"""
فحص جاهزية الإنتاج: الإعدادات، قاعدة البيانات، Redis، WhatsApp، أجهزة ZKTeco.

    python manage.py verify_integrations
    python manage.py verify_integrations --whatsapp-test-to 01001234567   # يرسل قالب hello_world فعلياً
    python manage.py verify_integrations --skip-devices

فحص WhatsApp الافتراضي للقراءة فقط (لا يرسل رسائل).
"""
import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

OK, WARN, FAIL = "OK", "WARN", "FAIL"


class Command(BaseCommand):
    help = "فحص إعدادات الإنتاج وتكاملات WhatsApp وZKTeco"

    def add_arguments(self, parser):
        parser.add_argument("--whatsapp-test-to", default="", help="رقم لإرسال قالب hello_world تجريبي إليه")
        parser.add_argument("--skip-devices", action="store_true", help="تخطي فحص الأجهزة")

    def _report(self, status, title, detail=""):
        style = {OK: self.style.SUCCESS, WARN: self.style.WARNING, FAIL: self.style.ERROR}[status]
        self.stdout.write(style(f"[{status}] {title}") + (f" — {detail}" if detail else ""))
        self.results.append(status)

    def handle(self, *args, **opts):
        self.results = []
        self.stdout.write("=== فحص الإعدادات ===")
        self.check_settings()
        self.stdout.write("=== قاعدة البيانات و Redis ===")
        self.check_database()
        self.check_redis()
        self.stdout.write("=== WhatsApp Business Cloud API ===")
        self.check_whatsapp(opts["whatsapp_test_to"])
        if not opts["skip_devices"]:
            self.stdout.write("=== أجهزة ZKTeco ===")
            self.check_devices()

        fails, warns = self.results.count(FAIL), self.results.count(WARN)
        self.stdout.write(f"\nالنتيجة: {self.results.count(OK)} ناجح، {warns} تحذير، {fails} فشل")
        if fails:
            raise SystemExit(1)

    # ---------- الإعدادات ----------
    def check_settings(self):
        key = settings.SECRET_KEY or ""
        if "insecure" in key or "change-me" in key or "__GENERATE__" in key or len(key) < 40:
            self._report(FAIL, "SECRET_KEY", "ضعيف أو افتراضي — شغّل scripts/generate_env.sh")
        else:
            self._report(OK, "SECRET_KEY")
        self._report(FAIL if settings.DEBUG else OK, "DEBUG", "يجب أن يكون False في الإنتاج" if settings.DEBUG else "False")
        hosts = [h for h in settings.ALLOWED_HOSTS if h not in ("localhost", "127.0.0.1")]
        if not hosts or "*" in hosts or any("example.com" in h for h in hosts):
            self._report(WARN, "ALLOWED_HOSTS", f"لم يُضبط نطاق حقيقي: {settings.ALLOWED_HOSTS}")
        else:
            self._report(OK, "ALLOWED_HOSTS", ", ".join(hosts))
        csrf = getattr(settings, "CSRF_TRUSTED_ORIGINS", [])
        self._report(OK if csrf else WARN, "CSRF_TRUSTED_ORIGINS", ", ".join(csrf) or "فارغ — تسجيل دخول لوحة الإدارة قد يفشل")
        if not getattr(settings, "SECURE_SSL_REDIRECT", False):
            self._report(WARN, "HTTPS", "SECURE_SSL_REDIRECT=False — فعّله بعد تركيب شهادة SSL")
        else:
            self._report(OK, "HTTPS", "التحويل إلى HTTPS مفعّل")

    def check_database(self):
        try:
            with connection.cursor() as c:
                c.execute("SELECT 1")
            vendor = connection.vendor
            self._report(OK if vendor == "postgresql" else WARN, "قاعدة البيانات",
                         vendor if vendor == "postgresql" else f"{vendor} — الإنتاج يتطلب PostgreSQL")
        except Exception as e:  # noqa: BLE001
            self._report(FAIL, "قاعدة البيانات", str(e)[:200])

    def check_redis(self):
        try:
            import redis
            redis.Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=5).ping()
            self._report(OK, "Redis / Celery broker", settings.CELERY_BROKER_URL)
        except Exception as e:  # noqa: BLE001
            self._report(FAIL, "Redis / Celery broker", str(e)[:200])

    # ---------- WhatsApp ----------
    def check_whatsapp(self, test_to):
        from apps.notifications.whatsapp_service import WhatsAppService
        svc = WhatsAppService()
        if not svc.is_configured:
            self._report(WARN, "WhatsApp", "غير مُعدّ (WHATSAPP_API_TOKEN / WHATSAPP_PHONE_NUMBER_ID) — الإشعارات معطلة")
            return
        try:
            r = requests.get(f"{svc.base_url}/{svc.phone_number_id}",
                             params={"fields": "display_phone_number,verified_name,quality_rating"},
                             headers={"Authorization": f"Bearer {svc.token}"}, timeout=20)
        except requests.RequestException as e:
            self._report(FAIL, "WhatsApp", f"تعذّر الاتصال بـ graph.facebook.com: {e}")
            return
        if r.status_code != 200:
            msg = r.json().get("error", {}).get("message", r.text[:200]) if r.headers.get("content-type", "").startswith("application/json") else r.text[:200]
            self._report(FAIL, "WhatsApp", f"HTTP {r.status_code}: {msg}")
            return
        info = r.json()
        self._report(OK, "WhatsApp", f"{info.get('verified_name', '?')} | {info.get('display_phone_number', '?')} | الجودة: {info.get('quality_rating', '?')}")
        if test_to:
            try:
                res = svc.send_template_message(test_to, "hello_world", language="en_US")
                self._report(OK, "WhatsApp رسالة تجريبية", f"أُرسلت إلى {svc.normalize_phone(test_to)} (id: {res.get('messages', [{}])[0].get('id', '?')})")
            except Exception as e:  # noqa: BLE001
                self._report(FAIL, "WhatsApp رسالة تجريبية", str(e)[:200])

    # ---------- ZKTeco ----------
    def check_devices(self):
        from apps.devices.models import ZKDevice
        from apps.devices.registry import get_adapter
        devices = ZKDevice.objects.filter(is_active=True, is_deleted=False)
        if not devices.exists():
            self._report(WARN, "أجهزة ZKTeco", "لا توجد أجهزة مُضافة — أضفها من الواجهة: الأجهزة ← إضافة جهاز")
            return
        for d in devices:
            label = f"{d.name} ({d.protocol} {d.ip_address or ''})".strip()
            if d.protocol == "mock":
                self._report(WARN, label, "جهاز محاكاة للاختبار — احذفه أو عطّله في الإنتاج")
                continue
            if d.protocol in ("adms", "push"):
                when = d.last_sync_at.strftime("%Y-%m-%d %H:%M") if d.last_sync_at else "لم يرسل بيانات بعد"
                self._report(OK if d.last_sync_at else WARN, label, f"الجهاز يرسل للسيرفر — آخر استلام: {when}")
                continue
            try:
                ok = get_adapter(d).test_connection()
                self._report(OK if ok else FAIL, label, "متصل" if ok else "لا يستجيب — تحقق من IP/المنفذ/كلمة مرور الاتصال (Comm Key)")
            except Exception as e:  # noqa: BLE001
                self._report(FAIL, label, str(e)[:200])
