"""B3: سياسات الخصم القابلة للضبط ونتائج الخصم اليومية (تحتاج اعتماد HR دائماً)."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel

U = settings.AUTH_USER_MODEL
VIOLATION_CHOICES = [("late", _("تأخير")), ("early_leave", _("انصراف مبكر")), ("absence", _("غياب")),
                     ("admin", _("إداري"))]


class DeductionPolicy(TimestampedModel):
    class GraceBehavior(models.TextChoices):
        FROM_GRACE_END = "from_grace_end", _("من نهاية السماح")
        FROM_SHIFT_START = "from_shift_start", _("من بداية الوردية")

    class Rounding(models.TextChoices):
        MINUTE = "minute", _("بالدقيقة")
        QUARTER = "quarter", _("ربع ساعة")

    class Method(models.TextChoices):
        PER_MINUTE = "per_minute", _("لكل دقيقة")
        PER_HOUR = "per_hour", _("لكل ساعة")
        PERCENTAGE = "percentage", _("نسبة من الراتب")
        FIXED_AMOUNT = "fixed_amount", _("مبلغ ثابت للمخالفة")
        TIERED = "tiered", _("شرائح")

    name = models.CharField(_("اسم السياسة"), max_length=150)
    # مستوى التطبيق (الأولوية: موظف ← وردية ← قسم ← فرع ← عامة)
    branch = models.ForeignKey("employees.Branch", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    department = models.ForeignKey("employees.Department", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    shift = models.ForeignKey("shifts.Shift", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    applies_to = models.JSONField(_("أنواع المخالفات"), default=list, blank=True,
                                  help_text=_("فارغ = كل الأنواع (late / early_leave / absence / admin)"))

    grace_minutes = models.PositiveIntegerField(_("دقائق السماح"), default=15)
    grace_behavior = models.CharField(_("بعد تجاوز السماح"), max_length=20, choices=GraceBehavior.choices,
                                      default=GraceBehavior.FROM_GRACE_END)
    rounding_unit = models.CharField(_("وحدة الاحتساب"), max_length=10, choices=Rounding.choices, default=Rounding.MINUTE)
    multiplier = models.DecimalField(_("معامل الضرب على الدقائق"), max_digits=4, decimal_places=2, default=Decimal("1.00"))

    deduction_method = models.CharField(_("طريقة الخصم"), max_length=20, choices=Method.choices, default=Method.PER_MINUTE)
    per_minute_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    per_hour_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    percentage_value = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    fixed_amount_value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tiers = models.JSONField(default=list, blank=True)

    max_daily_deduction = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    max_monthly_deduction = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    repeat_on_repeat_violation = models.BooleanField(_("يتكرر عند تكرار المخالفة"), default=True)
    requires_hr_approval = models.BooleanField(_("يحتاج اعتماد HR"), default=True)
    escalate_to_review = models.BooleanField(_("ترحيل المخالفات للمراجعة"), default=False)

    is_active = models.BooleanField(_("نشطة"), default=True)
    created_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("سياسة خصم")
        verbose_name_plural = _("سياسات الخصم")
        ordering = ["employee", "shift", "department", "branch", "id"]

    def __str__(self):
        return self.name

    @property
    def level(self) -> str:
        return ("employee" if self.employee_id else "shift" if self.shift_id else "department" if self.department_id
                else "branch" if self.branch_id else "global")


class DeductionResult(TimestampedModel):
    class Status(models.TextChoices):
        PENDING_REVIEW = "pending_review", _("معلق للمراجعة")
        PENDING_APPROVAL = "pending_approval", _("ينتظر اعتماد HR")
        APPROVED = "approved", _("معتمد")
        REJECTED = "rejected", _("مرفوض")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="deduction_results")
    date = models.DateField(db_index=True)
    violation_type = models.CharField(max_length=20, choices=VIOLATION_CHOICES)
    transaction = models.ForeignKey("attendance.AttendanceTransaction", on_delete=models.SET_NULL, null=True,
                                    blank=True, related_name="deduction_results")
    policy = models.ForeignKey(DeductionPolicy, on_delete=models.SET_NULL, null=True, blank=True, related_name="results")

    raw_minutes = models.IntegerField(default=0)
    grace_minutes = models.IntegerField(default=0)
    net_minutes = models.IntegerField(default=0)
    rounded_minutes = models.IntegerField(default=0)
    multiplied_minutes = models.IntegerField(default=0)

    deduction_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    deduction_method = models.CharField(max_length=20, blank=True)
    policy_snapshot = models.JSONField(default=dict)
    steps = models.JSONField(default=list, blank=True)  # الحساب خطوة بخطوة

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_APPROVAL, db_index=True)
    reviewed_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    is_locked = models.BooleanField(default=False, db_index=True)

    class Meta:
        verbose_name = _("نتيجة خصم")
        verbose_name_plural = _("نتائج الخصم")
        ordering = ["-date", "employee"]
        constraints = [models.UniqueConstraint(fields=["employee", "date", "violation_type"],
                                               condition=~models.Q(violation_type="admin"), name="uniq_deduction_day_type")]

    @property
    def is_final(self) -> bool:
        return self.is_locked or self.status in (self.Status.APPROVED, self.Status.REJECTED)
