from django.contrib import admin

from .models import AdvanceInstallment, EmployeeAdvance, MonthlyPayroll, MonthlySalaryItem, PayrollSettings, SalaryStructure


class ItemInline(admin.TabularInline):
    model = MonthlySalaryItem
    extra = 0


@admin.register(MonthlyPayroll)
class MonthlyPayrollAdmin(admin.ModelAdmin):
    list_display = ["employee", "year", "month", "gross_salary", "total_deductions", "net_salary", "status", "is_locked"]
    list_filter = ["status", "is_locked", "year", "month"]
    inlines = [ItemInline]


admin.site.register([PayrollSettings, SalaryStructure, EmployeeAdvance, AdvanceInstallment])
