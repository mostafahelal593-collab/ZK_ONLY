from rest_framework import serializers

from .models import Branch, Department, Employee, EmployeeStatusHistory, EmployeeTransfer, Position, WorkGroup


class BranchSerializer(serializers.ModelSerializer):
    employees_count = serializers.IntegerField(read_only=True, default=0)
    departments_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Branch
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("created_by", "updated_by", "created_at", "updated_at")


class DepartmentSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name_ar", read_only=True)
    employees_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Department
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("created_by", "updated_by", "created_at", "updated_at")


class PositionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Position
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("created_by", "updated_by", "created_at", "updated_at")


class WorkGroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = WorkGroup
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("created_by", "updated_by", "created_at", "updated_at")


class EmployeeSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name_ar", read_only=True, default=None)
    department_name = serializers.CharField(source="department.name_ar", read_only=True, default=None)
    position_name = serializers.CharField(source="position.name_ar", read_only=True, default=None)
    manager_name = serializers.CharField(source="manager.name_ar", read_only=True, default=None)

    class Meta:
        model = Employee
        exclude = ("is_deleted", "deleted_at")
        read_only_fields = ("employee_id", "created_by", "updated_by", "created_at", "updated_at")

    def validate(self, attrs):
        dept = attrs.get("department") or getattr(self.instance, "department", None)
        branch = attrs.get("branch") or getattr(self.instance, "branch", None)
        if dept and branch and dept.branch_id != branch.id:
            raise serializers.ValidationError({"department": "القسم لا يتبع الفرع المحدد"})
        return attrs


class EmployeeListSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source="branch.name_ar", read_only=True, default=None)
    department_name = serializers.CharField(source="department.name_ar", read_only=True, default=None)
    shift_name = serializers.SerializerMethodField()

    class Meta:
        model = Employee
        fields = ("id", "employee_id", "name_ar", "name_en", "device_user_id", "branch", "branch_name",
                  "department", "department_name", "position", "employment_status", "is_active", "phone", "shift_name")

    def get_shift_name(self, obj):
        """اسم الوردية الأساسية (أعلى أولوية بين الأهليات النشطة). يستخدم prefetch من الـ ViewSet."""
        elig = [e for e in obj.shift_eligibilities.all() if e.is_active and e.shift.is_active]
        if not elig:
            return None
        return min(elig, key=lambda e: e.priority).shift.name_ar


class EmployeeTransferSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeTransfer
        fields = "__all__"
        read_only_fields = ("employee", "from_branch", "from_department", "approved_by")


class EmployeeStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeStatusHistory
        fields = "__all__"


class TransferInputSerializer(serializers.Serializer):
    to_branch = serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all(), required=False, allow_null=True)
    to_department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.all(), required=False, allow_null=True)
    transfer_date = serializers.DateField()
    reason = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs.get("to_branch") and not attrs.get("to_department"):
            raise serializers.ValidationError("يجب تحديد الفرع أو القسم الجديد")
        return attrs
