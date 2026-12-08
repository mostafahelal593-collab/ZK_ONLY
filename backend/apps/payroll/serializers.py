from decimal import Decimal

from rest_framework import serializers

from .engine import advance_schedule
from .models import EmployeeAdvance, MonthlyPayroll, MonthlySalaryItem, PayrollSettings, SalaryStructure


class PayrollSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayrollSettings
        fields = ["id", "month_days_divisor", "default_daily_hours", "deduct_unpaid_leave", "include_overtime", "updated_at"]


class SalaryStructureSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    department_name = serializers.CharField(source="employee.department.name_ar", read_only=True, default="")
    total_allowances = serializers.SerializerMethodField()
    hour_value = serializers.SerializerMethodField()

    class Meta:
        model = SalaryStructure
        fields = ["id", "employee", "employee_name", "employee_code", "department_name", "basic_salary", "housing_allowance",
                  "transport_allowance", "meal_allowance", "other_allowances", "daily_hours", "effective_from", "branch",
                  "total_allowances", "hour_value", "created_at", "updated_at"]

    def get_total_allowances(self, o):
        return str(sum((v for _, v in o.allowances()), Decimal("0")))

    def get_hour_value(self, o):
        return str(o.hour_value().quantize(Decimal("0.01")))

    def validate_other_allowances(self, v):
        if not isinstance(v, list) or any(not isinstance(a, dict) or "name" not in a or "amount" not in a for a in v):
            raise serializers.ValidationError('الصيغة: [{"name": "...", "amount": 0}]')
        return v


class SalaryItemSerializer(serializers.ModelSerializer):
    item_type_display = serializers.CharField(source="get_item_type_display", read_only=True)
    is_earning = serializers.BooleanField(read_only=True)
    created_by_name = serializers.CharField(source="created_by.username", read_only=True, default="")

    class Meta:
        model = MonthlySalaryItem
        fields = ["id", "item_type", "item_type_display", "description", "amount", "is_auto", "is_earning", "reference_id",
                  "is_locked", "created_by_name", "created_at"]


class PayrollListSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    department_name = serializers.CharField(source="employee.department.name_ar", read_only=True, default="")
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = MonthlyPayroll
        fields = ["id", "employee", "employee_name", "employee_code", "department_name", "year", "month", "basic_salary",
                  "total_allowances", "gross_salary", "total_deductions", "net_salary", "overtime_hours", "overtime_value",
                  "status", "status_display", "is_locked", "calculated_at", "approved_at"]


class PayrollDetailSerializer(PayrollListSerializer):
    items = SalaryItemSerializer(many=True, read_only=True)
    approved_by_name = serializers.SerializerMethodField()
    locked_by_name = serializers.CharField(source="locked_by.username", read_only=True, default="")
    branch_name = serializers.CharField(source="employee.branch.name_ar", read_only=True, default="")
    position_name = serializers.CharField(source="employee.position.name_ar", read_only=True, default="")

    class Meta(PayrollListSerializer.Meta):
        fields = PayrollListSerializer.Meta.fields + ["items", "calculation_details", "approved_by_name", "locked_at",
                                                      "locked_by_name", "branch_name", "position_name"]

    def get_approved_by_name(self, o):
        u = o.approved_by
        return (u.get_full_name() or u.username) if u else ""


class ManualItemSerializer(serializers.Serializer):
    item_type = serializers.ChoiceField(choices=[t for t, _ in MonthlySalaryItem.TYPES])
    description = serializers.CharField(max_length=255, required=False, allow_blank=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)


class AdvanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    department_name = serializers.CharField(source="employee.department.name_ar", read_only=True, default="")
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    paid_amount = serializers.SerializerMethodField()
    remaining_installments = serializers.SerializerMethodField()
    schedule = serializers.SerializerMethodField()

    class Meta:
        model = EmployeeAdvance
        fields = ["id", "employee", "employee_name", "department_name", "amount", "date", "reason", "installment_months",
                  "monthly_installment", "remaining_amount", "start_year", "start_month", "status", "status_display",
                  "paid_amount", "remaining_installments", "schedule", "created_at"]
        read_only_fields = ["monthly_installment", "remaining_amount", "status"]

    def get_paid_amount(self, o):
        return str(Decimal(o.amount) - Decimal(o.remaining_amount))

    def get_remaining_installments(self, o):
        if not o.monthly_installment or o.remaining_amount <= 0:
            return 0
        n, r = 0, Decimal(o.remaining_amount)
        while r > 0:
            r -= Decimal(o.monthly_installment)
            n += 1
        return n

    def get_schedule(self, o):
        return advance_schedule(o)

    def validate(self, a):
        if a.get("amount") is not None and a["amount"] <= 0:
            raise serializers.ValidationError({"amount": "المبلغ يجب أن يكون أكبر من صفر"})
        if a.get("installment_months") is not None and a["installment_months"] < 1:
            raise serializers.ValidationError({"installment_months": "عدد الأشهر 1 على الأقل"})
        if a.get("start_month") is not None and not 1 <= a["start_month"] <= 12:
            raise serializers.ValidationError({"start_month": "شهر غير صحيح"})
        return a
