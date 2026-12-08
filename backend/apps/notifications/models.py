from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import TimestampedModel


class NotificationTemplate(TimestampedModel):
    name = models.CharField(max_length=100, unique=True)
    template_type = models.CharField(max_length=50, db_index=True)
    message_ar = models.TextField()
    message_en = models.TextField(blank=True)
    variables = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = _("قالب إشعار")
        verbose_name_plural = _("قوالب الإشعارات")

    def __str__(self):
        return self.name


class NotificationSetting(TimestampedModel):
    notification_type = models.CharField(max_length=50, unique=True)
    is_enabled = models.BooleanField(default=True)
    send_time = models.TimeField(null=True, blank=True)
    frequency = models.CharField(max_length=20, default="immediate")
    recipients = models.JSONField(default=list, blank=True)

    class Meta:
        verbose_name = _("إعداد إشعار")
        verbose_name_plural = _("إعدادات الإشعارات")


class NotificationHistory(models.Model):
    class Channel(models.TextChoices):
        WHATSAPP = "whatsapp", "WhatsApp"
        EMAIL = "email", _("بريد")
        IN_APP = "in_app", _("داخل النظام")

    recipient_employee = models.ForeignKey("employees.Employee", on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications")
    recipient_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications")
    template = models.ForeignKey(NotificationTemplate, on_delete=models.SET_NULL, null=True, blank=True)
    channel = models.CharField(max_length=20, choices=Channel.choices)
    message_sent = models.TextField()
    status = models.CharField(max_length=20, default="pending", db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        verbose_name = _("سجل إشعار")
        verbose_name_plural = _("سجل الإشعارات")
        ordering = ["-id"]
