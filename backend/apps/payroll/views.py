"""B5 API: الحساب ≠ الاعتماد ≠ الصرف. كل عملية حساسة تُسجَّل في AuditLog (داخل engine)."""
from decimal import Decimal

from django.core.exceptions import PermissionDenied as DjPermissionDenied
from django.core.exceptions import ValidationError as DjValidationError
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from rest_framework import viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.leaves.views import AuditedModelViewSet, own_employee
from apps.schedules.permissions import has_full_access, scoped_employees

from . import engine
from .models import EmployeeAdvance, MonthlyPayroll, MonthlySalaryItem, PayrollSettings, SalaryStructure
from .serializers import (AdvanceSerializer, ManualItemSerializer, PayrollDetailSerializer, PayrollListSerializer,
                          PayrollSettingsSerializer, SalaryStructureSerializer)
from rest_framework.permissions import SAFE_METHODS, BasePermission


class PayrollAdminOrRead(BasePermission):
    message = "التعديل للموارد البشرية فقط"

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (request.method in SAFE_METHODS or has_full_access(u)))


def _err(fn, *a, **kw):
    """تحويل أخطاء المحرك (Django) إلى أخطاء DRF."""
    try:
        return fn(*a, **kw)
    except DjPermissionDenied as e:
        raise PermissionDenied(str(e))
    except DjValidationError as e:
        raise ValidationError({"detail": e.messages[0] if e.messages else str(e)})


def _ym(y, m):
    y, m = int(y), int(m)
    if not (1 <= m <= 12 and 2000 <= y <= 2100):
        raise ValidationError({"detail": "السنة أو الشهر غير صحيح"})
    return y, m


def _visible(user):
    """HR: الكل. رئيس قسم: قسمه. الموظف: مرتبه المعتمد/المقفول فقط."""
    qs = MonthlyPayroll.objects.select_related("employee", "employee__department", "employee__branch",
                                               "employee__position", "approved_by", "locked_by")
    if has_full_access(user):
        return qs
    me = own_employee(user)
    own = Q(employee=me, status__in=["approved", "locked"]) if me else Q(pk__in=[])
    return qs.filter(Q(employee__in=scoped_employees(user)) | own)


def _get(request, pk):
    return get_object_or_404(_visible(request.user), pk=pk)


def _require_hr(user):
    if not has_full_access(user):
        raise PermissionDenied("هذه العملية للموارد البشرية فقط")


def _month_qs(request, year, month):
    qs = _visible(request.user).filter(year=year, month=month)
    dep = request.query_params.get("department_id") or request.query_params.get("department")
    if dep:
        qs = qs.filter(employee__department_id=dep)
    if request.query_params.get("status"):
        qs = qs.filter(status=request.query_params["status"])
    if request.query_params.get("search"):
        s = request.query_params["search"]
        qs = qs.filter(Q(employee__name_ar__icontains=s) | Q(employee__employee_id__icontains=s))
    return qs.order_by("employee__name_ar")


# ---------------------------------------------------------------- endpoints
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def calculate(request):
    _require_hr(request.user)
    y, m = _ym(request.data.get("year"), request.data.get("month"))
    emp_id = request.data.get("employee_id")
    if emp_id:
        from apps.employees.models import Employee
        emp = get_object_or_404(Employee, pk=emp_id, is_deleted=False)
        p = _err(engine.calculate_monthly_payroll, emp, y, m, request.user)
        return Response({"calculated": 1, "payroll": PayrollDetailSerializer(p).data})
    return Response(engine.calculate_month(y, m, request.user, request.data.get("department_id") or None))


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def month_list(request, year, month):
    y, m = _ym(year, month)
    qs = _month_qs(request, y, m)
    agg = qs.aggregate(count=Count("id"), basic=Sum("basic_salary"), allowances=Sum("total_allowances"),
                       gross=Sum("gross_salary"), deductions=Sum("total_deductions"), net=Sum("net_salary"),
                       overtime_hours=Sum("overtime_hours"), overtime_value=Sum("overtime_value"),
                       locked=Count("id", filter=Q(is_locked=True)), approved=Count("id", filter=Q(status="approved")),
                       calculated=Count("id", filter=Q(status="calculated")))
    summary = {k: (str(v) if isinstance(v, Decimal) else (v or 0)) for k, v in agg.items()}
    summary["month_locked"] = bool(agg["count"]) and agg["locked"] == agg["count"]
    return Response({"year": y, "month": m, "summary": summary, "results": PayrollListSerializer(qs, many=True).data})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def employee_month(request, employee_id, year, month):
    y, m = _ym(year, month)
    p = get_object_or_404(_visible(request.user), employee_id=employee_id, year=y, month=m)
    return Response(PayrollDetailSerializer(p).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def detail(request, pk):
    return Response(PayrollDetailSerializer(_get(request, pk)).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def approve(request, pk):
    p = _err(engine.approve_payroll, _get(request, pk), request.user)
    return Response(PayrollDetailSerializer(p).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def lock(request, pk):
    p = _err(engine.lock_payroll, _get(request, pk), request.user)
    return Response(PayrollDetailSerializer(p).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reopen(request, pk):
    p = _err(engine.reopen_payroll, _get(request, pk), request.user, request.data.get("reason", ""))
    return Response(PayrollDetailSerializer(p).data)


def _bulk(request, year, month, fn, status):
    y, m = _ym(year, month)
    done, errors = 0, []
    for p in _month_qs(request, y, m).filter(status=status):
        try:
            _err(fn, p, request.user)
            done += 1
        except PermissionDenied:
            raise
        except ValidationError as e:
            errors.append({"id": p.id, "name": p.employee.name_ar, "error": str(e.detail)})
    return Response({"done": done, "errors": errors})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def approve_month(request, year, month):
    return _bulk(request, year, month, engine.approve_payroll, "calculated")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def lock_month(request, year, month):
    return _bulk(request, year, month, engine.lock_payroll, "approved")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_item(request, pk):
    _require_hr(request.user)
    p = _get(request, pk)
    s = ManualItemSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    _err(engine.add_manual_item, p, request.user, **s.validated_data)
    p.refresh_from_db()
    return Response(PayrollDetailSerializer(p).data, status=201)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_item(request, item_id):
    _require_hr(request.user)
    item = get_object_or_404(MonthlySalaryItem.objects.select_related("payroll"), pk=item_id)
    _get(request, item.payroll_id)
    _err(engine.delete_manual_item, item, request.user)
    return Response(status=204)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def payslip(request, pk):
    p = _get(request, pk)
    data = PayrollDetailSerializer(p).data
    items = data["items"]
    data["earnings"] = [i for i in items if Decimal(i["amount"]) > 0]
    data["deductions"] = [{**i, "amount": str(-Decimal(i["amount"]))} for i in items if Decimal(i["amount"]) < 0]
    return Response(data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def export(request, year, month):
    _require_hr(request.user)
    y, m = _ym(year, month)
    qs = _month_qs(request, y, m).prefetch_related("items")
    wb = Workbook()
    ws = wb.active
    ws.title = f"مسير {y}-{m:02d}"
    ws.sheet_view.rightToLeft = True
    head = ["كود", "الموظف", "القسم", "الأساسي", "البدلات", "ساعات الإضافي", "قيمة الإضافي", "مستحقات أخرى",
            "إجمالي المستحقات", "خصم تأخير", "خصم خروج مبكر", "خصم غياب", "خصم إداري", "أقساط سلف", "خصومات أخرى",
            "إجمالي الخصومات", "الصافي", "الحالة"]
    ws.append(head)
    fill = PatternFill("solid", fgColor="0A1F5C")
    for c in ws[1]:
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), fill, Alignment(horizontal="center", wrap_text=True)
    buckets = {"deduction_late": 9, "deduction_early": 10, "deduction_absence": 11, "deduction_admin": 12, "installment": 13}
    totals = [Decimal("0")] * len(head)
    for p in qs:
        row = [p.employee.employee_id, p.employee.name_ar, getattr(p.employee.department, "name_ar", ""),
               p.basic_salary, p.total_allowances, p.overtime_hours, p.overtime_value, Decimal("0"), p.gross_salary,
               *[Decimal("0")] * 6, p.total_deductions, p.net_salary, p.get_status_display()]
        for it in p.items.all():
            if it.amount > 0 and it.item_type not in ("basic", "allowance", "overtime"):
                row[7] += it.amount
            elif it.amount < 0:
                row[buckets.get(it.item_type, 14)] += -it.amount
        for i in range(3, 17):
            totals[i] += Decimal(row[i])
        ws.append([float(v) if isinstance(v, Decimal) else v for v in row])
    ws.append(["", "الإجمالي", ""] + [float(totals[i]) for i in range(3, 17)] + [""])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for i, w in enumerate([10, 28, 18] + [13] * 14 + [10], start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    resp = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="payroll_{y}_{m:02d}.xlsx"'
    wb.save(resp)
    return resp


# ---------------------------------------------------------------- CRUD
class SalaryStructureViewSet(AuditedModelViewSet):
    audit_prefix = "salary_structure"
    serializer_class = SalaryStructureSerializer
    permission_classes = [PayrollAdminOrRead]

    def get_queryset(self):
        qs = SalaryStructure.objects.select_related("employee", "employee__department").filter(
            employee__in=scoped_employees(self.request.user)).order_by("employee__name_ar")
        p = self.request.query_params
        if p.get("employee"):
            qs = qs.filter(employee_id=p["employee"])
        if p.get("department"):
            qs = qs.filter(employee__department_id=p["department"])
        if p.get("search"):
            qs = qs.filter(Q(employee__name_ar__icontains=p["search"]) | Q(employee__employee_id__icontains=p["search"]))
        return qs


class AdvanceViewSet(AuditedModelViewSet):
    audit_prefix = "advance"
    serializer_class = AdvanceSerializer
    permission_classes = [PayrollAdminOrRead]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = EmployeeAdvance.objects.select_related("employee", "employee__department").prefetch_related(
            "installments__payroll")
        u = self.request.user
        if not has_full_access(u):
            me = own_employee(u)
            qs = qs.filter(Q(employee__in=scoped_employees(u)) | (Q(employee=me) if me else Q(pk__in=[])))
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("employee"):
            qs = qs.filter(employee_id=p["employee"])
        return qs

    def perform_create(self, serializer):
        d = serializer.validated_data
        inst = engine.q2(Decimal(d["amount"]) / Decimal(d["installment_months"]))
        serializer.validated_data.update(monthly_installment=inst, remaining_amount=d["amount"],
                                         approved_by=self.request.user)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        obj = serializer.instance
        if obj.installments.exists() and {"amount", "installment_months"} & set(serializer.validated_data):
            raise ValidationError({"detail": "لا يمكن تعديل مبلغ/مدة سلفة بدأ خصم أقساطها"})
        d = serializer.validated_data
        if "amount" in d or "installment_months" in d:
            amount = d.get("amount", obj.amount)
            months = d.get("installment_months", obj.installment_months)
            d.update(monthly_installment=engine.q2(Decimal(amount) / Decimal(months)), remaining_amount=amount)
        if self.request.data.get("status") == "cancelled":
            d["status"] = EmployeeAdvance.Status.CANCELLED
        super().perform_update(serializer)


class PayrollSettingsViewSet(viewsets.ViewSet):
    permission_classes = [PayrollAdminOrRead]

    def list(self, request):
        return Response(PayrollSettingsSerializer(PayrollSettings.get()).data)

    def create(self, request):
        from apps.leaves.services import audit
        obj = PayrollSettings.get()
        before = PayrollSettingsSerializer(obj).data
        s = PayrollSettingsSerializer(obj, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        audit(request, "payroll_settings_update", obj, dict(before), dict(s.data))
        return Response(s.data)
