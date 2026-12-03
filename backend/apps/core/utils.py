"""دوال مساعدة عامة."""
from datetime import date, datetime, time, timedelta

AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def generate_employee_id(prefix="EMP"):
    """توليد رقم موظف فريد بصيغة EMP-XXXXX."""
    from apps.employees.models import Employee

    last = Employee.all_objects.filter(employee_id__startswith=f"{prefix}-").order_by("-employee_id").values_list("employee_id", flat=True).first()
    num = int(last.split("-")[1]) + 1 if last and last.split("-")[1].isdigit() else 1
    return f"{prefix}-{num:05d}"


def arabic_date_format(value, include_day=True, arabic_digits=False):
    """تنسيق التاريخ بالعربية، مثال: الخميس 3 ديسمبر 2026."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        value = value.date()
    text = f"{value.day} {AR_MONTHS[value.month - 1]} {value.year}"
    if include_day:
        text = f"{AR_DAYS[value.weekday()]} {text}"
    return text.translate(AR_DIGITS) if arabic_digits else text


def calculate_time_difference(start, end, overnight=False):
    """حساب الفرق بالدقائق بين وقتين/تاريخين، مع دعم الورديات الليلية."""
    if start is None or end is None:
        return 0
    if isinstance(start, time) and isinstance(end, time):
        start = datetime.combine(date.today(), start)
        end = datetime.combine(date.today(), end)
        if overnight or end < start:
            end += timedelta(days=1)
    return int((end - start).total_seconds() // 60)


def get_client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")
