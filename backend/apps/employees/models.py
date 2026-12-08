from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import BaseModel, TimestampedModel


class Company(BaseModel):
    """B8: جاهزية تعدد الشركات لاحقاً — كل فرع يتبع شركة (اختياري الآن)."""
    name = models.CharField(_("اسم الشركة"), max_length=200)
    code = models.CharField(_("الكود"), max_length=20, unique=True)
    tax_number = models.CharField(_("الرقم الضريبي"), max_length=50, blank=True)
    is_active = models.BooleanField(_("نشط"), default=True)

    class Meta:
        verbose_name = _("شركة")
        verbose_name_plural = _("الشركات")
        ordering = ["code"]

    def __str__(self):
        return self.name


class Branch(BaseModel):
    name_ar = models.CharField(_("الاسم بالعربية"), max_length=150)
    name_en = models.CharField(_("الاسم بالإنجليزية"), max_length=150, blank=True)
    code = models.CharField(_("الكود"), max_length=20, unique=True)
    address = models.TextField(_("العنوان"), blank=True)
    phone = models.CharField(_("الهاتف"), max_length=20, blank=True)
    is_active = models.BooleanField(_("نشط"), default=True)
    manager = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="managed_branches")
    company = models.ForeignKey(Company, verbose_name=_("الشركة"), on_delete=models.PROTECT, null=True, blank=True,
                                related_name="branches")
    default_deduction_policy = models.ForeignKey("deductions.DeductionPolicy", verbose_name=_("سياسة الخصم الافتراضية"),
                                                 on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    default_shift = models.ForeignKey("shifts.Shift", verbose_name=_("الوردية الافتراضية"), on_delete=models.SET_NULL,
                                      null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("فرع")
        verbose_name_plural = _("الفروع")
        ordering = ["code"]

    def __str__(self):
        return self.name_ar


class Department(BaseModel):
    name_ar = models.CharField(_("الاسم بالعربية"), max_length=150)
    name_en = models.CharField(_("الاسم بالإنجليزية"), max_length=150, blank=True)
    code = models.CharField(_("الكود"), max_length=20, unique=True)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="departments")
    parent_dept = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="sub_departments")
    manager = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="managed_departments")
    is_active = models.BooleanField(_("نشط"), default=True)

    class Meta:
        verbose_name = _("قسم")
        verbose_name_plural = _("الأقسام")
        ordering = ["code"]

    def __str__(self):
        return self.name_ar


class Position(BaseModel):
    name_ar = models.CharField(_("الاسم بالعربية"), max_length=150)
    name_en = models.CharField(_("الاسم بالإنجليزية"), max_length=150, blank=True)
    code = models.CharField(_("الكود"), max_length=20, unique=True)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="positions")
    is_active = models.BooleanField(_("نشط"), default=True)

    class Meta:
        verbose_name = _("وظيفة")
        verbose_name_plural = _("الوظائف")

    def __str__(self):
        return self.name_ar


class WorkGroup(BaseModel):
    name_ar = models.CharField(_("الاسم بالعربية"), max_length=150)
    name_en = models.CharField(_("الاسم بالإنجليزية"), max_length=150, blank=True)
    code = models.CharField(_("الكود"), max_length=20, unique=True)
    description = models.TextField(_("الوصف"), blank=True)
    is_active = models.BooleanField(_("نشط"), default=True)

    class Meta:
        verbose_name = _("مجموعة عمل")
        verbose_name_plural = _("مجموعات العمل")

    def __str__(self):
        return self.name_ar


class Employee(BaseModel):
    class Status(models.TextChoices):
        ACTIVE = "active", _("نشط")
        INACTIVE = "inactive", _("غير نشط")
        SUSPENDED = "suspended", _("موقوف")
        TERMINATED = "terminated", _("منتهي الخدمة")
        ON_LEAVE = "on_leave", _("في إجازة")

    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", _("دوام كامل")
        PART_TIME = "part_time", _("دوام جزئي")
        CONTRACT = "contract", _("عقد")

    class Gender(models.TextChoices):
        MALE = "M", _("ذكر")
        FEMALE = "F", _("أنثى")

    employee_id = models.CharField(_("رقم الموظف"), max_length=20, unique=True, editable=False)
    national_id = models.CharField(_("الرقم القومي"), max_length=20, blank=True, db_index=True)
    name_ar = models.CharField(_("الاسم بالعربية"), max_length=200)
    name_en = models.CharField(_("الاسم بالإنجليزية"), max_length=200, blank=True)
    device_user_id = models.IntegerField(_("رقم المستخدم على جهاز البصمة"), null=True, blank=True, unique=True)
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="employees")
    position = models.ForeignKey(Position, on_delete=models.SET_NULL, null=True, blank=True, related_name="employees")
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="employees")
    work_group = models.ForeignKey(WorkGroup, on_delete=models.SET_NULL, null=True, blank=True, related_name="employees")
    employment_status = models.CharField(_("الحالة الوظيفية"), max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    employment_type = models.CharField(_("نوع التوظيف"), max_length=20, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME)
    gender = models.CharField(_("النوع"), max_length=1, choices=Gender.choices, blank=True)
    birth_date = models.DateField(_("تاريخ الميلاد"), null=True, blank=True)
    card_number = models.CharField(_("رقم الكارت"), max_length=50, blank=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, verbose_name=_("حساب المستخدم"), on_delete=models.SET_NULL,
                                null=True, blank=True, related_name="employee_profile")
    monthly_salary = models.DecimalField(_("الراتب الشهري"), max_digits=12, decimal_places=2, null=True, blank=True,
                                         help_text=_("يُستخدم فقط لطريقة الخصم «نسبة من الراتب»"))
    joining_date = models.DateField(_("تاريخ التعيين"), null=True, blank=True)
    termination_date = models.DateField(_("تاريخ انتهاء الخدمة"), null=True, blank=True)
    phone = models.CharField(_("الهاتف"), max_length=20, blank=True)
    email = models.EmailField(_("البريد الإلكتروني"), blank=True)
    whatsapp_number = models.CharField(_("رقم واتساب"), max_length=20, blank=True)
    manager = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="subordinates")
    emergency_contact_name = models.CharField(_("اسم جهة الطوارئ"), max_length=150, blank=True)
    emergency_contact_phone = models.CharField(_("هاتف الطوارئ"), max_length=20, blank=True)
    is_active = models.BooleanField(_("نشط"), default=True)
    notes = models.TextField(_("ملاحظات"), blank=True)

    class Meta:
        verbose_name = _("موظف")
        verbose_name_plural = _("الموظفون")
        ordering = ["employee_id"]

    def __str__(self):
        return f"{self.employee_id} - {self.name_ar}"

    # ===== فترة الاختبار / الأهلية =====
    @property
    def probation_end_date(self):
        """نهاية فترة الاختبار = تاريخ التعيين + PROBATION_PERIOD_DAYS (افتراضي 90 يوماً)."""
        if not self.joining_date:
            return None
        from datetime import timedelta
        days = getattr(settings, "PROBATION_PERIOD_DAYS", 90)
        return self.joining_date + timedelta(days=days)

    def is_on_probation(self, on_date=None):
        from django.utils import timezone
        end = self.probation_end_date
        on_date = on_date or timezone.localdate()
        return bool(end and self.joining_date <= on_date < end)

    def is_eligible(self, on_date=None):
        """مؤهل للمزايا (الإجازات السنوية وغيرها) بعد انتهاء فترة الاختبار وطالما الموظف نشط."""
        from django.utils import timezone
        on_date = on_date or timezone.localdate()
        end = self.probation_end_date
        return bool(self.is_active and self.employment_status == self.Status.ACTIVE and end and on_date >= end)

    def save(self, *args, **kwargs):
        if not self.employee_id:
            from apps.core.utils import generate_employee_id

            self.employee_id = generate_employee_id()
        super().save(*args, **kwargs)


class EmployeeTransfer(TimestampedModel):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="transfers")
    from_branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    to_branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    from_department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    to_department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    transfer_date = models.DateField(_("تاريخ النقل"))
    reason = models.TextField(_("السبب"), blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Meta:
        verbose_name = _("نقل موظف")
        verbose_name_plural = _("عمليات نقل الموظفين")
        ordering = ["-transfer_date"]


class EmployeeStatusHistory(TimestampedModel):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="status_history")
    old_status = models.CharField(max_length=20, choices=Employee.Status.choices, blank=True)
    new_status = models.CharField(max_length=20, choices=Employee.Status.choices)
    change_date = models.DateField(_("تاريخ التغيير"))
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    reason = models.TextField(_("السبب"), blank=True)

    class Meta:
        verbose_name = _("تغيير حالة")
        verbose_name_plural = _("تاريخ تغييرات الحالة")
        ordering = ["-change_date"]
