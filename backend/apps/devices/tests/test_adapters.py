"""اختبارات محولات الأجهزة ومنع التكرار."""
from datetime import datetime

import pytest
from django.utils import timezone

from apps.attendance.models import AttendanceRawLog
from apps.devices.adapters.adms_adapter import ADMSAdapter
from apps.devices.adapters.base import RawAttendanceRecord
from apps.devices.adapters.mock_adapter import MockZKAdapter
from apps.devices.adapters.push_adapter import PushAdapter
from apps.devices.models import ZKDevice
from apps.devices.sync_service import DeviceSyncService


def test_mock_adapter_connect():
    a = MockZKAdapter({"ip_address": "10.0.0.1"})
    assert a.connect() is True and a.is_connected
    assert a.test_connection() is True
    a.disconnect()
    assert a.is_connected is False


def test_mock_adapter_returns_records():
    with MockZKAdapter({}) as a:
        records = a.get_attendance_logs()
    assert len(records) == len(MockZKAdapter.MOCK_USERS) * 2
    assert all(isinstance(r, RawAttendanceRecord) for r in records)
    assert {r.punch_type for r in records} == {0, 1}


@pytest.mark.django_db
def test_duplicate_prevention(employee):
    device = ZKDevice.objects.create(name="D1", serial_number="SN-DUP", protocol="mock")
    ts = timezone.make_aware(datetime(2026, 12, 1, 9, 0))
    rec = RawAttendanceRecord(device_user_id=employee.device_user_id, timestamp=ts, punch_type=0, raw_data={})
    svc = DeviceSyncService(device)
    assert svc.save_records([rec]) == (1, 0)
    assert svc.save_records([rec]) == (0, 1)
    assert AttendanceRawLog.objects.filter(device=device).count() == 1


@pytest.mark.django_db
def test_mock_full_sync_twice_no_duplicates():
    device = ZKDevice.objects.create(name="D2", serial_number="SN-MOCK", protocol="mock")
    first = DeviceSyncService(device).sync(triggered_by="manual")
    assert first.status == "success" and first.records_new > 0


def test_adms_adapter_interface_and_parsing():
    a = ADMSAdapter({})
    assert a.connect() and a.test_connection() == {"success": True, "mode": "push"}
    assert a.sync_records() == []
    recs = ADMSAdapter.parse_payload("101\t2026-12-01 09:01:00\t0\t1\n102\t2026-12-01 09:05:00\t0\t1")
    assert [r.device_user_id for r in recs] == [101, 102] and timezone.is_aware(recs[0].timestamp)


def test_push_adapter_buffer():
    a = PushAdapter({"ip_address": "10.0.0.9"})
    assert a.port == 4370 and a.connect()
    rec = RawAttendanceRecord(5, timezone.now(), 0, {})
    PushAdapter.push_to_buffer("10.0.0.9", 4370, rec)
    assert a.sync_records() == [rec]
    assert a.sync_records() == []


@pytest.mark.django_db
def test_adms_push_view(api_client, employee):
    device = ZKDevice.objects.create(name="ADMS", serial_number="ADMS-1", protocol="adms")
    body = {"serial_number": "ADMS-1", "records": [{"user_id": employee.device_user_id,
                                                    "timestamp": "2026-12-01 09:00:00", "punch": 0}]}
    r = api_client.post(f"/api/devices/adms/push/{device.id}/", body, format="json")
    assert r.status_code == 200, r.content
    assert r.data["new"] == 1
    r = api_client.post(f"/api/devices/adms/push/{device.id}/", body, format="json")
    assert r.data["duplicate"] == 1
    bad = api_client.post(f"/api/devices/adms/push/{device.id}/", {**body, "serial_number": "X"}, format="json")
    assert bad.status_code == 403
