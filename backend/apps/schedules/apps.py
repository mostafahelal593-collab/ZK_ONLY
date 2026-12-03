from django.apps import AppConfig


class SchedulesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.schedules"
    verbose_name = "الشيفتات والجداول الشهرية"

    def ready(self):
        from django.db.models.signals import post_migrate

        from .permissions import ensure_dept_heads_group
        post_migrate.connect(ensure_dept_heads_group, sender=self)
