"""نماذج المستخدمين وسجل المراجعة."""
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class CustomUser(AbstractUser):
    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", _("مدير النظام")
        HR_MANAGER = "hr_manager", _("مدير الموارد البشرية")
        HR_EMPLOYEE = "hr_employee", _("موظف الموارد البشرية")
        BRANCH_MANAGER = "branch_manager", _("مدير فرع")
        DEPT_MANAGER = "dept_manager", _("مدير قسم")
        IT_ADMIN = "it_admin", _("مسؤول تقنية المعلومات")
        DEDUCTION_APPROVER = "deduction_approver", _("معتمد الخصومات")

    class Language(models.TextChoices):
        AR = "ar", _("العربية")
        EN = "en", _("English")

    role = models.CharField(_("الدور"), max_length=30, choices=Role.choices, default=Role.HR_EMPLOYEE, db_index=True)
    branch = models.ForeignKey("employees.Branch", verbose_name=_("الفرع"), on_delete=models.SET_NULL, null=True, blank=True, related_name="users")
    department = models.ForeignKey("employees.Department", verbose_name=_("القسم"), on_delete=models.SET_NULL, null=True, blank=True, related_name="users")
    phone = models.CharField(_("الهاتف"), max_length=20, blank=True)
    is_active = models.BooleanField(_("نشط"), default=True)
    preferred_language = models.CharField(_("اللغة المفضلة"), max_length=2, choices=Language.choices, default=Language.AR)
    last_login_ip = models.GenericIPAddressField(_("آخر IP دخول"), null=True, blank=True)

    class Meta:
        verbose_name = _("مستخدم")
        verbose_name_plural = _("المستخدمون")
        ordering = ["username"]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def is_super_admin(self):
        return self.is_superuser or self.role == self.Role.SUPER_ADMIN


class AuditLog(models.Model):
    user = models.ForeignKey("accounts.CustomUser", verbose_name=_("المستخدم"), on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs")
    action = models.CharField(_("الإجراء"), max_length=50, db_index=True)
    model_name = models.CharField(_("النموذج"), max_length=100, db_index=True)
    object_id = models.BigIntegerField(_("معرّف السجل"), null=True, blank=True)
    previous_data = models.JSONField(_("البيانات السابقة"), null=True, blank=True)
    new_data = models.JSONField(_("البيانات الجديدة"), null=True, blank=True)
    ip_address = models.GenericIPAddressField(_("عنوان IP"), null=True, blank=True)
    timestamp = models.DateTimeField(_("التوقيت"), auto_now_add=True, db_index=True)
    description = models.TextField(_("الوصف"), blank=True)

    class Meta:
        verbose_name = _("سجل مراجعة")
        verbose_name_plural = _("سجلات المراجعة")
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.action} {self.model_name} #{self.object_id}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("سجلات المراجعة غير قابلة للتعديل")
        super().save(*args, **kwargs)
