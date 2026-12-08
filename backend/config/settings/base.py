"""
الإعدادات الأساسية المشتركة لنظام الحضور الذكي وإدارة القوى العاملة.
"""
from datetime import timedelta
from pathlib import Path

import dj_database_url
from celery.schedules import crontab
from decouple import Csv, config
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = config("SECRET_KEY", default="insecure-dev-key-change-me")
DEBUG = config("DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="localhost,127.0.0.1", cast=Csv())

# ---------------------------------------------------------------------------
# التطبيقات
# ---------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
]
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.employees",
    "apps.shifts",
    "apps.devices",
    "apps.attendance",
    "apps.reports",
    "apps.notifications",
    "apps.zk_import",
    "apps.schedules",
    "apps.leaves",
    "apps.deductions",
    "apps.permits",
    "apps.payroll",
    "apps.portal",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.RequestIPMiddleware",
    "apps.core.middleware.AuditLogMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# قاعدة البيانات
# ---------------------------------------------------------------------------
DATABASES = {
    "default": dj_database_url.parse(
        config("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
        conn_max_age=600,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# المستخدم والمصادقة
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.CustomUser"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# اللغة والتوقيت
# ---------------------------------------------------------------------------
LANGUAGE_CODE = config("LANGUAGE_CODE", default="ar")
LANGUAGES = [("ar", _("العربية")), ("en", _("English"))]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = config("TIME_ZONE", default="Africa/Cairo")
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# الملفات الثابتة والوسائط
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# رفع ملفات كبيرة (قاعدة بيانات ZK حتى ~1GB): تُكتب على القرص مباشرة ولا تُحمّل في الذاكرة
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 20 * 1024 * 1024
ZK_IMPORT_MAX_UPLOAD_SIZE = config("ZK_IMPORT_MAX_UPLOAD_SIZE", default=1024 * 1024 * 1024, cast=int)
ZK_IMPORT_LOG_BATCH_SIZE = config("ZK_IMPORT_LOG_BATCH_SIZE", default=5000, cast=int)
FILE_UPLOAD_PERMISSIONS = 0o644
# الملفات الكبيرة تُكتب مؤقتاً على القرص (وليس في الذاكرة ولا في /tmp الصغير)
FILE_UPLOAD_TEMP_DIR = config("FILE_UPLOAD_TEMP_DIR", default=str(BASE_DIR / "media" / "tmp_uploads"))
Path(FILE_UPLOAD_TEMP_DIR).mkdir(parents=True, exist_ok=True)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardResultsPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {"anon": "30/minute", "user": "1000/minute", "login": "10/minute"},
    "EXCEPTION_HANDLER": "apps.core.exceptions.custom_exception_handler",
    "DATETIME_FORMAT": "%Y-%m-%dT%H:%M:%S%z",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=config("JWT_ACCESS_TOKEN_LIFETIME_MINUTES", default=60, cast=int)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=config("JWT_REFRESH_TOKEN_LIFETIME_DAYS", default=7, cast=int)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "نظام الحضور الذكي وإدارة القوى العاملة - API",
    "DESCRIPTION": "واجهة برمجية لنظام الحضور والانصراف وتكامل أجهزة ZKTeco للمركز الطبي",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}
# تحذيرات توليد توثيق OpenAPI للـ function views (تنزيل ملفات/PDF) — لا تؤثر على التشغيل
SILENCED_SYSTEM_CHECKS = ["drf_spectacular.W001", "drf_spectacular.W002"]

# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = config(
    "CORS_ALLOWED_ORIGINS", default="http://localhost:3000,http://127.0.0.1:3000", cast=Csv()
)
CORS_ALLOW_CREDENTIALS = True

# ---------------------------------------------------------------------------
# Redis و Celery
# ---------------------------------------------------------------------------
REDIS_URL = config("REDIS_URL", default="redis://localhost:6379/0")
CELERY_BROKER_URL = config("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = config("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60
CELERY_BEAT_SCHEDULE = {
    # تُعرَّف المهام الفعلية في المراحل اللاحقة (مزامنة الأجهزة، معالجة الحضور، الإشعارات)
    "sync-all-devices": {
        "task": "apps.devices.tasks.sync_all_devices",
        "schedule": crontab(minute="*/5"),
    },
    "process-daily-attendance": {
        "task": "apps.devices.tasks.process_daily_attendance",
        "schedule": crontab(minute=30, hour=1),
    },
    "freeze-daily-policies": {  # التجميد اليومي (وقته الفعلي من شاشة الإعدادات)
        "task": "apps.leaves.tasks.freeze_daily_policies",
        "schedule": crontab(minute="*/15"),
    },
    "permits-auto-approve": {  # موافقة تلقائية على الأذون بعد X ساعة (من إعدادات الموافقات)
        "task": "apps.permits.tasks.auto_approve_due",
        "schedule": crontab(minute="*/15"),
    },
    "daily-absence-report": {
        "task": "apps.notifications.tasks.send_daily_absence_report",
        "schedule": crontab(minute=0, hour=8),
    },
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

# ---------------------------------------------------------------------------
# WhatsApp Cloud API
# ---------------------------------------------------------------------------
WHATSAPP_API_TOKEN = config("WHATSAPP_API_TOKEN", default="")
WHATSAPP_PHONE_NUMBER_ID = config("WHATSAPP_PHONE_NUMBER_ID", default="")
WHATSAPP_API_VERSION = config("WHATSAPP_API_VERSION", default="v19.0")
WHATSAPP_DEFAULT_COUNTRY_CODE = config("WHATSAPP_DEFAULT_COUNTRY_CODE", default="20")

# ---------------------------------------------------------------------------
# ZKTeco
# ---------------------------------------------------------------------------
ZK_DEFAULT_PORT = config("ZK_DEFAULT_PORT", default=4370, cast=int)
ZK_DEFAULT_TIMEOUT = config("ZK_DEFAULT_TIMEOUT", default=30, cast=int)

# ---------------------------------------------------------------------------
# إعدادات سجل المراجعة
# ---------------------------------------------------------------------------
AUDIT_LOG_METHODS = ("POST", "PUT", "PATCH", "DELETE")
AUDIT_LOG_EXCLUDED_PATHS = ("/api/auth/refresh/", "/api/schema/", "/static/", "/media/")

# ---------------------------------------------------------------------------
# السجلات (Logging)
# ---------------------------------------------------------------------------
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "[{asctime}] {levelname} {name} {module}: {message}", "style": "{"},
        "simple": {"format": "{levelname} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": LOG_DIR / "app.log",
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
        "devices_file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": LOG_DIR / "devices.log",
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 5,
            "formatter": "verbose",
            "encoding": "utf-8",
        },
    },
    "root": {"handlers": ["console", "file"], "level": "INFO"},
    "loggers": {
        "django": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
        "apps": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
        "apps.devices": {"handlers": ["console", "devices_file"], "level": "INFO", "propagate": False},
        "celery": {"handlers": ["console", "file"], "level": "INFO", "propagate": False},
    },
}
PROBATION_PERIOD_DAYS = config("PROBATION_PERIOD_DAYS", default=90, cast=int)
ANNUAL_LEAVE_DAYS = config("ANNUAL_LEAVE_DAYS", default=21, cast=int)

# ---------------------------------------------------------------------------
# حساب الجداول الشهرية (apps.schedules)
# ---------------------------------------------------------------------------
SCHEDULE_NIGHT_START = config("SCHEDULE_NIGHT_START", default="22:00")  # بداية "السهر"
SCHEDULE_NIGHT_END = config("SCHEDULE_NIGHT_END", default="06:00")
SCHEDULE_FRIDAY_WEEKDAY = 4  # الجمعة في Python (الإثنين=0)

# B10: مجلد النسخ الاحتياطية (افتراضياً بجوار backend/)
BACKUP_DIR = config("BACKUP_DIR", default=str(BASE_DIR.parent / "backups"))
