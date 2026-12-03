from rest_framework import serializers

from .models import AttendanceDailySummary, AttendanceRawLog, AttendanceTransaction, AttendanceViolation, DeductionRequest


class AttendanceRawLogSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True, default=None)
    device_name = serializers.CharField(source="device.name", read_only=True)

    class Meta:
        model = AttendanceRawLog
        fields = "__all__"


class AttendanceViolationSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceViolation
        fields = "__all__"


class AttendanceTransactionSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    shift_name = serializers.CharField(source="shift.name_ar", read_only=True, default=None)
    shift_color = serializers.CharField(source="shift.color_code", read_only=True, default=None)
    branch_name = serializers.CharField(source="employee.branch.name_ar", read_only=True, default=None)
    violations = AttendanceViolationSerializer(many=True, read_only=True)

    class Meta:
        model = AttendanceTransaction
        fields = "__all__"
        read_only_fields = ("shift_match_confidence", "shift_match_method", "shift_match_explanation",
                            "is_manually_reviewed", "reviewed_by", "reviewed_at")


class ManualReviewSerializer(serializers.Serializer):
    shift = serializers.IntegerField(required=False, allow_null=True)
    status = serializers.ChoiceField(choices=AttendanceTransaction.Status.choices, required=False)
    late_minutes = serializers.IntegerField(required=False, min_value=0)
    early_departure_minutes = serializers.IntegerField(required=False, min_value=0)
    notes = serializers.CharField(required=False, allow_blank=True)


class ProcessRequestSerializer(serializers.Serializer):
    date = serializers.DateField()
    employee = serializers.IntegerField(required=False)


class AttendanceDailySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceDailySummary
        fields = "__all__"


class DeductionRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeductionRequest
        fields = "__all__"
        read_only_fields = ("requested_by", "status", "approved_by", "approved_at", "applied_at")
