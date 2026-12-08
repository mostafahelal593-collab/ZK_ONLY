"""مطابقة سجلات الأجهزة (Reconciliation): كل سجل من الجهاز = مربوط أو معلّق أو مكرر أو فاشل بسبب معلوم."""
import logging
import threading

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Max, Min
from django.utils import timezone

from apps.attendance.models import AttendanceRawLog
from apps.employees.models import Employee

from .models import DeviceSyncLog, SyncFailureLog, ZKDevice

logger = logging.getLogger("devices.reconciliation")
RL = AttendanceRawLog.MatchStatus


def date_bounds(from_date=None, to_date=None) -> tuple:
    """(بداية، نهاية حصرية) aware بالتوقيت المحلي لفترة تواريخ."""
    from datetime import datetime, time, timedelta
    tz = timezone.get_current_timezone()
    start = datetime.combine(from_date, time.min, tzinfo=tz) if from_date else None
    end = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=tz) if to_date else None
    return start, end


def filter_range(qs, field, from_date=None, to_date=None):
    start, end = date_bounds(from_date, to_date)
    if start:
        qs = qs.filter(**{f"{field}__gte": start})
    if end:
        qs = qs.filter(**{f"{field}__lt": end})
    return qs


def device_summary(device: ZKDevice, from_date=None, to_date=None) -> dict:
    raw = filter_range(AttendanceRawLog.objects.filter(device=device), "timestamp", from_date, to_date)
    by_status = dict(raw.values_list("match_status").annotate(c=Count("id")).values_list("match_status", "c"))
    fails = filter_range(SyncFailureLog.objects.filter(device=device), "created_at", from_date, to_date)
    failed = fails.count() + by_status.get(RL.FAILED, 0)
    last = DeviceSyncLog.objects.filter(device=device, status=DeviceSyncLog.Status.SUCCESS).order_by("-sync_start").first()
    last_full = (DeviceSyncLog.objects.filter(device=device, status=DeviceSyncLog.Status.SUCCESS, is_full_read=True)
                 .order_by("-sync_start").first())

    def _sync(s):
        if not s:
            return None
        accounted = s.records_new + s.records_duplicate + s.records_failed
        return {"id": s.id, "at": s.sync_start, "full": s.is_full_read, "fetched": s.records_fetched,
                "new": s.records_new, "duplicate": s.records_duplicate, "failed": s.records_failed,
                "matched": s.records_matched, "unmatched": s.records_unmatched,
                "unaccounted": s.records_fetched - accounted}

    return {
        "device_id": device.id, "device_name": device.name,
        "device_total": last_full.records_fetched if last_full else None,  # من آخر «قراءة كاملة»
        "imported": sum(by_status.values()),
        "processed": by_status.get(RL.MATCHED, 0),
        "pending": by_status.get(RL.UNMATCHED, 0),
        "duplicate": (last_full or last).records_duplicate if (last_full or last) else 0,
        "merged": by_status.get(RL.DUPLICATE, 0),
        "last_sync_success": device.last_sync_success,
        "range": {"from": str(from_date) if from_date else None, "to": str(to_date) if to_date else None},
        "failed": failed,
        "last_sync": _sync(last), "last_full_read": _sync(last_full),
        "last_clock_sync_at": device.last_clock_sync_at, "last_clock_drift_seconds": device.last_clock_drift_seconds,
    }


def unmatched_users(device: ZKDevice) -> list:
    rows = (AttendanceRawLog.objects.filter(device=device, match_status=RL.UNMATCHED)
            .values("device_user_id").annotate(records=Count("id"), first=Min("timestamp"), last=Max("timestamp"))
            .order_by("-records"))
    return list(rows)


def _affected_pairs(qs) -> list:
    tz = timezone.get_current_timezone()
    return sorted({(e, timezone.localtime(ts, tz).date().isoformat()) for e, ts in qs.values_list("employee_id", "timestamp")
                   if e})


def dispatch_processing(pairs: list) -> str:
    """تشغيل محرك الحضور للأيام المتأثرة في الخلفية (thread على Windows، Celery على السيرفر)."""
    if not pairs:
        return "none"
    from .tasks import process_employee_days
    if getattr(settings, "ZK_IMPORT_RUN_IN_THREAD", False):
        def _run():
            try:
                process_employee_days(pairs)
            except Exception as e:  # noqa: BLE001
                logger.exception("فشل معالجة الأيام بعد المطابقة: %s", e)
        threading.Thread(target=_run, daemon=True, name="reconcile-process").start()
        return "thread"
    try:
        process_employee_days.delay(pairs)
        return "celery"
    except Exception as e:  # noqa: BLE001
        logger.warning("Celery غير متاح، معالجة متزامنة: %s", e)
        process_employee_days(pairs)
        return "sync"


def range_pairs(device: ZKDevice, from_date, to_date) -> list:
    """كل أزواج (موظف، يوم) من سجلات الجهاز في الفترة — لإعادة المعالجة الكاملة."""
    return _affected_pairs(filter_range(AttendanceRawLog.objects.filter(device=device, employee__isnull=False,
                                                                        is_duplicate=False),
                                        "timestamp", from_date, to_date))


def relink_unmatched(device_user_ids=None) -> tuple:
    """إعادة محاولة ربط السجلات المعلقة (كل الأجهزة) بالموظفين حسب رقم المستخدم. يُرجع (عدد المربوط، أزواج المعالجة)."""
    emp_map = dict(Employee.objects.filter(device_user_id__isnull=False).values_list("device_user_id", "id"))
    qs = AttendanceRawLog.objects.filter(match_status=RL.UNMATCHED, device_user_id__in=list(emp_map))
    if device_user_ids is not None:
        qs = qs.filter(device_user_id__in=list(device_user_ids))
    linked, now = 0, timezone.now()
    with transaction.atomic():
        for uid in set(qs.values_list("device_user_id", flat=True)):
            linked += qs.filter(device_user_id=uid).update(employee_id=emp_map[uid], match_status=RL.MATCHED,
                                                           matched_at=now, match_note="ربط لاحق")
    pairs = _affected_pairs(AttendanceRawLog.objects.filter(matched_at=now, match_status=RL.MATCHED)) if linked else []
    return linked, pairs
