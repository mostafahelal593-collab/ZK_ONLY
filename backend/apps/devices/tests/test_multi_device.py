"""B1: تعدد الأجهزة + الدمج + نقل الجهاز + device_record_id + مزامنة فترة + سجل الفشل + إعادة المعالجة لفترة."""
from datetime import date, datetime, timedelta
from unittest import mock

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.attendance.models import AttendanceRawLog
from apps.devices.adapters.base import RawAttendanceRecord
from apps.devices.models import EmployeeDevice, SyncFailureLog, ZKDevice
from apps.devices.sync_service import DeviceSyncService
from apps.leaves.models import AttendancePolicySettings

pytestmark = pytest.mark.django_db


def ts(h, m=0, s=0, d=1):
    return timezone.make_aware(datetime(2026, 12, d, h, m, s))


@pytest.fixture
def devs(db):
    return (ZKDevice.objects.create(name="A", serial_number="SN-A", protocol="mock"),
            ZKDevice.objects.create(name="B", serial_number="SN-B", protocol="mock"))


def test_merge_same_employee_two_devices_within_window(devs, employee):
    a, b = devs
    DeviceSyncService(a)._save_logs([RawAttendanceRecord(employee.device_user_id, ts(9, 0, 0), 0, {})])
    s = DeviceSyncService(b)._save_logs([RawAttendanceRecord(employee.device_user_id, ts(9, 0, 40), 0, {}),
                                         RawAttendanceRecord(employee.device_user_id, ts(9, 5), 0, {})])
    assert s["merged"] == 1 and s["new"] == 2
    merged = AttendanceRawLog.objects.get(device=b, timestamp=ts(9, 0, 40))
    assert merged.is_duplicate is True  # محفوظ (لا حذف) لكنه مستبعد من الحساب
    assert AttendanceRawLog.objects.filter(device=b, timestamp=ts(9, 5), is_duplicate=False).exists()
    # الروابط تُنشأ تلقائياً للجهازين
    assert set(EmployeeDevice.objects.filter(employee=employee, active=True).values_list("device_id", flat=True)) == {a.id, b.id}


def test_merge_window_comes_from_settings(devs, employee):
    cfg = AttendancePolicySettings.get()
    cfg.multi_device_merge_seconds = 10
    cfg.save()
    a, b = devs
    DeviceSyncService(a)._save_logs([RawAttendanceRecord(employee.device_user_id, ts(9), 0, {})])
    s = DeviceSyncService(b)._save_logs([RawAttendanceRecord(employee.device_user_id, ts(9, 0, 40), 0, {})])
    assert s["merged"] == 0


def test_device_record_id_unique_and_idempotent(devs, employee):
    a, _ = devs
    log = AttendanceRawLog.objects.create(device=a, device_user_id=101, employee=employee, timestamp=ts(8))
    assert log.device_record_id == AttendanceRawLog.make_record_id(101, ts(8))
    with pytest.raises(IntegrityError), transaction.atomic():
        AttendanceRawLog.objects.create(device=a, device_user_id=101, timestamp=ts(8, 0, 1),
                                        device_record_id=log.device_record_id)
    svc = DeviceSyncService(a)
    recs = [RawAttendanceRecord(101, ts(8), 0, {})]
    assert svc._save_logs(recs)["duplicate"] == 1
    assert AttendanceRawLog.objects.filter(device=a).count() == 1


def test_sync_failure_log_has_raw_data_and_reason(devs):
    a, _ = devs
    DeviceSyncService(a)._save_logs([RawAttendanceRecord(None, ts(9), 255, {"user_id": "X"}, "77", "رقم غير صالح")])
    f = SyncFailureLog.objects.get(device=a)
    assert f.device_record_id == "77" and f.raw_data.get("user_id") == "X" and f.error_message == "رقم غير صالح"


def test_transfer_keeps_old_records(auth_client, devs, employee):
    a, b = devs
    DeviceSyncService(a)._save_logs([RawAttendanceRecord(employee.device_user_id, ts(9), 0, {})])
    r = auth_client.post("/api/devices/employee-links/transfer/",
                         {"employee": employee.id, "from_device": a.id, "to_device": b.id}, format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["records_kept"] == 1
    assert not EmployeeDevice.objects.get(employee=employee, device=a).active
    assert EmployeeDevice.objects.get(employee=employee, device=b).active
    assert AttendanceRawLog.objects.get(device=a).employee_id == employee.id
    assert AuditLog.objects.filter(action="employee_device_transfer").exists()
    # لا حذف للروابط
    link = EmployeeDevice.objects.get(employee=employee, device=a)
    assert auth_client.delete(f"/api/devices/employee-links/{link.id}/").status_code == 405


def _fake_adapter(records):
    ad = mock.MagicMock()
    ad.__enter__.return_value = ad
    ad.get_attendance_logs.side_effect = lambda start_date=None: [r for r in records
                                                                 if start_date is None or r.timestamp >= start_date]
    ad.IS_SIMULATION = False
    return ad


def test_range_sync_endpoint(auth_client, devs, employee):
    a, _ = devs
    a.auto_sync_clock = False
    a.save()
    recs = [RawAttendanceRecord(employee.device_user_id, ts(9, d=d), 0, {}) for d in (1, 5, 10)]
    with mock.patch("apps.devices.sync_service.get_adapter", return_value=_fake_adapter(recs)):
        r = auth_client.post(f"/api/devices/{a.id}/sync/",
                             {"mode": "range", "from_date": "2026-12-04", "to_date": "2026-12-06"}, format="json")
    assert r.status_code in (200, 202), r.json()
    assert list(AttendanceRawLog.objects.filter(device=a).values_list("timestamp", flat=True)) == [ts(9, d=5)]
    a.refresh_from_db()
    assert a.last_sync_success is not None and a.last_sync_at is None  # range لا يحرّك مؤشر الجديد
    bad = auth_client.post(f"/api/devices/{a.id}/sync/", {"mode": "range", "from_date": "2026-12-06",
                                                          "to_date": "2026-12-01"}, format="json")
    assert bad.status_code == 400
    assert auth_client.post(f"/api/devices/{a.id}/sync/", {"mode": "xyz"}, format="json").status_code == 400


def test_reconciliation_date_filter_and_reprocess_range(auth_client, devs, employee):
    a, _ = devs
    DeviceSyncService(a)._save_logs([RawAttendanceRecord(employee.device_user_id, ts(9, d=1), 0, {}),
                                     RawAttendanceRecord(employee.device_user_id, ts(9, d=20), 0, {})])
    r = auth_client.get(f"/api/devices/{a.id}/reconciliation/?from_date=2026-12-15&to_date=2026-12-31")
    assert r.status_code == 200 and r.json()["count"] == 1
    assert "last_sync_success" in r.json()["summary"]
    r = auth_client.post(f"/api/devices/{a.id}/reprocess-range/", {"from_date": "2026-12-01", "to_date": "2026-12-31"},
                         format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["days_to_process"] == 2
    assert AuditLog.objects.filter(action="device_reprocess_range", object_id=a.id).exists()
    assert AttendanceRawLog.objects.filter(device=a).count() == 2
    too_long = auth_client.post(f"/api/devices/{a.id}/reprocess-range/",
                                {"from_date": "2024-01-01", "to_date": "2026-01-01"}, format="json")
    assert too_long.status_code == 400
