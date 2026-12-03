from rest_framework import serializers

from .models import DeviceConnectionLog, DeviceSyncLog, ZKDevice


class ZKDeviceSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name_ar", read_only=True, default=None)
    is_simulation = serializers.SerializerMethodField()

    class Meta:
        model = ZKDevice
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("is_online", "last_sync_at", "last_online_at", "created_by", "updated_by")
        extra_kwargs = {"password": {"write_only": True}}

    def get_is_simulation(self, obj):
        return obj.protocol == "mock"

    def validate(self, attrs):
        proto = attrs.get("protocol", getattr(self.instance, "protocol", None))
        ip = attrs.get("ip_address", getattr(self.instance, "ip_address", None))
        if proto == "tcp_ip" and not ip:
            raise serializers.ValidationError({"ip_address": "عنوان IP مطلوب لبروتوكول TCP/IP"})
        return attrs


class DeviceSyncLogSerializer(serializers.ModelSerializer):
    device_name = serializers.CharField(source="device.name", read_only=True)

    class Meta:
        model = DeviceSyncLog
        fields = "__all__"


class DeviceConnectionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeviceConnectionLog
        fields = "__all__"
