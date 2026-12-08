"""
إعدادات ويندوز — تعمل بدون Docker أو Redis أو PostgreSQL أو Nginx.
الاستخدام: DJANGO_SETTINGS_MODULE=config.settings.windows (يضبطها run_windows.py و setup.ps1 تلقائياً).
"""
import os
from pathlib import Path

# تحميل ../.env.windows (الذي يولّده setup.ps1) قبل قراءة base.py لقيمه عبر decouple
_ROOT = Path(__file__).resolve().parents[3]  # مجلد البرنامج (فيه backend و frontend)
_env_file = Path(os.environ.get("DJANGO_ENV_FILE", _ROOT / ".env.windows"))
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8-sig").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _, _v = _line.partition("=")
            os.environ.setdefault(_k.strip(), _v.strip())

from .base import *  # noqa: F401, F403, E402
import dj_database_url  # noqa: E402

DEBUG = os.environ.get("DEBUG", "False").lower() == "true"

# شبكة محلية: الدخول من localhost أو من أي جهاز آخر بعنوان IP الخادم
ALLOWED_HOSTS = ["*"]
CORS_ALLOW_ALL_ORIGINS = True  # الواجهة تُخدم من نفس الخادم؛ هذا فقط لعدم حجب الوصول من الشبكة
CORS_ALLOW_CREDENTIALS = True
_port = os.environ.get("PORT", "8000")
CSRF_TRUSTED_ORIGINS = [f"http://localhost:{_port}", f"http://127.0.0.1:{_port}"] + [
    o.strip() for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()
]

# ---------------------------------------------------------------------------
# قاعدة البيانات — SQLite مدمجة (لا تحتاج تثبيت)
# ---------------------------------------------------------------------------
_DATA_DIR = _ROOT / "data"
_DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("DATABASE_URL") or f"sqlite:///{(_DATA_DIR / 'attendance.db').as_posix()}"
    )
}
if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
    DATABASES["default"].setdefault("OPTIONS", {})["timeout"] = 60  # انتظار القفل أثناء الاستيراد

# ---------------------------------------------------------------------------
# Celery بدون Redis: المهام القصيرة تُنفَّذ فوراً داخل الطلب، والاستيراد الطويل في خيط خلفي
# والمهام الدورية يشغّلها مجدول بسيط داخل run_windows.py
# ---------------------------------------------------------------------------
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_BEAT_SCHEDULE = {}
ZK_IMPORT_RUN_IN_THREAD = True

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tarabut"}}

# ---------------------------------------------------------------------------
# الواجهة الأمامية المبنية مسبقاً (frontend/dist) — تُخدم من Django نفسه
# ---------------------------------------------------------------------------
FRONTEND_DIST = _ROOT / "frontend" / "dist"
SERVE_SPA = True
WHITENOISE_ROOT = str(FRONTEND_DIST) if FRONTEND_DIST.exists() else None  # /assets/* و favicon
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# رفع ملفات حتى 1GB (بدون Nginx) — الملفات الكبيرة تُكتب على القرص لا في الذاكرة
DATA_UPLOAD_MAX_MEMORY_SIZE = None

# ---------------------------------------------------------------------------
# السجلات — مجلد logs بجوار البرنامج
# ---------------------------------------------------------------------------
_LOG_DIR = _ROOT / "logs"
_LOG_DIR.mkdir(parents=True, exist_ok=True)
for _h in ("file", "devices_file"):
    if _h in LOGGING["handlers"]:  # noqa: F405
        LOGGING["handlers"][_h]["filename"] = str(_LOG_DIR / Path(LOGGING["handlers"][_h]["filename"]).name)  # noqa: F405

# ---------------------------------------------------------------------------
# الأمان — شبكة محلية بدون شهادة SSL
# ---------------------------------------------------------------------------
# افتراضياً HTTP داخل الشبكة؛ لو اتركّبت شهادة على الخادم: USE_HTTPS=true يفعّل كل إعدادات HTTPS.
USE_HTTPS = os.environ.get("USE_HTTPS", "False").lower() == "true"
SECURE_SSL_REDIRECT = USE_HTTPS
SECURE_HSTS_SECONDS = 31536000 if USE_HTTPS else 0
SESSION_COOKIE_SECURE = USE_HTTPS
CSRF_COOKIE_SECURE = USE_HTTPS
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if not USE_HTTPS:
    # تحذيرات HTTPS غير منطبقة على تشغيل LAN عبر HTTP (تفعيلها يكسر تسجيل الدخول)
    SILENCED_SYSTEM_CHECKS = SILENCED_SYSTEM_CHECKS + ["security.W004", "security.W008", "security.W012", "security.W016"]  # noqa: F405
