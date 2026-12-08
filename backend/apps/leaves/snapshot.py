"""التجميد اليومي للوردية والسياسة (DailyAttendancePolicy).

- يُولَّد لكل موظف نشط كل يوم (المجدول عند منتصف الليل حسب الإعدادات).
- أي حساب حضور يقرأ من التجميد؛ لو غير موجود يُنشأ لحظياً من الإعداد الحالي ويُحفظ.
- بعد التجميد: تعديل الورديات/السياسات لا يغيّر الأيام المجمدة (إلا «إعادة تجميد» صريحة مسجّلة في سجل التدقيق).
"""
import logging
from datetime import date, time
from decimal import Decimal
from types import SimpleNamespace

from django.db import IntegrityError, transaction
from django.db.models import Q

from .models import AttendancePolicySettings, DailyAttendancePolicy, PublicHoliday, ShiftOverride, WeeklyOff, to_spec_weekday

logger = logging.getLogger("leaves.snapshot")

SHIFT_FIELDS = ("id", "name_ar", "code", "shift_type", "start_time", "end_time", "window_start", "window_end",
                "min_hours", "is_overnight", "grace_period_minutes", "early_departure_minutes", "required_work_hours",
                "applicable_days", "is_flexible", "break_duration_minutes")


def _ser(v):
    if isinstance(v, time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, Decimal):
        return str(v)
    return v


def shift_to_dict(shift) -> dict:
    return {f: _ser(getattr(shift, f, None)) for f in SHIFT_FIELDS}


def frozen_shift(d: dict):
    """كائن وردية من النسخة المجمدة بنفس الخصائص التي يستخدمها محرك الحضور."""
    def t(v):
        return time.fromisoformat(v) if v else None

    def dec(v):
        return Decimal(v) if v not in (None, "") else None

    return SimpleNamespace(
        id=d.get("id"), name_ar=d.get("name_ar") or "", code=d.get("code") or "", shift_type=d.get("shift_type"),
        start_time=t(d.get("start_time")), end_time=t(d.get("end_time")),
        window_start=t(d.get("window_start")), window_end=t(d.get("window_end")), min_hours=dec(d.get("min_hours")),
        is_overnight=bool(d.get("is_overnight")), grace_period_minutes=int(d.get("grace_period_minutes") or 0),
        early_departure_minutes=int(d.get("early_departure_minutes") or 0),
        required_work_hours=dec(d.get("required_work_hours")) or Decimal("0"),
        applicable_days=d.get("applicable_days") or [], is_flexible=bool(d.get("is_flexible")),
        break_duration_minutes=int(d.get("break_duration_minutes") or 0), is_frozen=True)


def _is_flex(s) -> bool:
    return bool(getattr(s, "is_flexible", False) or getattr(s, "shift_type", "") == "flexible")


def resolve_shifts(employee, d: date) -> tuple:
    """(قائمة الورديات المرشحة بالأولوية، المصدر، يوم راحة من استثناء؟)."""
    from apps.shifts.models import ScheduleException, ShiftEligibility
    ov = (ShiftOverride.objects.filter(employee=employee, is_active=True, start_date__lte=d, end_date__gte=d)
          .select_related("new_shift").order_by("-created_at").first())
    if ov:
        return [ov.new_shift], "override", False, {"override_id": ov.id, "reason": ov.reason,
                                                   "swapped_with": ov.swapped_with_id}
    exc = ScheduleException.objects.filter(employee=employee, date=d).select_related("shift").first()
    if exc and exc.exception_type == "shift_change" and exc.shift:
        return [exc.shift], "exception", False, {"exception_id": exc.id}
    if exc and exc.exception_type == "day_off":
        return [], "exception", True, {"exception_id": exc.id}
    elig = list(ShiftEligibility.objects.filter(employee=employee, is_active=True, shift__is_active=True)
                .filter(Q(effective_from__lte=d) | Q(effective_from__isnull=True))
                .filter(Q(effective_to__gte=d) | Q(effective_to__isnull=True))
                .select_related("shift").order_by("priority"))
    return [e.shift for e in elig], ("eligibility" if elig else "none"), False, {}


def _multipliers() -> dict:
    from apps.schedules.models import OvertimeMultiplier
    out = {}
    for m in OvertimeMultiplier.objects.filter(is_active=True).order_by("id"):
        out.setdefault(m.kind, str(m.multiplier))
    return out


def build_policy(employee, d: date, frozen_by: str = "on_demand") -> DailyAttendancePolicy:
    cfg = AttendancePolicySettings.get()
    shifts, source, exc_off, extra = resolve_shifts(employee, d)
    holiday = PublicHoliday.for_date(d)
    weekly = to_spec_weekday(d) in WeeklyOff.weekdays_for(employee) or exc_off
    mults = _multipliers()
    primary = shifts[0] if shifts else None
    if holiday or weekly:
        kind = cfg.rest_day_overtime_kind
    elif primary and (primary.is_overnight or primary.shift_type == "night"):
        kind = "night"
    else:
        kind = "regular"
    mult = Decimal(mults.get(kind) or mults.get("regular") or "1")
    snap = {
        "candidates": [shift_to_dict(s) for s in shifts], "source": source, **extra,
        "holiday": {"id": holiday.id, "name": holiday.name, "type": holiday.holiday_type} if holiday else None,
        "weekly_off_weekdays": sorted(WeeklyOff.weekdays_for(employee)), "weekly_off_from_exception": exc_off,
        "overtime_multipliers": mults, "overtime_kind": kind,
        "settings": {"multi_device_merge_seconds": cfg.multi_device_merge_seconds,
                     "deduct_only_confirmed_shift": cfg.deduct_only_confirmed_shift,
                     "rest_day_overtime_kind": cfg.rest_day_overtime_kind},
        "employee": {"department_id": employee.department_id, "branch_id": employee.branch_id},
    }
    return DailyAttendancePolicy(
        employee=employee, date=d, shift_id=primary.id if primary else None,
        shift_name=primary.name_ar if primary else "", shift_type=("flexible" if _is_flex(primary) else "fixed") if primary else "",
        start_time=getattr(primary, "start_time", None), end_time=getattr(primary, "end_time", None),
        window_start=getattr(primary, "window_start", None), window_end=getattr(primary, "window_end", None),
        min_hours=getattr(primary, "min_hours", None), grace_minutes=(primary.grace_period_minutes or 0) if primary else 0,
        is_holiday=bool(holiday), holiday_name=holiday.name if holiday else "", is_weekly_off=bool(weekly),
        overtime_multiplier=mult, source=source, policy_snapshot=snap, frozen_by=frozen_by)


def get_or_freeze(employee, d: date) -> DailyAttendancePolicy:
    p = DailyAttendancePolicy.objects.filter(employee=employee, date=d).first()
    if p:
        return p
    p = build_policy(employee, d, "on_demand")
    try:
        with transaction.atomic():
            p.save()
    except IntegrityError:  # تجميد متزامن من خيط آخر
        p = DailyAttendancePolicy.objects.get(employee=employee, date=d)
    return p


def freeze_day(d: date, employees=None, frozen_by: str = "scheduler") -> int:
    """تجميد يوم لكل الموظفين النشطين (لا يلمس الموجود). يُرجع عدد ما تم إنشاؤه."""
    from apps.employees.models import Employee
    emps = employees if employees is not None else Employee.objects.filter(is_active=True, is_deleted=False)
    done = set(DailyAttendancePolicy.objects.filter(date=d).values_list("employee_id", flat=True))
    new = [build_policy(e, d, frozen_by) for e in emps if e.id not in done]
    DailyAttendancePolicy.objects.bulk_create(new, batch_size=500, ignore_conflicts=True)
    logger.info("تجميد %s: %d موظف", d, len(new))
    return len(new)


def refreeze(employee, d: date, frozen_by: str = "refreeze") -> tuple:
    """إعادة تجميد صريحة (قبل/بعد للتدقيق)."""
    old = DailyAttendancePolicy.objects.filter(employee=employee, date=d).first()
    before = policy_dict(old) if old else None
    new = build_policy(employee, d, frozen_by)
    with transaction.atomic():
        if old:
            DailyAttendancePolicy.objects.filter(pk=old.pk).delete()
        new.save()
    return before, policy_dict(new)


def policy_dict(p: DailyAttendancePolicy) -> dict:
    return {"date": str(p.date), "shift_id": p.shift_id, "shift_name": p.shift_name, "shift_type": p.shift_type,
            "start_time": _ser(p.start_time), "end_time": _ser(p.end_time), "grace_minutes": p.grace_minutes,
            "is_holiday": p.is_holiday, "is_weekly_off": p.is_weekly_off,
            "overtime_multiplier": str(p.overtime_multiplier), "source": p.source,
            "candidates": [c.get("id") for c in (p.policy_snapshot or {}).get("candidates", [])]}


def candidate_shifts(p: DailyAttendancePolicy) -> list:
    return [frozen_shift(c) for c in (p.policy_snapshot or {}).get("candidates", [])]
