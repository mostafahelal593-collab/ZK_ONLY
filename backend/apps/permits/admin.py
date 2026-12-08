from django.contrib import admin

from .models import ApprovalSettings, MonthlyPermissionBalance, PermissionRequest, PermissionSettings

admin.site.register([ApprovalSettings, MonthlyPermissionBalance, PermissionSettings])


@admin.register(PermissionRequest)
class PermissionRequestAdmin(admin.ModelAdmin):
    list_display = ("employee", "permission_type", "date", "duration_minutes", "status", "current_level")
    list_filter = ("status", "permission_type")
