from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AuditLog, CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "branch", "is_active")
    list_filter = ("role", "is_active", "branch")
    fieldsets = UserAdmin.fieldsets + (("بيانات النظام", {"fields": ("role", "branch", "department", "phone", "preferred_language", "last_login_ip")}),)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "user", "action", "model_name", "object_id", "ip_address")
    list_filter = ("action", "model_name")
    readonly_fields = [f.name for f in AuditLog._meta.fields]
