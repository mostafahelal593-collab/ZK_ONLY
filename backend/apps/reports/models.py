from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel


class ReportTemplate(TimestampedModel):
    """إعدادات تقرير محفوظة (نوع التقرير + الفلاتر) لإعادة استخدامها أو جدولتها."""
    class Format(models.TextChoices):
        EXCEL = "excel", "Excel"
        PDF = "pdf", "PDF"

    name = models.CharField(_("اسم القالب"), max_length=150)
    report_key = models.CharField(_("نوع التقرير"), max_length=50, db_index=True)
    filters = models.JSONField(_("الفلاتر"), default=dict, blank=True)
    default_format = models.CharField(_("صيغة التصدير الافتراضية"), max_length=10, choices=Format.choices, default=Format.EXCEL)
    is_shared = models.BooleanField(_("مشترك مع الجميع"), default=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="report_templates")

    class Meta:
        verbose_name = _("قالب تقرير")
        verbose_name_plural = _("قوالب التقارير")
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.report_key})"
