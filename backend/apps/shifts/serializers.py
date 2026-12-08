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

    REQUIRED_MSG = "هذا الحقل مطلوب"

    def _val(self, attrs, key):
        return attrs[key] if key in attrs else getattr(self.instance, key, None)

    def validate(self, attrs):
        shift_type = self._val(attrs, "shift_type") or Shift.ShiftType.MORNING
        flexible = shift_type == Shift.ShiftType.FLEXIBLE or bool(attrs.get("is_flexible") and "shift_type" not in attrs
                                                                    and self.instance is None)
        errors = {}
        if flexible:
            attrs["shift_type"], attrs["is_flexible"] = Shift.ShiftType.FLEXIBLE, True
            ws, we, mh = self._val(attrs, "window_start"), self._val(attrs, "window_end"), self._val(attrs, "min_hours")
            for key, v in (("window_start", ws), ("window_end", we), ("min_hours", mh)):
                if v in (None, ""):
                    errors[key] = [self.REQUIRED_MSG]
            if ws and we and ws == we:
                errors["window_end"] = ["نهاية نافذة الدخول يجب أن تختلف عن بدايتها"]
            if mh is not None and not (0 < float(mh) <= 24):
                errors["min_hours"] = ["الحد الأدنى للساعات بين 0 و 24"]
            if errors:
                raise serializers.ValidationError(errors)
            # الوردية المرنة ليس لها بداية/نهاية ثابتة
            attrs["start_time"] = attrs["end_time"] = None
            attrs["is_overnight"] = False
            attrs["required_work_hours"] = mh
            attrs["min_work_hours"] = mh
        else:
            attrs["is_flexible"] = False
            start, end = self._val(attrs, "start_time"), self._val(attrs, "end_time")
            if not start:
                errors["start_time"] = [self.REQUIRED_MSG]
            if not end:
                errors["end_time"] = [self.REQUIRED_MSG]
            if errors:
                raise serializers.ValidationError(errors)
            if "grace_period_minutes" not in attrs and self.instance is None:
                attrs["grace_period_minutes"] = 15
            attrs["is_overnight"] = end <= start  # النهاية قبل البداية = وردية تمتد لليوم التالي
            attrs["window_start"] = attrs["window_end"] = attrs["min_hours"] = None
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
