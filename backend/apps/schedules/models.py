"""الشيفتات (ثابتة/متغيرة) والجدول الشهري ومعاملات الإضافي ونتائج الحساب الشهري (بالدقائق، بدون مبالغ مالية)."""
from datetime import datetime, timedelta

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class ShiftType(models.Model):
    class Category(models.TextChoices):
        FIXED = "FIXED", _("ثابت")
        VARIABLE = "VARIABLE", _("متغير")

    name = models.CharField(_("اسم الشيفت"), max_length=100)
    shift_category = models.CharField(_("نوع الشيفت"), max_length=10, choices=Category.choices, default=Category.FIXED)
    start_time = models.TimeField(_("بداية الشيفت"))
    end_time = models.TimeField(_("نهاية الشيفت"), help_text=_("لو أصغر من البداية فالشيفت يعبر منتصف الليل"))
    grace_minutes = models.PositiveIntegerField(_("دقائق السماح"), default=15)
    # أيام الراحة الأسبوعية للموظفين أصحاب الشيفت الثابت (0=الإثنين ... 4=الجمعة ... 6=الأحد)
    off_weekdays = models.CharField(_("أيام الراحة الأسبوعية"), max_length=20, blank=True, default="4")
    department = models.ForeignKey("employees.Department", verbose_name=_("القسم"), on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name="shift_types")
    is_active = models.BooleanField(_("نشط"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("نوع شيفت")
        verbose_name_plural = _("أنواع الشيفتات")
        ordering = ["start_time", "name"]

    def __str__(self):
        return f"{self.name} ({self.start_time:%H:%M}-{self.end_time:%H:%M})"

    @property
    def is_overnight(self) -> bool:
        return self.end_time <= self.start_time

    @property
    def duration_minutes(self) -> int:
        s = datetime.combine(datetime.min.date(), self.start_time)
        e = datetime.combine(datetime.min.date(), self.end_time)
        if e <= s:
            e += timedelta(days=1)
        return int((e - s).total_seconds() // 60)

    def off_days(self) -> set:
        return {int(x) for x in (self.off_weekdays or "").split(",") if x.strip().isdigit()}


class EmployeeShiftAssignment(models.Model):
    """ربط موظف بشيفت ثابت (موظف واحد = تعيين واحد)."""
    employee = models.OneToOneField("employees.Employee", verbose_name=_("الموظف"), on_delete=models.CASCADE,
                                    related_name="fixed_shift")
    shift_type = models.ForeignKey(ShiftType, verbose_name=_("الشيفت"), on_delete=models.PROTECT, related_name="assignments")
    effective_from = models.DateField(_("ساري من"))
    effective_to = models.DateField(_("ساري حتى"), null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("تعيين شيفت ثابت")
        verbose_name_plural = _("تعيينات الشيفتات الثابتة")

    def covers(self, day) -> bool:
        return self.effective_from <= day and (self.effective_to is None or day <= self.effective_to)


class MonthlyScheduleEntry(models.Model):
    """يوم في الجدول الشهري: شيفت، أو إجازة/ملاحظة نصية، أو فارغ = غياب."""
    employee = models.ForeignKey("employees.Employee", verbose_name=_("الموظف"), on_delete=models.CASCADE,
                                 related_name="schedule_entries")
    date = models.DateField(_("التاريخ"), db_index=True)
    shift_type = models.ForeignKey(ShiftType, verbose_name=_("الشيفت"), on_delete=models.PROTECT, null=True, blank=True,
                                   related_name="schedule_entries")
    leave_note = models.CharField(_("إجازة / ملاحظة"), max_length=100, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("يوم في الجدول الشهري")
        verbose_name_plural = _("الجدول الشهري")
        unique_together = [("employee", "date")]
        ordering = ["employee_id", "date"]


class OvertimeMultiplier(models.Model):
    class Kind(models.TextChoices):
        REGULAR = "regular", _("إضافي عادي")
        NIGHT = "night", _("سهر")
        FRIDAY = "friday", _("جمعة")
        OTHER = "other", _("أخرى")

    name = models.CharField(_("الاسم"), max_length=100)
    kind = models.CharField(_("يُطبَّق على"), max_length=10, choices=Kind.choices, default=Kind.OTHER)
    multiplier = models.DecimalField(_("المعامل"), max_digits=4, decimal_places=2, default=1.5)
    is_active = models.BooleanField(_("نشط"), default=True)

    class Meta:
        verbose_name = _("معامل إضافي")
        verbose_name_plural = _("معاملات الإضافي")
        ordering = ["kind", "name"]

    def __str__(self):
        return f"{self.name} × {self.multiplier}"


class AttendanceCalculationResult(models.Model):
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="monthly_results")
    year = models.PositiveIntegerField()
    month = models.PositiveSmallIntegerField()
    total_scheduled_days = models.PositiveIntegerField(default=0)
    total_present_days = models.PositiveIntegerField(default=0)
    total_absent_days = models.PositiveIntegerField(default=0)
    total_leave_days = models.PositiveIntegerField(default=0)
    total_overtime_minutes = models.PositiveIntegerField(default=0)
    total_late_minutes = models.PositiveIntegerField(default=0)
    total_early_departure_minutes = models.PositiveIntegerField(default=0)
    # تفصيل الإضافي حسب النوع (regular/night/friday بالدقائق) والإضافي بعد ضرب المعاملات
    overtime_breakdown = models.JSONField(default=dict, blank=True)
    weighted_overtime_minutes = models.PositiveIntegerField(default=0)
    missing_checkout_days = models.PositiveIntegerField(default=0)
    daily_details = models.JSONField(default=list, blank=True)
    calculated_at = models.DateTimeField(auto_now=True)
    calculated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name="+")

    class Meta:
        verbose_name = _("نتيجة حساب شهري")
        verbose_name_plural = _("نتائج الحساب الشهري")
        unique_together = [("employee", "year", "month")]
        ordering = ["employee__name_ar"]
