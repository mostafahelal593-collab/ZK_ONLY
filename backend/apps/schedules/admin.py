from django.contrib import admin

from .models import (AttendanceCalculationResult, EmployeeShiftAssignment, MonthlyScheduleEntry, OvertimeMultiplier,
                     ShiftType)


@admin.register(ShiftType)
class ShiftTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "shift_category", "start_time", "end_time", "grace_minutes", "department", "is_active")
    list_filter = ("shift_category", "is_active")
    search_fields = ("name",)


@admin.register(EmployeeShiftAssignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("employee", "shift_type", "effective_from", "effective_to")
    search_fields = ("employee__name_ar", "employee__employee_id")
    raw_id_fields = ("employee",)


@admin.register(MonthlyScheduleEntry)
class MonthlyScheduleEntryAdmin(admin.ModelAdmin):
    list_display = ("employee", "date", "shift_type", "leave_note")
    list_filter = ("shift_type",)
    date_hierarchy = "date"
    search_fields = ("employee__name_ar", "employee__employee_id")
    raw_id_fields = ("employee",)


@admin.register(OvertimeMultiplier)
class OvertimeMultiplierAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "multiplier", "is_active")


@admin.register(AttendanceCalculationResult)
class ResultAdmin(admin.ModelAdmin):
    list_display = ("employee", "year", "month", "total_present_days", "total_absent_days", "total_late_minutes",
                    "total_overtime_minutes", "calculated_at")
    list_filter = ("year", "month")
    raw_id_fields = ("employee",)
    readonly_fields = ("daily_details", "overtime_breakdown")
