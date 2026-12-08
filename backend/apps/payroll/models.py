"""B5: هيكل الراتب، المرتب الشهري وبنوده، السلف والأقساط. الحساب ≠ الاعتماد ≠ الصرف."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel

U = settings.AUTH_USER_MODEL
D0 = Decimal("0")


class PayrollSettings(models.Model):
    """إعدادات عامة (صف واحد) — بدون قيم ثابتة في الكود."""
    month_days_divisor = models.PositiveSmallIntegerField(_("عدد أيام الشهر في حساب قيمة اليوم"), default=30)
    default_daily_hours = models.DecimalField(_("ساعات اليوم الافتراضية"), max_digits=4, decimal_places=2, default=Decimal("8"))
    deduct_unpaid_leave = models.BooleanField(_("خصم أيام الإجازة بدون أجر"), default=True)
    include_overtime = models.BooleanField(_("احتساب قيمة الإضافي في المرتب"), default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("إعدادات المرتبات")
        verbose_name_plural = _("إعدادات المرتبات")

    @classmethod
    def get(cls):
        return cls.objects.order_by("id").first() or cls.objects.create()


class SalaryStructure(TimestampedModel):
    employee = models.OneToOneField("employees.Employee", on_delete=models.CASCADE, related_name="salary_structure")
    basic_salary = models.DecimalField(_("الراتب الأساسي"), max_digits=12, decimal_places=2)
    housing_allowance = models.DecimalField(_("بدل سكن"), max_digits=12, decimal_places=2, default=D0)
    transport_allowance = models.DecimalField(_("بدل انتقال"), max_digits=12, decimal_places=2, default=D0)
    meal_allowance = models.DecimalField(_("بدل وجبة"), max_digits=12, decimal_places=2, default=D0)
    other_allowances = models.JSONField(_("بدلات أخرى"), default=list, blank=True)  # [{"name":..., "amount":...}]
    daily_hours = models.DecimalField(_("ساعات اليوم"), max_digits=4, decimal_places=2, default=Decimal("8"))
    effective_from = models.DateField(_("ساري من"))
    branch = models.ForeignKey("employees.Branch", verbose_name=_("الفرع"), on_delete=models.SET_NULL, null=True,
                               blank=True, related_name="+")
    created_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("هيكل راتب")
        verbose_name_plural = _("هياكل الرواتب")

    def allowances(self) -> list:
        out = [(n, Decimal(str(v or 0))) for n, v in (("بدل سكن", self.housing_allowance), ("بدل انتقال", self.transport_allowance),
                                                       ("بدل وجبة", self.meal_allowance))]
        out += [(str(a.get("name") or "بدل"), Decimal(str(a.get("amount") or 0))) for a in (self.other_allowances or [])]
        return [(n, v) for n, v in out if v]

    def hour_value(self, divisor=None) -> Decimal:
        divisor = divisor or PayrollSettings.get().month_days_divisor
        hours = Decimal(str(self.daily_hours or 0)) or Decimal(str(PayrollSettings.get().default_daily_hours))
        return Decimal(self.basic_salary) / Decimal(divisor) / hours


class MonthlyPayroll(TimestampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", _("مسودة")
        CALCULATED = "calculated", _("محسوب")
        APPROVED = "approved", _("معتمد")
        LOCKED = "locked", _("مقفول")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="payrolls")
    year = models.PositiveIntegerField()
    month = models.PositiveSmallIntegerField()
    basic_salary = models.DecimalField(max_digits=12, decimal_places=2, default=D0)
    total_allowances = models.DecimalField(max_digits=12, decimal_places=2, default=D0)
    gross_salary = models.DecimalField(max_digits=12, decimal_places=2, default=D0)
    total_deductions = models.DecimalField(max_digits=12, decimal_places=2, default=D0)
    net_salary = models.DecimalField(max_digits=12, decimal_places=2, default=D0)
    overtime_hours = models.DecimalField(max_digits=8, decimal_places=2, default=D0)
    overtime_value = models.DecimalField(max_digits=12, decimal_places=2, default=D0)
    calculation_details = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    calculated_at = models.DateTimeField(null=True, blank=True)
    calculated_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    locked_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    is_locked = models.BooleanField(default=False, db_index=True)

    class Meta:
        verbose_name = _("مرتب شهري")
        verbose_name_plural = _("المرتبات الشهرية")
        unique_together = ["employee", "year", "month"]
        ordering = ["-year", "-month", "employee__name_ar"]
        permissions = [("reopen_payroll", "إعادة فتح مرتب مقفول (PAYROLL_REOPEN)")]


class MonthlySalaryItem(models.Model):
    EARNINGS = ("basic", "allowance", "overtime", "bonus", "commission", "settlement", "end_of_service")
    TYPES = [("basic", _("راتب أساسي")), ("allowance", _("بدل")), ("overtime", _("وقت إضافي")), ("bonus", _("حافز/مكافأة")),
             ("commission", _("عمولة")), ("settlement", _("تسوية")), ("end_of_service", _("مكافأة نهاية خدمة")),
             ("deduction_late", _("خصم تأخير")), ("deduction_absence", _("خصم غياب")), ("deduction_early", _("خصم خروج مبكر")),
             ("deduction_admin", _("خصم إداري")), ("deduction_unpaid_leave", _("خصم إجازة بدون أجر")), ("advance", _("سلفة")),
             ("installment", _("قسط")), ("other_deduction", _("خصم أخرى"))]

    payroll = models.ForeignKey(MonthlyPayroll, on_delete=models.CASCADE, related_name="items")
    item_type = models.CharField(max_length=30, choices=TYPES)
    description = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2)  # موجب = مستحق، سالب = خصم
    is_auto = models.BooleanField(default=True)
    reference_id = models.IntegerField(null=True, blank=True)
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    is_locked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("بند مرتب")
        verbose_name_plural = _("بنود المرتب")
        ordering = ["id"]

    @property
    def is_earning(self) -> bool:
        return self.item_type in self.EARNINGS


class EmployeeAdvance(TimestampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", _("نشطة")
        COMPLETED = "completed", _("مكتملة")
        CANCELLED = "cancelled", _("ملغاة")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="advances")
    amount = models.DecimalField(_("المبلغ"), max_digits=12, decimal_places=2)
    date = models.DateField(_("التاريخ"))
    reason = models.TextField(_("السبب"), blank=True)
    installment_months = models.PositiveIntegerField(_("عدد الأشهر"), default=1)
    monthly_installment = models.DecimalField(_("القسط الشهري"), max_digits=12, decimal_places=2, default=D0)
    remaining_amount = models.DecimalField(_("المتبقي"), max_digits=12, decimal_places=2, default=D0)
    start_year = models.PositiveIntegerField(_("بداية الخصم - سنة"))
    start_month = models.PositiveSmallIntegerField(_("بداية الخصم - شهر"))
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    approved_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("سلفة")
        verbose_name_plural = _("السلف")
        ordering = ["-date"]


class AdvanceInstallment(models.Model):
    advance = models.ForeignKey(EmployeeAdvance, on_delete=models.CASCADE, related_name="installments")
    payroll = models.ForeignKey(MonthlyPayroll, on_delete=models.CASCADE, related_name="installments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    is_paid = models.BooleanField(default=False)  # يُعلَّم مدفوعاً عند إقفال المرتب (الصرف)

    class Meta:
        verbose_name = _("قسط سلفة")
        verbose_name_plural = _("أقساط السلف")
        constraints = [models.UniqueConstraint(fields=["advance", "payroll"], name="uniq_installment_per_payroll")]
