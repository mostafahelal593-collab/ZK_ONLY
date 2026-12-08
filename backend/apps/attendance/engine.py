"""
محرك قواعد الحضور الذكي
Smart Attendance Rules Engine

يحدد الوردية الصحيحة بشكل تلقائي لكل سجل بصمة عبر تقييم مرجّح لعدة عوامل.
"""
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Optional

from django.db.models import Q
from django.utils import timezone

logger = logging.getLogger("attendance.engine")


def _local(dt: datetime) -> datetime:
    return timezone.localtime(dt) if timezone.is_aware(dt) else dt


def _combine(d: date, t: time, ref: datetime) -> datetime:
    """دمج تاريخ ووقت بنفس المنطقة الزمنية لوقت البصمة المرجعي."""
    return datetime.combine(d, t, tzinfo=ref.tzinfo)


def _is_flexible(shift) -> bool:
    return bool(getattr(shift, "is_flexible", False) and shift.window_start and shift.window_end)


def _flex_window(d: date, shift, ref: datetime) -> tuple:
    ws = _combine(d, shift.window_start, ref)
    we = _combine(d, shift.window_end, ref)
    if we <= ws:
        we += timedelta(days=1)
    return ws, we


@dataclass
class ShiftMatchResult:
    """نتيجة مطابقة الوردية"""
    shift: object
    confidence_score: Decimal
    match_method: str
    explanation: dict
    is_late: bool = False
    late_minutes: int = 0
    is_early_departure: bool = False
    early_departure_minutes: int = 0
    requires_review: bool = False
    review_reason: str = ""
    raw_late_minutes: int = 0      # الدقائق الفعلية قبل أي سماح (لمحرك الخصومات)
    raw_early_minutes: int = 0


@dataclass
class EngineDecision:
    """قرار المحرك النهائي"""
    employee_id: int
    date: date
    best_match: Optional[ShiftMatchResult]
    all_candidates: list = field(default_factory=list)
    check_in_log_id: Optional[int] = None
    check_out_log_id: Optional[int] = None
    check_in_time: Optional[datetime] = None
    check_out_time: Optional[datetime] = None
    final_status: str = "unknown"
    actual_work_minutes: int = 0
    overtime_minutes: int = 0
    is_anomaly: bool = False
    anomaly_type: str = ""
    requires_manual_review: bool = False
    decision_log: list = field(default_factory=list)


class ShiftMatcher:
    """
    محدد الوردية بناءً على وقت البصمة.
    1. لكل وردية مؤهلة للموظف: احسب درجة المطابقة
    2. اختر الوردية ذات أعلى درجة
    3. إذا كانت الدرجة < 60: أرسل للمراجعة اليدوية
    """
    PROXIMITY_WEIGHT = 40
    GRACE_BONUS_WEIGHT = 20
    HISTORY_WEIGHT = 15
    DURATION_WEIGHT = 15
    DAY_MATCH_WEIGHT = 10

    HIGH_CONFIDENCE = 80
    MEDIUM_CONFIDENCE = 60
    LOW_CONFIDENCE = 40

    def __init__(self, employee, work_date: date, policy=None):
        self.employee = employee
        self.work_date = work_date
        self.policy = policy
        self.eligible_shifts = self._get_eligible_shifts()

    def _get_eligible_shifts(self):
        """الورديات المؤهلة: من التجميد اليومي (DailyAttendancePolicy) أولاً، وإلا من الإعداد الحالي."""
        from apps.shifts.models import ScheduleException, ShiftEligibility

        if self.policy is not None:
            from apps.leaves.snapshot import candidate_shifts
            return [SimpleNamespace(shift=s, priority=i) for i, s in enumerate(candidate_shifts(self.policy))]

        exc = ScheduleException.objects.filter(employee=self.employee, date=self.work_date,
                                               exception_type="shift_change", shift__isnull=False).select_related("shift").first()
        if exc:
            return [ShiftEligibility(employee=self.employee, shift=exc.shift, priority=0, effective_from=self.work_date)]
        return list(ShiftEligibility.objects.filter(employee=self.employee, is_active=True, shift__is_active=True)
                    .filter(Q(effective_from__lte=self.work_date) | Q(effective_from__isnull=True))
                    .filter(Q(effective_to__gte=self.work_date) | Q(effective_to__isnull=True))
                    .select_related("shift").order_by("priority"))

    def calculate_proximity_score(self, punch_time: datetime, shift) -> tuple:
        """
        درجة قرب البصمة من بداية الوردية.
        مثال: صباحية 09:00-16:00 ومسائية 16:00-23:00 → بصمة 16:05 تُعيَّن للمسائية.
        """
        punch_time = _local(punch_time)
        if _is_flexible(shift):
            # الوردية المرنة: الدخول في أي وقت داخل النافذة = في الموعد؛ التأخير يُحسب من نهاية النافذة
            ws, we = _flex_window(self.work_date, shift, punch_time)
            shift_start = we if punch_time > we else ws if punch_time < ws else punch_time
        else:
            shift_start = _combine(self.work_date, shift.start_time, punch_time)
        diff_minutes = (punch_time - shift_start).total_seconds() / 60
        grace = shift.grace_period_minutes or 0
        explanation = {"shift_start": shift_start.isoformat(), "punch_time": punch_time.isoformat(),
                       "diff_minutes": round(diff_minutes, 2), "grace_period": grace,
                       "flexible": _is_flexible(shift)}

        if -30 <= diff_minutes <= 0:
            score, st = 95 + (diff_minutes / 30) * 5, "early_arrival"       # 90-95
        elif 0 < diff_minutes <= grace:
            score, st = 90 - (diff_minutes / grace) * 10, "within_grace"    # 80-90
        elif grace < diff_minutes <= grace + 60:
            score, st = 70 - ((diff_minutes - grace) / 60) * 30, "late"     # 40-70
        elif diff_minutes > grace + 60:
            score, st = max(0, 40 - (diff_minutes - grace - 60) / 10), "very_late"
        else:  # أبكر من 30 دقيقة
            score, st = max(0, 60 + diff_minutes), "very_early"
        explanation["status"] = st
        return float(score), explanation

    def calculate_day_match_score(self, shift) -> float:
        if not shift.applicable_days:
            return 100.0
        return 100.0 if self.work_date.weekday() in shift.applicable_days else 10.0

    def calculate_duration_score(self, check_in, check_out, shift) -> float:
        if not check_out:
            return 50.0
        required = float(shift.required_work_hours or 0) * 60
        if required == 0:
            return 50.0
        ratio = (check_out - check_in).total_seconds() / 60 / required
        if 0.9 <= ratio <= 1.2:
            return 100.0
        if 0.75 <= ratio < 0.9:
            return 75.0
        if 0.5 <= ratio < 0.75:
            return 50.0
        return 20.0

    def calculate_history_score(self, shift) -> float:
        """نسبة آخر 10 أيام حضور التي كانت على هذه الوردية."""
        from apps.attendance.models import AttendanceTransaction

        recent = list(AttendanceTransaction.objects.filter(employee=self.employee, date__lt=self.work_date,
                                                           shift__isnull=False)
                      .order_by("-date").values_list("shift_id", flat=True)[:10])
        if not recent:
            return 50.0
        return recent.count(shift.id) / len(recent) * 100

    def evaluate_shift(self, shift, check_in: datetime, check_out: Optional[datetime]) -> ShiftMatchResult:
        prox_score, prox = self.calculate_proximity_score(check_in, shift)
        day_score = self.calculate_day_match_score(shift)
        duration_score = self.calculate_duration_score(check_in, check_out, shift)
        history_score = self.calculate_history_score(shift)
        grace_bonus = 100 if prox["status"] in ("within_grace", "early_arrival") else 0

        total = (prox_score * self.PROXIMITY_WEIGHT + grace_bonus * self.GRACE_BONUS_WEIGHT
                 + history_score * self.HISTORY_WEIGHT + duration_score * self.DURATION_WEIGHT
                 + day_score * self.DAY_MATCH_WEIGHT) / 100

        diff = prox["diff_minutes"]
        is_late = diff > shift.grace_period_minutes
        late_minutes = int(diff - shift.grace_period_minutes) if is_late else 0

        is_early, early_minutes, raw_early = False, 0, 0
        if check_out:
            co = _local(check_out)
            if _is_flexible(shift):
                # نهاية متوقعة = وقت الدخول (لا يقل عن بداية النافذة) + الحد الأدنى للساعات
                ws, _we = _flex_window(self.work_date, shift, co)
                shift_end = max(_local(check_in), ws) + timedelta(minutes=float(shift.min_hours or 0) * 60)
            else:
                end_date = self.work_date + timedelta(days=1) if shift.is_overnight else self.work_date
                shift_end = _combine(end_date, shift.end_time, co)
            checkout_diff = (shift_end - co).total_seconds() / 60
            raw_early = max(0, int(checkout_diff))
            if checkout_diff > shift.early_departure_minutes:
                is_early, early_minutes = True, int(checkout_diff - shift.early_departure_minutes)

        requires_review = total < self.MEDIUM_CONFIDENCE
        explanation = {
            "scores": {"proximity": round(prox_score, 2), "grace_bonus": grace_bonus, "history": round(history_score, 2),
                       "duration": round(duration_score, 2), "day_match": day_score},
            "weights": {"proximity": self.PROXIMITY_WEIGHT, "grace_bonus": self.GRACE_BONUS_WEIGHT,
                        "history": self.HISTORY_WEIGHT, "duration": self.DURATION_WEIGHT, "day_match": self.DAY_MATCH_WEIGHT},
            "proximity_details": prox,
            "total_score": round(total, 2),
        }
        return ShiftMatchResult(
            shift=shift, confidence_score=Decimal(str(round(total, 2))), match_method="smart_scoring",
            explanation=explanation, is_late=is_late, late_minutes=late_minutes, is_early_departure=is_early,
            early_departure_minutes=early_minutes, requires_review=requires_review,
            raw_late_minutes=max(0, int(diff)), raw_early_minutes=raw_early,
            review_reason=f"درجة المطابقة منخفضة ({total:.1f}%) - تحتاج مراجعة يدوية" if requires_review else "",
        )

    def find_best_shift(self, check_in: datetime, check_out: Optional[datetime] = None) -> EngineDecision:
        decision = EngineDecision(employee_id=self.employee.id, date=self.work_date, best_match=None,
                                  check_in_time=check_in, check_out_time=check_out)
        if check_in and check_out:
            decision.actual_work_minutes = int((check_out - check_in).total_seconds() / 60)

        if not self.eligible_shifts:
            decision.final_status = "no_eligible_shifts"
            decision.requires_manual_review = True
            decision.is_anomaly, decision.anomaly_type = True, "no_eligible_shifts"
            decision.decision_log.append("لا توجد ورديات مؤهلة لهذا الموظف")
            return decision

        candidates = []
        for elig in self.eligible_shifts:
            if not _is_flexible(elig.shift) and not (elig.shift.start_time and elig.shift.end_time):
                decision.decision_log.append(f"تخطي وردية '{elig.shift.name_ar}': بياناتها غير مكتملة")
                continue
            r = self.evaluate_shift(elig.shift, check_in, check_out)
            candidates.append(r)
            decision.decision_log.append(f"تقييم وردية '{elig.shift.name_ar}': {r.confidence_score}%")
        if not candidates:
            decision.final_status = "no_eligible_shifts"
            decision.requires_manual_review = True
            decision.is_anomaly, decision.anomaly_type = True, "no_eligible_shifts"
            return decision
        candidates.sort(key=lambda x: x.confidence_score, reverse=True)
        decision.all_candidates = candidates
        best = decision.best_match = candidates[0]

        if best.confidence_score >= self.HIGH_CONFIDENCE:
            decision.final_status = "confirmed"
            decision.decision_log.append(f"✅ وردية محددة بثقة عالية: '{best.shift.name_ar}' ({best.confidence_score}%)")
        elif best.confidence_score >= self.MEDIUM_CONFIDENCE:
            decision.final_status = "probable"
            decision.requires_manual_review = True
            decision.decision_log.append(f"⚠️ وردية بثقة متوسطة: '{best.shift.name_ar}' ({best.confidence_score}%) - تحتاج مراجعة")
        else:
            decision.final_status = "ambiguous"
            decision.requires_manual_review = True
            decision.decision_log.append(f"❌ لا يمكن تحديد الوردية بثقة كافية - أعلى درجة: {best.confidence_score}%")

        # تقارب شديد بين أفضل مرشحَين → غموض
        if len(candidates) > 1 and best.confidence_score - candidates[1].confidence_score < 5:
            decision.requires_manual_review = True
            decision.decision_log.append("⚠️ تقارب شديد بين أفضل ورديتين - تحتاج مراجعة")

        if check_out:
            required = float(best.shift.required_work_hours or 0) * 60
            if decision.actual_work_minutes > required + 30:
                decision.overtime_minutes = int(decision.actual_work_minutes - required)
        return decision


class AttendanceProcessor:
    """معالج الحضور: يربط البصمات الخام، يشغّل محرك المطابقة، ويحفظ النتائج."""

    def __init__(self, employee, work_date: date, use_snapshot: bool = True):
        self.employee = employee
        self.work_date = work_date
        self.policy = None
        if use_snapshot:
            from apps.leaves.snapshot import get_or_freeze
            self.policy = get_or_freeze(employee, work_date)
        self.logger = logging.getLogger(f"attendance.processor.{employee.id}")

    def _has_overnight_shift(self) -> bool:
        from apps.shifts.models import ShiftEligibility
        if getattr(self, "policy", None) is not None:
            from apps.leaves.snapshot import candidate_shifts
            return any(s.is_overnight for s in candidate_shifts(self.policy))
        return ShiftEligibility.objects.filter(employee=self.employee, is_active=True, shift__is_overnight=True).exists()

    def get_raw_logs_for_day(self):
        """البصمات الخام لليوم. للوردية الليلية: من 12 ظهراً حتى 12 ظهراً لليوم التالي."""
        from apps.attendance.models import AttendanceRawLog

        tz = timezone.get_current_timezone()
        if self._has_overnight_shift():
            start = datetime.combine(self.work_date, time(12, 0), tzinfo=tz)
            end = start + timedelta(days=1)
        else:
            start = datetime.combine(self.work_date, time(0, 0), tzinfo=tz)
            end = start + timedelta(days=1)
        return AttendanceRawLog.objects.filter(employee=self.employee, timestamp__gte=start, timestamp__lt=end,
                                               is_duplicate=False).order_by("timestamp")

    @staticmethod
    def pair_check_in_out(logs):
        """أول بصمة = دخول، آخر بصمة = خروج."""
        logs = list(logs)
        if not logs:
            return None, None, None, None
        first = logs[0]
        last = logs[-1] if len(logs) > 1 else None
        # بصمات متكررة خلال دقيقتين تُعامل كبصمة واحدة
        if last and (last.timestamp - first.timestamp) < timedelta(minutes=2):
            last = None
        return first, last, first.timestamp, (last.timestamp if last else None)

    def process(self) -> EngineDecision:
        from apps.attendance.models import Holiday, Leave

        self.logger.info("معالجة حضور الموظف %s ليوم %s", self.employee.employee_id, self.work_date)
        from apps.leaves.models import LeaveRequest

        p = self.policy
        leave = (LeaveRequest.approved_for(self.employee, self.work_date)
                 or Leave.objects.filter(employee=self.employee, start_date__lte=self.work_date,
                                         end_date__gte=self.work_date, status="approved").first())
        holiday = (p.is_holiday if p is not None else None) or Holiday.objects.filter(
            Q(date=self.work_date) | Q(is_recurring=True, date__month=self.work_date.month,
                                       date__day=self.work_date.day)).first()
        weekly_off = bool(p is not None and p.is_weekly_off)
        ci_log, co_log, ci, co = self.pair_check_in_out(self.get_raw_logs_for_day())

        if ci:
            decision = ShiftMatcher(self.employee, self.work_date, policy=p).find_best_shift(ci, co)
            if not co:
                decision.is_anomaly, decision.anomaly_type = True, "missing_checkout"
            if holiday or weekly_off or leave:
                # يوم عطلة/راحة/إجازة: لا تأخير ولا انصراف مبكر ولا خصم — أي عمل يُحسب إضافياً
                self._rest_day_work(decision, "عطلة رسمية" if holiday else "إجازة أسبوعية" if weekly_off else "إجازة معتمدة")
            else:
                self._apply_permissions(decision)
        else:
            decision = EngineDecision(employee_id=self.employee.id, date=self.work_date, best_match=None,
                                      final_status="holiday" if holiday else "leave" if leave
                                      else "day_off" if weekly_off else "absent")
        decision.check_in_log_id = ci_log.id if ci_log else None
        decision.check_out_log_id = co_log.id if co_log else None
        self._save_transaction(decision, leave, holiday, weekly_off)
        return decision

    def _apply_permissions(self, decision: EngineDecision):
        """إذن معتمد (B4): يغطي دقائق التأخير/الخروج المبكر. ما يتبقى بعده يُحسب كاملاً بدون سماح إضافي."""
        from apps.permits.services import covered_minutes
        self.permission_cover = cover = covered_minutes(self.employee, self.work_date)
        bm = decision.best_match
        if not bm:
            return
        if cover["late"] and bm.raw_late_minutes > 0:
            rest = bm.raw_late_minutes - cover["late"]
            bm.is_late, bm.late_minutes = rest > 0, max(0, rest)
            decision.decision_log.append(f"📝 إذن تأخير معتمد ({cover['late']} د) ← تأخير متبقٍ {max(0, rest)} د")
        if cover["early_leave"] and bm.raw_early_minutes > 0 and decision.check_out_time:
            rest = bm.raw_early_minutes - cover["early_leave"]
            bm.is_early_departure, bm.early_departure_minutes = rest > 0, max(0, rest)
            decision.decision_log.append(f"📝 إذن خروج مبكر معتمد ({cover['early_leave']} د) ← خروج مبكر متبقٍ {max(0, rest)} د")

    def _scheduled_minutes(self) -> int:
        p = self.policy
        if p is None:
            return 0
        if p.min_hours:
            return int(float(p.min_hours) * 60)
        if p.start_time and p.end_time:
            a = datetime.combine(self.work_date, p.start_time)
            b = datetime.combine(self.work_date, p.end_time)
            if b <= a:
                b += timedelta(days=1)
            return int((b - a).total_seconds() // 60)
        return 0

    def _sync_deductions(self, tx, decision: EngineDecision, status: str, rest_day: bool):
        """B3: تحويل المخالفات لنتائج خصم (معلقة دائماً — الاعتماد من HR فقط)."""
        from apps.deductions.engine import sync_for_transaction
        bm = decision.best_match
        cover = getattr(self, "permission_cover", None) or {"late": 0, "early_leave": 0}
        items = {"late": 0, "early_leave": 0, "absence": 0}
        if bm and decision.check_in_time:
            items["late"] = bm.raw_late_minutes
            if decision.check_out_time:
                items["early_leave"] = bm.raw_early_minutes
        if status == "absent":
            items["absence"] = self._scheduled_minutes()
            confirmed = items["absence"] > 0
        else:
            confirmed = bool(bm and decision.final_status == "confirmed"
                             and Decimal(str(bm.confidence_score)) >= ShiftMatcher.MEDIUM_CONFIDENCE)
        return sync_for_transaction(tx, items, shift_confirmed=confirmed, rest_day=rest_day, permission_cover=cover)

    @staticmethod
    def _rest_day_work(decision: EngineDecision, label: str):
        bm = decision.best_match
        if bm:
            bm.is_late, bm.late_minutes = False, 0
            bm.is_early_departure, bm.early_departure_minutes = False, 0
        decision.overtime_minutes = decision.actual_work_minutes
        decision.rest_day = True
        decision.decision_log.append(f"🗓️ {label}: لا تأخير ولا خصم — ساعات العمل ({decision.actual_work_minutes} د) تُحسب إضافياً")

    @staticmethod
    def _real_shift_id(shift):
        """رقم الوردية المحفوظة (لو حُذفت الوردية لاحقاً تبقى النسخة المجمدة في الشرح فقط)."""
        from apps.shifts.models import Shift
        sid = getattr(shift, "id", None)
        return sid if sid and Shift.objects.filter(id=sid).exists() else None

    def _save_transaction(self, decision: EngineDecision, leave=None, holiday=None, weekly_off=False):
        from apps.attendance.models import AttendanceTransaction, AttendanceViolation
        from apps.leaves.models import AttendancePolicySettings

        bm = decision.best_match
        rest_day = bool(holiday or weekly_off or leave)
        if holiday and not decision.check_in_time:
            status = "holiday"
        elif leave and not decision.check_in_time:
            status = "leave"
        elif weekly_off and not decision.check_in_time:
            status = "day_off"
        elif rest_day:
            status = "present"
        elif not decision.check_in_time:
            status = "absent"
        elif bm and bm.is_late:
            status = "late"
        elif not decision.check_out_time:
            status = "missing_checkout"
        elif bm and bm.is_early_departure:
            status = "early_departure"
        else:
            status = "present"

        late = bm.late_minutes if bm else 0
        early = bm.early_departure_minutes if bm and decision.check_out_time else 0
        defaults = {
            "shift_id": self._real_shift_id(bm.shift) if bm else None,
            "check_in_log_id": decision.check_in_log_id, "check_out_log_id": decision.check_out_log_id,
            "check_in_time": decision.check_in_time, "check_out_time": decision.check_out_time,
            "status": status,
            "shift_match_confidence": bm.confidence_score if bm else 0,
            "shift_match_method": bm.match_method if bm else "",
            "shift_match_explanation": {
                "candidates": [{"shift_id": c.shift.id, "shift": c.shift.name_ar, "score": float(c.confidence_score),
                                "explanation": c.explanation} for c in decision.all_candidates],
                "decision_log": decision.decision_log, "final_status": decision.final_status,
                "daily_policy_id": self.policy.id if self.policy is not None else None,
                "frozen": bool(bm and getattr(bm.shift, "is_frozen", False)),
                "leave": (getattr(getattr(leave, "leave_type", None), "name_ar", None) or "approved") if leave else None,
            },
            "is_manually_reviewed": False,
            "late_minutes": late, "early_departure_minutes": early,
            "actual_work_minutes": decision.actual_work_minutes, "overtime_minutes": decision.overtime_minutes,
            "is_anomaly": decision.is_anomaly, "anomaly_type": decision.anomaly_type,
            "requires_review": decision.requires_manual_review,
        }
        existing = AttendanceTransaction.objects.filter(employee=self.employee, date=self.work_date).first()
        if existing and existing.is_manually_reviewed:
            self.logger.info("تخطي: المعاملة تمت مراجعتها يدوياً")
            return existing
        if existing:
            for k, v in defaults.items():
                setattr(existing, k, v)
            existing.save()
            tx = existing
        else:
            tx = AttendanceTransaction.objects.create(employee=self.employee, date=self.work_date, **defaults)

        tx.violations.exclude(violation_type__in=[t for t, m in (("late", late), ("early_departure", early)) if m > 0]).filter(
            violation_type__in=["late", "early_departure", "absent"], is_excused=False).delete()
        if rest_day:
            self._sync_deductions(tx, decision, status, True)
            return tx
        # لا خصم عند ثقة منخفضة (< 60%): المخالفة تُسجل للمراجعة فقط
        confident = Decimal(str(tx.shift_match_confidence or 0)) >= ShiftMatcher.MEDIUM_CONFIDENCE
        # ممنوع خصم تلقائي على وردية غير مؤكدة (حسب الإعدادات) → مراجعة يدوية
        if AttendancePolicySettings.get().deduct_only_confirmed_shift and decision.final_status != "confirmed":
            confident = False
        for vtype, minutes in (("late", late), ("early_departure", early)):
            if minutes > 0:
                AttendanceViolation.objects.update_or_create(
                    transaction=tx, violation_type=vtype,
                    defaults={"violation_minutes": minutes, "requires_deduction": confident and minutes > 30})
                if not confident and not tx.requires_review:
                    tx.requires_review = True
                    tx.save(update_fields=["requires_review"])
        if status == "absent":
            AttendanceViolation.objects.update_or_create(transaction=tx, violation_type="absent",
                                                         defaults={"requires_deduction": True})
        self._sync_deductions(tx, decision, status, False)
        return tx
