from django.db.models import Count
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, RolePermission

from apps.attendance.models import AttendanceRawLog

from . import reconciliation
from .models import DeviceConnectionLog, DeviceSyncLog, EmployeeDevice, SyncFailureLog, ZKDevice
from .registry import get_adapter
from .serializers import (DeviceConnectionLogSerializer, DeviceSyncLogSerializer, EmployeeDeviceSerializer,
                          ZKDeviceSerializer)
from .sync_service import DeviceSyncService


class ITWrite(IsAdminOrReadOnly):
    allowed_roles = ("it_admin",)


class ITOrHR(RolePermission):
    allowed_roles = ("it_admin", "hr_manager")


def parse_date_range(data, required=False):
    """from_date/to_date بصيغة YYYY-MM-DD (اختيارية إلا لو required)."""
    from datetime import date
    out = []
    for k in ("from_date", "to_date"):
        v = data.get(k)
        if not v:
            if required:
                raise ValidationError({k: ["التاريخ مطلوب (YYYY-MM-DD)"]})
            out.append(None)
            continue
        try:
            out.append(date.fromisoformat(str(v)))
        except ValueError:
            raise ValidationError({k: ["صيغة التاريخ YYYY-MM-DD"]})
    if out[0] and out[1] and out[1] < out[0]:
        raise ValidationError({"to_date": ["تاريخ النهاية قبل البداية"]})
    return out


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
        """مزامنة يدوية. body: {"mode": "new"|"full"|"range", "from_date", "to_date"} (full=true للتوافق، async=true لـ Celery)."""
        device = self.get_object()
        mode = request.data.get("mode") or ("full" if str(request.data.get("full", "")).lower() == "true" else "new")
        if mode not in DeviceSyncService.MODES:
            raise ValidationError({"mode": ["الوضع: new أو full أو range"]})
        f, t = parse_date_range(request.data, required=(mode == "range"))
        if str(request.data.get("async", "")).lower() == "true" and mode == "new":
            from .tasks import sync_device
            task = sync_device.delay(device.id, triggered_by="manual")
            return Response({"detail": "تمت جدولة المزامنة", "task_id": task.id}, status=202)
        log = DeviceSyncService(device).sync(triggered_by="manual", mode=mode, from_date=f, to_date=t)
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
                    DeviceSyncService(device).sync_clock(adapter)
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
        mode = request.data.get("mode") or ("full" if full else "new")
        if mode not in DeviceSyncService.MODES:
            raise ValidationError({"mode": ["الوضع: new أو full أو range"]})
        f, t = parse_date_range(request.data, required=(mode == "range"))
        log = DeviceSyncService(device).sync(triggered_by="manual", mode=mode, from_date=f, to_date=t)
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

    # ---------- المطابقة (Reconciliation) ----------
    @action(detail=False, methods=["get"], url_path="reconciliation-summary")
    def reconciliation_summary(self, request):
        """ملخص المطابقة لكل الأجهزة."""
        return Response([reconciliation.device_summary(d) for d in ZKDevice.objects.filter(is_deleted=False)])

    @action(detail=True, methods=["get"])
    def reconciliation(self, request, pk=None):
        """ملخص جهاز + جدول السجلات مصفّى بالحالة (?status=matched|unmatched|duplicate|failed&page=1&page_size=50)."""
        device = self.get_object()
        status_f = request.query_params.get("status") or ""
        try:
            page = max(1, int(request.query_params.get("page", 1)))
            size = min(500, max(1, int(request.query_params.get("page_size", 50))))
        except ValueError:
            return Response({"detail": "رقم الصفحة غير صالح"}, status=400)
        off = (page - 1) * size
        fd, td = parse_date_range(request.query_params)
        if status_f == "failed":
            fq = reconciliation.filter_range(SyncFailureLog.objects.filter(device=device), "created_at", fd, td)
            total = fq.count()
            rows = [{"id": f"F{f.id}", "kind": "failure", "device_user_id": f.raw_data.get("user_id"),
                     "timestamp": f.raw_data.get("timestamp"), "match_status": "failed", "match_note": f.error_message,
                     "device_record_id": f.device_record_id, "employee": None, "employee_name": None}
                    for f in fq[off:off + size]]
        else:
            qs = reconciliation.filter_range(AttendanceRawLog.objects.filter(device=device), "timestamp", fd, td)
            qs = qs.select_related("employee").order_by("-timestamp")
            if status_f:
                if status_f not in AttendanceRawLog.MatchStatus.values:
                    return Response({"detail": "حالة غير معروفة"}, status=400)
                qs = qs.filter(match_status=status_f)
            uid = request.query_params.get("device_user_id")
            if uid and uid.isdigit():
                qs = qs.filter(device_user_id=int(uid))
            total = qs.count()
            rows = [{"id": r.id, "kind": "raw", "device_user_id": r.device_user_id, "timestamp": r.timestamp,
                     "punch_type": r.punch_type, "match_status": r.match_status, "match_note": r.match_note,
                     "device_record_id": r.device_record_id,
                     "employee": r.employee_id, "employee_name": r.employee.name_ar if r.employee else None}
                    for r in qs[off:off + size]]
        return Response({"summary": reconciliation.device_summary(device, fd, td), "count": total, "page": page,
                         "page_size": size, "results": rows})

    @action(detail=True, methods=["get"])
    def unmatched(self, request, pk=None):
        """أرقام المستخدمين على الجهاز غير المربوطة بموظف (مع عدد سجلاتها)."""
        return Response(reconciliation.unmatched_users(self.get_object()))

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def match(self, request, pk=None):
        """ربط رقم مستخدم على الجهاز بموظف ومعالجة سجلاته المعلقة. body: {device_user_id, employee_id}"""
        from apps.accounts.models import AuditLog
        from apps.employees.models import Employee
        device = self.get_object()
        errors = {}
        try:
            uid = int(request.data.get("device_user_id"))
        except (TypeError, ValueError):
            errors["device_user_id"] = ["رقم المستخدم على الجهاز مطلوب ويجب أن يكون رقماً"]
        emp = Employee.objects.filter(pk=request.data.get("employee_id")).first() if request.data.get("employee_id") else None
        if not emp:
            errors["employee_id"] = ["اختر موظفاً صحيحاً"]
        if errors:
            raise ValidationError(errors)
        other = Employee.all_objects.filter(device_user_id=uid).exclude(pk=emp.pk).first()
        if other:
            raise ValidationError({"device_user_id": [f"الرقم {uid} مربوط بالفعل بالموظف {other.name_ar}"]})
        if emp.device_user_id and emp.device_user_id != uid:
            raise ValidationError({"employee_id": [f"الموظف مربوط برقم آخر على الجهاز ({emp.device_user_id})"]})
        before = {"device_user_id": emp.device_user_id}
        if emp.device_user_id != uid:
            emp.device_user_id = uid
            emp.save(update_fields=["device_user_id"])
        linked, pairs = reconciliation.relink_unmatched([uid])
        mode = reconciliation.dispatch_processing(pairs)
        AuditLog.objects.create(user=request.user, action="device_user_match", model_name="employees.Employee",
                                object_id=emp.pk, previous_data=before,
                                new_data={"device_user_id": uid, "device_id": device.id, "linked_records": linked},
                                ip_address=request.META.get("REMOTE_ADDR"),
                                description=f"ربط رقم الجهاز {uid} بالموظف {emp.name_ar}")
        return Response({"detail": f"تم ربط {linked} سجل بالموظف {emp.name_ar}", "linked_records": linked,
                         "days_to_process": len(pairs), "processing": mode})

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def reprocess(self, request, pk=None):
        """زر «معالجة»: إعادة ربط السجلات المعلقة (لو أُضيف الموظف لاحقاً) وتشغيل المحرك للأيام المتأثرة."""
        from apps.accounts.models import AuditLog
        device = self.get_object()
        ids = request.data.get("device_user_ids")
        uids = None
        if ids:
            try:
                uids = [int(x) for x in ids]
            except (TypeError, ValueError):
                raise ValidationError({"device_user_ids": ["قائمة أرقام غير صالحة"]})
        else:
            uids = list(AttendanceRawLog.objects.filter(device=device, match_status="unmatched")
                        .values_list("device_user_id", flat=True).distinct())
        linked, pairs = reconciliation.relink_unmatched(uids)
        mode = reconciliation.dispatch_processing(pairs)
        AuditLog.objects.create(user=request.user, action="device_reprocess", model_name="devices.ZKDevice",
                                object_id=device.pk, new_data={"linked_records": linked, "days": len(pairs)},
                                ip_address=request.META.get("REMOTE_ADDR"), description="معالجة السجلات المعلقة")
        still = AttendanceRawLog.objects.filter(device=device, match_status="unmatched").count()
        return Response({"detail": f"تم ربط {linked} سجل — المتبقي معلّق: {still} (يحتاج ربط رقم المستخدم بموظف)",
                         "linked_records": linked, "still_pending": still, "days_to_process": len(pairs),
                         "processing": mode})

    @action(detail=True, methods=["post"], url_path="reprocess-range", permission_classes=[IsAuthenticated, ITOrHR])
    def reprocess_range(self, request, pk=None):
        """«إعادة المعالجة بالكامل» لفترة: ربط المعلّق + إعادة حساب كل (موظف، يوم) له بصمات على الجهاز في الفترة.
        لا يحذف أي سجل خام. الأيام المراجَعة يدوياً لا تُلمس (المحرك يتخطاها)."""
        from apps.accounts.models import AuditLog
        device = self.get_object()
        f, t = parse_date_range(request.data, required=True)
        if (t - f).days > 366:
            raise ValidationError({"to_date": ["الحد الأقصى سنة واحدة في المرة"]})
        start, end = reconciliation.date_bounds(f, t)
        uids = list(AttendanceRawLog.objects.filter(device=device, match_status="unmatched", timestamp__gte=start,
                                                    timestamp__lt=end).values_list("device_user_id", flat=True).distinct())
        linked, _ = reconciliation.relink_unmatched(uids) if uids else (0, [])
        pairs = reconciliation.range_pairs(device, f, t)
        mode = reconciliation.dispatch_processing(pairs)
        AuditLog.objects.create(user=request.user, action="device_reprocess_range", model_name="devices.ZKDevice",
                                object_id=device.pk, previous_data={"from": str(f), "to": str(t)},
                                new_data={"linked_records": linked, "days": len(pairs)},
                                ip_address=request.META.get("REMOTE_ADDR"), description="إعادة المعالجة بالكامل لفترة")
        return Response({"detail": f"تمت جدولة إعادة معالجة {len(pairs)} يوم/موظف — ربط {linked} سجل معلّق",
                         "linked_records": linked, "days_to_process": len(pairs), "processing": mode})

    @action(detail=True, methods=["get"])
    def sync_logs(self, request, pk=None):
        qs = self.get_object().sync_logs.all()[:50]
        return Response(DeviceSyncLogSerializer(qs, many=True).data)

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated, ITOrHR])
    def sync_all(self, request):
        from .tasks import sync_all_devices
        task = sync_all_devices.delay()
        return Response({"detail": "تمت جدولة مزامنة جميع الأجهزة", "task_id": task.id}, status=202)


class EmployeeDeviceViewSet(viewsets.ModelViewSet):
    """ربط الموظفين بالأجهزة. لا حذف: الإيقاف = active=False، والسجلات القديمة تبقى مربوطة بالموظف."""
    serializer_class = EmployeeDeviceSerializer
    permission_classes = [IsAuthenticated, ITOrHR]
    queryset = EmployeeDevice.objects.select_related("employee", "device")
    filterset_fields = ["employee", "device", "active"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def _audit(self, action_name, obj, before, after, desc):
        from apps.accounts.models import AuditLog
        AuditLog.objects.create(user=self.request.user, action=action_name, model_name="devices.EmployeeDevice",
                                object_id=obj.pk, previous_data=before, new_data=after, description=desc,
                                ip_address=self.request.META.get("REMOTE_ADDR"))

    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        emp, dev = s.validated_data["employee"], s.validated_data["device"]
        link = EmployeeDevice.objects.filter(employee=emp, device=dev).first()
        before = {"active": link.active} if link else None
        if link:
            link.active, link.deactivated_at, link.assigned_by = True, None, request.user
            link.save(update_fields=["active", "deactivated_at", "assigned_by"])
        else:
            link = EmployeeDevice.objects.create(employee=emp, device=dev, assigned_by=request.user,
                                                 note=s.validated_data.get("note", ""))
        self._audit("employee_device_link", link, before, {"active": True, "device": dev.id}, f"ربط {emp.name_ar} بالجهاز {dev.name}")
        return Response(EmployeeDeviceSerializer(link).data, status=201)

    def perform_update(self, serializer):
        before = {"active": serializer.instance.active}
        active = serializer.validated_data.get("active", serializer.instance.active)
        obj = serializer.save(deactivated_at=None if active else (serializer.instance.deactivated_at or timezone.now()))
        self._audit("employee_device_update", obj, before, {"active": obj.active}, "تعديل ربط موظف بجهاز")

    @action(detail=False, methods=["post"])
    def transfer(self, request):
        """تغيير جهاز الموظف: body {employee, from_device, to_device} ← القديم active=False والجديد active=True."""
        from apps.employees.models import Employee
        emp = Employee.objects.filter(pk=request.data.get("employee")).first()
        old = ZKDevice.objects.filter(pk=request.data.get("from_device"), is_deleted=False).first()
        new = ZKDevice.objects.filter(pk=request.data.get("to_device"), is_deleted=False).first()
        errs = {k: ["مطلوب"] for k, v in (("employee", emp), ("from_device", old), ("to_device", new)) if not v}
        if not errs and old.pk == new.pk:
            errs["to_device"] = ["الجهاز الجديد هو نفس القديم"]
        if errs:
            raise ValidationError(errs)
        now = timezone.now()
        EmployeeDevice.objects.filter(employee=emp, device=old, active=True).update(active=False, deactivated_at=now)
        link, _ = EmployeeDevice.objects.get_or_create(employee=emp, device=new, defaults={"assigned_by": request.user})
        link.active, link.deactivated_at, link.assigned_by = True, None, request.user
        link.save(update_fields=["active", "deactivated_at", "assigned_by"])
        self._audit("employee_device_transfer", link, {"device": old.id}, {"device": new.id},
                    f"نقل {emp.name_ar} من {old.name} إلى {new.name}")
        kept = AttendanceRawLog.objects.filter(employee=emp).count()
        return Response({"detail": f"تم نقل الموظف إلى {new.name} — سجلاته السابقة ({kept}) باقية مربوطة به",
                         "link": EmployeeDeviceSerializer(link).data, "records_kept": kept})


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
        device.is_online, device.last_online_at, device.last_sync_at, device.last_sync_success = True, now, now, now
        device.save(update_fields=["is_online", "last_online_at", "last_sync_at", "last_sync_success"])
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
