"""device_record_id: مفتاح فريد لكل جهاز. السجلات القديمة (فارغة أو تحمل uid المستخدم من pyzk وهو غير فريد)
تُعاد كتابتها بالمفتاح الثابت: رقم المستخدم + وقت البصمة UTC — بدون حذف أي سجل."""
from django.db import migrations, models


def backfill(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    table = "attendance_attendancerawlog"
    with schema_editor.connection.cursor() as c:
        if vendor == "sqlite":
            c.execute(f"UPDATE {table} SET device_record_id = CAST(device_user_id AS TEXT) || '-' || "
                      f"strftime('%Y%m%d%H%M%S', timestamp)")
        elif vendor == "postgresql":
            c.execute(f"UPDATE {table} SET device_record_id = device_user_id::text || '-' || "
                      f"to_char(timestamp AT TIME ZONE 'UTC', 'YYYYMMDDHH24MISS')")
        else:
            Raw = apps.get_model("attendance", "AttendanceRawLog")
            from datetime import timezone as tz
            batch = []
            for r in Raw.objects.only("id", "device_user_id", "timestamp").iterator(chunk_size=5000):
                r.device_record_id = f"{r.device_user_id}-{r.timestamp.astimezone(tz.utc):%Y%m%d%H%M%S}"
                batch.append(r)
                if len(batch) >= 5000:
                    Raw.objects.bulk_update(batch, ["device_record_id"])
                    batch = []
            if batch:
                Raw.objects.bulk_update(batch, ["device_record_id"])


class Migration(migrations.Migration):
    dependencies = [("attendance", "0003_attendancerawlog_device_record_id_and_more")]

    operations = [
        migrations.AlterField(model_name="attendancerawlog", name="device_record_id",
                              field=models.CharField(blank=True, max_length=64, null=True, verbose_name="رقم السجل على الجهاز")),
        migrations.RunPython(backfill, migrations.RunPython.noop),
        migrations.AddConstraint(model_name="attendancerawlog", constraint=models.UniqueConstraint(
            condition=models.Q(device_record_id__isnull=False), fields=("device", "device_record_id"),
            name="uniq_rawlog_device_record_id")),
    ]
