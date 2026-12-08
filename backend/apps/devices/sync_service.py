"""خدمة مزامنة أجهزة ZKTeco"""
import logging
import uuid

from django.db import transaction
from django.utils import timezone

from apps.attendance.models import AttendanceRawLog
from apps.employees.models import Employee

from .models import DeviceConnectionLog, DeviceRecordFailure, DeviceSyncLog, ZKDevice
from .registry import get_adapter

logger = logging.getLogger("devices.sync")
PUNCH_MAP = {0: "check_in", 1: "check_out"}


class DeviceSyncService:
    def __init__(self, device: ZKDevice):
        self.device = device
        self.batch_id = str(uuid.uuid4())[:8]

    def sync(self, triggered_by: str = "scheduled", full: bool = False) -> DeviceSyncLog:
        """قراءة السجلات من الجهاز: full=True = كل السجلات المخزنة، وإلا من آخر مزامنة فقط."""
        sync_log = DeviceSyncLog.objects.create(device=self.device, sync_start=timezone.now(), is_full_read=full,
                                                status=DeviceSyncLog.Status.PARTIAL, triggered_by=triggered_by)
        try:
            adapter = get_adapter(self.device)
            with adapter:
                self.sync_clock(adapter)
                logs = adapter.get_attendance_logs(start_date=None if full else self.device.last_sync_at)
            stats = self._save_logs(logs, sync_log=sync_log)
            now = timezone.now()
            self.device.is_online, self.device.last_online_at, self.device.last_sync_at = True, now, now
            self.device.save(update_fields=["is_online", "last_online_at", "last_sync_at"])
            sync_log.status = DeviceSyncLog.Status.SUCCESS
            sync_log.records_fetched = len(logs)
            sync_log.records_new, sync_log.records_duplicate = stats["new"], stats["duplicate"]
            sync_log.records_failed, sync_log.records_matched = stats["failed"], stats["matched"]
            sync_log.records_unmatched = stats["unmatched"]
            DeviceConnectionLog.objects.create(device=self.device, event_type="sync_success",
                                               details={**stats, "full": full, "simulation": adapter.IS_SIMULATION})
            logger.info("✅ مزامنة ناجحة للجهاز %s: %s", self.device.name, stats)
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

    def sync_clock(self, adapter):
        """ضبط ساعة الجهاز على ساعة السيرفر (إن كان مفعّلاً للجهاز). الفشل لا يوقف المزامنة."""
        if not self.device.auto_sync_clock:
            return None
        try:
            drift = adapter.sync_clock()
        except Exception as e:  # noqa: BLE001
            logger.warning("تعذر ضبط ساعة الجهاز %s: %s", self.device.name, e)
            DeviceConnectionLog.objects.create(device=self.device, event_type="clock_sync_failed", details={"error": str(e)})
            return None
        if drift is None:
            return None
        self.device.last_clock_sync_at = timezone.now()
        self.device.last_clock_drift_seconds = int(round(drift))
        self.device.save(update_fields=["last_clock_sync_at", "last_clock_drift_seconds"])
        DeviceConnectionLog.objects.create(device=self.device, event_type="clock_synced",
                                           details={"drift_seconds": int(round(drift))})
        return drift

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
        stats = self._save_logs(raw_logs)
        return stats["new"], stats["duplicate"]

    @staticmethod
    def employee_map() -> dict:
        """رقم المستخدم على الجهاز ← الموظف (كل الموظفين غير المحذوفين، نشطين أو لا)."""
        return dict(Employee.objects.filter(device_user_id__isnull=False).values_list("device_user_id", "id"))

    def _save_logs(self, raw_logs, sync_log=None) -> dict:
        """
        يحفظ كل سجل يأتي من الجهاز في AttendanceRawLog بغض النظر عن ربطه بموظف (Idempotent):
        - المفتاح الفريد (الجهاز، رقم المستخدم، الوقت) ← get_or_create؛ الموجود = مكرر (لا حذف ولا تكرار).
        - رقم مستخدم غير مربوط ← match_status=unmatched (يظهر في شاشة المطابقة).
        - سجل تالف ← DeviceRecordFailure بالسبب.
        """
        stats = {"new": 0, "duplicate": 0, "failed": 0, "matched": 0, "unmatched": 0}
        emp_map = self.employee_map()
        prepared, failures = [], []
        for raw in raw_logs:
            if raw.error or raw.device_user_id is None or raw.timestamp is None:
                failures.append(DeviceRecordFailure(device=self.device, sync_log=sync_log, raw_data=raw.raw_data or {},
                                                    reason=(raw.error or "سجل ناقص البيانات")[:255]))
                continue
            ts = raw.timestamp if timezone.is_aware(raw.timestamp) else timezone.make_aware(raw.timestamp)
            prepared.append((raw, ts))
        if failures:
            DeviceRecordFailure.objects.bulk_create(failures)
            stats["failed"] = len(failures)

        existing = set()
        if prepared:  # تحميل الموجود دفعة واحدة (سريع بعد استيراد قاعدة بيانات ZK) ثم get_or_create للجديد فقط
            min_ts = min(ts for _, ts in prepared)
            existing = set(AttendanceRawLog.objects.filter(device=self.device, timestamp__gte=min_ts)
                           .values_list("device_user_id", "timestamp"))
        now = timezone.now()
        with transaction.atomic():
            for raw, ts in prepared:
                key = (raw.device_user_id, ts)
                if key in existing:
                    stats["duplicate"] += 1
                    continue
                emp_id = emp_map.get(raw.device_user_id)
                status = AttendanceRawLog.MatchStatus.MATCHED if emp_id else AttendanceRawLog.MatchStatus.UNMATCHED
                _obj, created = AttendanceRawLog.objects.get_or_create(
                    device=self.device, device_user_id=raw.device_user_id, timestamp=ts,
                    defaults={"employee_id": emp_id, "punch_type": PUNCH_MAP.get(raw.punch_type, "unknown"),
                              "is_duplicate": False, "raw_data": raw.raw_data, "sync_batch_id": self.batch_id,
                              "device_record_id": (raw.device_record_id or "")[:64], "match_status": status,
                              "matched_at": now if emp_id else None,
                              "match_note": "" if emp_id else "رقم المستخدم غير مربوط بموظف"})
                existing.add(key)
                if not created:
                    stats["duplicate"] += 1
                    continue
                stats["new"] += 1
                stats["matched" if emp_id else "unmatched"] += 1
        return stats
