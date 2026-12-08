"""B2: العطلات + الإجازة الأسبوعية + طلبات/أرصدة الإجازات + تبديل الوردية + التجميد اليومي + تكامل المحرك."""
from datetime import date, datetime, time
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import AuditLog
from apps.attendance.engine import AttendanceProcessor
from apps.attendance.models import AttendanceRawLog, AttendanceTransaction
from apps.devices.models import ZKDevice
from apps.employees.models import Employee
from apps.leaves import snapshot
from apps.leaves.models import (DailyAttendancePolicy, LeaveBalance, LeaveRequest, LeaveType, PublicHoliday,
                                ShiftOverride, WeeklyOff, to_spec_weekday)
from apps.leaves.tasks import freeze_daily_policies
from apps.shifts.models import Shift, ShiftEligibility

pytestmark = pytest.mark.django_db

PAST = date(2026, 12, 1)       # الثلاثاء (0=الأحد → 2)
FUTURE = date(2026, 12, 20)    # الأحد


def aware(h, m=0, d=PAST):
    return timezone.make_aware(datetime.combine(d, time(h, m)))


@pytest.fixture
def shift(db):
    return Shift.objects.create(name_ar="صباحية", code="M1", shift_type="morning", start_time=time(9),
                                end_time=time(17), grace_period_minutes=15, required_work_hours=8)


@pytest.fixture
def emp(employee, shift):
    ShiftEligibility.objects.create(employee=employee, shift=shift, priority=1, effective_from=date(2026, 1, 1))
    return employee


@pytest.fixture
def device(db):
    return ZKDevice.objects.create(name="D", serial_number="SN-LV", protocol="mock")


@pytest.fixture
def annual(db):
    return LeaveType.objects.create(name="سنوية-اختبار", max_days_per_year=5)


def punch(device, emp, h, m=0, d=PAST):
    return AttendanceRawLog.objects.create(device=device, device_user_id=emp.device_user_id, employee=emp,
                                           timestamp=aware(h, m, d))


# ---------- العطلات والإجازة الأسبوعية ----------
def test_public_holiday_crud_admin_only(auth_client, django_user_model, admin_user):
    r = auth_client.post("/api/public-holidays/", {"name": "عيد", "date": "2026-12-25", "holiday_type": "religious"},
                         format="json")
    assert r.status_code == 201, r.json()
    hid = r.json()["id"]
    assert auth_client.patch(f"/api/public-holidays/{hid}/", {"name": "عيد الميلاد"}, format="json").status_code == 200
    assert AuditLog.objects.filter(model_name="leaves.PublicHoliday", object_id=hid).count() >= 2
    viewer = django_user_model.objects.create_user(username="v", password="********************", role="hr_employee")
    from rest_framework.test import APIClient
    vc = APIClient()
    vc.force_authenticate(viewer)
    assert vc.get("/api/public-holidays/").status_code == 200
    assert vc.post("/api/public-holidays/", {"name": "x", "date": "2026-12-26"}, format="json").status_code == 403
    assert auth_client.delete(f"/api/public-holidays/{hid}/").status_code == 204


def test_recurring_holiday_matches_any_year():
    PublicHoliday.objects.create(name="ثورة", date=date(2020, 7, 23), is_recurring=True)
    assert PublicHoliday.for_date(date(2027, 7, 23)) and not PublicHoliday.for_date(date(2027, 7, 24))


def test_weekly_off_priority(emp, org):
    WeeklyOff.objects.create(weekday=5)                              # عام: الجمعة
    assert WeeklyOff.weekdays_for(emp) == {5}
    WeeklyOff.objects.create(department=org["d1"], weekday=6)        # القسم: السبت
    assert WeeklyOff.weekdays_for(emp) == {6}
    WeeklyOff.objects.create(employee=emp, weekday=0)                # الموظف: الأحد
    assert WeeklyOff.weekdays_for(emp) == {0}
    assert to_spec_weekday(date(2026, 12, 6)) == 0  # الأحد


# ---------- طلبات الإجازة والأرصدة ----------
def test_leave_cycle_balance_math(auth_client, emp, annual):
    r = auth_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                  "start_date": "2026-12-20", "end_date": "2026-12-22"}, format="json")
    assert r.status_code == 201, r.json()
    rid = r.json()["id"]
    bal = LeaveBalance.objects.get(employee=emp, leave_type=annual, year=2026)
    assert (bal.allocated, bal.used, bal.pending, bal.remaining) == (5, 0, 3, 2)
    assert auth_client.post(f"/api/leave-requests/{rid}/approve/").status_code == 200
    bal.refresh_from_db()
    assert (bal.used, bal.pending, bal.remaining) == (3, 0, 2)
    assert auth_client.post(f"/api/leave-requests/{rid}/cancel/").status_code == 200
    bal.refresh_from_db()
    assert (bal.used, bal.pending, bal.remaining) == (0, 0, 5)
    actions = set(AuditLog.objects.filter(object_id=rid, model_name="leaves.LeaveRequest").values_list("action", flat=True))
    assert {"leave_request_create", "leave_request_approve", "leave_request_cancel"} <= actions


def test_reject_releases_pending_and_needs_reason(auth_client, emp, annual):
    rid = auth_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                    "start_date": "2026-12-20", "end_date": "2026-12-20"},
                           format="json").json()["id"]
    assert auth_client.post(f"/api/leave-requests/{rid}/reject/", {}, format="json").status_code == 400
    r = auth_client.post(f"/api/leave-requests/{rid}/reject/", {"rejection_reason": "ضغط عمل"}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    bal = LeaveBalance.objects.get(employee=emp, leave_type=annual)
    assert bal.pending == 0 and bal.used == 0


def test_insufficient_balance_and_overlap(auth_client, emp, annual):
    r = auth_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                  "start_date": "2026-12-14", "end_date": "2026-12-20"}, format="json")
    assert r.status_code == 400 and "total_days" in r.json()["errors"]
    ok = auth_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                   "start_date": "2026-12-20", "end_date": "2026-12-21"}, format="json")
    assert ok.status_code == 201
    dup = auth_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                    "start_date": "2026-12-21", "end_date": "2026-12-21"}, format="json")
    assert dup.status_code == 400


def test_leave_days_exclude_holidays_and_weekly_off(auth_client, emp, annual):
    WeeklyOff.objects.create(weekday=5)  # الجمعة
    PublicHoliday.objects.create(name="عطلة", date=date(2026, 12, 21))
    r = auth_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                  "start_date": "2026-12-20", "end_date": "2026-12-26"}, format="json")
    assert r.status_code == 201, r.json()
    assert Decimal(r.json()["total_days"]) == 5  # 7 أيام − الجمعة − العطلة


def test_employee_cannot_approve_own_and_dept_head_can(api_client, django_user_model, emp, annual, org):
    me = django_user_model.objects.create_user(username="emp1", password="********************", role="hr_employee")
    emp.user = me
    emp.save()
    head = django_user_model.objects.create_user(username="head", password="********************", role="dept_manager")
    org["d1"].manager = head
    org["d1"].save()
    api_client.force_authenticate(me)
    rid = api_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                   "start_date": "2026-12-20", "end_date": "2026-12-20"},
                          format="json").json()["id"]
    assert api_client.post(f"/api/leave-requests/{rid}/approve/").status_code == 403
    api_client.force_authenticate(head)
    assert api_client.post(f"/api/leave-requests/{rid}/approve/").status_code == 200
    assert LeaveRequest.objects.get(pk=rid).approved_by == head


# ---------- التجميد اليومي ----------
def test_freeze_then_shift_edit_does_not_change_frozen_day(emp, shift):
    p = snapshot.get_or_freeze(emp, PAST)
    assert p.shift_id == shift.id and p.start_time == time(9) and p.source == "eligibility"
    shift.start_time, shift.grace_period_minutes = time(11), 0
    shift.save()
    p2 = snapshot.get_or_freeze(emp, PAST)
    assert p2.pk == p.pk and p2.start_time == time(9) and p2.grace_minutes == 15
    assert DailyAttendancePolicy.objects.filter(employee=emp, date=PAST).count() == 1
    # يوم غير مجمد يأخذ الإعداد الجديد
    assert snapshot.get_or_freeze(emp, date(2026, 12, 2)).start_time == time(11)


def test_engine_uses_frozen_shift_after_edit(emp, shift, device):
    snapshot.get_or_freeze(emp, PAST)
    shift.start_time = time(7)  # تعديل لاحق: كان سيجعل البصمة متأخرة ساعتين
    shift.save()
    punch(device, emp, 9, 5)
    punch(device, emp, 17)
    AttendanceProcessor(emp, PAST).process()
    tx = AttendanceTransaction.objects.get(employee=emp, date=PAST)
    assert tx.late_minutes == 0 and tx.status == "present"
    assert tx.shift_match_explanation["frozen"] is True


def test_on_demand_freeze_and_scheduler_task_idempotent(emp):
    assert not DailyAttendancePolicy.objects.filter(employee=emp).exists()
    r1 = freeze_daily_policies(date_str="2026-12-03", force=True)
    r2 = freeze_daily_policies(date_str="2026-12-03", force=True)
    assert DailyAttendancePolicy.objects.filter(employee=emp, date=date(2026, 12, 3)).count() == 1
    assert r1 != r2 or DailyAttendancePolicy.objects.count() == 1


def test_frozen_holiday_flag_and_multiplier(emp):
    PublicHoliday.objects.create(name="عطلة", date=PAST)
    p = snapshot.get_or_freeze(emp, PAST)
    assert p.is_holiday and p.holiday_name == "عطلة" and p.policy_snapshot["overtime_kind"] == "friday"


# ---------- تكامل المحرك ----------
def test_holiday_no_late_no_deduction(emp, device):
    PublicHoliday.objects.create(name="عطلة", date=PAST)
    punch(device, emp, 10, 30)
    punch(device, emp, 14)
    AttendanceProcessor(emp, PAST).process()
    tx = AttendanceTransaction.objects.get(employee=emp, date=PAST)
    assert tx.late_minutes == 0 and tx.early_departure_minutes == 0
    assert tx.violations.count() == 0 and tx.overtime_minutes == 210


def test_weekly_off_without_punch_is_day_off(emp):
    WeeklyOff.objects.create(weekday=to_spec_weekday(PAST))
    AttendanceProcessor(emp, PAST).process()
    tx = AttendanceTransaction.objects.get(employee=emp, date=PAST)
    assert tx.status == "day_off" and tx.violations.count() == 0


def test_holiday_without_punch_is_holiday(emp):
    PublicHoliday.objects.create(name="عطلة", date=PAST)
    AttendanceProcessor(emp, PAST).process()
    assert AttendanceTransaction.objects.get(employee=emp, date=PAST).status == "holiday"


def test_approved_leave_request_shows_as_leave(auth_client, emp, annual):
    r = auth_client.post("/api/leave-requests/", {"employee": emp.id, "leave_type": annual.id,
                                                  "start_date": "2026-12-01", "end_date": "2026-12-01"}, format="json")
    auth_client.post(f"/api/leave-requests/{r.json()['id']}/approve/")
    AttendanceProcessor(emp, PAST).process()
    tx = AttendanceTransaction.objects.get(employee=emp, date=PAST)
    assert tx.status == "leave" and not tx.violations.filter(violation_type="absent").exists()


def test_absent_on_normal_day_still_absent(emp):
    AttendanceProcessor(emp, PAST).process()
    assert AttendanceTransaction.objects.get(employee=emp, date=PAST).status == "absent"


# ---------- تبديل الوردية ----------
def test_shift_override_and_swap_refreezes(auth_client, emp, shift, org):
    night = Shift.objects.create(name_ar="مسائية", code="N1", shift_type="evening", start_time=time(15),
                                 end_time=time(23), grace_period_minutes=10, required_work_hours=8)
    other = Employee.objects.create(name_ar="منى", branch=org["b1"], department=org["d1"], device_user_id=202)
    ShiftEligibility.objects.create(employee=other, shift=night, priority=1, effective_from=date(2026, 1, 1))
    snapshot.get_or_freeze(emp, FUTURE)  # يوم مجمد مسبقاً
    r = auth_client.post("/api/shift-overrides/", {"employee": emp.id, "date": "2026-12-20", "new_shift": night.id,
                                                   "reason": "تبديل", "swapped_with": other.id}, format="json")
    assert r.status_code == 201, r.json()
    assert snapshot.get_or_freeze(emp, FUTURE).shift_id == night.id         # أُعيد تجميده بقرار صريح
    assert snapshot.get_or_freeze(other, FUTURE).shift_id == shift.id       # الطرف الآخر أخذ وردية الموظف
    assert ShiftOverride.objects.filter(mirror_of_id=r.json()["id"]).exists()
    assert AuditLog.objects.filter(action="daily_policy_refreeze").exists()
    # الإلغاء = تعطيل لا حذف
    assert auth_client.delete(f"/api/shift-overrides/{r.json()['id']}/").status_code == 204
    assert ShiftOverride.objects.filter(is_active=False).count() == 2
    assert snapshot.get_or_freeze(emp, FUTURE).shift_id == shift.id


def test_calendar_and_settings_endpoints(auth_client, emp, annual):
    PublicHoliday.objects.create(name="عطلة", date=date(2026, 12, 25))
    WeeklyOff.objects.create(weekday=5)
    r = auth_client.get(f"/api/leave-calendar/?year=2026&month=12&employee_id={emp.id}")
    assert r.status_code == 200
    kinds = {d["date"]: d["kind"] for d in r.json()["days"]}
    assert kinds["2026-12-25"] == "holiday" and kinds["2026-12-18"] == "weekly_off" and kinds["2026-12-01"] == "work"
    assert not DailyAttendancePolicy.objects.filter(date=date(2026, 12, 15)).exists()  # المعاينة لا تحفظ
    s = auth_client.patch("/api/policy-settings/", {"multi_device_merge_seconds": 45}, format="json")
    assert s.status_code == 200 and s.json()["multi_device_merge_seconds"] == 45
    assert AuditLog.objects.filter(action="policy_settings_update").exists()
    assert auth_client.get("/api/leave-me/").status_code == 200
