"""
خدمة WhatsApp Business Cloud API الرسمية (Meta).
تتطلب: WHATSAPP_API_TOKEN و WHATSAPP_PHONE_NUMBER_ID في متغيرات البيئة،
وقوالب رسائل معتمدة مسبقاً من Meta بنفس الأسماء المستخدمة هنا.
"""
import logging

import requests
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger("notifications.whatsapp")


class WhatsAppNotConfigured(Exception):
    """تُرفع عند غياب بيانات اعتماد WhatsApp."""


class WhatsAppService:
    TEMPLATE_MAP = {
        "late": "attendance_late_alert",
        "absent": "attendance_absent_alert",
        "missing_checkout": "attendance_missing_checkout",
        "device_offline": "device_offline_alert",
        "daily_absence_report": "daily_absence_report",
    }

    def __init__(self):
        self.token = getattr(settings, "WHATSAPP_API_TOKEN", "")
        self.phone_number_id = getattr(settings, "WHATSAPP_PHONE_NUMBER_ID", "")
        version = getattr(settings, "WHATSAPP_API_VERSION", "v19.0")
        self.base_url = f"https://graph.facebook.com/{version}"

    @property
    def is_configured(self) -> bool:
        return bool(self.token and self.phone_number_id)

    @staticmethod
    def normalize_phone(phone: str) -> str:
        """تحويل الرقم لصيغة دولية بدون + (مثال: 01001234567 → 201001234567)."""
        p = "".join(ch for ch in (phone or "") if ch.isdigit())
        if p.startswith("00"):
            p = p[2:]
        elif p.startswith("0"):
            p = getattr(settings, "WHATSAPP_DEFAULT_COUNTRY_CODE", "20") + p[1:]
        return p

    def send_template_message(self, to_phone: str, template_name: str, language: str = "ar",
                              components: list | None = None) -> dict:
        """إرسال رسالة قالب مسبق الموافقة."""
        if not self.is_configured:
            raise WhatsAppNotConfigured("بيانات WhatsApp غير مُعدّة (WHATSAPP_API_TOKEN / WHATSAPP_PHONE_NUMBER_ID)")
        payload = {
            "messaging_product": "whatsapp",
            "to": self.normalize_phone(to_phone),
            "type": "template",
            "template": {"name": template_name, "language": {"code": language}, "components": components or []},
        }
        try:
            response = requests.post(
                f"{self.base_url}/{self.phone_number_id}/messages",
                headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
                json=payload, timeout=30,
            )
            response.raise_for_status()
            return response.json()
        except requests.HTTPError as e:
            body = e.response.text if e.response is not None else ""
            logger.error("خطأ WhatsApp HTTP: %s | %s", e, body[:500])
            raise
        except Exception as e:  # noqa: BLE001
            logger.error("خطأ WhatsApp: %s", e)
            raise

    @staticmethod
    def _body(*values) -> list:
        return [{"type": "body", "parameters": [{"type": "text", "text": str(v)} for v in values]}]

    def send_attendance_alert(self, employee_phone: str, employee_name: str, alert_type: str, details: dict):
        """إرسال تنبيه حضور (تأخير / غياب / بصمة خروج مفقودة)."""
        template = self.TEMPLATE_MAP.get(alert_type, "attendance_general_alert")
        return self.send_template_message(
            employee_phone, template, "ar",
            self._body(employee_name, details.get("date", ""), details.get("minutes", "")),
        )

    def send_and_log(self, to_phone: str, template_key: str, params: list, message_text: str,
                     employee=None, user=None) -> bool:
        """يرسل ويسجل النتيجة في NotificationHistory. يعيد True عند النجاح."""
        from .models import NotificationHistory

        hist = NotificationHistory.objects.create(
            recipient_employee=employee, recipient_user=user,
            channel=NotificationHistory.Channel.WHATSAPP, message_sent=message_text, status="pending",
        )
        try:
            self.send_template_message(to_phone, self.TEMPLATE_MAP.get(template_key, template_key), "ar", self._body(*params))
            hist.status, hist.sent_at = "sent", timezone.now()
            ok = True
        except Exception as e:  # noqa: BLE001
            hist.status, hist.error_message = "failed", str(e)[:1000]
            ok = False
        hist.save(update_fields=["status", "sent_at", "error_message"])
        return ok
