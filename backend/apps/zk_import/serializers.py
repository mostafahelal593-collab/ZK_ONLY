import os

from django.conf import settings
from rest_framework import serializers

from apps.employees.models import Branch

from .mdb_reader import ALLOWED_EXTENSIONS
from .models import ImportJob


class ImportJobSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True, default=None)
    duration_seconds = serializers.FloatField(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = ImportJob
        exclude = ("file", "source_path", "mdb_path")
        read_only_fields = [f.name for f in ImportJob._meta.fields]


class UploadSerializer(serializers.Serializer):
    file = serializers.FileField()

    def validate_file(self, f):
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise serializers.ValidationError(f"امتداد غير مدعوم. المسموح: {', '.join(ALLOWED_EXTENSIONS)}")
        if f.size > settings.ZK_IMPORT_MAX_UPLOAD_SIZE:
            raise serializers.ValidationError("حجم الملف أكبر من الحد المسموح")
        return f


class StartSerializer(serializers.Serializer):
    branch_id = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all(), required=False, allow_null=True)
    import_logs = serializers.BooleanField(default=True)
    import_templates = serializers.BooleanField(default=True)
    import_positions = serializers.BooleanField(default=True)
    import_devices = serializers.BooleanField(default=True)
    update_existing = serializers.BooleanField(default=True)
    date_from = serializers.DateField(required=False, allow_null=True)
    date_to = serializers.DateField(required=False, allow_null=True)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": "تاريخ النهاية قبل تاريخ البداية"})
        return attrs

    def to_options(self) -> dict:
        d = dict(self.validated_data)
        b = d.pop("branch_id", None)
        d["branch_id"] = b.pk if b else None
        for k in ("date_from", "date_to"):
            d[k] = d[k].isoformat() if d.get(k) else None
        return d
