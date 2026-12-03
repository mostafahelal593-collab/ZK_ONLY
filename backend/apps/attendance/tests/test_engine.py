"""اختبارات محرك الحضور الذكي."""
from datetime import date, datetime, time
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.attendance.deductions import calculate_deduction
from apps.attendance.engine import AttendanceProcessor, ShiftMatcher
from apps.attendance.models import AttendanceRawLog, AttendanceTransaction, DeductionRule
from apps.devices.models import ZKDevice
from apps.shifts.models import Shift, ShiftEligibility

WORK_DATE = date(2026, 12, 1)  # الثلاثاء


def aware(h, m=0, d=WORK_DATE):
    return timezone.make_aware(datetime.combine(d, time(h, m)))


@pytest.fixture
def shifts(db):
    morning = Shift.objects.create(name_ar="صباحية", code="M", shift_type="morning", start_time=time(9),
                                   end_time=time(16), grace_period_minutes=15, required_work_hours=7)
    evening = Shift.objects.create(name_ar="مسائية", code="E", shift_type="evening", start_time=time(16),
                                   end_time=time(23), grace_period_minutes=15, required_work_hours=7)
    return morning, evening


@pytest.fixture
def eligible_employee(employee, shifts):
    for i, s in enumerate(shifts, start=1):
        ShiftEligibility.objects.create(employee=employee, shift=s, priority=i, effective_from=date(2026, 1, 1))
    return employee


@pytest.fixture
def device(db):
    return ZKDevice.objects.create(name="جهاز اختبار", serial_number="TEST-SN-1", protocol="mock")


def punch(device, emp, dt):
    return AttendanceRawLog.objects.create(device=device, employee=emp, device_user_id=emp.device_user_id, timestamp=dt)


def test_shift_matcher_exact_match(eligible_employee, shifts):
    decision = ShiftMatcher(eligible_employee, WORK_DATE).find_best_shift(aware(9, 0), aware(16, 0))
    assert decision.best_match.shift == shifts[0]
    assert decision.best_match.confidence_score >= ShiftMatcher.HIGH_CONFIDENCE
    assert decision.final_status == "confirmed"
    assert not decision.best_match.is_late


def test_shift_matcher_evening_shift(eligible_employee, shifts):
    decision = ShiftMatcher(eligible_employee, WORK_DATE).find_best_shift(aware(16, 5), aware(23, 0))
    assert decision.best_match.shift == shifts[1]
    assert decision.best_match.confidence_score >= 85
    assert decision.best_match.late_minutes == 0  # داخل فترة السماح


def test_low_confidence_goes_to_review(eligible_employee, device):
    punch(device, eligible_employee, aware(13, 0))  # منتصف المسافة بين الورديتين
    decision = AttendanceProcessor(eligible_employee, WORK_DATE).process()
    assert decision.requires_manual_review
    assert decision.best_match.confidence_score < ShiftMatcher.MEDIUM_CONFIDENCE
    tx = AttendanceTransaction.objects.get(employee=eligible_employee, date=WORK_DATE)
    assert tx.requires_review is True


def test_explanation_contains_reason(eligible_employee, device, shifts):
    punch(device, eligible_employee, aware(8, 55))
    punch(device, eligible_employee, aware(16, 2))
    AttendanceProcessor(eligible_employee, WORK_DATE).process()
    tx = AttendanceTransaction.objects.get(employee=eligible_employee, date=WORK_DATE)
    expl = tx.shift_match_explanation
    assert expl["candidates"], "يجب حفظ المرشحين"
    assert any(shifts[0].name_ar in line for line in expl["decision_log"])
    best = max(expl["candidates"], key=lambda c: c["score"])
    assert best["shift"] == shifts[0].name_ar
    assert "proximity" in best["explanation"]["scores"]


def test_no_deduction_on_low_confidence(eligible_employee, device):
    DeductionRule.objects.create(name="تأخير", rule_type="LATENESS", threshold_minutes=15, deduction_type="PER_MINUTE",
                                 deduction_value=Decimal("1.00"))
    punch(device, eligible_employee, aware(13, 0))
    AttendanceProcessor(eligible_employee, WORK_DATE).process()
    tx = AttendanceTransaction.objects.get(employee=eligible_employee, date=WORK_DATE)
    assert tx.shift_match_confidence < 60
    assert not tx.violations.filter(requires_deduction=True).exists()
    amount, _ = calculate_deduction(tx, "late", tx.late_minutes)
    assert amount == Decimal("0")


def test_deduction_applied_on_high_confidence(eligible_employee, device, shifts):
    """ضبط عكسي: مع ثقة كافية (≥60%) تُطبَّق قاعدة الخصم."""
    from datetime import timedelta
    for i in range(1, 6):  # سجل تاريخي على الوردية الصباحية يرفع الثقة
        AttendanceTransaction.objects.create(employee=eligible_employee, date=WORK_DATE - timedelta(days=i),
                                             shift=shifts[0], status="present")
    DeductionRule.objects.create(name="تأخير", rule_type="LATENESS", threshold_minutes=10, deduction_type="PER_MINUTE",
                                 deduction_value=Decimal("2.00"))
    punch(device, eligible_employee, aware(9, 28))
    punch(device, eligible_employee, aware(16, 30))
    AttendanceProcessor(eligible_employee, WORK_DATE).process()
    tx = AttendanceTransaction.objects.get(employee=eligible_employee, date=WORK_DATE)
    assert tx.late_minutes == 13
    assert tx.shift_match_confidence >= 60
    amount, rule = calculate_deduction(tx, "late", tx.late_minutes)
    assert rule is not None and amount == Decimal("26.00")
