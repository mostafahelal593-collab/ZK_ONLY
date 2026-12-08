"""B2: العطلات الرسمية، الإجازة الأسبوعية، أنواع/أرصدة/طلبات الإجازات، تبديل الوردية المؤقت، والتجميد اليومي للسياسة."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel

U = settings.AUTH_USER_MODEL
WEEKDAYS_AR = ["الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"]  # 0=الأحد


def to_spec_weekday(d) -> int:
    """weekday بنظام النظام (0=الأحد … 6=السبت) من تاريخ Python (0=الاثنين)."""
    return (d.weekday() + 1) % 7


class AttendancePolicySettings(models.Model):
    """إعدادات عامة قابلة للتعديل من الشاشة (بدون أي قيم ثابتة في الكود). صف واحد فقط."""
    multi_device_merge_seconds = models.PositiveIntegerField(
        _("دمج البصمات على أجهزة مختلفة خلال (ثانية)"), default=60)
    snapshot_hour = models.PositiveSmallIntegerField(_("ساعة التجميد اليومي"), default=0)
    snapshot_minute = models.PositiveSmallIntegerField(_("دقيقة التجميد اليومي"), default=0)
    rest_day_overtime_kind = models.CharField(
        _("معامل الإضافي لأيام العطلات/الراحة"), max_length=10, default="friday",
        help_text=_("نوع معامل الإضافي (regular/night/friday/other) المطبّق عند العمل في عطلة أو يوم راحة"))
    deduct_only_confirmed_shift = models.BooleanField(
        _("الخصم التلقائي فقط عند تأكيد الوردية"), default=True,
        help_text=_("الوردية غير المؤكدة ← مراجعة يدوية بدون خصم تلقائي"))
    branch = models.OneToOneField("employees.Branch", verbose_name=_("الفرع (فارغ = عام)"), on_delete=models.CASCADE,
                                  null=True, blank=True, related_name="attendance_policy")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("إعدادات سياسة الحضور")
        verbose_name_plural = _("إعدادات سياسة الحضور")

    @classmethod
    def get(cls):
        obj = cls.objects.filter(branch__isnull=True).order_by("id").first()
        return obj or cls.objects.create()

    @classmethod
    def for_branch(cls, branch_id):
        """إعدادات الفرع إن وُجدت، وإلا الإعدادات العامة."""
        return (cls.objects.filter(branch_id=branch_id).first() if branch_id else None) or cls.get()


class PublicHoliday(models.Model):
    class HolidayType(models.TextChoices):
        OFFICIAL = "official", _("رسمية")
        RELIGIOUS = "religious", _("دينية")
        COMPANY = "company", _("خاصة بالشركة")

    name = models.CharField(_("اسم العطلة"), max_length=100)
    date = models.DateField(_("التاريخ"), db_index=True)
    is_recurring = models.BooleanField(_("متكررة كل سنة"), default=False)
    holiday_type = models.CharField(_("النوع"), max_length=10, choices=HolidayType.choices, default=HolidayType.OFFICIAL)
    created_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("عطلة رسمية")
        verbose_name_plural = _("العطلات الرسمية")
        ordering = ["date"]

    def __str__(self):
        return f"{self.name} ({self.date})"

    @classmethod
    def for_date(cls, d):
        return cls.objects.filter(models.Q(date=d) | models.Q(is_recurring=True, date__month=d.month,
                                                                date__day=d.day)).first()


class WeeklyOff(models.Model):
    """يوم راحة أسبوعي. الأولوية: قواعد الموظف ← قواعد قسمه ← القواعد العامة (الموظف والقسم فارغان)."""
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, null=True, blank=True, related_name="weekly_offs")
    department = models.ForeignKey("employees.Department", on_delete=models.CASCADE, null=True, blank=True, related_name="weekly_offs")
    weekday = models.PositiveSmallIntegerField(_("اليوم (0=الأحد … 6=السبت)"))

    class Meta:
        verbose_name = _("إجازة أسبوعية")
        verbose_name_plural = _("الإجازات الأسبوعية")
        ordering = ["employee", "department", "weekday"]
        constraints = [models.UniqueConstraint(fields=["employee", "department", "weekday"], name="uniq_weekly_off")]

    def __str__(self):
        return WEEKDAYS_AR[self.weekday] if 0 <= self.weekday <= 6 else str(self.weekday)

    @classmethod
    def weekdays_for(cls, employee) -> set:
        rules = list(cls.objects.filter(models.Q(employee=employee) | models.Q(department_id=employee.department_id,
                                                                               employee__isnull=True)
                                        | models.Q(employee__isnull=True, department__isnull=True))
                     .values_list("employee_id", "department_id", "weekday"))
        own = {w for e, _d, w in rules if e}
        if own:
            return own
        dept = {w for e, d, w in rules if not e and d}
        if dept:
            return dept
        return {w for e, d, w in rules if not e and not d}


class LeaveType(models.Model):
    name = models.CharField(_("نوع الإجازة"), max_length=100, unique=True)
    max_days_per_year = models.PositiveIntegerField(_("الحد الأقصى سنوياً"), null=True, blank=True,
                                                    help_text=_("فارغ = غير محدود"))
    is_paid = models.BooleanField(_("مدفوعة"), default=True)
    requires_approval = models.BooleanField(_("تحتاج موافقة"), default=True)
    deduct_from_balance = models.BooleanField(_("تُخصم من الرصيد"), default=True)
    is_active = models.BooleanField(_("نشط"), default=True)

    class Meta:
        verbose_name = _("نوع إجازة")
        verbose_name_plural = _("أنواع الإجازات")
        ordering = ["name"]

    def __str__(self):
        return self.name


class LeaveBalance(models.Model):
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="leave_balances")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="balances")
    year = models.PositiveIntegerField(_("السنة"))
    allocated = models.DecimalField(_("المستحق"), max_digits=6, decimal_places=2, default=Decimal("0"))
    used = models.DecimalField(_("المستخدم"), max_digits=6, decimal_places=2, default=Decimal("0"))
    pending = models.DecimalField(_("طلبات معلقة"), max_digits=6, decimal_places=2, default=Decimal("0"))

    class Meta:
        verbose_name = _("رصيد إجازة")
        verbose_name_plural = _("أرصدة الإجازات")
        constraints = [models.UniqueConstraint(fields=["employee", "leave_type", "year"], name="uniq_leave_balance")]
        ordering = ["employee", "leave_type", "-year"]

    @property
    def remaining(self):
        return self.allocated - self.used - self.pending


class LeaveRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("معلقة")
        APPROVED = "approved", _("معتمدة")
        REJECTED = "rejected", _("مرفوضة")
        CANCELLED = "cancelled", _("ملغاة")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="requests")
    start_date = models.DateField(_("من"))
    end_date = models.DateField(_("إلى"))
    total_days = models.DecimalField(_("عدد الأيام"), max_digits=6, decimal_places=2)
    reason = models.TextField(_("السبب"), blank=True)
    status = models.CharField(_("الحالة"), max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(_("سبب الرفض"), blank=True)
    created_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("طلب إجازة")
        verbose_name_plural = _("طلبات الإجازات")
        ordering = ["-created_at"]

    @classmethod
    def approved_for(cls, employee, d):
        return (cls.objects.filter(employee=employee, status=cls.Status.APPROVED, start_date__lte=d, end_date__gte=d)
                .select_related("leave_type").first())


class ShiftOverride(TimestampedModel):
    """تبديل وردية مؤقت ليوم أو فترة (اختيارياً تبديل مع موظف آخر)."""
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="shift_overrides")
    start_date = models.DateField(_("من"))
    end_date = models.DateField(_("إلى"))
    new_shift = models.ForeignKey("shifts.Shift", on_delete=models.PROTECT, related_name="overrides")
    reason = models.TextField(_("السبب"))
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    swapped_with = models.ForeignKey("employees.Employee", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    mirror_of = models.ForeignKey("self", on_delete=models.CASCADE, null=True, blank=True, related_name="mirrors")
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("تبديل وردية مؤقت")
        verbose_name_plural = _("تبديلات الورديات")
        ordering = ["-start_date"]

    @property
    def date(self):
        return self.start_date if self.start_date == self.end_date else None


class DailyAttendancePolicy(models.Model):
    """نسخة مجمدة من الوردية والسياسة المطبقة على يوم لموظف. الحساب يقرأ منها فقط."""
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="daily_policies")
    date = models.DateField(db_index=True)
    shift_id = models.IntegerField(null=True, blank=True)
    shift_name = models.CharField(max_length=150, blank=True)
    shift_type = models.CharField(max_length=10, blank=True)  # fixed / flexible / "" (لا وردية)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    window_start = models.TimeField(null=True, blank=True)
    window_end = models.TimeField(null=True, blank=True)
    min_hours = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    grace_minutes = models.IntegerField(default=0)
    is_holiday = models.BooleanField(default=False)
    holiday_name = models.CharField(max_length=100, blank=True)
    is_weekly_off = models.BooleanField(default=False)
    overtime_multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("1"))
    source = models.CharField(max_length=20, blank=True)  # override / exception / eligibility / none
    policy_snapshot = models.JSONField(default=dict)
    frozen_at = models.DateTimeField(auto_now_add=True)
    frozen_by = models.CharField(max_length=20, default="scheduler")  # scheduler / on_demand / refreeze / override

    class Meta:
        verbose_name = _("سياسة يوم مجمدة")
        verbose_name_plural = _("السياسات اليومية المجمدة")
        constraints = [models.UniqueConstraint(fields=["employee", "date"], name="uniq_daily_policy")]
        ordering = ["-date"]
