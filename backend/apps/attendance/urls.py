from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("attendance/raw-logs", views.AttendanceRawLogViewSet, basename="raw-log")
router.register("attendance/transactions", views.AttendanceTransactionViewSet, basename="transaction")
router.register("attendance/violations", views.AttendanceViolationViewSet, basename="violation")
router.register("attendance/deductions", views.DeductionRequestViewSet, basename="deduction")
router.register("attendance/daily-summaries", views.AttendanceDailySummaryViewSet, basename="daily-summary")
urlpatterns = router.urls
