from celery import shared_task


@shared_task
def auto_approve_due():
    """موافقة تلقائية على الأذون المعلقة بعد المدة المحددة في إعدادات الموافقات (لو مضبوطة)."""
    from .services import auto_approve_due as run
    return run()
