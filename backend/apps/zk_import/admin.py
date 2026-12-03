from django.contrib import admin

from .models import ImportJob


@admin.register(ImportJob)
class ImportJobAdmin(admin.ModelAdmin):
    list_display = ("id", "original_name", "status", "progress", "created_by", "created_at", "finished_at")
    list_filter = ("status",)
    readonly_fields = [f.name for f in ImportJob._meta.fields]
