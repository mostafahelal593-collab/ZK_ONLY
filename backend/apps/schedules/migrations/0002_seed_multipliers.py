from decimal import Decimal

from django.db import migrations

DEFAULTS = [("إضافي عادي", "regular", Decimal("1.50")), ("سهر", "night", Decimal("2.00")),
            ("جمعة", "friday", Decimal("2.00"))]


def seed(apps, schema_editor):
    M = apps.get_model("schedules", "OvertimeMultiplier")
    if not M.objects.exists():
        for name, kind, mult in DEFAULTS:
            M.objects.create(name=name, kind=kind, multiplier=mult, is_active=True)


class Migration(migrations.Migration):
    dependencies = [("schedules", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
