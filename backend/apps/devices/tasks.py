"""مهام Celery لمزامنة الأجهزة ومعالجة الحضور"""
from celery import shared_task
from celery.utils.log import get_task_logger

logger = get_task_logger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def sync_device(self, device_id: int, triggered_by: str = "scheduled"):
    from .models import ZKDevice
    from .sync_service import DeviceSyncService
    try:
        device = ZKDevice.objects.get(id=device_id, is_active=True)
    except ZKDevice.DoesNotExist:
        logger.error("الجهاز %s غير موجود", device_id)
        return {"status": "not_found"}
    try:
        log = DeviceSyncService(device).sync(triggered_by=triggered_by)
        return {"status": log.status, "new_records": log.records_new}
    except Exception as exc:  # noqa: BLE001
        raise self.retry(exc=exc)


@shared_task
def sync_all_devices():
    from .models import ZKDevice
    ids = list(ZKDevice.objects.filter(is_active=True, is_deleted=False).values_list("id", flat=True))
    for i in ids:
        sync_device.delay(i, triggered_by="scheduled")
    logger.info("تم جدولة مزامنة %d جهاز", len(ids))
    return len(ids)


@shared_task
def process_daily_attendance(date_str: str = None):
    from datetime import date
    from apps.attendance.engine import AttendanceProcessor
    from apps.employees.models import Employee
    day = date.fromisoformat(date_str) if date_str else date.today()
    emps = Employee.objects.filter(is_active=True, is_deleted=False)
    ok = 0
    for emp in emps:
        try:
            AttendanceProcessor(emp, day).process()
            ok += 1
        except Exception as e:  # noqa: BLE001
            logger.error("خطأ في معالجة حضور %s: %s", emp.employee_id, e)
    logger.info("تمت معالجة %d/%d موظف", ok, emps.count())
    return ok


@shared_task
def process_employee_days(pairs: list):
    """معالجة حضور قائمة (employee_id, 'YYYY-MM-DD') - تُستدعى بعد استقبال بيانات ADMS."""
    from datetime import date
    from apps.attendance.engine import AttendanceProcessor
    from apps.employees.models import Employee
    done = 0
    for emp_id, d in pairs:
        emp = Employee.objects.filter(id=emp_id).first()
        if emp:
            AttendanceProcessor(emp, date.fromisoformat(d)).process()
            done += 1
    return done
