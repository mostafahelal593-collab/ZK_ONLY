from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("devices", "0003_devicesynclog_is_full_read_and_more"),
        ("employees", "0003_employee_user"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(model_name="zkdevice", name="last_sync_success",
                            field=models.DateTimeField(blank=True, null=True, verbose_name="آخر سحب ناجح")),
        migrations.RenameModel(old_name="DeviceRecordFailure", new_name="SyncFailureLog"),
        migrations.RenameField(model_name="syncfailurelog", old_name="reason", new_name="error_message"),
        migrations.AlterField(model_name="syncfailurelog", name="error_message",
                              field=models.TextField(verbose_name="سبب الفشل")),
        migrations.AddField(model_name="syncfailurelog", name="device_record_id",
                            field=models.CharField(blank=True, max_length=64, verbose_name="رقم السجل على الجهاز")),
        migrations.AlterModelOptions(name="syncfailurelog", options={
            "ordering": ["-created_at"], "verbose_name": "سجل مزامنة فاشل", "verbose_name_plural": "سجلات المزامنة الفاشلة"}),
        migrations.CreateModel(
            name="EmployeeDevice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("active", models.BooleanField(db_index=True, default=True, verbose_name="نشط")),
                ("assigned_at", models.DateTimeField(auto_now_add=True)),
                ("deactivated_at", models.DateTimeField(blank=True, null=True)),
                ("note", models.CharField(blank=True, max_length=255, verbose_name="ملاحظة")),
                ("assigned_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                  related_name="+", to=settings.AUTH_USER_MODEL)),
                ("device", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="employee_links",
                                             to="devices.zkdevice")),
                ("employee", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="device_links",
                                               to="employees.employee")),
            ],
            options={"verbose_name": "ربط موظف بجهاز", "verbose_name_plural": "ربط الموظفين بالأجهزة",
                     "ordering": ["employee", "-active", "device"]},
        ),
        migrations.AddConstraint(model_name="employeedevice",
                                 constraint=models.UniqueConstraint(fields=("employee", "device"), name="uniq_employee_device")),
    ]
