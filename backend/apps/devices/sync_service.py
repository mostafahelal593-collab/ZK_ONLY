"""خدمة مزامنة أجهزة ZKTeco"""
import logging
import uuid

from django.db import transaction
from django.utils import timezone

from apps.attendance.models import AttendanceRawLog
from apps.employees.models import Employee

from .models import DeviceConnectionLog, DeviceSyncLog, ZKDevice
from .registry import get_adapter

logger = logging.getLogger("devices.sync")
PUNCH_MAP = {0: "check_in", 1: "check_out"}


class DeviceSyncService:
    def __init__(self, device: ZKDevice):
        self.device = device
        self.batch_id = str(uuid.uuid4())[:8]

    def sync(self, triggered_by: str = "scheduled", full: bool = False) -> DeviceSyncLog:
        sync_log = DeviceSyncLog.objects.create(device=self.device, sync_start=timezone.now(),
                                                status=DeviceSyncLog.Status.PARTIAL, triggered_by=triggered_by)
        try:
            adapter = get_adapter(self.device)
            with adapter:
                logs = adapter.get_attendance_logs(start_date=None if full else self.device.last_sync_at)
                new_count, dup_count = self._save_logs(logs)
            now = timezone.now()
            self.device.is_online, self.device.last_online_at, self.device.last_sync_at = True, now, now
            self.device.save(update_fields=["is_online", "last_online_at", "last_sync_at"])
            sync_log.status = DeviceSyncLog.Status.SUCCESS
            sync_log.records_fetched, sync_log.records_new, sync_log.records_duplicate = len(logs), new_count, dup_count
            DeviceConnectionLog.objects.create(device=self.device, event_type="sync_success",
                                               details={"new": new_count, "simulation": adapter.IS_SIMULATION})
            logger.info("✅ مزامنة ناجحة للجهاز %s: %d سجل جديد", self.device.name, new_count)
        except Exception as e:  # noqa: BLE001
            logger.error("❌ فشل مزامنة الجهاز %s: %s", self.device.name, e)
            was_online = self.device.is_online
            self.device.is_online = False
            self.device.save(update_fields=["is_online"])
            if was_online:
                self._notify_offline(str(e))
            sync_log.status, sync_log.error_message = DeviceSyncLog.Status.FAILED, str(e)
            DeviceConnectionLog.objects.create(device=self.device, event_type="sync_failed", details={"error": str(e)})
        sync_log.sync_end = timezone.now()
        sync_log.save()
        return sync_log

    @transaction.atomic
    def _notify_offline(self, error: str) -> None:
        """إرسال تنبيه انفصال الجهاز عبر Celery (لا يُفشل المزامنة إن تعذر الإرسال)."""
        try:
            from apps.notifications.tasks import notify_device_offline
            notify_device_offline.delay(self.device.pk, error)
        except Exception as exc:  # noqa: BLE001
            logger.warning("تعذر جدولة تنبيه انفصال الجهاز %s: %s", self.device.name, exc)

    def pull_users(self, create_missing: bool = True) -> dict:
        """سحب المستخدمين من الجهاز وربطهم/إنشاؤهم كموظفين حسب رقم المستخدم على الجهاز."""
        adapter = get_adapter(self.device)
        with adapter:
            users = adapter.get_users()
        existing = set(Employee.all_objects.filter(device_user_id__in=[u.device_user_id for u in users])
                       .values_list("device_user_id", flat=True))
        created = 0
        if create_missing:
            for u in users:
                if u.device_user_id in existing:
                    continue
                Employee.objects.create(name_ar=u.name or f"موظف {u.device_user_id}", name_en=u.name,
                                        device_user_id=u.device_user_id, branch=self.device.branch,
                                        card_number=(u.card or "")[:50] if u.card not in ("0", 0) else "")
                existing.add(u.device_user_id)
                created += 1
        DeviceConnectionLog.objects.create(device=self.device, event_type="pull_users",
                                           details={"users": len(users), "created": created,
                                                    "simulation": adapter.IS_SIMULATION})
        return {"users_on_device": len(users), "employees_created": created,
                "already_linked": len(users) - created, "is_simulation": adapter.IS_SIMULATION}

    def save_records(self, raw_logs) -> tuple:
        """واجهة عامة لحفظ سجلات (تُستخدم أيضاً من ADMSPushView)."""
        return self._save_logs(raw_logs)

    def _save_logs(self, raw_logs) -> tuple:
        new_count = dup_count = 0
        emp_map = dict(Employee.objects.filter(device_user_id__isnull=False, is_active=True)
                       .values_list("device_user_id", "id"))
        prepared = [(raw, raw.timestamp if timezone.is_aware(raw.timestamp) else timezone.make_aware(raw.timestamp))
                    for raw in raw_logs]
        existing = set()
        if prepared:  # تحميل الموجود مسبقاً دفعة واحدة بدلاً من استعلام لكل سجل (مهم بعد استيراد قاعدة بيانات ZK)
            min_ts = min(ts for _, ts in prepared)
            existing = set(AttendanceRawLog.objects.filter(device=self.device, timestamp__gte=min_ts)
                           .values_list("device_user_id", "timestamp"))
        for raw, ts in prepared:
            if (raw.device_user_id, ts) in existing:
                dup_count += 1  # السجل موجود مسبقاً - لا يُكرّر (السجلات الخام لا تُعدّل)
                continue
            AttendanceRawLog.objects.create(
                device=self.device, employee_id=emp_map.get(raw.device_user_id), device_user_id=raw.device_user_id,
                timestamp=ts, punch_type=PUNCH_MAP.get(raw.punch_type, "unknown"), is_duplicate=False,
                raw_data=raw.raw_data, sync_batch_id=self.batch_id)
            existing.add((raw.device_user_id, ts))
            new_count += 1
        return new_count, dup_count
