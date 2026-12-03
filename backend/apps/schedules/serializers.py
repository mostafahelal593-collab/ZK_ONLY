from rest_framework import serializers

from .models import (AttendanceCalculationResult, EmployeeShiftAssignment, MonthlyScheduleEntry, OvertimeMultiplier,
                     ShiftType)


class ShiftTypeSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name_ar", read_only=True, default="")
    is_overnight = serializers.BooleanField(read_only=True)
    duration_minutes = serializers.IntegerField(read_only=True)

    class Meta:
        model = ShiftType
        fields = ["id", "name", "shift_category", "start_time", "end_time", "grace_minutes", "off_weekdays",
                  "department", "department_name", "is_active", "is_overnight", "duration_minutes"]

    def validate_off_weekdays(self, v):
        parts = [x.strip() for x in (v or "").split(",") if x.strip()]
        if any(not p.isdigit() or int(p) > 6 for p in parts):
            raise serializers.ValidationError("أيام الراحة أرقام من 0 إلى 6 مفصولة بفواصل")
        return ",".join(parts)

    def validate_name(self, v):
        qs = ShiftType.objects.filter(name__iexact=v.strip())
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("يوجد شيفت بنفس الاسم")
        return v.strip()


class AssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    shift_name = serializers.CharField(source="shift_type.name", read_only=True)

    class Meta:
        model = EmployeeShiftAssignment
        fields = ["id", "employee", "employee_name", "employee_code", "shift_type", "shift_name",
                  "effective_from", "effective_to"]
        # التعيين فريد لكل موظف: الإنشاء على موظف لديه تعيين = تحديث (يُعالج في الـ view)
        extra_kwargs = {"employee": {"validators": []}}

    def validate(self, attrs):
        f, t = attrs.get("effective_from"), attrs.get("effective_to")
        if f and t and t < f:
            raise serializers.ValidationError({"effective_to": "تاريخ الانتهاء قبل تاريخ البداية"})
        return attrs


class MonthlyEntrySerializer(serializers.ModelSerializer):
    shift_name = serializers.CharField(source="shift_type.name", read_only=True, default="")

    class Meta:
        model = MonthlyScheduleEntry
        fields = ["id", "employee", "date", "shift_type", "shift_name", "leave_note"]


class MultiplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = OvertimeMultiplier
        fields = ["id", "name", "kind", "multiplier", "is_active"]

    def validate_multiplier(self, v):
        if v <= 0 or v > 10:
            raise serializers.ValidationError("المعامل بين 0 و 10")
        return v


class ResultSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    department_name = serializers.CharField(source="employee.department.name_ar", read_only=True, default="")

    class Meta:
        model = AttendanceCalculationResult
        fields = ["id", "employee", "employee_name", "employee_code", "department_name", "year", "month",
                  "total_scheduled_days", "total_present_days", "total_absent_days", "total_leave_days",
                  "total_overtime_minutes", "total_late_minutes", "total_early_departure_minutes",
                  "overtime_breakdown", "weighted_overtime_minutes", "missing_checkout_days",
                  "daily_details", "calculated_at"]


class ResultListSerializer(ResultSerializer):
    class Meta(ResultSerializer.Meta):
        fields = [f for f in ResultSerializer.Meta.fields if f != "daily_details"]
