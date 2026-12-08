from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import BaseModel


class ZKDevice(BaseModel):
    class Protocol(models.TextChoices):
        TCP_IP = "tcp_ip", "TCP/IP"
        ADMS = "adms", "ADMS"
        PUSH = "push", "Push"
        MOCK = "mock", _("محاكاة")

    name = models.CharField(_("الاسم"), max_length=100)
    serial_number = models.CharField(_("الرقم التسلسلي"), max_length=50, unique=True)
    device_model = models.CharField(_("الموديل"), max_length=50, blank=True)
    ip_address = models.GenericIPAddressField(_("عنوان IP"), null=True, blank=True)
    port = models.PositiveIntegerField(_("المنفذ"), default=4370)
    branch = models.ForeignKey("employees.Branch", on_delete=models.SET_NULL, null=True, blank=True, related_name="devices")
    location = models.CharField(_("الموقع"), max_length=150, blank=True)
    protocol = models.CharField(max_length=10, choices=Protocol.choices, default=Protocol.TCP_IP)
    is_active = models.BooleanField(default=True)
    is_online = models.BooleanField(default=False)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_online_at = models.DateTimeField(null=True, blank=True)
    sync_interval_minutes = models.PositiveIntegerField(default=5)
    timeout_seconds = models.PositiveIntegerField(default=30)
    password = models.CharField(_("كلمة مرور الجهاز"), max_length=50, blank=True)
    notes = models.TextField(blank=True)
    auto_sync_clock = models.BooleanField(_("مزامنة ساعة الجهاز مع السيرفر عند كل اتصال"), default=True)
    last_clock_sync_at = models.DateTimeField(null=True, blank=True)
    last_clock_drift_seconds = models.IntegerField(_("فرق ساعة الجهاز قبل الضبط (ثانية)"), null=True, blank=True)

    class Meta:
        verbose_name = _("جهاز بصمة")
        verbose_name_plural = _("أجهزة البصمة")

    def __str__(self):
        return f"{self.name} ({self.serial_number})"


class DeviceSyncLog(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "success", _("ناجحة")
        FAILED = "failed", _("فاشلة")
        PARTIAL = "partial", _("جزئية")

    class Trigger(models.TextChoices):
        SCHEDULED = "scheduled", _("مجدولة")
        MANUAL = "manual", _("يدوية")
        STARTUP = "startup", _("عند التشغيل")

    device = models.ForeignKey(ZKDevice, on_delete=models.CASCADE, related_name="sync_logs")
    sync_start = models.DateTimeField()
    sync_end = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices)
    records_fetched = models.PositiveIntegerField(default=0)
    records_new = models.PositiveIntegerField(default=0)
    records_duplicate = models.PositiveIntegerField(default=0)
    records_failed = models.PositiveIntegerField(default=0)
    records_matched = models.PositiveIntegerField(default=0)
    records_unmatched = models.PositiveIntegerField(default=0)
    is_full_read = models.BooleanField(default=False)
    error_message = models.TextField(blank=True)
    triggered_by = models.CharField(max_length=10, choices=Trigger.choices, default=Trigger.SCHEDULED)

    class Meta:
        verbose_name = _("سجل مزامنة")
        verbose_name_plural = _("سجلات المزامنة")
        ordering = ["-sync_start"]


class DeviceConnectionLog(models.Model):
    device = models.ForeignKey(ZKDevice, on_delete=models.CASCADE, related_name="connection_logs")
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    event_type = models.CharField(max_length=30)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = _("سجل اتصال")
        verbose_name_plural = _("سجلات الاتصال")
        ordering = ["-timestamp"]


class DeviceRecordFailure(models.Model):
    """سجل من الجهاز تعذّر حفظه كبصمة خام (بيانات تالفة/رقم مستخدم غير صالح) — يُحفظ بالسبب حتى لا يختفي أي سجل."""
    device = models.ForeignKey(ZKDevice, on_delete=models.CASCADE, related_name="record_failures")
    sync_log = models.ForeignKey(DeviceSyncLog, on_delete=models.SET_NULL, null=True, blank=True, related_name="failures")
    raw_data = models.JSONField(default=dict, blank=True)
    reason = models.CharField(_("السبب"), max_length=255)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("سجل جهاز فاشل")
        verbose_name_plural = _("سجلات الأجهزة الفاشلة")
        ordering = ["-created_at"]


class FingerprintTemplate(models.Model):
    """قالب بصمة إصبع (كما هو من قاعدة بيانات ZK أو الجهاز، مخزن base64 دون تعديل)."""
    employee = models.ForeignKey("employees.Employee", on_delete=models.CASCADE, related_name="fingerprint_templates")
    finger_index = models.PositiveSmallIntegerField(_("رقم الإصبع"))
    template = models.TextField(_("القالب (base64)"))
    version = models.CharField(_("إصدار الخوارزمية"), max_length=20, blank=True)
    source = models.CharField(_("المصدر"), max_length=30, default="zk_mdb")
    flag = models.SmallIntegerField(default=1)
    size_bytes = models.PositiveIntegerField(default=0)
    extra = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("قالب بصمة")
        verbose_name_plural = _("قوالب البصمات")
        constraints = [models.UniqueConstraint(fields=["employee", "finger_index"], name="uniq_fp_employee_finger")]

    def __str__(self):
        return f"{self.employee_id} / {self.finger_index}"
