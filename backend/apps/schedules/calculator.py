"""حساب الحضور الشهري: يقارن الجدول (شهري متغير أو شيفت ثابت) بالبصمات الخام AttendanceRawLog.

القواعد (كل الحسابات بالدقائق، بدون مبالغ):
- سماح grace_minutes (افتراضي 15) على الحضور وعلى الانصراف.
- التأخير = دقائق الحضور بعد (بداية الشيفت + السماح). الخروج المبكر = دقائق قبل (نهاية الشيفت - السماح).
- الإضافي = دقائق الانصراف بعد (نهاية الشيفت + السماح). الجزء الواقع بين بداية ونهاية "السهر" يُحسب سهراً،
  وإضافي يوم الجمعة يُحسب "جمعة". العمل في يوم راحة/إجازة يُحسب كله إضافياً.
- الإضافي المرجّح = مجموع (دقائق كل نوع × معامله من OvertimeMultiplier). لو لا يوجد معامل نشط للنوع فالمعامل 1.
- يوم بشيفت بدون أي بصمة = غياب. خلية فارغة في الجدول (بدون شيفت وبدون ملاحظة) = غياب.
- ملاحظة إجازة نصية = إجازة، إلا كلمات الراحة (راحة / off / rest ...) فتُعتبر يوم راحة لا يُحسب.
السجلات الخام تُقرأ فقط ولا تُعدَّل أو تُحذف.
"""
import calendar
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Dict, List, Optional

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.attendance.models import AttendanceRawLog

from .models import AttendanceCalculationResult, EmployeeShiftAssignment, MonthlyScheduleEntry, OvertimeMultiplier

REST_WORDS = ("راحة", "راحه", "off", "rest", "اجازة اسبوعية", "إجازة أسبوعية", "اجازه اسبوعيه", "عطلة", "عطله")
WINDOW_BEFORE = timedelta(hours=4)   # أول بصمة مقبولة قبل بداية الشيفت
WINDOW_AFTER = timedelta(hours=6)    # آخر بصمة مقبولة بعد نهاية الشيفت
DUPLICATE_GAP = timedelta(minutes=2)  # بصمتان متتاليتان أقل من دقيقتين = بصمة واحدة
STATUS_AR = {
    "present": "حاضر", "absent": "غائب", "leave": "إجازة", "rest": "راحة", "off": "بدون جدول",
    "worked_off_day": "عمل في يوم راحة", "future": "لم يأتِ بعد",
}


def is_rest_note(note: str) -> bool:
    n = (note or "").strip().lower()
    return bool(n) and any(w in n for w in REST_WORDS)


def _parse_hhmm(v: str) -> time:
    h, m = (v or "22:00").split(":")[:2]
    return time(int(h), int(m))


def _minutes(td: timedelta) -> int:
    return max(0, int(td.total_seconds() // 60))


def _overlap(a1, a2, b1, b2) -> timedelta:
    s, e = max(a1, b1), min(a2, b2)
    return e - s if e > s else timedelta(0)


@dataclass
class Multipliers:
    regular: Decimal = Decimal("1")
    night: Decimal = Decimal("1")
    friday: Decimal = Decimal("1")

    @classmethod
    def load(cls) -> "Multipliers":
        m = cls()
        for row in OvertimeMultiplier.objects.filter(is_active=True).order_by("id"):
            if row.kind in ("regular", "night", "friday") and getattr(m, row.kind) == Decimal("1"):
                setattr(m, row.kind, Decimal(row.multiplier))
        return m


class MonthlyCalculator:
    def __init__(self, year: int, month: int, user=None, today: Optional[date] = None):
        if not (1 <= int(month) <= 12) or not (2000 <= int(year) <= 2100):
            raise ValueError("السنة أو الشهر غير صحيح")
        self.year, self.month, self.user = int(year), int(month), user
        self.days = [date(self.year, self.month, d) for d in range(1, calendar.monthrange(self.year, self.month)[1] + 1)]
        self.today = today or timezone.localdate()
        self.tz = timezone.get_current_timezone()
        self.night_start = _parse_hhmm(getattr(settings, "SCHEDULE_NIGHT_START", "22:00"))
        self.night_end = _parse_hhmm(getattr(settings, "SCHEDULE_NIGHT_END", "06:00"))
        self.friday = getattr(settings, "SCHEDULE_FRIDAY_WEEKDAY", 4)
        self.mult = Multipliers.load()

    # ------------------------------------------------------------------
    def _aware(self, d: date, t: time) -> datetime:
        return timezone.make_aware(datetime.combine(d, t), self.tz)

    def _night_minutes(self, start: datetime, end: datetime) -> int:
        """دقائق الفترة [start, end] الواقعة داخل نافذة السهر (قد تعبر منتصف الليل)."""
        total = timedelta(0)
        d = timezone.localtime(start, self.tz).date() - timedelta(days=1)
        while self._aware(d, time(0)) <= end:
            ns = self._aware(d, self.night_start)
            ne = self._aware(d + timedelta(days=1) if self.night_end <= self.night_start else d, self.night_end)
            total += _overlap(start, end, ns, ne)
            d += timedelta(days=1)
        return _minutes(total)

    def _punches(self, employee) -> List[datetime]:
        start = self._aware(self.days[0] - timedelta(days=1), time(0))
        end = self._aware(self.days[-1] + timedelta(days=2), time(0))
        cond = Q(employee=employee)
        if employee.device_user_id is not None:
            cond |= Q(employee__isnull=True, device_user_id=employee.device_user_id)
        stamps = (AttendanceRawLog.objects.filter(cond, timestamp__gte=start, timestamp__lt=end, is_duplicate=False)
                  .order_by("timestamp").values_list("timestamp", flat=True))
        result: List[datetime] = []
        for ts in stamps:
            if not result or ts - result[-1] >= DUPLICATE_GAP:
                result.append(ts)
        return result

    def _plan(self, employee) -> Dict[date, dict]:
        """لكل يوم: shift أو leave/rest/absent/off حسب الجدول الشهري ثم الشيفت الثابت."""
        entries = {e.date: e for e in MonthlyScheduleEntry.objects.filter(
            employee=employee, date__gte=self.days[0], date__lte=self.days[-1]).select_related("shift_type")}
        fixed = (EmployeeShiftAssignment.objects.filter(employee=employee).select_related("shift_type").first())
        plan = {}
        for d in self.days:
            e = entries.get(d)
            if e is not None:
                if e.shift_type_id:
                    plan[d] = {"kind": "shift", "shift": e.shift_type, "note": e.leave_note, "source": "monthly"}
                elif e.leave_note.strip():
                    plan[d] = {"kind": "rest" if is_rest_note(e.leave_note) else "leave", "note": e.leave_note,
                               "source": "monthly"}
                else:
                    plan[d] = {"kind": "absent", "note": "", "source": "monthly"}
            elif fixed and fixed.covers(d) and fixed.shift_type.is_active:
                if d.weekday() in fixed.shift_type.off_days():
                    plan[d] = {"kind": "rest", "note": "راحة أسبوعية", "source": "fixed"}
                else:
                    plan[d] = {"kind": "shift", "shift": fixed.shift_type, "note": "", "source": "fixed"}
            else:
                plan[d] = {"kind": "off", "note": "", "source": ""}
        return plan

    # ------------------------------------------------------------------
    def calculate_employee(self, employee) -> AttendanceCalculationResult:
        punches = self._punches(employee)
        used = set()
        plan = self._plan(employee)
        t = {"scheduled": 0, "present": 0, "absent": 0, "leave": 0, "late": 0, "early": 0, "missing": 0}
        ot = {"regular": 0, "night": 0, "friday": 0}
        details = []

        def take(lo: datetime, hi: datetime) -> List[datetime]:
            got = [p for p in punches if lo <= p <= hi and p not in used]
            used.update(got)
            return got

        # الأيام ذات الشيفت أولاً (حتى لا تأخذ أيام الراحة بصماتها)، ثم باقي الأيام
        order = sorted(self.days, key=lambda d: (plan[d]["kind"] != "shift", d))
        rows: Dict[date, dict] = {}
        for d in order:
            p = plan[d]
            row = {"date": d.isoformat(), "weekday": d.weekday(), "status": "", "shift": "", "shift_start": "",
                   "shift_end": "", "check_in": "", "check_out": "", "late_minutes": 0, "early_minutes": 0,
                   "overtime_minutes": 0, "overtime_kind": "", "note": p.get("note", ""), "source": p["source"]}
            if d > self.today:
                row["status"] = "future"
                if p["kind"] == "shift":
                    row["shift"] = p["shift"].name
                rows[d] = row
                continue
            is_friday = d.weekday() == self.friday
            if p["kind"] == "shift":
                sh = p["shift"]
                start = self._aware(d, sh.start_time)
                end = self._aware(d + timedelta(days=1) if sh.is_overnight else d, sh.end_time)
                grace = timedelta(minutes=sh.grace_minutes)
                row.update(shift=sh.name, shift_start=sh.start_time.strftime("%H:%M"), shift_end=sh.end_time.strftime("%H:%M"))
                t["scheduled"] += 1
                got = take(start - WINDOW_BEFORE, end + WINDOW_AFTER)
                if not got:
                    row["status"] = "absent"
                    t["absent"] += 1
                else:
                    row["status"] = "present"
                    t["present"] += 1
                    cin, cout = got[0], got[-1] if len(got) > 1 else None
                    if cout is None:  # بصمة واحدة: نحدد هل هي حضور أم انصراف بالأقرب
                        if abs(cin - end) < abs(cin - start):
                            cin, cout = None, cin
                        row["note"] = (row["note"] + " " if row["note"] else "") + "بصمة واحدة فقط"
                        t["missing"] += 1
                    if cin:
                        row["check_in"] = timezone.localtime(cin, self.tz).strftime("%H:%M")
                        row["late_minutes"] = _minutes(cin - start - grace)
                    if cout:
                        row["check_out"] = timezone.localtime(cout, self.tz).strftime("%H:%M")
                        row["early_minutes"] = _minutes(end - grace - cout)
                        ot_start = end + grace
                        if cout > ot_start:
                            total = _minutes(cout - ot_start)
                            if is_friday:
                                ot["friday"] += total
                                row["overtime_kind"] = "friday"
                            else:
                                night = min(total, self._night_minutes(ot_start, cout))
                                ot["night"] += night
                                ot["regular"] += total - night
                                row["overtime_kind"] = "night" if night == total else ("mixed" if night else "regular")
                            row["overtime_minutes"] = total
                    t["late"] += row["late_minutes"]
                    t["early"] += row["early_minutes"]
            elif p["kind"] == "absent":
                t["scheduled"] += 1
                got = take(self._aware(d, time(0)), self._aware(d + timedelta(days=1), time(0)) - timedelta(seconds=1))
                if got:
                    row.update(status="present", check_in=timezone.localtime(got[0], self.tz).strftime("%H:%M"),
                               note="حضر بدون شيفت محدد في الجدول")
                    if len(got) > 1:
                        row["check_out"] = timezone.localtime(got[-1], self.tz).strftime("%H:%M")
                    t["present"] += 1
                else:
                    row["status"] = "absent"
                    t["absent"] += 1
            else:  # leave / rest / off: أي عمل في هذا اليوم إضافي كامل
                got = take(self._aware(d, time(0)), self._aware(d + timedelta(days=1), time(0)) - timedelta(seconds=1))
                if len(got) >= 2:
                    total = _minutes(got[-1] - got[0])
                    row.update(status="worked_off_day", check_in=timezone.localtime(got[0], self.tz).strftime("%H:%M"),
                               check_out=timezone.localtime(got[-1], self.tz).strftime("%H:%M"), overtime_minutes=total)
                    if is_friday:
                        ot["friday"] += total
                        row["overtime_kind"] = "friday"
                    else:
                        night = min(total, self._night_minutes(got[0], got[-1]))
                        ot["night"] += night
                        ot["regular"] += total - night
                        row["overtime_kind"] = "night" if night == total else ("mixed" if night else "regular")
                else:
                    row["status"] = p["kind"]
                    if p["kind"] == "leave":
                        t["leave"] += 1
            row["status_display"] = STATUS_AR.get(row["status"], row["status"])
            rows[d] = row
        for row in rows.values():
            row.setdefault("status_display", STATUS_AR.get(row["status"], row["status"]))

        weighted = (Decimal(ot["regular"]) * self.mult.regular + Decimal(ot["night"]) * self.mult.night
                    + Decimal(ot["friday"]) * self.mult.friday)
        breakdown = {**ot, "multipliers": {"regular": str(self.mult.regular), "night": str(self.mult.night),
                                           "friday": str(self.mult.friday)},
                     "night_window": f"{self.night_start:%H:%M}-{self.night_end:%H:%M}"}
        with transaction.atomic():
            res, _ = AttendanceCalculationResult.objects.update_or_create(
                employee=employee, year=self.year, month=self.month,
                defaults=dict(
                    total_scheduled_days=t["scheduled"], total_present_days=t["present"], total_absent_days=t["absent"],
                    total_leave_days=t["leave"], total_overtime_minutes=sum(ot.values()), total_late_minutes=t["late"],
                    total_early_departure_minutes=t["early"], overtime_breakdown=breakdown,
                    weighted_overtime_minutes=int(weighted.to_integral_value()), missing_checkout_days=t["missing"],
                    daily_details=[rows[d] for d in self.days],
                    calculated_by=self.user if getattr(self.user, "is_authenticated", False) else None,
                ),
            )
        return res

    def calculate(self, employees) -> List[AttendanceCalculationResult]:
        return [self.calculate_employee(e) for e in employees]
