from decimal import Decimal

from rest_framework import serializers

from .models import DeductionPolicy, DeductionResult

TIER_METHODS = ("per_minute", "per_hour", "percentage", "fixed_amount")
VTYPES = ("late", "early_leave", "absence", "admin")
METHOD_FIELD = {"per_minute": "per_minute_value", "per_hour": "per_hour_value", "percentage": "percentage_value",
                "fixed_amount": "fixed_amount_value"}


class DeductionPolicySerializer(serializers.ModelSerializer):
    level = serializers.CharField(read_only=True)
    branch_name = serializers.CharField(source="branch.name_ar", read_only=True, default=None)
    department_name = serializers.CharField(source="department.name_ar", read_only=True, default=None)
    shift_name = serializers.CharField(source="shift.name_ar", read_only=True, default=None)
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True, default=None)
    deduction_method_display = serializers.CharField(source="get_deduction_method_display", read_only=True)
    level = serializers.CharField(read_only=True)

    class Meta:
        model = DeductionPolicy
        fields = "__all__"
        read_only_fields = ("created_by", "created_at", "updated_at")

    def validate_applies_to(self, v):
        v = v or []
        bad = [x for x in v if x not in VTYPES]
        if bad:
            raise serializers.ValidationError(f"أنواع غير معروفة: {bad}")
        return v

    def validate_tiers(self, tiers):
        tiers = tiers or []
        if not isinstance(tiers, list):
            raise serializers.ValidationError("الشرائح يجب أن تكون قائمة")
        seen_open = False
        for i, t in enumerate(tiers, 1):
            if not isinstance(t, dict) or t.get("method") not in TIER_METHODS:
                raise serializers.ValidationError(f"الشريحة {i}: طريقة غير صحيحة")
            try:
                if Decimal(str(t.get("value"))) < 0:
                    raise ValueError
            except Exception:  # noqa: BLE001
                raise serializers.ValidationError(f"الشريحة {i}: قيمة غير صحيحة")
            up = t.get("up_to_minutes")
            if up in (None, ""):
                if seen_open:
                    raise serializers.ValidationError("لا يمكن وجود أكثر من شريحة مفتوحة (بدون حد)")
                seen_open = True
                t["up_to_minutes"] = None
            else:
                try:
                    t["up_to_minutes"] = int(up)
                    assert t["up_to_minutes"] > 0
                except Exception:  # noqa: BLE001
                    raise serializers.ValidationError(f"الشريحة {i}: حد الدقائق يجب أن يكون رقماً موجباً")
        ups = [t["up_to_minutes"] for t in tiers if t["up_to_minutes"] is not None]
        if len(ups) != len(set(ups)):
            raise serializers.ValidationError("حدود الشرائح مكررة")
        return tiers

    def validate(self, attrs):
        g = lambda k: attrs.get(k, getattr(self.instance, k, None))  # noqa: E731
        method = g("deduction_method")
        if method == "tiered":
            if not g("tiers"):
                raise serializers.ValidationError({"tiers": ["أضف شريحة واحدة على الأقل"]})
        elif method in METHOD_FIELD and g(METHOD_FIELD[method]) in (None, ""):
            raise serializers.ValidationError({METHOD_FIELD[method]: ["قيمة الطريقة المختارة مطلوبة"]})
        mult = g("multiplier")
        if mult is not None and Decimal(str(mult)) <= 0:
            raise serializers.ValidationError({"multiplier": ["المعامل يجب أن يكون أكبر من صفر"]})
        if g("requires_hr_approval") is False:
            raise serializers.ValidationError({"requires_hr_approval": ["قاعدة ملزمة: أي خصم لا يُنفَّذ إلا باعتماد HR"]})
        emp, dept, br = g("employee"), g("department"), g("branch")
        if dept and br and dept.branch_id != br.id:
            raise serializers.ValidationError({"department": ["القسم لا يتبع الفرع المحدد"]})
        if emp and dept and emp.department_id != dept.id:
            raise serializers.ValidationError({"employee": ["الموظف لا يتبع القسم المحدد"]})
        return attrs


class DeductionResultSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    department_name = serializers.CharField(source="employee.department.name_ar", read_only=True, default=None)
    violation_type_display = serializers.CharField(source="get_violation_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.username", read_only=True, default=None)
    policy_name = serializers.CharField(source="policy.name", read_only=True, default=None)

    class Meta:
        model = DeductionResult
        fields = "__all__"
        read_only_fields = [f.name for f in DeductionResult._meta.fields]
