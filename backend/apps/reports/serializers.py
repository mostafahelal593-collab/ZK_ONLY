from rest_framework import serializers

from .generators import REPORTS
from .models import ReportTemplate


class ReportTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReportTemplate
        fields = ["id", "name", "report_key", "filters", "default_format", "is_shared", "owner", "created_at"]
        read_only_fields = ["owner", "created_at"]

    def validate_report_key(self, v):
        if v not in REPORTS:
            raise serializers.ValidationError("نوع تقرير غير معروف")
        return v
