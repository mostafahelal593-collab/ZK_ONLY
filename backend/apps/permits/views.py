from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.leaves.views import AdminWriteOrRead, AuditedModelViewSet, own_employee, visible_employee_ids
from apps.schedules.permissions import scoped_employees

from . import services
from .models import ApprovalSettings, InAppNotification, MonthlyPermissionBalance, PermissionRequest, PermissionSettings
from .serializers import (ApprovalSettingsSerializer, BalanceSerializer, NotificationSerializer,
                          PermissionRequestSerializer, PermissionSettingsSerializer)


class PermissionRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                               viewsets.GenericViewSet):
    serializer_class = PermissionRequestSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["employee", "status", "permission_type"]

    def get_queryset(self):
        qs = PermissionRequest.objects.select_related("employee").filter(visible_employee_ids(self.request.user))
        if self.request.query_params.get("mine") == "true":
            me = own_employee(self.request.user)
            qs = qs.filter(employee=me) if me else qs.none()
        return qs

    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        emp = s.validated_data["employee"]
        me = own_employee(request.user)
        if not ((me and me.id == emp.id) or scoped_employees(request.user).filter(pk=emp.pk).exists()):
            raise PermissionDenied("لا يمكنك تقديم طلب لهذا الموظف")
        return Response(PermissionRequestSerializer(services.create(request, emp, s.validated_data)).data, status=201)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return Response(PermissionRequestSerializer(services.approve(request, self.get_object(),
                                                                     request.data.get("note", ""))).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return Response(PermissionRequestSerializer(services.reject(request, self.get_object(),
                                                                    request.data.get("rejection_reason", ""))).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        req = self.get_object()
        me = own_employee(request.user)
        if not (me and me.id == req.employee_id and req.status == PermissionRequest.Status.PENDING):
            if not services.can_approve_level(request.user, req):
                raise PermissionDenied("الإلغاء لصاحب الطلب المعلق أو لمن يملك صلاحية الاعتماد")
        return Response(PermissionRequestSerializer(services.cancel(request, req)).data)


class BalanceViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = BalanceSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["employee", "year", "month"]

    def get_queryset(self):
        return MonthlyPermissionBalance.objects.select_related("employee").filter(visible_employee_ids(self.request.user))

    @action(detail=False, methods=["get"])
    def employee(self, request):
        me = own_employee(request.user)
        eid = request.query_params.get("employee_id")
        emp = scoped_employees(request.user).filter(pk=eid).first() if eid else me
        if not emp:
            raise PermissionDenied("اختر موظفاً ضمن صلاحياتك")
        today = timezone.localdate()
        b = services.get_balance(emp, int(request.query_params.get("year") or today.year),
                                 int(request.query_params.get("month") or today.month))
        return Response(BalanceSerializer(b).data)


class PermissionSettingsViewSet(AuditedModelViewSet):
    serializer_class = PermissionSettingsSerializer
    permission_classes = [IsAuthenticated, AdminWriteOrRead]
    audit_prefix = "permission_settings"
    pagination_class = None
    queryset = PermissionSettings.objects.all()


class ApprovalSettingsViewSet(AuditedModelViewSet):
    serializer_class = ApprovalSettingsSerializer
    permission_classes = [IsAuthenticated, AdminWriteOrRead]
    audit_prefix = "approval_settings"
    pagination_class = None
    queryset = ApprovalSettings.objects.all()


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return InAppNotification.objects.filter(user=self.request.user)

    @action(detail=False, methods=["post"], url_path="mark-read")
    def mark_read(self, request):
        n = self.get_queryset().filter(is_read=False).update(is_read=True)
        return Response({"updated": n})

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"count": self.get_queryset().filter(is_read=False).count()})
