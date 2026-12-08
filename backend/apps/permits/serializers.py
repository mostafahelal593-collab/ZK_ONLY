from rest_framework import serializers

from .models import ApprovalSettings, InAppNotification, MonthlyPermissionBalance, PermissionRequest, PermissionSettings


class PermissionRequestSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    permission_type_display = serializers.CharField(source="get_permission_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = PermissionRequest
        fields = "__all__"
        read_only_fields = ("status", "current_level", "approval_trail", "approved_by", "approved_at", "rejection_reason",
                            "balance_charged", "created_by")


class BalanceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    remaining_hours = serializers.DecimalField(max_digits=6, decimal_places=2, read_only=True)

    class Meta:
        model = MonthlyPermissionBalance
        fields = "__all__"


class PermissionSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = PermissionSettings
        fields = "__all__"


class ApprovalSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApprovalSettings
        fields = "__all__"


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = InAppNotification
        fields = "__all__"
