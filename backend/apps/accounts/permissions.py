"""صلاحيات حسب الدور. مدير النظام يملك كل الصلاحيات دائماً."""
from rest_framework.permissions import SAFE_METHODS, BasePermission


class RolePermission(BasePermission):
    allowed_roles = ()
    message = "ليس لديك صلاحية لتنفيذ هذا الإجراء"

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and u.is_active):
            return False
        return u.is_superuser or u.role == "super_admin" or u.role in self.allowed_roles


class IsSuperAdmin(RolePermission):
    allowed_roles = ("super_admin",)


class IsHRManager(RolePermission):
    allowed_roles = ("hr_manager",)


class IsHREmployee(RolePermission):
    allowed_roles = ("hr_manager", "hr_employee")


class IsBranchManager(RolePermission):
    allowed_roles = ("branch_manager",)


class IsDeptManager(RolePermission):
    allowed_roles = ("dept_manager",)


class IsITAdmin(RolePermission):
    allowed_roles = ("it_admin",)


class IsDeductionApprover(RolePermission):
    allowed_roles = ("deduction_approver", "hr_manager")


class IsAdminOrReadOnly(RolePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return super().has_permission(request, view)


class IsSelfOrAdmin(BasePermission):
    def has_object_permission(self, request, view, obj):
        u = request.user
        return obj == u or u.is_superuser or u.role in ("super_admin", "hr_manager")
