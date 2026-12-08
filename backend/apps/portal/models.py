"""B6: اعتراضات الموظفين. أثناء المراجعة لا يُعتمد أي خصم على اليوم المتنازع عليه."""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel

U = settings.AUTH_USER_MODEL


class Objection(TimestampedModel):
    class Type(models.TextChoices):
        MISSING_PUNCH = "missing_punch", _("بصمة غير مسجلة")
        WRONG_LATE = "wrong_late", _("تأخير غير صحيح")
        UNDESERVED_DEDUCTION = "undeserved_deduction", _("خصم غير مستحق")
        WRONG_ABSENCE = "wrong_absence", _("غياب مسجل بالخطأ")

    class Status(models.TextChoices):
        PENDING = "pending", _("قيد المراجعة")
        ACCEPTED = "accepted", _("مقبول")
        REJECTED = "rejected", _("مرفوض")

    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="objections")
    objection_type = models.CharField(_("نوع الاعتراض"), max_length=30, choices=Type.choices)
    date = models.DateField(_("التاريخ المتنازع عليه"), db_index=True)
    description = models.TextField(_("الوصف"))
    attachment = models.FileField(_("مرفق"), upload_to="objections/%Y/%m/", null=True, blank=True)
    status = models.CharField(_("الحالة"), max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    submitted_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_by = models.ForeignKey(U, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(_("ملاحظة المراجع"), blank=True)
    held_deductions = models.JSONField(default=list, blank=True)  # خصومات أُوقفت أثناء المراجعة
    correction = models.JSONField(default=dict, blank=True)       # ما تم تصحيحه عند القبول

    class Meta:
        verbose_name = _("اعتراض")
        verbose_name_plural = _("الاعتراضات")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.employee} — {self.get_objection_type_display()} {self.date}"
