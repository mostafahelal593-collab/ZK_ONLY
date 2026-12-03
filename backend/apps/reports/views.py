"""واجهات التقارير: القائمة، البيانات، والتصدير (Excel / PDF)."""
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .generators import REPORTS, get_report
from .models import ReportTemplate
from .serializers import ReportTemplateSerializer

ALLOWED_FILTERS = {"date", "date_from", "date_to", "month", "year", "branch", "department", "employee", "device"}
CONTENT_TYPES = {
    "excel": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "pdf": ("application/pdf", "pdf"),
}


def _filters(request) -> dict:
    qp = request.query_params
    f = {k: v for k, v in qp.items() if k in ALLOWED_FILTERS and v not in ("", None)}
    # دعم start_date/end_date (أسماء الواجهة) كبديل لـ date_from/date_to
    if qp.get("start_date"):
        f.setdefault("date_from", qp["start_date"])
        f.setdefault("date", qp["start_date"])
    if qp.get("end_date"):
        f.setdefault("date_to", qp["end_date"])
    return f


def _scoped_filters(request) -> dict:
    """مدير الفرع/القسم يرى نطاقه فقط."""
    f = _filters(request)
    u = request.user
    if getattr(u, "role", None) == "branch_manager" and u.branch_id:
        f["branch"] = u.branch_id
    if getattr(u, "role", None) == "dept_manager" and u.department_id:
        f["department"] = u.department_id
    return f


class ReportListView(APIView):
    """قائمة التقارير المتاحة مع الفلاتر المدعومة لكل تقرير."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response([cls.meta() for cls in REPORTS.values()])


class ReportDataView(APIView):
    """GET /api/reports/<key>/?date_from=&date_to=&branch=... → بيانات JSON."""
    permission_classes = [IsAuthenticated]

    def get(self, request, report_key):
        try:
            report = get_report(report_key)
        except KeyError:
            return Response({"detail": "التقرير غير موجود"}, status=404)
        try:
            return Response(report.get_data(_scoped_filters(request)))
        except ValueError as e:
            return Response({"detail": str(e)}, status=400)


class ReportExportView(APIView):
    """GET /api/reports/<key>/export/?format=excel|pdf → ملف للتحميل."""
    permission_classes = [IsAuthenticated]

    def perform_content_negotiation(self, request, force=False):
        # ?format=excel|pdf ليس صيغة DRF renderer، لذا نتجاوز التفاوض الافتراضي
        return super().perform_content_negotiation(request, force=True)

    def get(self, request, report_key):
        fmt = request.query_params.get("export_format") or request.query_params.get("format", "excel")
        fmt = "excel" if fmt in ("xlsx", "excel") else fmt
        if fmt not in CONTENT_TYPES:
            return Response({"detail": "الصيغة يجب أن تكون excel أو pdf"}, status=400)
        try:
            report = get_report(report_key)
        except KeyError:
            return Response({"detail": "التقرير غير موجود"}, status=404)
        try:
            buf = report.to_excel(_scoped_filters(request)) if fmt == "excel" else report.to_pdf(_scoped_filters(request))
        except ValueError as e:
            return Response({"detail": str(e)}, status=400)
        ctype, ext = CONTENT_TYPES[fmt]
        resp = HttpResponse(buf.getvalue(), content_type=ctype)
        resp["Content-Disposition"] = f'attachment; filename="{report_key}_{timezone.localdate():%Y%m%d}.{ext}"'
        return resp


class ReportTemplateViewSet(viewsets.ModelViewSet):
    """قوالب التقارير المحفوظة (الخاصة بالمستخدم + المشتركة)."""
    serializer_class = ReportTemplateSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        u = self.request.user
        return ReportTemplate.objects.filter(Q(owner=u) | Q(is_shared=True))

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)
