from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("devices/sync-logs", views.DeviceSyncLogViewSet, basename="device-sync-log")
router.register("devices/connection-logs", views.DeviceConnectionLogViewSet, basename="device-connection-log")
router.register("devices", views.ZKDeviceViewSet, basename="device")
urlpatterns = router.urls
