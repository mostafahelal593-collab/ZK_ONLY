from django.apps import AppConfig


class ZkImportConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.zk_import"
    verbose_name = "استيراد قاعدة بيانات ZK"
