"""النماذج الأساسية المجردة المشتركة بين جميع التطبيقات."""
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class TimestampedModel(models.Model):
    """يضيف تاريخ الإنشاء وتاريخ آخر تعديل."""

    created_at = models.DateTimeField(_("تاريخ الإنشاء"), auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(_("تاريخ التعديل"), auto_now=True)

    class Meta:
        abstract = True


class ActiveManager(models.Manager):
    """مدير يستبعد السجلات المحذوفة حذفاً ناعماً."""

    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class SoftDeleteModel(models.Model):
    """حذف ناعم: لا تُحذف السجلات فعلياً من قاعدة البيانات."""

    is_deleted = models.BooleanField(_("محذوف"), default=False, db_index=True)
    deleted_at = models.DateTimeField(_("تاريخ الحذف"), null=True, blank=True)

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def delete(self, using=None, keep_parents=False, hard=False):
        if hard:
            return super().delete(using=using, keep_parents=keep_parents)
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at"])
        return (1, {self._meta.label: 1})

    def restore(self):
        self.is_deleted = False
        self.deleted_at = None
        self.save(update_fields=["is_deleted", "deleted_at"])


class AuditedModel(models.Model):
    """يسجل المستخدم الذي أنشأ السجل والمستخدم الذي عدّله آخر مرة."""

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("أنشئ بواسطة"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_created",
        editable=False,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("عُدّل بواسطة"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_updated",
        editable=False,
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        from apps.core.threadlocal import get_current_user

        user = get_current_user()
        if user is not None and getattr(user, "is_authenticated", False):
            if not self.pk and not self.created_by_id:
                self.created_by = user
            self.updated_by = user
        super().save(*args, **kwargs)


class BaseModel(TimestampedModel, SoftDeleteModel, AuditedModel):
    """النموذج الأساسي الكامل: طوابع زمنية + حذف ناعم + تتبع المستخدم."""

    class Meta:
        abstract = True
