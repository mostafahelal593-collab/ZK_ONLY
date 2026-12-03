# تحميل تطبيق Celery عند بدء Django لضمان تسجيل المهام المشتركة
from .celery import app as celery_app

__all__ = ("celery_app",)
