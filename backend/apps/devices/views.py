from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, RolePermission

from .models import DeviceConnectionLog, DeviceSyncLog, ZKDevice
from .registry import get_adapter
from .serializers import DeviceConnectionLogSerializer, DeviceSyncLogSerializer, ZKDeviceSerializer
from .sync_service import DeviceSyncService


class ITWrite(IsAdminOrReadOnly):
    allowed_roles = ("it_admin",)


class ITOrHR(RolePermission):
    allowed_roles = ("it_admin", "hr_manager")


class ZKDeviceViewSet(viewsets.ModelViewSet):
    serializer_class = ZKDeviceSerializer
    permission_classes = [IsAuthenticated, ITWrite]
    queryset = ZKDevice.objects.filter(is_deleted=False).select_related("branch")
    filterset_fields = ["branch", "protocol", "is_active", "is_online"]

    def perform_destroy(self, instance):
        instance.is_deleted, instance.is_active, instance.deleted_at = True, False, timezone.now()
        instance.save()

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def sync(self, request, pk=None):
        """مزامنة يدوية فورية (async=true لإرسالها إلى Celery)."""
        device = self.get_object()
        if str(request.data.get("async", "")).lower() == "true":
            from .tasks import sync_device
            task = sync_device.delay(device.id, triggered_by="manual")
            return Response({"detail": "تمت جدولة المزامنة", "task_id": task.id}, status=202)
        log = DeviceSyncService(device).sync(triggered_by="manual")
        return Response(DeviceSyncLogSerializer(log).data, status=200 if log.status == "success" else 502)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def test_connection(self, request, pk=None):
        device = self.get_object()
        adapter = get_adapter(device)
        ok = adapter.test_connection()
        info = None
        if ok:
            try:
                with adapter:
                    i = adapter.get_device_info()
                    info = i.__dict__ if i else None
            except Exception:  # noqa: BLE001
                pass
        DeviceConnectionLog.objects.create(device=device, event_type="test_ok" if ok else "test_failed",
                                           details={"info": info})
        device.is_online = ok
        if ok:
            device.last_online_at = timezone.now()
        device.save(update_fields=["is_online", "last_online_at"])
        return Response({"connected": ok, "is_simulation": adapter.IS_SIMULATION, "device_info": info,
                         "detail": "الاتصال ناجح" if ok else "فشل الاتصال بالجهاز"})

    @action(detail=True, methods=["get"])
    def sync_logs(self, request, pk=None):
        qs = self.get_object().sync_logs.all()[:50]
        return Response(DeviceSyncLogSerializer(qs, many=True).data)

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def sync_all(self, request):
        from .tasks import sync_all_devices
        task = sync_all_devices.delay()
        return Response({"detail": "تمت جدولة مزامنة جميع الأجهزة", "task_id": task.id}, status=202)


class DeviceSyncLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DeviceSyncLogSerializer
    permission_classes = [IsAuthenticated]
    queryset = DeviceSyncLog.objects.select_related("device")
    filterset_fields = ["device", "status", "triggered_by"]


class DeviceConnectionLogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DeviceConnectionLogSerializer
    permission_classes = [IsAuthenticated]
    queryset = DeviceConnectionLog.objects.all()
    filterset_fields = ["device", "event_type"]
