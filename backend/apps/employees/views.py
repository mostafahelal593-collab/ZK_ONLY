from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, Q, Sum
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly

from .models import Branch, Department, Employee, EmployeeStatusHistory, EmployeeTransfer, Position, WorkGroup
from .serializers import (
    BranchSerializer, DepartmentSerializer, EmployeeListSerializer, EmployeeSerializer,
    EmployeeStatusHistorySerializer, EmployeeTransferSerializer, PositionSerializer,
    TransferInputSerializer, WorkGroupSerializer,
)


class HRWritePermission(IsAdminOrReadOnly):
    allowed_roles = ("hr_manager", "hr_employee")


class BaseOrgViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HRWritePermission]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name_ar", "name_en", "code"]
    filterset_fields = ["is_active"]

    def perform_destroy(self, instance):
        # حذف ناعم
        if hasattr(instance, "is_deleted"):
            from django.utils import timezone
            instance.is_deleted = True
            instance.deleted_at = timezone.now()
            instance.is_active = False
            instance.save()
        else:
            instance.delete()


class BranchViewSet(BaseOrgViewSet):
    serializer_class = BranchSerializer

    def get_queryset(self):
        return Branch.objects.filter(is_deleted=False).order_by("code").annotate(
            employees_count=Count("employees", filter=Q(employees__is_active=True, employees__is_deleted=False), distinct=True),
            departments_count=Count("departments", filter=Q(departments__is_deleted=False), distinct=True),
        )

    @action(detail=True, methods=["get"])
    def employees(self, request, pk=None):
        qs = Employee.objects.filter(branch=self.get_object(), is_deleted=False).select_related("branch", "department")
        page = self.paginate_queryset(qs)
        ser = EmployeeListSerializer(page if page is not None else qs, many=True)
        return self.get_paginated_response(ser.data) if page is not None else Response(ser.data)


class DepartmentViewSet(BaseOrgViewSet):
    serializer_class = DepartmentSerializer
    filterset_fields = ["is_active", "branch", "parent_dept"]

    def get_queryset(self):
        return Department.objects.filter(is_deleted=False).select_related("branch").annotate(
            employees_count=Count("employees", filter=Q(employees__is_deleted=False)))


class PositionViewSet(BaseOrgViewSet):
    serializer_class = PositionSerializer
    filterset_fields = ["is_active", "department"]
    queryset = Position.objects.filter(is_deleted=False)


class WorkGroupViewSet(BaseOrgViewSet):
    serializer_class = WorkGroupSerializer
    queryset = WorkGroup.objects.filter(is_deleted=False)


class EmployeeViewSet(BaseOrgViewSet):
    search_fields = ["employee_id", "name_ar", "name_en", "national_id", "phone", "email"]
    filterset_fields = ["branch", "department", "position", "work_group", "employment_status",
                        "employment_type", "is_active", "manager", "device_user_id"]
    ordering_fields = ["employee_id", "name_ar", "joining_date", "created_at"]

    def get_queryset(self):
        qs = Employee.objects.filter(is_deleted=False).select_related("branch", "department", "position", "manager").prefetch_related(
            "shift_eligibilities__shift")
        jf, jt = self.request.query_params.get("joined_from"), self.request.query_params.get("joined_to")
        if jf:
            qs = qs.filter(joining_date__gte=jf)
        if jt:
            qs = qs.filter(joining_date__lte=jt)
        return qs

    def get_serializer_class(self):
        return EmployeeListSerializer if self.action == "list" else EmployeeSerializer

    def _change_status(self, emp, new_status, is_active, reason):
        old = emp.employment_status
        emp.employment_status, emp.is_active = new_status, is_active
        emp.save(update_fields=["employment_status", "is_active", "updated_at"])
        EmployeeStatusHistory.objects.create(employee=emp, old_status=old, new_status=new_status,
                                             change_date=date.today(), changed_by=self.request.user, reason=reason)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def transfer(self, request, pk=None):
        emp = self.get_object()
        inp = TransferInputSerializer(data=request.data)
        inp.is_valid(raise_exception=True)
        d = inp.validated_data
        to_branch = d.get("to_branch") or (d["to_department"].branch if d.get("to_department") else emp.branch)
        to_dept = d.get("to_department")
        if to_dept and to_dept.branch_id != to_branch.id:
            return Response({"detail": "القسم لا يتبع الفرع المحدد"}, status=400)
        tr = EmployeeTransfer.objects.create(
            employee=emp, from_branch=emp.branch, to_branch=to_branch, from_department=emp.department,
            to_department=to_dept, transfer_date=d["transfer_date"], reason=d.get("reason", ""), approved_by=request.user)
        emp.branch, emp.department = to_branch, to_dept
        emp.save(update_fields=["branch", "department", "updated_at"])
        return Response(EmployeeTransferSerializer(tr).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        emp = self.get_object()
        self._change_status(emp, Employee.Status.ACTIVE, True, request.data.get("reason", ""))
        return Response({"detail": "تم تفعيل الموظف", "employment_status": emp.employment_status})

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        emp = self.get_object()
        self._change_status(emp, request.data.get("status", Employee.Status.INACTIVE), False, request.data.get("reason", ""))
        return Response({"detail": "تم إيقاف الموظف", "employment_status": emp.employment_status})

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        emp = self.get_object()
        return Response({
            "transfers": EmployeeTransferSerializer(emp.transfers.all(), many=True).data,
            "status_changes": EmployeeStatusHistorySerializer(emp.status_history.all(), many=True).data,
        })

    @action(detail=True, methods=["get"])
    def attendance_summary(self, request, pk=None):
        from apps.attendance.models import AttendanceTransaction
        emp = self.get_object()
        end = date.fromisoformat(request.query_params.get("to", date.today().isoformat()))
        start = date.fromisoformat(request.query_params.get("from", (end - timedelta(days=30)).isoformat()))
        qs = AttendanceTransaction.objects.filter(employee=emp, date__range=(start, end))
        by_status = dict(qs.values_list("status").annotate(c=Count("id")))
        totals = qs.aggregate(late=Sum("late_minutes"), early=Sum("early_departure_minutes"),
                              work=Sum("actual_work_minutes"), overtime=Sum("overtime_minutes"))
        return Response({
            "employee_id": emp.employee_id, "from": start, "to": end, "total_days": qs.count(),
            "by_status": by_status, "requires_review": qs.filter(requires_review=True).count(),
            "total_late_minutes": totals["late"] or 0, "total_early_departure_minutes": totals["early"] or 0,
            "total_work_minutes": totals["work"] or 0, "total_overtime_minutes": totals["overtime"] or 0,
        })
