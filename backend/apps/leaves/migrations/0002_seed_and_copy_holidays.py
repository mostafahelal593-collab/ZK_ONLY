"""نقل العطلات القديمة (attendance.Holiday) إلى PublicHoliday + أنواع إجازات افتراضية قابلة للتعديل من الشاشة."""
from django.db import migrations

SEED = [  # (الاسم، الحد السنوي، مدفوعة، تحتاج موافقة، تُخصم من الرصيد)
    ("سنوية", 21, True, True, True),
    ("مرضية", None, True, True, False),
    ("بدون راتب", None, False, True, False),
    ("طارئة", 7, True, True, True),
    ("رسمية", None, True, False, False),
]


def forward(apps, schema_editor):
    Old = apps.get_model("attendance", "Holiday")
    New = apps.get_model("leaves", "PublicHoliday")
    for h in Old.objects.all():
        t = h.holiday_type if h.holiday_type in ("official", "religious", "company") else "official"
        New.objects.get_or_create(name=h.name_ar[:100], date=h.date,
                                  defaults={"is_recurring": h.is_recurring, "holiday_type": t})
    LT = apps.get_model("leaves", "LeaveType")
    for name, mx, paid, appr, deduct in SEED:
        LT.objects.get_or_create(name=name, defaults={"max_days_per_year": mx, "is_paid": paid,
                                                      "requires_approval": appr, "deduct_from_balance": deduct})
    apps.get_model("leaves", "AttendancePolicySettings").objects.get_or_create(id=1)


class Migration(migrations.Migration):
    dependencies = [("leaves", "0001_initial"), ("attendance", "0004_rawlog_device_record_id_unique")]
    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
