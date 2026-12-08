from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("devices/sync-logs", views.DeviceSyncLogViewSet, basename="device-sync-log")
router.register("devices/connection-logs", views.DeviceConnectionLogViewSet, basename="device-connection-log")
router.register("devices/employee-links", views.EmployeeDeviceViewSet, basename="employee-device")
router.register("devices", views.ZKDeviceViewSet, basename="device")
urlpatterns = [
    path("devices/adms/push/<int:device_id>/", views.ADMSPushView.as_view(), name="adms-push"),
] + router.urls
