"""B3/B4: محرك الخصومات + الأذون + التكامل مع معالج الحضور."""
from datetime import date, datetime, time
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.attendance.engine import AttendanceProcessor
from apps.attendance.models import AttendanceRawLog
from apps.deductions.engine import compute
from apps.deductions.models import DeductionPolicy, DeductionResult
from apps.devices.models import ZKDevice
from apps.permits.models import MonthlyPermissionBalance, PermissionRequest
from apps.shifts.models import Shift, ShiftEligibility

pytestmark = pytest.mark.django_db
DAY = date(2026, 12, 1)


def P(**kw):
    base = dict(name="t", grace_minutes=15, deduction_method="per_minute", per_minute_value=Decimal("2"))
    base.update(kw)
    return DeductionPolicy(**base)


def test_grace_then_multiplier_on_minutes():
    c = compute(P(multiplier=Decimal("3")), 20, "late")
    assert (c["net_minutes"], c["multiplied_minutes"], c["deduction_amount"]) == (5, 15, Decimal("30.00"))
    assert compute(P(), 15, "late")["deduction_amount"] == 0          # داخل السماح
    assert compute(P(grace_behavior="from_shift_start"), 20, "late")["net_minutes"] == 20


def test_quarter_rounding_and_methods():
    assert compute(P(rounding_unit="quarter"), 17, "late")["rounded_minutes"] == 15
    assert compute(P(rounding_unit="quarter"), 32, "late")["rounded_minutes"] == 30
    assert compute(P(deduction_method="per_hour", per_hour_value=Decimal("60")), 45, "late")["deduction_amount"] == Decimal("30.00")
    assert compute(P(deduction_method="fixed_amount", fixed_amount_value=Decimal("50")), 16, "late")["deduction_amount"] == Decimal("50.00")
    assert compute(P(deduction_method="percentage", percentage_value=Decimal("1")), 30, "late", salary=Decimal("6000"))["deduction_amount"] == Decimal("60.00")
    tiers = [{"up_to_minutes": 15, "method": "per_minute", "value": 2}, {"up_to_minutes": 30, "method": "per_minute", "value": 3},
             {"up_to_minutes": None, "method": "fixed_amount", "value": 50}]
    t = P(deduction_method="tiered", tiers=tiers)
    assert compute(t, 25, "late")["deduction_amount"] == Decimal("20.00")   # 10 د × 2
    assert compute(t, 40, "late")["deduction_amount"] == Decimal("75.00")   # 25 د × 3
    assert compute(t, 60, "late")["deduction_amount"] == Decimal("50.00")


def test_permission_cover_no_second_grace():
    c = compute(P(), 40, "late", permission_minutes=30)
    assert c["net_minutes"] == 10 and c["grace_minutes"] == 0


@pytest.fixture
def setup(employee):
    sh = Shift.objects.create(name_ar="صباحية", code="M1", shift_type="morning", start_time=time(9), end_time=time(17),
                              grace_period_minutes=15, required_work_hours=8)
    ShiftEligibility.objects.create(employee=employee, shift=sh, priority=1, effective_from=date(2026, 1, 1))
    dev = ZKDevice.objects.create(name="D", serial_number="SN-B3", protocol="mock")
    DeductionPolicy.objects.create(name="عامة", grace_minutes=15, deduction_method="per_minute", per_minute_value=Decimal("1"))
    return employee, dev


def punch(dev, emp, h, m=0):
    AttendanceRawLog.objects.create(device=dev, device_user_id=emp.device_user_id, employee=emp,
                                    timestamp=timezone.make_aware(datetime.combine(DAY, time(h, m))))


def test_engine_creates_pending_result_and_hr_approval(setup, auth_client, api_client, django_user_model):
    emp, dev = setup
    punch(dev, emp, 9, 40)
    punch(dev, emp, 17, 0)
    AttendanceProcessor(emp, DAY).process()
    AttendanceProcessor(emp, DAY).process()  # idempotent
    rs = DeductionResult.objects.filter(employee=emp, date=DAY)
    assert rs.count() == 1
    r = rs.get()
    assert r.violation_type == "late" and r.raw_minutes == 40 and r.net_minutes == 25
    assert r.status in ("pending_approval", "pending_review")  # لا اعتماد تلقائي أبداً
    u = django_user_model.objects.create_user(username="dm", password="x", role="dept_manager")
    api_client.force_authenticate(u)
    assert api_client.post(f"/api/deduction-results/{r.id}/approve/", {}, format="json").status_code == 403
    api_client.force_authenticate(django_user_model.objects.get(username="admin_t"))
    resp = api_client.post(f"/api/deduction-results/{r.id}/approve/", {"review_note": "ok"}, format="json")
    assert resp.status_code == 200 and resp.json()["status"] == "approved"
    assert AuditLog.objects.filter(action="deduction_approve", object_id=r.id).exists()
    AttendanceProcessor(emp, DAY).process()
    assert DeductionResult.objects.get(pk=r.id).status == "approved"  # النتيجة المعتمدة لا تُلمس


def test_policy_rejects_no_hr_approval_and_preview(auth_client):
    r = auth_client.post("/api/deduction-policies/", {"name": "x", "deduction_method": "per_minute", "per_minute_value": "1",
                                                      "requires_hr_approval": False}, format="json")
    assert r.status_code == 400
    r = auth_client.post("/api/deduction-policies/preview/", {"minutes": 20, "violation_type": "late", "grace_minutes": 15,
                                                              "multiplier": "3", "deduction_method": "per_minute",
                                                              "per_minute_value": "2"}, format="json")
    assert r.status_code == 200 and r.json()["deduction_amount"] == "30.00"


def test_permission_flow_covers_late_and_charges_balance(setup, auth_client, admin_user):
    emp, dev = setup
    emp.user = admin_user.__class__.objects.create_user(username="emp1", password="x")
    emp.save()
    r = auth_client.post("/api/permission-requests/", {"employee": emp.id, "permission_type": "late_in", "date": "2026-12-01",
                                                       "start_time": "09:00", "end_time": "10:00", "reason": "مشوار"}, format="json")
    assert r.status_code == 201, r.json()
    assert r.json()["duration_minutes"] == 60
    assert auth_client.post(f"/api/permission-requests/{r.json()['id']}/approve/", {}, format="json").status_code == 200
    bal = MonthlyPermissionBalance.objects.get(employee=emp, year=2026, month=12)
    assert bal.used_hours == Decimal("1.00") and bal.remaining_hours == Decimal("1.00")
    punch(dev, emp, 9, 50)
    punch(dev, emp, 17, 0)
    AttendanceProcessor(emp, DAY).process()
    assert not DeductionResult.objects.filter(employee=emp, date=DAY, violation_type="late").exists()
    # تجاوز الرصيد (المتبقي ساعة واحدة)
    r2 = auth_client.post("/api/permission-requests/", {"employee": emp.id, "permission_type": "hours_during_day",
                                                        "date": "2026-12-02", "start_time": "11:00", "end_time": "13:00",
                                                        "reason": "x"}, format="json")
    assert r2.status_code == 400
    assert PermissionRequest.objects.count() == 1
