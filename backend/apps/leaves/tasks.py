from celery import shared_task


@shared_task
def freeze_daily_policies(date_str: str = None, force: bool = False):
    """تجميد اليوم لكل الموظفين النشطين. يُستدعى دورياً؛ ينفّذ بعد وقت التجميد المضبوط في الإعدادات
    (افتراضياً 00:00). Idempotent: يُنشئ الناقص فقط (ويغطي الموظفين المضافين خلال اليوم)."""
    from datetime import date

    from django.utils import timezone

    from .models import AttendancePolicySettings
    from .snapshot import freeze_day
    if date_str:
        return freeze_day(date.fromisoformat(date_str))
    now = timezone.localtime()
    cfg = AttendancePolicySettings.get()
    if not force and (now.hour, now.minute) < (cfg.snapshot_hour, cfg.snapshot_minute):
        return 0
    return freeze_day(now.date())
