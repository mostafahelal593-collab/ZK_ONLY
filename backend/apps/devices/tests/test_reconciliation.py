"""المزامنة Idempotent + حفظ السجلات غير المربوطة + الفاشلة + شاشة المطابقة + ضبط الساعة."""
from datetime import datetime

import pytest
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.attendance.models import AttendanceRawLog
from apps.devices.adapters.base import RawAttendanceRecord
from apps.devices.models import SyncFailureLog, ZKDevice
from apps.devices.sync_service import DeviceSyncService
from apps.employees.models import Employee

pytestmark = pytest.mark.django_db


def ts(h, m=0, d=1):
    return timezone.make_aware(datetime(2026, 12, d, h, m))


@pytest.fixture
def device(db):
    return ZKDevice.objects.create(name="D", serial_number="SN-REC", protocol="mock")


def records(employee):
    return [RawAttendanceRecord(employee.device_user_id, ts(9), 0, {}, "1"),
            RawAttendanceRecord(employee.device_user_id, ts(17), 1, {}, "2"),
            RawAttendanceRecord(555, ts(9, 5), 0, {"user_id": "555"}, "3"),      # غير مربوط
            RawAttendanceRecord(None, ts(9, 7), 255, {"user_id": "AB"}, "4", "رقم مستخدم غير رقمي"),
            RawAttendanceRecord(employee.device_user_id, ts(9), 0, {}, "1")]      # مكرر داخل نفس الدفعة


def test_every_record_accounted_and_idempotent(device, employee):
    svc = DeviceSyncService(device)
    s1 = svc._save_logs(records(employee))
    assert s1 == {"new": 3, "duplicate": 1, "failed": 1, "matched": 2, "unmatched": 1, "merged": 0}
    assert sum(s1[k] for k in ("new", "duplicate", "failed")) == len(records(employee))
    raw = AttendanceRawLog.objects.get(device_user_id=555)
    assert raw.employee_id is None and raw.match_status == "unmatched"
    assert SyncFailureLog.objects.get(device=device).error_message == "رقم مستخدم غير رقمي"
    s2 = svc._save_logs(records(employee)[:3])  # إعادة القراءة الكاملة: لا تكرار
    assert s2["new"] == 0 and s2["duplicate"] == 3
    assert AttendanceRawLog.objects.filter(device=device).count() == 3


def test_inactive_employee_still_matched(device, employee):
    employee.is_active = False
    employee.save()
    DeviceSyncService(device)._save_logs(records(employee)[:1])
    assert AttendanceRawLog.objects.get(device=device).match_status == "matched"


def test_unmatched_and_match_endpoints(auth_client, device, employee, org):
    DeviceSyncService(device)._save_logs(records(employee))
    r = auth_client.get(f"/api/devices/{device.id}/unmatched/")
    assert r.status_code == 200 and [u["device_user_id"] for u in r.json()] == [555]
    new_emp = Employee.objects.create(name_ar="سارة", branch=org["b1"], department=org["d1"])
    bad = auth_client.post(f"/api/devices/{device.id}/match/", {"device_user_id": 555, "employee_id": employee.id},
                           format="json")
    assert bad.status_code == 400 and "employee_id" in bad.json()["errors"]
    r = auth_client.post(f"/api/devices/{device.id}/match/", {"device_user_id": 555, "employee_id": new_emp.id},
                         format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["linked_records"] == 1
    raw = AttendanceRawLog.objects.get(device_user_id=555)
    assert raw.employee_id == new_emp.id and raw.match_status == "matched"
    assert AuditLog.objects.filter(action="device_user_match", object_id=new_emp.id).exists()
    assert auth_client.get(f"/api/devices/{device.id}/unmatched/").json() == []


def test_reconciliation_and_reprocess(auth_client, device, employee, org):
    DeviceSyncService(device)._save_logs(records(employee))
    r = auth_client.get(f"/api/devices/{device.id}/reconciliation/?status=unmatched")
    assert r.status_code == 200
    s = r.json()["summary"]
    assert (s["imported"], s["processed"], s["pending"], s["failed"]) == (3, 2, 1, 1)
    assert r.json()["count"] == 1 and r.json()["results"][0]["device_user_id"] == 555
    assert auth_client.get(f"/api/devices/{device.id}/reconciliation/?status=failed").json()["count"] == 1
    # الموظف أُضيف لاحقاً بنفس الرقم → «معالجة» تربطه
    Employee.objects.create(name_ar="جديد", branch=org["b1"], department=org["d1"], device_user_id=555)
    r = auth_client.post(f"/api/devices/{device.id}/reprocess/", {}, format="json")
    assert r.status_code == 200 and r.json()["linked_records"] == 1 and r.json()["still_pending"] == 0
    assert auth_client.get("/api/devices/reconciliation-summary/").status_code == 200


def test_full_sync_records_clock_and_counts(auth_client, device):
    r = auth_client.post(f"/api/devices/{device.id}/pull_logs/", {"full": "true"}, format="json")
    assert r.status_code == 200
    device.refresh_from_db()
    assert device.last_clock_sync_at is not None and device.last_clock_drift_seconds == 0
    s = auth_client.get(f"/api/devices/{device.id}/reconciliation/").json()["summary"]
    lf = s["last_full_read"]
    assert lf["full"] is True and lf["unaccounted"] == 0 and s["device_total"] == lf["fetched"]
    assert s["pending"] == lf["unmatched"] and lf["unmatched"] == lf["fetched"]  # لا موظفين = كل السجلات معلقة


def test_clock_sync_disabled(device):
    device.auto_sync_clock = False
    device.save()
    DeviceSyncService(device).sync(full=True)
    device.refresh_from_db()
    assert device.last_clock_sync_at is None
