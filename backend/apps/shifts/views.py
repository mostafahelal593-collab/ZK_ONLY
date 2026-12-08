from django.utils import timezone
from rest_framework import filters, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly
from apps.attendance.models import Holiday, Leave

from .models import ScheduleException, Shift, ShiftEligibility, WorkSchedule
from .serializers import (
    HolidaySerializer, LeaveSerializer, ScheduleExceptionSerializer, ShiftEligibilitySerializer,
    ShiftSerializer, WorkScheduleSerializer,
)


class HRWrite(IsAdminOrReadOnly):
    allowed_roles = ("hr_manager", "hr_employee")


class Base(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HRWrite]
    filter_backends = viewsets.ModelViewSet.filter_backends + [filters.SearchFilter, filters.OrderingFilter]


class ShiftViewSet(Base):
    serializer_class = ShiftSerializer
    queryset = Shift.objects.filter(is_deleted=False)
    search_fields = ["name_ar", "name_en", "code"]
    filterset_fields = ["shift_type", "is_active", "is_overnight", "is_flexible"]

    def perform_destroy(self, instance):
        instance.is_deleted, instance.is_active, instance.deleted_at = True, False, timezone.now()
        instance.save()


class ShiftEligibilityViewSet(Base):
    serializer_class = ShiftEligibilitySerializer
    queryset = ShiftEligibility.objects.select_related("shift", "employee")
    filterset_fields = ["employee", "shift", "is_active"]


class WorkScheduleViewSet(Base):
    serializer_class = WorkScheduleSerializer
    queryset = WorkSchedule.objects.filter(is_deleted=False).order_by("id").prefetch_related("days")
    filterset_fields = ["schedule_type", "work_group", "is_active"]


class ScheduleExceptionViewSet(Base):
    serializer_class = ScheduleExceptionSerializer
    queryset = ScheduleException.objects.select_related("employee", "shift")
    filterset_fields = ["employee", "date", "exception_type"]

    def perform_create(self, serializer):
        serializer.save(approved_by=self.request.user)


class LeaveViewSet(Base):
    serializer_class = LeaveSerializer
    queryset = Leave.objects.select_related("employee")
    filterset_fields = ["employee", "leave_type", "status"]

    def _decide(self, request, new_status):
        leave = self.get_object()
        if leave.status != "pending":
            return Response({"detail": "تم اتخاذ قرار بشأن هذه الإجازة مسبقاً"}, status=400)
        leave.status, leave.approved_by, leave.approved_at = new_status, request.user, timezone.now()
        leave.save()
        return Response(LeaveSerializer(leave).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decide(request, "approved")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decide(request, "rejected")


class HolidayViewSet(Base):
    serializer_class = HolidaySerializer
    queryset = Holiday.objects.all()
    filterset_fields = ["date", "is_recurring", "holiday_type"]
