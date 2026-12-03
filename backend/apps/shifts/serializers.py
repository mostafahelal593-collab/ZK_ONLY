from rest_framework import serializers

from apps.attendance.models import Holiday, Leave

from .models import ScheduleException, Shift, ShiftEligibility, WorkSchedule, WorkScheduleDay


class ShiftSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shift
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("created_by", "updated_by", "created_at", "updated_at")

    def validate_applicable_days(self, value):
        if any((not isinstance(d, int)) or d < 0 or d > 6 for d in value):
            raise serializers.ValidationError("أيام التطبيق يجب أن تكون أرقاماً من 0 إلى 6")
        return value

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start and end:
            if end <= start:
                attrs["is_overnight"] = True  # منطق الوردية الليلية: النهاية في اليوم التالي
            elif "is_overnight" not in attrs:
                attrs["is_overnight"] = False
        return attrs


class ShiftEligibilitySerializer(serializers.ModelSerializer):
    shift_name = serializers.CharField(source="shift.name_ar", read_only=True)
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)

    class Meta:
        model = ShiftEligibility
        fields = "__all__"

    def validate(self, attrs):
        f, t = attrs.get("effective_from"), attrs.get("effective_to")
        if f and t and t < f:
            raise serializers.ValidationError({"effective_to": "تاريخ النهاية قبل تاريخ البداية"})
        return attrs


class WorkScheduleDaySerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkScheduleDay
        fields = ("id", "day_of_week_or_date", "shift")


class WorkScheduleSerializer(serializers.ModelSerializer):
    days = WorkScheduleDaySerializer(many=True, required=False)

    class Meta:
        model = WorkSchedule
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("created_by", "updated_by", "created_at", "updated_at")

    def _save_days(self, schedule, days):
        if days is None:
            return
        schedule.days.all().delete()
        WorkScheduleDay.objects.bulk_create([WorkScheduleDay(schedule=schedule, **d) for d in days])

    def create(self, validated_data):
        days = validated_data.pop("days", None)
        obj = super().create(validated_data)
        self._save_days(obj, days)
        return obj

    def update(self, instance, validated_data):
        days = validated_data.pop("days", None)
        obj = super().update(instance, validated_data)
        self._save_days(obj, days)
        return obj


class ScheduleExceptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScheduleException
        fields = "__all__"
        read_only_fields = ("approved_by",)


class LeaveSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)

    class Meta:
        model = Leave
        fields = "__all__"
        read_only_fields = ("days_count", "status", "approved_by", "approved_at")

    def validate(self, attrs):
        s = attrs.get("start_date", getattr(self.instance, "start_date", None))
        e = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if s and e and e < s:
            raise serializers.ValidationError({"end_date": "تاريخ النهاية قبل تاريخ البداية"})
        return attrs


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = "__all__"
