from rest_framework import serializers

from .models import DeviceConnectionLog, DeviceSyncLog, EmployeeDevice, SyncFailureLog, ZKDevice


class ZKDeviceSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name_ar", read_only=True, default=None)
    is_simulation = serializers.SerializerMethodField()
    has_password = serializers.SerializerMethodField()
    raw_logs_count = serializers.SerializerMethodField()
    # يكفي إدخال IP فقط: الرقم التسلسلي يُولّد تلقائياً إن لم يُدخل
    serial_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    name = serializers.CharField(max_length=100, required=False, allow_blank=True)

    class Meta:
        model = ZKDevice
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("is_online", "last_sync_at", "last_online_at", "created_by", "updated_by",
                            "last_clock_sync_at", "last_clock_drift_seconds", "last_sync_success")
        extra_kwargs = {"password": {"write_only": True}}

    def get_is_simulation(self, obj):
        return obj.protocol == "mock"

    def get_has_password(self, obj):
        return bool(obj.password)

    def get_raw_logs_count(self, obj):
        return getattr(obj, "raw_logs_total", None)

    def validate(self, attrs):
        proto = attrs.get("protocol", getattr(self.instance, "protocol", None))
        ip = attrs.get("ip_address", getattr(self.instance, "ip_address", None))
        if proto == "tcp_ip" and not ip:
            raise serializers.ValidationError({"ip_address": "عنوان IP مطلوب لبروتوكول TCP/IP"})
        port = attrs.get("port", getattr(self.instance, "port", 4370)) or 4370
        if not self.instance or "serial_number" in attrs:
            serial = (attrs.get("serial_number") or "").strip()
            if not serial:
                if self.instance:
                    attrs.pop("serial_number", None)
                else:
                    attrs["serial_number"] = f"IP-{ip or 'NOIP'}-{port}"[:50]
            else:
                attrs["serial_number"] = serial
            sn = attrs.get("serial_number")
            if sn and ZKDevice.all_objects.filter(serial_number=sn).exclude(pk=getattr(self.instance, "pk", None)).exists():
                raise serializers.ValidationError({"serial_number": "يوجد جهاز آخر بنفس الرقم التسلسلي / نفس IP والمنفذ"})
        if not self.instance and not (attrs.get("name") or "").strip():
            attrs["name"] = f"جهاز {ip}" if ip else attrs.get("serial_number", "جهاز بصمة")
        elif "name" in attrs and not attrs["name"].strip():
            attrs.pop("name")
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


class EmployeeDeviceSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    device_name = serializers.CharField(source="device.name", read_only=True)

    class Meta:
        model = EmployeeDevice
        fields = ("id", "employee", "employee_name", "employee_code", "device", "device_name",
                  "active", "assigned_at", "deactivated_at", "note")
        read_only_fields = ("assigned_at", "deactivated_at")


class SyncFailureLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncFailureLog
        fields = "__all__"
