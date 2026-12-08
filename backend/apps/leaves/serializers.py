from rest_framework import serializers

from .models import (WEEKDAYS_AR, AttendancePolicySettings, DailyAttendancePolicy, LeaveBalance, LeaveRequest,
                     LeaveType, PublicHoliday, ShiftOverride, WeeklyOff)


class PublicHolidaySerializer(serializers.ModelSerializer):
    holiday_type_display = serializers.CharField(source="get_holiday_type_display", read_only=True)

    class Meta:
        model = PublicHoliday
        fields = ["id", "name", "date", "is_recurring", "holiday_type", "holiday_type_display", "created_by", "created_at"]
        read_only_fields = ["created_by", "created_at"]


class WeeklyOffSerializer(serializers.ModelSerializer):
    weekday_display = serializers.SerializerMethodField()
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True, default=None)
    department_name = serializers.CharField(source="department.name_ar", read_only=True, default=None)

    class Meta:
        model = WeeklyOff
        fields = ["id", "employee", "employee_name", "department", "department_name", "weekday", "weekday_display"]
        validators = []

    def get_weekday_display(self, o):
        return WEEKDAYS_AR[o.weekday] if 0 <= o.weekday <= 6 else ""

    def validate(self, attrs):
        wd = attrs.get("weekday", getattr(self.instance, "weekday", None))
        if wd is None or not 0 <= wd <= 6:
            raise serializers.ValidationError({"weekday": ["اليوم يجب أن يكون من 0 (الأحد) إلى 6 (السبت)"]})
        emp = attrs.get("employee", getattr(self.instance, "employee", None))
        dept = attrs.get("department", getattr(self.instance, "department", None))
        if emp and dept:
            raise serializers.ValidationError({"department": ["اختر موظفاً أو قسماً — ليس الاثنين"]})
        dup = WeeklyOff.objects.filter(employee=emp, department=dept, weekday=wd)
        if self.instance:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise serializers.ValidationError({"weekday": ["هذا اليوم مسجل بالفعل لنفس النطاق"]})
        return attrs


class LeaveTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveType
        fields = ["id", "name", "max_days_per_year", "is_paid", "requires_approval", "deduct_from_balance", "is_active"]


class LeaveBalanceSerializer(serializers.ModelSerializer):
    remaining = serializers.DecimalField(max_digits=7, decimal_places=2, read_only=True)
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)

    class Meta:
        model = LeaveBalance
        fields = ["id", "employee", "employee_name", "employee_code", "leave_type", "leave_type_name", "year",
                  "allocated", "used", "pending", "remaining"]
        read_only_fields = ["used", "pending"]


class LeaveRequestSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    department_name = serializers.CharField(source="employee.department.name_ar", read_only=True, default=None)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    approved_by_name = serializers.CharField(source="approved_by.username", read_only=True, default=None)
    total_days = serializers.DecimalField(max_digits=6, decimal_places=2, required=False, allow_null=True)

    class Meta:
        model = LeaveRequest
        fields = ["id", "employee", "employee_name", "department_name", "leave_type", "leave_type_name", "start_date",
                  "end_date", "total_days", "reason", "status", "status_display", "approved_by", "approved_by_name",
                  "approved_at", "rejection_reason", "created_at"]
        read_only_fields = ["status", "approved_by", "approved_at", "rejection_reason", "created_at"]


class ShiftOverrideSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    new_shift_name = serializers.CharField(source="new_shift.name_ar", read_only=True)
    swapped_with_name = serializers.CharField(source="swapped_with.name_ar", read_only=True, default=None)
    date = serializers.DateField(required=False, write_only=True)
    start_date = serializers.DateField(required=False)
    end_date = serializers.DateField(required=False)

    class Meta:
        model = ShiftOverride
        fields = ["id", "employee", "employee_name", "date", "start_date", "end_date", "new_shift", "new_shift_name",
                  "reason", "approved_by", "swapped_with", "swapped_with_name", "mirror_of", "is_active", "created_at"]
        read_only_fields = ["approved_by", "mirror_of", "created_at"]

    def validate(self, attrs):
        d = attrs.pop("date", None)
        if d:
            attrs["start_date"] = attrs["end_date"] = d
        inst = self.instance
        s = attrs.get("start_date") or (inst.start_date if inst else None)
        e = attrs.get("end_date") or (inst.end_date if inst and not d else None)
        attrs["start_date"] = s
        if not s:
            raise serializers.ValidationError({"start_date": ["حدد اليوم (date) أو الفترة (start_date/end_date)"]})
        if not e:
            attrs["end_date"] = e = s
        if e < s:
            raise serializers.ValidationError({"end_date": ["تاريخ النهاية قبل البداية"]})
        if not (attrs.get("reason", inst.reason if inst else "") or "").strip():
            raise serializers.ValidationError({"reason": ["السبب مطلوب"]})
        if attrs.get("swapped_with") and attrs["swapped_with"] == attrs.get("employee"):
            raise serializers.ValidationError({"swapped_with": ["لا يمكن التبديل مع نفس الموظف"]})
        return attrs


class DailyAttendancePolicySerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)

    class Meta:
        model = DailyAttendancePolicy
        fields = "__all__"


class PolicySettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendancePolicySettings
        fields = ["multi_device_merge_seconds", "snapshot_hour", "snapshot_minute", "rest_day_overtime_kind",
                  "deduct_only_confirmed_shift", "updated_at"]
        read_only_fields = ["updated_at"]

    def validate(self, attrs):
        if attrs.get("snapshot_hour", 0) > 23 or attrs.get("snapshot_minute", 0) > 59:
            raise serializers.ValidationError({"snapshot_hour": ["وقت غير صالح"]})
        if "rest_day_overtime_kind" in attrs and attrs["rest_day_overtime_kind"] not in ("regular", "night", "friday", "other"):
            raise serializers.ValidationError({"rest_day_overtime_kind": ["نوع معامل غير معروف"]})
        if "multi_device_merge_seconds" in attrs and attrs["multi_device_merge_seconds"] > 3600:
            raise serializers.ValidationError({"multi_device_merge_seconds": ["الحد الأقصى 3600 ثانية"]})
        return attrs
