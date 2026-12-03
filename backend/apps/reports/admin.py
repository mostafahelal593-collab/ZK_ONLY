from django.contrib import admin

from .models import ReportTemplate


@admin.register(ReportTemplate)
class ReportTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "report_key", "default_format", "owner", "is_shared", "created_at")
    list_filter = ("report_key", "default_format", "is_shared")
