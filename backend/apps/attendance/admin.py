from django.contrib import admin

from .models import (AttendanceRawLog, AttendanceTransaction, AttendanceViolation, DeductionRequest,
                     DeductionRule, Holiday, Leave)


@admin.register(DeductionRule)
class DeductionRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "rule_type", "threshold_minutes", "deduction_type", "deduction_value",
                    "grace_period_minutes", "requires_approval", "is_active")
    list_filter = ("rule_type", "deduction_type", "is_active", "requires_approval")
    search_fields = ("name",)
    filter_horizontal = ("branches",)
    readonly_fields = ("created_by", "created_at")

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(AttendanceTransaction)
class AttendanceTransactionAdmin(admin.ModelAdmin):
    list_display = ("employee", "date", "shift", "status", "shift_match_confidence", "requires_review", "is_manually_reviewed")
    list_filter = ("status", "requires_review", "is_manually_reviewed", "date")
    search_fields = ("employee__name_ar", "employee__employee_id")


@admin.register(AttendanceRawLog)
class AttendanceRawLogAdmin(admin.ModelAdmin):
    list_display = ("device", "device_user_id", "employee", "timestamp", "punch_type", "sync_batch_id")
    list_filter = ("device", "punch_type")


admin.site.register(AttendanceViolation)
admin.site.register(DeductionRequest)
admin.site.register(Leave)
admin.site.register(Holiday)
