from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel

U = settings.AUTH_USER_MODEL


class AttendanceRawLog(TimestampedModel):
    """سجل بصمة خام - لا يُحذف أبداً."""
    class PunchType(models.TextChoices):
        CHECK_IN = "check_in", _("حضور")
        CHECK_OUT = "check_out", _("انصراف")
        UNKNOWN = "unknown", _("غير معروف")

    class MatchStatus(models.TextChoices):
        MATCHED = "matched", _("مربوط بموظف")
        UNMATCHED = "unmatched", _("معلّق - غير مربوط")
        DUPLICATE = "duplicate", _("مكرر")
        FAILED = "failed", _("فاشل")

    device = models.ForeignKey("devices.ZKDevice", on_delete=models.PROTECT, related_name="raw_logs")
    employee = models.ForeignKey("employees.Employee", on_delete=models.PROTECT, null=True, blank=True, related_name="raw_logs")
    device_user_id = models.IntegerField(db_index=True)
    timestamp = models.DateTimeField(db_index=True)
    punch_type = models.CharField(max_length=10, choices=PunchType.choices, default=PunchType.UNKNOWN)
    is_duplicate = models.BooleanField(default=False)
    raw_data = models.JSONField(default=dict, blank=True)
    sync_batch_id = models.CharField(max_length=64, blank=True, db_index=True)
    # حالة الربط: كل سجل من الجهاز يُحفظ دائماً حتى لو رقم المستخدم غير مربوط بموظف
    match_status = models.CharField(_("حالة الربط"), max_length=10, choices=MatchStatus.choices,
                                    default=MatchStatus.UNMATCHED, db_index=True)
    # الـ ID الأصلي للسجل على الجهاز. لو الجهاز لا يوفّر رقماً فريداً (pyzk يعطي uid المستخدم لا السجل)
    # يُولَّد مفتاح ثابت = رقم المستخدم + وقت البصمة (UTC) ← فريد لكل جهاز ومستقر عند إعادة القراءة.
    device_record_id = models.CharField(_("رقم السجل على الجهاز"), max_length=64, null=True, blank=True)
    match_note = models.CharField(_("ملاحظة الربط"), max_length=255, blank=True)
    matched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("بصمة خام")
        verbose_name_plural = _("البصمات الخام")
        ordering = ["-timestamp"]
        unique_together = ("device", "device_user_id", "timestamp")
        constraints = [models.UniqueConstraint(fields=["device", "device_record_id"],
                                               condition=models.Q(device_record_id__isnull=False),
                                               name="uniq_rawlog_device_record_id")]

    @staticmethod
    def make_record_id(device_user_id, ts) -> str:
        from datetime import timezone as dt_tz
        from django.utils import timezone as dj_tz
        if dj_tz.is_naive(ts):
            ts = dj_tz.make_aware(ts)
        return f"{device_user_id}-{ts.astimezone(dt_tz.utc):%Y%m%d%H%M%S}"

    def save(self, *args, **kwargs):
        if not self.device_record_id and self.device_user_id is not None and self.timestamp:
            self.device_record_id = self.make_record_id(self.device_user_id, self.timestamp)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("لا يمكن حذف سجلات البصمة الخام")


class AttendanceTransaction(TimestampedModel):
    class Status(models.TextChoices):
        PRESENT = "present", _("حاضر")
        ABSENT = "absent", _("غائب")
        LATE = "late", _("متأخر")
        EARLY_DEPARTURE = "early_departure", _("انصراف مبكر")
        MISSING_CHECKOUT = "missing_checkout", _("بصمة انصراف مفقودة")
        HOLIDAY = "holiday", _("عطلة رسمية")
        LEAVE = "leave", _("إجازة")
        DAY_OFF = "day_off", _("يوم راحة")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="attendance_transactions")
    date = models.DateField(db_index=True)
    shift = models.ForeignKey("shifts.Shift", on_delete=models.SET_NULL, null=True, blank=True)
    check_in_log = models.ForeignKey(AttendanceRawLog, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    check_out_log = models.ForeignKey(AttendanceRawLog, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    check_in_time = models.DateTimeField(null=True, blank=True)
    check_out_time = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, db_index=True)
    shift_match_confidence = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    shift_match_method = models.CharField(max_length=50, blank=True)
    shift_match_explanation = models.JSONField(default=dict, blank=True)
    is_manually_reviewed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    late_minutes = models.IntegerField(default=0)
    early_departure_minutes = models.IntegerField(default=0)
    actual_work_minutes = models.IntegerField(default=0)
    overtime_minutes = models.IntegerField(default=0)
    is_anomaly = models.BooleanField(default=False)
    anomaly_type = models.CharField(max_length=50, blank=True)
    requires_review = models.BooleanField(default=False, db_index=True)
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name = _("معاملة حضور")
        verbose_name_plural = _("معاملات الحضور")
        ordering = ["-date"]
        unique_together = ("employee", "date", "shift")


class AttendanceDailySummary(TimestampedModel):
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="daily_summaries")
    date = models.DateField(db_index=True)
    total_present_days = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    total_late_minutes = models.IntegerField(default=0)
    total_early_departure_minutes = models.IntegerField(default=0)
    total_work_minutes = models.IntegerField(default=0)
    total_overtime_minutes = models.IntegerField(default=0)
    attendance_score = models.DecimalField(max_digits=5, decimal_places=2, default=100)

    class Meta:
        verbose_name = _("ملخص يومي")
        verbose_name_plural = _("الملخصات اليومية")
        unique_together = ("employee", "date")


class DeductionRequest(TimestampedModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("قيد الانتظار")
        APPROVED = "approved", _("معتمد")
        REJECTED = "rejected", _("مرفوض")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="deduction_requests")
    violation = models.ForeignKey("attendance.AttendanceViolation", on_delete=models.SET_NULL, null=True, blank=True, related_name="deduction_requests")
    requested_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    deduction_type = models.CharField(max_length=50)
    deduction_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    deduction_minutes = models.IntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    applied_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("طلب خصم")
        verbose_name_plural = _("طلبات الخصم")
        ordering = ["-created_at"]


class AttendanceViolation(TimestampedModel):
    class ViolationType(models.TextChoices):
        LATE = "late", _("تأخير")
        EARLY_DEPARTURE = "early_departure", _("انصراف مبكر")
        ABSENT = "absent", _("غياب")
        MISSING_FINGERPRINT = "missing_fingerprint", _("بصمة مفقودة")
        OVERTIME_WITHOUT_APPROVAL = "overtime_without_approval", _("عمل إضافي بدون موافقة")

    transaction = models.ForeignKey(AttendanceTransaction, on_delete=models.CASCADE, related_name="violations")
    violation_type = models.CharField(max_length=30, choices=ViolationType.choices)
    violation_minutes = models.IntegerField(default=0)
    is_excused = models.BooleanField(default=False)
    excuse_reason = models.TextField(blank=True)
    requires_deduction = models.BooleanField(default=False)
    deduction_request = models.ForeignKey(DeductionRequest, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("مخالفة حضور")
        verbose_name_plural = _("مخالفات الحضور")


class Leave(TimestampedModel):
    class LeaveType(models.TextChoices):
        ANNUAL = "annual", _("سنوية")
        SICK = "sick", _("مرضية")
        EMERGENCY = "emergency", _("طارئة")
        UNPAID = "unpaid", _("بدون أجر")
        MATERNITY = "maternity", _("وضع")
        HAJJ = "hajj", _("حج")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="leaves")
    leave_type = models.CharField(max_length=20, choices=LeaveType.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    days_count = models.IntegerField(default=1)
    status = models.CharField(max_length=10, choices=DeductionRequest.Status.choices, default="pending")
    reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("إجازة")
        verbose_name_plural = _("الإجازات")
        ordering = ["-start_date"]

    def save(self, *args, **kwargs):
        if self.start_date and self.end_date:
            self.days_count = (self.end_date - self.start_date).days + 1
        super().save(*args, **kwargs)


class Holiday(TimestampedModel):
    name_ar = models.CharField(max_length=100)
    name_en = models.CharField(max_length=100, blank=True)
    date = models.DateField(db_index=True)
    is_recurring = models.BooleanField(default=False)
    holiday_type = models.CharField(max_length=30, default="official")

    class Meta:
        verbose_name = _("عطلة رسمية")
        verbose_name_plural = _("العطلات الرسمية")
        ordering = ["date"]


class DeductionRule(models.Model):
    """قاعدة خصم قابلة للضبط من لوحة الإدارة."""
    class RuleType(models.TextChoices):
        LATENESS = "LATENESS", _("تأخير")
        ABSENCE = "ABSENCE", _("غياب")
        EARLY_LEAVE = "EARLY_LEAVE", _("انصراف مبكر")

    class DeductionType(models.TextChoices):
        FIXED = "FIXED", _("مبلغ ثابت")
        PERCENTAGE = "PERCENTAGE", _("نسبة من الأجر اليومي")
        PER_MINUTE = "PER_MINUTE", _("لكل دقيقة")

    name = models.CharField(_("اسم القاعدة"), max_length=100)
    rule_type = models.CharField(_("نوع المخالفة"), max_length=20, choices=RuleType.choices, db_index=True)
    threshold_minutes = models.IntegerField(_("الحد الأدنى بالدقائق"), default=15)
    deduction_type = models.CharField(_("نوع الخصم"), max_length=20, choices=DeductionType.choices, default=DeductionType.FIXED)
    deduction_value = models.DecimalField(_("قيمة الخصم"), max_digits=10, decimal_places=2)
    grace_period_minutes = models.IntegerField(_("فترة السماح"), default=0)
    requires_approval = models.BooleanField(_("يتطلب موافقة"), default=True)
    is_active = models.BooleanField(_("نشط"), default=True)
    branches = models.ManyToManyField("employees.Branch", blank=True, related_name="deduction_rules",
                                      help_text=_("فارغ = تنطبق على كل الفروع"))
    created_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("قاعدة خصم")
        verbose_name_plural = _("قواعد الخصم")
        ordering = ["rule_type", "threshold_minutes"]

    def __str__(self):
        return f"{self.name} ({self.get_rule_type_display()})"
