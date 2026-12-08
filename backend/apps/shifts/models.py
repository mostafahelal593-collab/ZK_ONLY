from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import BaseModel, TimestampedModel


class Shift(BaseModel):
    class ShiftType(models.TextChoices):
        MORNING = "morning", _("صباحية")
        EVENING = "evening", _("مسائية")
        NIGHT = "night", _("ليلية")
        ADMINISTRATIVE = "administrative", _("إدارية")
        CUSTOM = "custom", _("مخصصة")
        FLEXIBLE = "flexible", _("مرنة")

    name_ar = models.CharField(_("الاسم بالعربية"), max_length=100)
    name_en = models.CharField(_("الاسم بالإنجليزية"), max_length=100, blank=True)
    code = models.CharField(_("الكود"), max_length=20, unique=True)
    shift_type = models.CharField(_("نوع الوردية"), max_length=20, choices=ShiftType.choices, default=ShiftType.MORNING)
    # للوردية الثابتة: البداية والنهاية إلزاميتان. للمرنة: تُترك فارغة ويُستخدم نافذة الدخول + الحد الأدنى للساعات
    start_time = models.TimeField(_("وقت البداية"), null=True, blank=True)
    end_time = models.TimeField(_("وقت النهاية"), null=True, blank=True)
    window_start = models.TimeField(_("بداية نافذة الدخول (مرنة)"), null=True, blank=True)
    window_end = models.TimeField(_("نهاية نافذة الدخول (مرنة)"), null=True, blank=True)
    min_hours = models.DecimalField(_("الحد الأدنى لساعات العمل (مرنة)"), max_digits=4, decimal_places=2, null=True, blank=True)
    is_overnight = models.BooleanField(_("وردية ليلية تمتد لليوم التالي"), default=False)
    grace_period_minutes = models.PositiveIntegerField(_("فترة السماح للتأخير"), default=15)
    early_departure_minutes = models.PositiveIntegerField(_("السماح بالانصراف المبكر"), default=0)
    break_duration_minutes = models.PositiveIntegerField(_("مدة الاستراحة"), default=0)
    required_work_hours = models.DecimalField(_("ساعات العمل المطلوبة"), max_digits=4, decimal_places=2, default=8)
    applicable_days = models.JSONField(_("أيام التطبيق (0-6)"), default=list, blank=True)
    is_active = models.BooleanField(_("نشط"), default=True)
    is_flexible = models.BooleanField(_("مرنة"), default=False)
    min_work_hours = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    max_work_hours = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    color_code = models.CharField(_("اللون"), max_length=7, default="#3B82F6")

    class Meta:
        verbose_name = _("وردية")
        verbose_name_plural = _("الورديات")
        ordering = ["start_time"]

    def __str__(self):
        if self.is_flexible and self.window_start and self.window_end:
            return f"{self.name_ar} (مرنة {self.window_start:%H:%M}-{self.window_end:%H:%M} / {self.min_hours}س)"
        if self.start_time and self.end_time:
            return f"{self.name_ar} ({self.start_time:%H:%M}-{self.end_time:%H:%M})"
        return self.name_ar


class ShiftEligibility(TimestampedModel):
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="shift_eligibilities")
    shift = models.ForeignKey(Shift, on_delete=models.CASCADE, related_name="eligibilities")
    priority = models.PositiveIntegerField(_("الأولوية"), default=1)
    effective_from = models.DateField(_("ساري من"))
    effective_to = models.DateField(_("ساري حتى"), null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("أهلية وردية")
        verbose_name_plural = _("أهلية الورديات")
        ordering = ["employee", "priority"]
        unique_together = ("employee", "shift", "effective_from")


class WorkSchedule(BaseModel):
    class ScheduleType(models.TextChoices):
        WEEKLY = "weekly", _("أسبوعي")
        MONTHLY = "monthly", _("شهري")
        ROTATING = "rotating", _("دوّار")

    name_ar = models.CharField(max_length=100)
    name_en = models.CharField(max_length=100, blank=True)
    schedule_type = models.CharField(max_length=20, choices=ScheduleType.choices, default=ScheduleType.WEEKLY)
    work_group = models.ForeignKey("employees.WorkGroup", on_delete=models.SET_NULL, null=True, blank=True, related_name="schedules")
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("جدول عمل")
        verbose_name_plural = _("جداول العمل")

    def __str__(self):
        return self.name_ar


class WorkScheduleDay(models.Model):
    schedule = models.ForeignKey(WorkSchedule, on_delete=models.CASCADE, related_name="days")
    day_of_week_or_date = models.CharField(_("اليوم (0-6) أو التاريخ/رقم اليوم"), max_length=20)
    shift = models.ForeignKey(Shift, on_delete=models.SET_NULL, null=True, blank=True, help_text=_("فارغ = يوم إجازة"))

    class Meta:
        verbose_name = _("يوم جدول")
        verbose_name_plural = _("أيام الجدول")
        unique_together = ("schedule", "day_of_week_or_date")


class ScheduleException(TimestampedModel):
    class ExceptionType(models.TextChoices):
        DAY_OFF = "day_off", _("يوم راحة")
        SHIFT_CHANGE = "shift_change", _("تغيير وردية")
        HOLIDAY = "holiday", _("إجازة")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="schedule_exceptions")
    date = models.DateField(db_index=True)
    shift = models.ForeignKey(Shift, on_delete=models.SET_NULL, null=True, blank=True)
    exception_type = models.CharField(max_length=20, choices=ExceptionType.choices)
    reason = models.TextField(blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("استثناء جدول")
        verbose_name_plural = _("استثناءات الجدول")
        unique_together = ("employee", "date")
