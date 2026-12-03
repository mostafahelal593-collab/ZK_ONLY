"""إعدادات بيئة التطوير."""
from .base import *  # noqa: F401,F403
from .base import config

DEBUG = config("DEBUG", default=True, cast=bool)
ALLOWED_HOSTS = ["*"]
CORS_ALLOW_ALL_ORIGINS = True

# في التطوير: كاش في الذاكرة لتجنب الاعتماد على Redis
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# تنفيذ مهام Celery مباشرة عند عدم توفر Redis (اختياري)
CELERY_TASK_ALWAYS_EAGER = config("CELERY_TASK_ALWAYS_EAGER", default=False, cast=bool)

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
