from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("shifts", views.ShiftViewSet, basename="shift")
router.register("shift-eligibilities", views.ShiftEligibilityViewSet, basename="shift-eligibility")
router.register("work-schedules", views.WorkScheduleViewSet, basename="work-schedule")
router.register("schedule-exceptions", views.ScheduleExceptionViewSet, basename="schedule-exception")
router.register("leaves", views.LeaveViewSet, basename="leave")
router.register("holidays", views.HolidayViewSet, basename="holiday")
urlpatterns = router.urls
