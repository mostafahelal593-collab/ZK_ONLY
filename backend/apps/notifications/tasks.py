"""مهام Celery للإشعارات: تقرير الغياب اليومي وتنبيه انفصال الأجهزة."""
import logging
from datetime import date, timedelta

from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone

from .whatsapp_service import WhatsAppService

logger = logging.getLogger("notifications")

MANAGER_ROLES = ("super_admin", "hr_manager", "it_admin")


def _managers(roles=MANAGER_ROLES):
    """المستخدمون النشطون ذوو الأدوار الإدارية ولديهم رقم هاتف."""
    User = get_user_model()
    return User.objects.filter(is_active=True, role__in=roles).exclude(phone="")


@shared_task(name="apps.notifications.tasks.send_daily_absence_report")
def send_daily_absence_report(target_date: str | None = None) -> dict:
    """مهمة يومية: ترسل لمديري الموارد البشرية ملخص الغياب، وللموظف الغائب تنبيهاً."""
    from apps.attendance.models import AttendanceTransaction

    d = date.fromisoformat(target_date) if target_date else timezone.localdate() - timedelta(days=1)
    qs = AttendanceTransaction.objects.filter(date=d).select_related("employee", "employee__branch")
    absent = qs.filter(status=AttendanceTransaction.Status.ABSENT)
    late = qs.filter(status=AttendanceTransaction.Status.LATE).count()
    missing = qs.filter(status=AttendanceTransaction.Status.MISSING_CHECKOUT).count()

    svc = WhatsAppService()
    result = {"date": d.isoformat(), "absent": absent.count(), "late": late, "missing_checkout": missing,
              "sent": 0, "failed": 0, "configured": svc.is_configured}
    if not svc.is_configured:
        logger.warning("تقرير الغياب %s: WhatsApp غير مُعدّ، تم تخطي الإرسال", d)
        return result

    names = "، ".join(t.employee.name_ar for t in absent[:20]) or "لا يوجد"
    text = f"تقرير غياب {d}: غائب {result['absent']}، متأخر {late}، خروج مفقود {missing}. {names}"
    for user in _managers(("super_admin", "hr_manager")):
        ok = svc.send_and_log(user.phone, "daily_absence_report",
                              [d.isoformat(), result["absent"], late, missing], text, user=user)
        result["sent" if ok else "failed"] += 1

    for tx in absent:
        phone = tx.employee.whatsapp_number or tx.employee.phone
        if phone:
            ok = svc.send_and_log(phone, "absent", [tx.employee.name_ar, d.isoformat(), ""],
                                  f"تنبيه غياب {tx.employee.name_ar} بتاريخ {d}", employee=tx.employee)
            result["sent" if ok else "failed"] += 1
    logger.info("تقرير الغياب اليومي: %s", result)
    return result


@shared_task(name="apps.notifications.tasks.notify_device_offline")
def notify_device_offline(device_id: int, error: str = "") -> dict:
    """تُستدعى عند انفصال جهاز (تحول من متصل إلى غير متصل): ترسل تنبيهاً لمسؤولي النظام."""
    from apps.devices.models import ZKDevice

    device = ZKDevice.objects.filter(pk=device_id).select_related("branch").first()
    if not device:
        return {"error": "device not found"}
    svc = WhatsAppService()
    result = {"device": device.name, "sent": 0, "failed": 0, "configured": svc.is_configured}
    if not svc.is_configured:
        logger.warning("الجهاز %s غير متصل - WhatsApp غير مُعدّ", device.name)
        return result
    when = timezone.localtime().strftime("%Y-%m-%d %H:%M")
    branch = device.branch.name_ar if device.branch else "-"
    text = f"⚠️ انقطع الاتصال بجهاز البصمة {device.name} ({device.ip_address}) - فرع {branch} - {when}. {error[:200]}"
    for user in _managers(("super_admin", "it_admin")):
        ok = svc.send_and_log(user.phone, "device_offline", [device.name, branch, when], text, user=user)
        result["sent" if ok else "failed"] += 1
    return result
