"""الوردية المرنة: التحقق حسب النوع + منطق المحرك (نافذة دخول + حد أدنى للساعات)."""
from datetime import date, datetime, time

import pytest
from django.utils import timezone

from apps.attendance.engine import ShiftMatcher
from apps.shifts.models import Shift, ShiftEligibility

FLEX = {"name_ar": "مرنة", "code": "FLX", "shift_type": "flexible", "window_start": "08:00",
        "window_end": "10:00", "min_hours": "8", "grace_period_minutes": 15}


def test_create_flexible_shift_201(auth_client):
    r = auth_client.post("/api/shifts/", FLEX, format="json")
    assert r.status_code == 201, r.json()
    d = r.json()
    assert d["is_flexible"] is True and d["start_time"] is None and d["end_time"] is None
    assert d["window_start"] == "08:00:00" and d["min_hours"] == "8.00" and d["is_overnight"] is False


def test_patch_flexible_shift_200(auth_client):
    sid = auth_client.post("/api/shifts/", FLEX, format="json").json()["id"]
    r = auth_client.patch(f"/api/shifts/{sid}/", {"min_hours": "7.5", "window_end": "11:00"}, format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["min_hours"] == "7.50" and r.json()["window_end"] == "11:00:00"


def test_flexible_missing_fields_arabic_errors(auth_client):
    r = auth_client.post("/api/shifts/", {"name_ar": "x", "code": "X1", "shift_type": "flexible"}, format="json")
    assert r.status_code == 400
    body = r.json()["errors"]
    for f in ("window_start", "window_end", "min_hours"):
        assert body[f] == ["هذا الحقل مطلوب"]
    assert "start_time" not in body


def test_fixed_requires_times_and_default_grace(auth_client):
    r = auth_client.post("/api/shifts/", {"name_ar": "ص", "code": "M9", "shift_type": "morning"}, format="json")
    assert r.status_code == 400 and r.json()["errors"]["start_time"] == ["هذا الحقل مطلوب"]
    r = auth_client.post("/api/shifts/", {"name_ar": "ص", "code": "M9", "shift_type": "morning",
                                          "start_time": "09:00", "end_time": "17:00"}, format="json")
    assert r.status_code == 201 and r.json()["grace_period_minutes"] == 15 and r.json()["window_start"] is None


def test_switch_fixed_to_flexible(auth_client):
    sid = auth_client.post("/api/shifts/", {"name_ar": "ص", "code": "M8", "start_time": "09:00",
                                            "end_time": "17:00"}, format="json").json()["id"]
    r = auth_client.patch(f"/api/shifts/{sid}/", {"shift_type": "flexible", "window_start": "07:00",
                                                  "window_end": "09:00", "min_hours": 8}, format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["start_time"] is None and r.json()["is_flexible"] is True


def _aware(h, m=0):
    return timezone.make_aware(datetime.combine(date(2026, 12, 1), time(h, m)))


@pytest.fixture
def flex_employee(employee):
    s = Shift.objects.create(name_ar="مرنة", code="F1", shift_type="flexible", is_flexible=True,
                             window_start=time(8), window_end=time(10), min_hours=8, required_work_hours=8,
                             grace_period_minutes=15)
    ShiftEligibility.objects.create(employee=employee, shift=s, priority=1, effective_from=date(2026, 1, 1))
    return employee


def test_engine_flexible_inside_window_on_time(flex_employee):
    d = ShiftMatcher(flex_employee, date(2026, 12, 1)).find_best_shift(_aware(9, 40), _aware(17, 45))
    assert d.best_match.is_late is False and d.best_match.late_minutes == 0
    assert d.best_match.is_early_departure is False


def test_engine_flexible_late_after_window_and_short_hours(flex_employee):
    # دخول 10:30 (بعد نهاية النافذة 10:00 بـ30د، السماح 15د) → تأخير 15د؛ خروج 17:30 → أقل من 8 ساعات بـ60د
    d = ShiftMatcher(flex_employee, date(2026, 12, 1)).find_best_shift(_aware(10, 30), _aware(17, 30))
    assert d.best_match.is_late is True and d.best_match.late_minutes == 15
    assert d.best_match.is_early_departure is True and d.best_match.early_departure_minutes == 60
