"""صلاحيات رؤساء الأقسام: كل رئيس قسم يرى ويعدّل موظفي قسمه (والأقسام الفرعية) فقط."""
from rest_framework.permissions import SAFE_METHODS, BasePermission

DEPT_HEADS_GROUP = "رؤساء الأقسام"
FULL_ACCESS_ROLES = ("super_admin", "hr_manager", "hr_employee")


def ensure_dept_heads_group(**kwargs):
    from django.contrib.auth.models import Group
    Group.objects.get_or_create(name=DEPT_HEADS_GROUP)


def has_full_access(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_superuser or user.role in FULL_ACCESS_ROLES))


def is_dept_head(user) -> bool:
    if not (user and user.is_authenticated):
        return False
    return user.role == "dept_manager" or user.groups.filter(name=DEPT_HEADS_GROUP).exists()


def managed_department_ids(user) -> set:
    """القسم المرتبط بالمستخدم + الأقسام التي هو مديرها + كل الأقسام الفرعية تحتها."""
    from apps.employees.models import Department, Employee
    roots = set(Department.objects.filter(manager=user).values_list("id", flat=True))
    if getattr(user, "department_id", None):
        roots.add(user.department_id)
    # ربط الموظف بحساب المستخدم (Employee.user): رئيس القسم يدير قسمه كموظف
    prof = Employee.objects.filter(user=user, is_deleted=False).values_list("department_id", flat=True).first()
    if prof:
        roots.add(prof)
    result, frontier = set(roots), set(roots)
    while frontier:
        children = set(Department.objects.filter(parent_dept_id__in=frontier).values_list("id", flat=True)) - result
        result |= children
        frontier = children
    return result


def scoped_employees(user):
    """الموظفون المسموح للمستخدم برؤيتهم/تعديل جداولهم."""
    from apps.employees.models import Employee
    qs = Employee.objects.filter(is_deleted=False)
    if has_full_access(user):
        return qs
    if is_dept_head(user):
        return qs.filter(department_id__in=managed_department_ids(user))
    return qs.none()


class CanManageSchedules(BasePermission):
    """أدمن/موارد بشرية: كل شيء. رئيس القسم: جداول ونتائج قسمه فقط."""
    message = "ليس لديك صلاحية على الجداول الشهرية"

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active and (has_full_access(u) or is_dept_head(u)))


class IsScheduleAdminOrReadOnly(BasePermission):
    """القراءة لكل من له صلاحية الجداول، والتعديل للأدمن/الموارد البشرية فقط (الشيفتات والمعاملات)."""
    message = "تعديل الشيفتات والمعاملات للمسؤولين فقط"

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and u.is_active):
            return False
        if request.method in SAFE_METHODS:
            return has_full_access(u) or is_dept_head(u)
        return u.is_superuser or u.role in ("super_admin", "hr_manager")
