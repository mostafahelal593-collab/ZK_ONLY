from django.db.models import Count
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
    queryset = (ZKDevice.objects.filter(is_deleted=False).select_related("branch")
                .annotate(raw_logs_total=Count("raw_logs")))
    filterset_fields = ["branch", "protocol", "is_active", "is_online"]

    def perform_destroy(self, instance):
        instance.is_deleted, instance.is_active, instance.deleted_at = True, False, timezone.now()
        instance.save()

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def sync(self, request, pk=None):
        """مزامنة يدوية فورية (async=true لإرسالها إلى Celery)."""
        device = self.get_object()
        full = str(request.data.get("full", "")).lower() == "true"
        if str(request.data.get("async", "")).lower() == "true":
            from .tasks import sync_device
            task = sync_device.delay(device.id, triggered_by="manual")
            return Response({"detail": "تمت جدولة المزامنة", "task_id": task.id}, status=202)
        log = DeviceSyncService(device).sync(triggered_by="manual", full=full)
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

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def pull_logs(self, request, pk=None):
        """سحب السجلات الآن من الجهاز (full=true لسحب كل السجلات المخزنة على الجهاز)."""
        device = self.get_object()
        full = str(request.data.get("full", "")).lower() == "true"
        log = DeviceSyncService(device).sync(triggered_by="manual", full=full)
        return Response(DeviceSyncLogSerializer(log).data, status=200 if log.status == "success" else 502)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def pull_users(self, request, pk=None):
        """سحب المستخدمين المسجلين على الجهاز وإنشاء الموظفين غير الموجودين."""
        device = self.get_object()
        create = str(request.data.get("create_missing", "true")).lower() != "false"
        try:
            result = DeviceSyncService(device).pull_users(create_missing=create)
        except Exception as e:  # noqa: BLE001
            DeviceConnectionLog.objects.create(device=device, event_type="pull_users_failed", details={"error": str(e)})
            return Response({"detail": f"فشل سحب المستخدمين: {e}"}, status=502)
        return Response({**result, "detail": "تم سحب المستخدمين من الجهاز"})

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


# ================== ADMS Push ==================
import logging  # noqa: E402

from django.utils import timezone as dj_tz  # noqa: E402
from rest_framework.views import APIView  # noqa: E402

from .adapters.adms_adapter import ADMSAdapter  # noqa: E402

adms_logger = logging.getLogger("devices.adms")


class ADMSPushView(APIView):
    """
    يستقبل بيانات الحضور المرسلة من جهاز ADMS تلقائياً.
    التحقق: device_id في الرابط + الرقم التسلسلي (SN في query أو serial_number في الجسم أو ترويسة X-Device-Serial).
    """
    permission_classes = []
    authentication_classes = []
    throttle_classes = []

    def post(self, request, device_id):
        serial = (request.query_params.get("SN") or request.headers.get("X-Device-Serial")
                  or (request.data.get("serial_number") if isinstance(request.data, dict) else None))
        device = ZKDevice.objects.filter(pk=device_id, is_active=True, protocol__in=["adms", "push"]).first()
        if not device or not serial or serial != device.serial_number:
            adms_logger.warning("ADMS push مرفوض للجهاز %s (SN=%s)", device_id, serial)
            return Response({"detail": "جهاز غير معروف أو رقم تسلسلي غير صحيح"}, status=403)

        payload = request.data if isinstance(request.data, dict) else request.body.decode("utf-8", "ignore")
        try:
            records = ADMSAdapter.parse_payload(payload)
        except (KeyError, ValueError) as e:
            return Response({"detail": f"صيغة بيانات غير صالحة: {e}"}, status=400)

        service = DeviceSyncService(device)
        new_count, dup_count = service.save_records(records)
        now = dj_tz.now()
        device.is_online, device.last_online_at, device.last_sync_at = True, now, now
        device.save(update_fields=["is_online", "last_online_at", "last_sync_at"])
        DeviceSyncLog.objects.create(device=device, sync_start=now, sync_end=now, status=DeviceSyncLog.Status.SUCCESS,
                                     records_fetched=len(records), records_new=new_count,
                                     records_duplicate=dup_count, triggered_by=DeviceSyncLog.Trigger.SCHEDULED)

        # تشغيل محرك الحضور async للأيام المتأثرة
        from apps.employees.models import Employee
        uid_map = dict(Employee.objects.filter(device_user_id__in=[r.device_user_id for r in records])
                       .values_list("device_user_id", "id"))
        pairs = sorted({(uid_map[r.device_user_id], dj_tz.localtime(r.timestamp).date().isoformat())
                        for r in records if r.device_user_id in uid_map})
        if pairs:
            from .tasks import process_employee_days
            try:
                process_employee_days.delay(pairs)
            except Exception as exc:  # noqa: BLE001  (Redis غير متاح)
                adms_logger.warning("تعذر جدولة المعالجة، تشغيل متزامن: %s", exc)
                process_employee_days(pairs)
        return Response({"received": len(records), "new": new_count, "duplicate": dup_count})
