"""B4: الأذون (تأخير / خروج مبكر / ساعات خلال اليوم) + الرصيد الشهري + الإعدادات + دورة الموافقات."""
from datetime import datetime, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel

U = settings.AUTH_USER_MODEL


class PermissionSettings(TimestampedModel):
    """على مستوى الشركة (بدون فرع/قسم) أو فرع أو قسم. الأولوية: قسم ← فرع ← شركة."""
    branch = models.ForeignKey("employees.Branch", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    department = models.ForeignKey("employees.Department", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    max_monthly_permission_hours = models.DecimalField(_("ساعات الأذون المسموحة شهرياً"), max_digits=5,
                                                       decimal_places=2, default=Decimal("2"))
    allow_late_in = models.BooleanField(_("السماح بإذن تأخير"), default=True)
    allow_early_out = models.BooleanField(_("السماح بإذن خروج مبكر"), default=True)
    allow_hours_during_day = models.BooleanField(_("السماح بإذن ساعات"), default=True)
    max_permission_per_day = models.PositiveIntegerField(_("أقصى عدد أذون في اليوم"), default=1)

    class Meta:
        verbose_name = _("إعدادات الأذون")
        verbose_name_plural = _("إعدادات الأذون")
        constraints = [models.UniqueConstraint(fields=["branch", "department"], name="uniq_permission_settings_scope")]

    @classmethod
    def for_employee(cls, employee):
        for q in ({"department_id": employee.department_id} if employee.department_id else None,
                  {"department__isnull": True, "branch_id": employee.branch_id} if employee.branch_id else None,
                  {"department__isnull": True, "branch__isnull": True}):
            if q:
                obj = cls.objects.filter(**q).order_by("-id").first()
                if obj:
                    return obj
        return cls.objects.create()


class ApprovalSettings(TimestampedModel):
    class RequestType(models.TextChoices):
        LEAVE = "leave", _("إجازة")
        PERMISSION = "permission", _("إذن")
        SHIFT_OVERRIDE = "shift_override", _("تبديل وردية")

    ROLE_CHOICES = [("dept_manager", _("رئيس القسم")), ("branch_manager", _("مدير الفرع")),
                    ("hr_manager", _("مدير الموارد البشرية")), ("hr_employee", _("موظف الموارد البشرية")),
                    ("super_admin", _("مدير النظام"))]

    request_type = models.CharField(_("نوع الطلب"), max_length=20, choices=RequestType.choices, unique=True)
    level_1_role = models.CharField(_("المستوى الأول"), max_length=30, choices=ROLE_CHOICES, default="dept_manager")
    level_2_role = models.CharField(_("المستوى الثاني (اختياري)"), max_length=30, choices=ROLE_CHOICES, blank=True, default="")
    auto_approve_after_hours = models.PositiveIntegerField(_("موافقة تلقائية بعد (ساعة)"), null=True, blank=True)

    class Meta:
        verbose_name = _("إعدادات الموافقات")
        verbose_name_plural = _("إعدادات الموافقات")

    @classmethod
    def for_type(cls, request_type):
        return cls.objects.get_or_create(request_type=request_type)[0]


class PermissionRequest(TimestampedModel):
    class Type(models.TextChoices):
        LATE_IN = "late_in", _("إذن تأخير")
        EARLY_OUT = "early_out", _("إذن خروج مبكر")
        HOURS = "hours_during_day", _("إذن ساعات خلال اليوم")

    class Status(models.TextChoices):
        PENDING = "pending", _("معلق")
        APPROVED = "approved", _("معتمد")
        REJECTED = "rejected", _("مرفوض")
        CANCELLED = "cancelled", _("ملغى")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="permission_requests")
    permission_type = models.CharField(_("نوع الإذن"), max_length=20, choices=Type.choices)
    date = models.DateField(_("التاريخ"), db_index=True)
    start_time = models.TimeField(_("من"), null=True, blank=True)
    end_time = models.TimeField(_("إلى"), null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(_("المدة بالدقائق"), default=0)
    reason = models.TextField(_("السبب"))
    status = models.CharField(_("الحالة"), max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    current_level = models.PositiveSmallIntegerField(default=1)
    approval_trail = models.JSONField(default=list, blank=True)  # [{level, user, action, at, note}]
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    deduct_from_monthly_hours = models.BooleanField(_("يخصم من رصيد الساعات الشهري"), default=True)
    balance_charged = models.BooleanField(default=False)
    created_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("طلب إذن")
        verbose_name_plural = _("طلبات الأذون")
        ordering = ["-created_at"]

    def compute_duration(self) -> int:
        if self.start_time and self.end_time:
            a = datetime.combine(self.date, self.start_time)
            b = datetime.combine(self.date, self.end_time)
            if b <= a:
                b += timedelta(days=1)
            return int((b - a).total_seconds() // 60)
        return int(self.duration_minutes or 0)

    @property
    def hours(self) -> Decimal:
        return (Decimal(self.duration_minutes) / Decimal(60)).quantize(Decimal("0.01"))


class MonthlyPermissionBalance(TimestampedModel):
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="permission_balances")
    year = models.PositiveIntegerField()
    month = models.PositiveSmallIntegerField()
    allocated_hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    used_hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))

    class Meta:
        verbose_name = _("رصيد أذون شهري")
        verbose_name_plural = _("أرصدة الأذون الشهرية")
        constraints = [models.UniqueConstraint(fields=["employee", "year", "month"], name="uniq_permission_balance")]
        ordering = ["-year", "-month", "employee"]

    @property
    def remaining_hours(self):
        return self.allocated_hours - self.used_hours


class InAppNotification(models.Model):
    """إشعار داخل النظام (طلب جديد / قرار)."""
    user = models.ForeignKey(U, on_delete=models.CASCADE, related_name="in_app_notifications")
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("إشعار داخلي")
        verbose_name_plural = _("الإشعارات الداخلية")
        ordering = ["-created_at"]
