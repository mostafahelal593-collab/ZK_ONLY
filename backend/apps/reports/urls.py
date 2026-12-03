from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import ReportDataView, ReportExportView, ReportListView, ReportTemplateViewSet

router = DefaultRouter()
router.register("reports/templates", ReportTemplateViewSet, basename="report-template")

urlpatterns = router.urls + [
    path("reports/", ReportListView.as_view(), name="report-list"),
    path("reports/<str:report_key>/", ReportDataView.as_view(), name="report-data"),
    path("reports/<str:report_key>/data/", ReportDataView.as_view(), name="report-data-alias"),
    path("reports/<str:report_key>/export/", ReportExportView.as_view(), name="report-export"),
]
