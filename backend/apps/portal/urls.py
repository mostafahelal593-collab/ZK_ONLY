from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("objections", views.ObjectionViewSet, basename="objection")

urlpatterns = [
    path("my-portal/", views.my_portal),
    path("dashboard/admin/", views.admin_dashboard),
    path("branches-summary/", views.branches_summary),
    path("pdf/attendance/<int:year>/<int:month>/", views.attendance_pdf),
    path("pdf/payroll/<int:year>/<int:month>/", views.payroll_pdf),
    path("pdf/payslip/<int:pk>/", views.payslip_pdf),
    path("system/backups/", views.backups),
    path("system/backups/<str:name>/", views.backup_download),
    path("employees-import/template/", views.import_template),
    path("employees-import/preview/", views.import_preview),
    path("employees-import/commit/", views.import_commit),
    path("", include(router.urls)),
]
