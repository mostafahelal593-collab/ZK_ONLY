from datetime import date

from django.db.models import Count, Q, Sum
from django.forms.models import model_to_dict
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.leaves.services import audit
from apps.schedules.permissions import has_full_access, is_dept_head, scoped_employees

from . import engine
from .models import DeductionPolicy, DeductionResult
from .serializers import DeductionPolicySerializer, DeductionResultSerializer

POLICY_ADMIN_ROLES = ("super_admin", "hr_manager")
APPROVER_ROLES = ("super_admin", "hr_manager", "deduction_approver")


def is_policy_admin(u) -> bool:
    return bool(u and u.is_authenticated and (u.is_superuser or u.role in POLICY_ADMIN_ROLES))


def is_hr_approver(u) -> bool:
    return bool(u and u.is_authenticated and (u.is_superuser or u.role in APPROVER_ROLES))


def _plain(o):
    return {k: (v if isinstance(v, (int, bool, type(None), list, dict)) else str(v)) for k, v in model_to_dict(o).items()}


class PolicyPermission(BasePermission):
    message = "إعداد سياسات الخصم لمدير النظام/مدير الموارد البشرية فقط"

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and u.is_active):
            return False
        if request.method in SAFE_METHODS or getattr(view, "action", "") == "preview":
            return has_full_access(u) or is_hr_approver(u)
        return is_policy_admin(u)


class DeductionPolicyViewSet(viewsets.ModelViewSet):
    serializer_class = DeductionPolicySerializer
    permission_classes = [IsAuthenticated, PolicyPermission]
    pagination_class = None
    queryset = DeductionPolicy.objects.select_related("branch", "department", "shift", "employee")

    def perform_create(self, s):
        obj = s.save(created_by=self.request.user)
        audit(self.request, "deduction_policy_create", obj, None, _plain(obj))

    def perform_update(self, s):
        before = _plain(s.instance)
        obj = s.save()
        audit(self.request, "deduction_policy_update", obj, before, _plain(obj))

    def perform_destroy(self, instance):
        audit(self.request, "deduction_policy_delete", instance, _plain(instance), None)
        instance.delete()

    @action(detail=False, methods=["post"])
    def preview(self, request):
        """معاينة: «إذا تأخر موظف X دقيقة، سيُخصم منه Y». تقبل policy_id أو بيانات سياسة غير محفوظة."""
        data = dict(request.data)
        minutes = int(data.pop("minutes", 0) or 0)
        vtype = data.pop("violation_type", "late") or "late"
        salary = data.pop("salary", None)
        pid = data.pop("policy_id", None)
        if pid:
            policy = DeductionPolicy.objects.filter(pk=pid).first()
            if not policy:
                raise ValidationError({"policy_id": ["السياسة غير موجودة"]})
        else:
            data.setdefault("name", "معاينة")
            s = DeductionPolicySerializer(data=data)
            s.is_valid(raise_exception=True)
            policy = DeductionPolicy(**{k: v for k, v in s.validated_data.items()})
        c = engine.compute(policy, minutes, vtype, salary)
        c["deduction_amount"] = str(c["deduction_amount"])
        c["sentence"] = f"إذا {'تأخر' if vtype == 'late' else 'خرج مبكراً' if vtype == 'early_leave' else 'غاب'} موظف {minutes} دقيقة، سيُخصم منه {c['deduction_amount']} (قبل السقف وقبل اعتماد HR)"
        return Response(c)

    @action(detail=True, methods=["post"])
    def copy(self, request, pk=None):
        src = self.get_object()
        clone = DeductionPolicy.objects.get(pk=src.pk)
        clone.pk = None
        clone.name = request.data.get("name") or f"{src.name} (نسخة)"
        clone.created_by = request.user
        clone.save()
        audit(request, "deduction_policy_copy", clone, {"source_id": src.pk}, _plain(clone))
        return Response(DeductionPolicySerializer(clone).data, status=201)

    @action(detail=True, methods=["post"], url_path="apply-to")
    def apply_to(self, request, pk=None):
        """تطبيق السياسة على أقسام/فروع كاملة (نسخة لكل قسم أو فرع)."""
        from apps.employees.models import Branch, Department
        src = self.get_object()
        dept_ids = [int(x) for x in request.data.get("department_ids", []) or []]
        branch_ids = [int(x) for x in request.data.get("branch_ids", []) or []]
        if not dept_ids and not branch_ids:
            raise ValidationError({"detail": "اختر قسماً أو فرعاً واحداً على الأقل"})
        created = []
        targets = [("department", d) for d in Department.objects.filter(pk__in=dept_ids)] + \
                  [("branch", b) for b in Branch.objects.filter(pk__in=branch_ids)]
        for kind, target in targets:
            c = DeductionPolicy.objects.get(pk=src.pk)
            c.pk, c.employee, c.shift, c.created_by = None, None, None, request.user
            c.department = target if kind == "department" else None
            c.branch = target.branch if kind == "department" else target
            c.name = f"{src.name} — {target.name_ar}"
            c.save()
            audit(request, "deduction_policy_apply", c, {"source_id": src.pk}, _plain(c))
            created.append(c)
        return Response(DeductionPolicySerializer(created, many=True).data, status=201)


class DeductionResultViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = DeductionResultSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        u = self.request.user
        qs = DeductionResult.objects.select_related("employee", "employee__department", "reviewed_by", "policy")
        if not (has_full_access(u) or is_hr_approver(u)):
            if not is_dept_head(u):
                return qs.none()
            qs = qs.filter(employee__in=scoped_employees(u))
        p = self.request.query_params
        st = p.get("status")
        if st == "pending":
            qs = qs.filter(engine.pending_q())
        elif st:
            qs = qs.filter(status=st)
        for f in ("employee", "violation_type"):
            if p.get(f):
                qs = qs.filter(**{f: p[f]})
        if p.get("department"):
            qs = qs.filter(employee__department_id=p["department"])
        if p.get("from_date"):
            qs = qs.filter(date__gte=p["from_date"])
        if p.get("to_date"):
            qs = qs.filter(date__lte=p["to_date"])
        return qs

    def _require_hr(self):
        if not is_hr_approver(self.request.user):
            raise PermissionDenied("اعتماد الخصومات للموارد البشرية (مدير HR / معتمد الخصومات) فقط")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        self._require_hr()
        return Response(DeductionResultSerializer(engine.decide(self.get_object(), request.user, True,
                                                                request.data.get("review_note", ""))).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        self._require_hr()
        return Response(DeductionResultSerializer(engine.decide(self.get_object(), request.user, False,
                                                                request.data.get("review_note", ""))).data)

    @action(detail=False, methods=["post"], url_path="lock-month")
    def lock_month(self, request):
        self._require_hr()
        try:
            y, m = int(request.data.get("year")), int(request.data.get("month"))
            date(y, m, 1)
        except (TypeError, ValueError):
            raise ValidationError({"month": ["حدد السنة والشهر"]})
        return Response({"locked": engine.lock_month(y, m, request.user)})

    @action(detail=False, methods=["post"])
    def manual(self, request):
        """مخالفة إدارية يدوية — تُحسب بالسياسة وتنتظر الاعتماد."""
        self._require_hr()
        from apps.employees.models import Employee
        emp = Employee.objects.filter(pk=request.data.get("employee"), is_deleted=False).first()
        if not emp:
            raise ValidationError({"employee": ["اختر موظفاً"]})
        try:
            d = date.fromisoformat(str(request.data.get("date")))
        except ValueError:
            raise ValidationError({"date": ["تاريخ غير صحيح"]})
        note = (request.data.get("review_note") or "").strip()
        if not note:
            raise ValidationError({"review_note": ["اذكر سبب المخالفة"]})
        minutes = int(request.data.get("minutes") or 0)
        policy = engine.resolve_policy(emp, "admin")
        if not policy:
            raise ValidationError({"detail": "لا توجد سياسة خصم تنطبق على المخالفات الإدارية لهذا الموظف"})
        c = engine.compute(policy, minutes, "admin", emp.monthly_salary)
        c["steps"].append(f"مخالفة إدارية: {note}")
        r = DeductionResult.objects.create(
            employee=emp, date=d, violation_type="admin", policy=policy, policy_snapshot=engine.policy_snapshot(policy),
            status=DeductionResult.Status.PENDING_APPROVAL, review_note=note,
            **{k: c[k] for k in ("raw_minutes", "grace_minutes", "net_minutes", "rounded_minutes", "multiplied_minutes",
                                 "deduction_amount", "deduction_method", "steps")})
        audit(request, "deduction_result_manual", r, None, engine.result_dict(r), note)
        return Response(DeductionResultSerializer(r).data, status=201)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        qs = self.get_queryset()
        rows = qs.values("status").annotate(n=Count("id"), total=Sum("deduction_amount"))
        return Response({r["status"]: {"count": r["n"], "total": str(r["total"] or 0)} for r in rows})
