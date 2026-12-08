from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("public-holidays", views.PublicHolidayViewSet, basename="public-holiday")
router.register("weekly-offs", views.WeeklyOffViewSet, basename="weekly-off")
router.register("leave-types", views.LeaveTypeViewSet, basename="leave-type")
router.register("leave-balances", views.LeaveBalanceViewSet, basename="leave-balance")
router.register("leave-requests", views.LeaveRequestViewSet, basename="leave-request")
router.register("shift-overrides", views.ShiftOverrideViewSet, basename="shift-override")
router.register("daily-policies", views.DailyPolicyViewSet, basename="daily-policy")

urlpatterns = [
    path("leave-calendar/", views.leave_calendar, name="leave-calendar"),
    path("leave-me/", views.leaves_me, name="leaves-me"),
    path("policy-settings/", views.policy_settings, name="policy-settings"),
    path("", include(router.urls)),
]
