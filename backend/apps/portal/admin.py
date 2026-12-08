from django.contrib import admin

from .models import Objection


@admin.register(Objection)
class ObjectionAdmin(admin.ModelAdmin):
    list_display = ["employee", "objection_type", "date", "status", "reviewed_by"]
    list_filter = ["status", "objection_type"]
