from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("shifts", views.ShiftTypeViewSet, basename="schedule-shift")
router.register("assignments", views.AssignmentViewSet, basename="schedule-assignment")
router.register("monthly", views.MonthlyScheduleViewSet, basename="schedule-monthly")
router.register("results", views.ResultViewSet, basename="schedule-result")
router.register("multipliers", views.MultiplierViewSet, basename="schedule-multiplier")

urlpatterns = [
    path("schedules/calculate/", views.calculate_view, name="schedule-calculate"),
    path("schedules/departments/", views.departments_view, name="schedule-departments"),
    path("schedules/me/", views.me_view, name="schedule-me"),
    path("schedules/", include(router.urls)),
]
