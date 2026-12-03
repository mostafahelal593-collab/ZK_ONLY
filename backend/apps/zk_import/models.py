from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


def _empty_counters():
    return {}


class ImportJob(models.Model):
    """عملية استيراد قاعدة بيانات ZK (Att2000 / ZKTime) - قابلة للتكرار دون تكرار البيانات."""

    class Status(models.TextChoices):
        PENDING = "pending", _("في الانتظار")
        PREVIEWING = "previewing", _("جاري المعاينة")
        READY = "ready", _("جاهز للاستيراد")
        RUNNING = "running", _("جاري الاستيراد")
        COMPLETED = "completed", _("مكتمل")
        FAILED = "failed", _("فشل")

    file = models.FileField(_("الملف"), upload_to="zk_imports/%Y/%m/", max_length=500, blank=True)
    source_path = models.CharField(_("مسار ملف على الخادم"), max_length=500, blank=True)
    original_name = models.CharField(max_length=255, blank=True)
    file_size = models.BigIntegerField(default=0)
    mdb_path = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    options = models.JSONField(default=dict, blank=True)
    preview = models.JSONField(default=dict, blank=True)
    counters = models.JSONField(default=_empty_counters, blank=True)
    errors = models.JSONField(default=list, blank=True)
    log = models.JSONField(default=list, blank=True)
    progress = models.PositiveSmallIntegerField(default=0)
    current_step = models.CharField(max_length=100, blank=True)
    task_id = models.CharField(max_length=64, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="zk_import_jobs")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("عملية استيراد ZK")
        verbose_name_plural = _("عمليات استيراد ZK")
        ordering = ["-created_at"]

    def __str__(self):
        return f"#{self.pk} {self.original_name} ({self.status})"

    @property
    def source_file_path(self) -> str:
        if self.file:
            return self.file.path
        return self.source_path

    @property
    def work_dir(self) -> str:
        return str(settings.MEDIA_ROOT / "zk_imports" / "work" / str(self.pk))

    @property
    def duration_seconds(self):
        if self.started_at and self.finished_at:
            return round((self.finished_at - self.started_at).total_seconds(), 1)
        return None
