from django.contrib import admin

from .models import DeductionPolicy, DeductionResult


@admin.register(DeductionPolicy)
class DeductionPolicyAdmin(admin.ModelAdmin):
    list_display = ("name", "deduction_method", "grace_minutes", "multiplier", "is_active")


@admin.register(DeductionResult)
class DeductionResultAdmin(admin.ModelAdmin):
    list_display = ("employee", "date", "violation_type", "multiplied_minutes", "deduction_amount", "status", "is_locked")
    list_filter = ("status", "violation_type", "is_locked")
    readonly_fields = [f.name for f in DeductionResult._meta.fields]
