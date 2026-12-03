from django.utils import timezone
from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, IsDeductionApprover, IsHREmployee

from .models import AttendanceDailySummary, AttendanceRawLog, AttendanceTransaction, AttendanceViolation, DeductionRequest
from .serializers import (
    AttendanceDailySummarySerializer, AttendanceRawLogSerializer, AttendanceTransactionSerializer,
    AttendanceViolationSerializer, DeductionRequestSerializer, ManualReviewSerializer, ProcessRequestSerializer,
)


class HRWrite(IsAdminOrReadOnly):
    allowed_roles = ("hr_manager", "hr_employee")


class DateRangeMixin:
    date_field = "date"

    def filter_dates(self, qs):
        p = self.request.query_params
        if p.get("from"):
            qs = qs.filter(**{f"{self.date_field}__gte": p["from"]})
        if p.get("to"):
            qs = qs.filter(**{f"{self.date_field}__lte": p["to"]})
        return qs


class AttendanceRawLogViewSet(DateRangeMixin, viewsets.ReadOnlyModelViewSet):
    """البصمات الخام - للقراءة فقط (لا تُعدّل ولا تُحذف)."""
    serializer_class = AttendanceRawLogSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["device", "employee", "device_user_id", "punch_type", "is_duplicate", "sync_batch_id"]
    date_field = "timestamp__date"

    def get_queryset(self):
        return self.filter_dates(AttendanceRawLog.objects.select_related("employee", "device"))


class AttendanceTransactionViewSet(DateRangeMixin, viewsets.ModelViewSet):
    serializer_class = AttendanceTransactionSerializer
    permission_classes = [IsAuthenticated, HRWrite]
    filter_backends = viewsets.ModelViewSet.filter_backends + [filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["employee", "shift", "status", "requires_review", "is_anomaly", "is_manually_reviewed",
                        "employee__branch", "employee__department"]
    search_fields = ["employee__name_ar", "employee__employee_id"]
    ordering_fields = ["date", "shift_match_confidence", "late_minutes"]

    def get_queryset(self):
        return self.filter_dates(AttendanceTransaction.objects.select_related("employee", "shift").prefetch_related("violations"))

    @action(detail=False, methods=["get"])
    def review_queue(self, request):
        """قائمة المعاملات التي تحتاج مراجعة يدوية."""
        qs = self.filter_queryset(self.get_queryset()).filter(requires_review=True, is_manually_reviewed=False)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, IsHREmployee])
    def review(self, request, pk=None):
        """مراجعة يدوية: تعديل الوردية/الحالة واعتماد القرار."""
        from apps.shifts.models import Shift
        tx = self.get_object()
        inp = ManualReviewSerializer(data=request.data)
        inp.is_valid(raise_exception=True)
        d = inp.validated_data
        if "shift" in d:
            tx.shift = Shift.objects.filter(pk=d["shift"]).first() if d["shift"] else None
        for f in ("status", "late_minutes", "early_departure_minutes", "notes"):
            if f in d:
                setattr(tx, f, d[f])
        expl = dict(tx.shift_match_explanation or {})
        expl.setdefault("manual_reviews", []).append({
            "by": request.user.username, "at": timezone.now().isoformat(),
            "changes": {k: v for k, v in d.items()},
        })
        tx.shift_match_explanation = expl
        tx.is_manually_reviewed, tx.requires_review = True, False
        tx.reviewed_by, tx.reviewed_at = request.user, timezone.now()
        tx.shift_match_method = "manual" if "shift" in d else tx.shift_match_method
        tx.save()
        return Response(self.get_serializer(tx).data)

    @action(detail=True, methods=["get"])
    def explanation(self, request, pk=None):
        tx = self.get_object()
        return Response({"confidence": tx.shift_match_confidence, "method": tx.shift_match_method,
                         "explanation": tx.shift_match_explanation})

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated, IsHREmployee])
    def process(self, request):
        """تشغيل محرك الحضور يدوياً ليوم معين (لموظف أو لجميع الموظفين)."""
        from apps.attendance.engine import AttendanceProcessor
        from apps.employees.models import Employee
        inp = ProcessRequestSerializer(data=request.data)
        inp.is_valid(raise_exception=True)
        d = inp.validated_data
        emps = Employee.objects.filter(is_active=True, is_deleted=False)
        if d.get("employee"):
            emps = emps.filter(pk=d["employee"])
        results, errors = [], []
        for emp in emps:
            try:
                dec = AttendanceProcessor(emp, d["date"]).process()
                results.append({"employee": emp.employee_id, "final_status": dec.final_status,
                                "shift": dec.best_match.shift.name_ar if dec.best_match else None,
                                "confidence": float(dec.best_match.confidence_score) if dec.best_match else 0,
                                "requires_review": dec.requires_manual_review})
            except Exception as e:  # noqa: BLE001
                errors.append({"employee": emp.employee_id, "error": str(e)})
        return Response({"processed": len(results), "errors": errors, "results": results})


class AttendanceViolationViewSet(viewsets.ModelViewSet):
    serializer_class = AttendanceViolationSerializer
    permission_classes = [IsAuthenticated, HRWrite]
    queryset = AttendanceViolation.objects.select_related("transaction")
    filterset_fields = ["violation_type", "is_excused", "requires_deduction", "transaction__employee"]

    @action(detail=True, methods=["post"])
    def excuse(self, request, pk=None):
        v = self.get_object()
        v.is_excused, v.excuse_reason, v.requires_deduction = True, request.data.get("reason", ""), False
        v.save()
        return Response(self.get_serializer(v).data)


class DeductionRequestViewSet(viewsets.ModelViewSet):
    serializer_class = DeductionRequestSerializer
    permission_classes = [IsAuthenticated, HRWrite]
    queryset = DeductionRequest.objects.select_related("employee")
    filterset_fields = ["employee", "status", "deduction_type"]

    def perform_create(self, serializer):
        serializer.save(requested_by=self.request.user)

    def _decide(self, request, new_status):
        obj = self.get_object()
        if obj.status != "pending":
            return Response({"detail": "تم اتخاذ قرار مسبقاً"}, status=status.HTTP_400_BAD_REQUEST)
        obj.status, obj.approved_by, obj.approved_at = new_status, request.user, timezone.now()
        obj.rejection_reason = request.data.get("reason", "") if new_status == "rejected" else ""
        obj.save()
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, IsDeductionApprover])
    def approve(self, request, pk=None):
        return self._decide(request, "approved")

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, IsDeductionApprover])
    def reject(self, request, pk=None):
        return self._decide(request, "rejected")


class AttendanceDailySummaryViewSet(DateRangeMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = AttendanceDailySummarySerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["employee"]

    def get_queryset(self):
        return self.filter_dates(AttendanceDailySummary.objects.all())
