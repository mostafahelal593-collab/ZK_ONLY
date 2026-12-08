from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import health, spa_index

admin.site.site_header = "نظام الحضور الذكي"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.employees.urls")),
    path("api/", include("apps.shifts.urls")),
    path("api/", include("apps.attendance.urls")),
    path("api/", include("apps.devices.urls")),
    path("api/", include("apps.reports.urls")),
    path("api/", include("apps.zk_import.urls")),
    path("api/", include("apps.schedules.urls")),
    path("api/", include("apps.leaves.urls")),
    path("api/", include("apps.deductions.urls")),
    path("api/", include("apps.permits.urls")),
    path("api/", include("apps.payroll.urls")),
    path("api/", include("apps.portal.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

if getattr(settings, "SERVE_SPA", False):
    # الواجهة الأمامية من نفس الخادم (ويندوز بدون Nginx): أي مسار ليس api/admin/static/media
    urlpatterns += [re_path(r"^(?!api/|admin/|static/|media/).*$", spa_index, name="spa")]
