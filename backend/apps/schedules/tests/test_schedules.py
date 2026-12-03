"""اختبارات الشيفتات والجداول الشهرية والحساب الشهري وصلاحيات رؤساء الأقسام."""
import io
from datetime import date, datetime, time
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.attendance.models import AttendanceRawLog
from apps.devices.models import ZKDevice
from apps.employees.models import Employee
from apps.schedules.calculator import MonthlyCalculator
from apps.schedules.models import (AttendanceCalculationResult, EmployeeShiftAssignment, MonthlyScheduleEntry,
                                   OvertimeMultiplier, ShiftType)
from apps.schedules.permissions import DEPT_HEADS_GROUP

pytestmark = pytest.mark.django_db
TODAY = date(2026, 4, 15)


def aware(d, h, m=0):
    return timezone.make_aware(datetime.combine(d, time(h, m)))


@pytest.fixture
def device(db):
    return ZKDevice.objects.create(name="جهاز", serial_number="SCH-1", protocol="mock")


@pytest.fixture
def morning(db):
    return ShiftType.objects.create(name="صباحي", start_time=time(9), end_time=time(17), grace_minutes=15)


@pytest.fixture
def night(db):
    return ShiftType.objects.create(name="ليلي", shift_category="VARIABLE", start_time=time(20), end_time=time(4))


@pytest.fixture
def multipliers(db):
    OvertimeMultiplier.objects.all().delete()
    OvertimeMultiplier.objects.create(name="إضافي عادي", kind="regular", multiplier=Decimal("1.5"))
    OvertimeMultiplier.objects.create(name="سهر", kind="night", multiplier=Decimal("2"))
    OvertimeMultiplier.objects.create(name="جمعة", kind="friday", multiplier=Decimal("2"))


def punch(device, emp, dt, link=True):
    return AttendanceRawLog.objects.create(device=device, employee=emp if link else None,
                                           device_user_id=emp.device_user_id, timestamp=dt)


def entry(emp, d, shift=None, note=""):
    return MonthlyScheduleEntry.objects.create(employee=emp, date=d, shift_type=shift, leave_note=note)


@pytest.fixture
def dept_head(org, django_user_model):
    return django_user_model.objects.create_user(username="head1", password="x-Test-123", role="dept_manager",
                                                 department=org["d1"])


@pytest.fixture
def other_emp(org):
    return Employee.objects.create(name_ar="موظف الحسابات", branch=org["b1"], department=org["d2"], device_user_id=202)


# ---------------------------------------------------------------- calculator
def test_calculator_variable_schedule(employee, device, morning, night, multipliers):
    d = lambda n: date(2026, 3, n)  # noqa: E731  (1 مارس 2026 = الأحد، 6 مارس = الجمعة)
    entry(employee, d(1), morning); punch(device, employee, aware(d(1), 9, 10)); punch(device, employee, aware(d(1), 17))
    entry(employee, d(2), morning); punch(device, employee, aware(d(2), 9, 30)); punch(device, employee, aware(d(2), 16, 30))
    entry(employee, d(3), morning); punch(device, employee, aware(d(3), 9)); punch(device, employee, aware(d(3), 18, 15))
    entry(employee, d(4), morning)                      # بدون بصمات = غياب
    entry(employee, d(5), note="إجازة مرضية")            # إجازة
    entry(employee, d(6), morning); punch(device, employee, aware(d(6), 9)); punch(device, employee, aware(d(6), 17, 45))
    entry(employee, d(7))                               # خلية فارغة = غياب
    entry(employee, d(8), note="راحة")                   # راحة لا تُحسب
    entry(employee, d(9), night); punch(device, employee, aware(d(9), 20))
    punch(device, employee, aware(d(10), 5, 15), link=False)  # بصمة غير مربوطة بنفس رقم الجهاز

    raw_before = AttendanceRawLog.objects.count()
    r = MonthlyCalculator(2026, 3, today=TODAY).calculate_employee(employee)
    assert AttendanceRawLog.objects.count() == raw_before

    assert r.total_scheduled_days == 7
    assert r.total_present_days == 5
    assert r.total_absent_days == 2
    assert r.total_leave_days == 1
    assert r.total_late_minutes == 15            # 9:30 - (9:00 + 15)
    assert r.total_early_departure_minutes == 15  # (17:00 - 15) - 16:30
    assert r.overtime_breakdown["regular"] == 60  # 18:15 - 17:15
    assert r.overtime_breakdown["friday"] == 30   # 17:45 - 17:15
    assert r.overtime_breakdown["night"] == 60    # 05:15 - 04:15 داخل نافذة السهر
    assert r.total_overtime_minutes == 150
    assert r.weighted_overtime_minutes == 60 * 1.5 + 30 * 2 + 60 * 2
    days = {x["date"]: x for x in r.daily_details}
    assert len(days) == 31
    assert days["2026-03-01"]["late_minutes"] == 0  # داخل السماح
    assert days["2026-03-05"]["status"] == "leave" and days["2026-03-05"]["note"] == "إجازة مرضية"
    assert days["2026-03-08"]["status"] == "rest"
    assert days["2026-03-09"]["check_out"] == "05:15"
    assert days["2026-03-20"]["status"] == "off"


def test_calculator_fixed_shift_off_days_and_future(employee, morning):
    EmployeeShiftAssignment.objects.create(employee=employee, shift_type=morning, effective_from=date(2026, 3, 1))
    r = MonthlyCalculator(2026, 3, today=date(2026, 3, 10)).calculate_employee(employee)
    # 1..10 مارس ماعدا الجمعة 6 مارس، وما بعد اليوم "لم يأتِ بعد"
    assert r.total_scheduled_days == 9
    assert r.total_absent_days == 9
    days = {x["date"]: x for x in r.daily_details}
    assert days["2026-03-06"]["status"] == "rest"
    assert days["2026-03-11"]["status"] == "future"


def test_monthly_entry_overrides_fixed_and_recalc_updates(employee, device, morning, night):
    EmployeeShiftAssignment.objects.create(employee=employee, shift_type=morning, effective_from=date(2026, 3, 1))
    entry(employee, date(2026, 3, 2), note="مأمورية")
    calc = MonthlyCalculator(2026, 3, today=TODAY)
    r1 = calc.calculate_employee(employee)
    assert r1.total_leave_days == 1
    calc.calculate_employee(employee)
    assert AttendanceCalculationResult.objects.filter(employee=employee, year=2026, month=3).count() == 1


def test_worked_on_rest_day_is_overtime(employee, device, morning, multipliers):
    entry(employee, date(2026, 3, 6), note="راحة")  # الجمعة
    punch(device, employee, aware(date(2026, 3, 6), 10)); punch(device, employee, aware(date(2026, 3, 6), 14))
    r = MonthlyCalculator(2026, 3, today=TODAY).calculate_employee(employee)
    assert r.overtime_breakdown["friday"] == 240
    assert r.weighted_overtime_minutes == 480


def test_raw_log_cannot_be_deleted(employee, device):
    log = punch(device, employee, aware(date(2026, 3, 1), 9))
    with pytest.raises(PermissionError):
        log.delete()


# ---------------------------------------------------------------- API: shifts & permissions
def test_shift_crud_admin_only(auth_client, api_client, dept_head):
    r = auth_client.post("/api/schedules/shifts/", {"name": "مسائي", "shift_category": "VARIABLE",
                                                   "start_time": "16:00", "end_time": "00:00"}, format="json")
    assert r.status_code == 201, r.content
    assert r.json()["is_overnight"] is True and r.json()["grace_minutes"] == 15
    dup = auth_client.post("/api/schedules/shifts/", {"name": "مسائي", "start_time": "16:00", "end_time": "23:00"},
                           format="json")
    assert dup.status_code == 400
    api_client.force_authenticate(dept_head)
    assert api_client.get("/api/schedules/shifts/").status_code == 200
    r = api_client.post("/api/schedules/shifts/", {"name": "x", "start_time": "08:00", "end_time": "16:00"}, format="json")
    assert r.status_code == 403


def test_regular_employee_has_no_access(api_client, django_user_model):
    u = django_user_model.objects.create_user(username="emp1", password="x-Test-123", role="it_admin")
    api_client.force_authenticate(u)
    assert api_client.get("/api/schedules/results/?year=2026&month=3").status_code == 403


def test_multipliers_seeded_and_admin_write(auth_client):
    r = auth_client.get("/api/schedules/multipliers/")
    assert r.status_code == 200
    assert {m["kind"] for m in r.json()} >= {"regular", "night", "friday"}
    r = auth_client.post("/api/schedules/multipliers/", {"name": "عيد", "kind": "other", "multiplier": "3"}, format="json")
    assert r.status_code == 201


def test_assignment_upsert_and_scope(api_client, dept_head, employee, other_emp, morning):
    api_client.force_authenticate(dept_head)
    payload = {"employee": employee.id, "shift_type": morning.id, "effective_from": "2026-03-01"}
    assert api_client.post("/api/schedules/assignments/", payload, format="json").status_code == 201
    payload["effective_from"] = "2026-03-05"
    assert api_client.post("/api/schedules/assignments/", payload, format="json").status_code == 200
    assert EmployeeShiftAssignment.objects.get(employee=employee).effective_from == date(2026, 3, 5)
    r = api_client.post("/api/schedules/assignments/", {**payload, "employee": other_emp.id}, format="json")
    assert r.status_code == 403
    r = api_client.get(f"/api/schedules/assignments/?employee_id={employee.employee_id}")
    assert len(r.json()) == 1


def test_dept_head_via_group_and_employee_link(api_client, django_user_model, org, employee, other_emp):
    u = django_user_model.objects.create_user(username="head2", password="x-Test-123", role="hr_employee")
    u.role = "deduction_approver"
    u.save()
    u.groups.add(Group.objects.get(name=DEPT_HEADS_GROUP))
    other_emp.user = u
    other_emp.save()
    api_client.force_authenticate(u)
    r = api_client.get("/api/schedules/monthly/?year=2026&month=3")
    names = [e["name"] for e in r.json()["employees"]]
    assert names == ["موظف الحسابات"]
    assert api_client.get(f"/api/schedules/monthly/?year=2026&month=3&department_id={org['d1'].id}").status_code == 403


# ---------------------------------------------------------------- API: upload & grid
def _xlsx(rows):
    wb = Workbook()
    ws = wb.active
    ws.append(["employee_id", "date", "shift_name", "leave_note"])
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile("s.xlsx", buf.getvalue())


def test_upload_xlsx_with_errors(api_client, dept_head, employee, other_emp, morning):
    api_client.force_authenticate(dept_head)
    f = _xlsx([
        [employee.employee_id, "2026-03-01", "صباحي", ""],
        [employee.employee_id, datetime(2026, 3, 2), "  صباحي ", ""],
        [str(employee.device_user_id), "2026-03-03", "", "إجازة عارضة"],
        [employee.employee_id, "2026-03-04", "", ""],
        [employee.employee_id, "2026-03-05", "غير موجود", ""],
        [employee.employee_id, "05-2026-03", "صباحي", ""],
        [other_emp.employee_id, "2026-03-01", "صباحي", ""],  # خارج قسمه
        ["99999", "2026-03-01", "صباحي", ""],
    ])
    r = api_client.post("/api/schedules/monthly/upload/", {"file": f}, format="multipart")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["saved"] == 4 and body["absent_cells"] == 1 and body["error_count"] == 4
    assert sorted(e["row"] for e in body["errors"]) == [6, 7, 8, 9]
    assert MonthlyScheduleEntry.objects.get(employee=employee, date=date(2026, 3, 3)).leave_note == "إجازة عارضة"
    assert not MonthlyScheduleEntry.objects.filter(employee=other_emp).exists()


def test_upload_csv_case_insensitive(auth_client, employee):
    ShiftType.objects.create(name="Morning", start_time=time(8), end_time=time(16))
    csv = f"employee_id,date,shift_name,leave_note\n{employee.employee_id},2026-03-01,MORNING,\n".encode("utf-8-sig")
    r = auth_client.post("/api/schedules/monthly/upload/", {"file": SimpleUploadedFile("s.csv", csv)}, format="multipart")
    assert r.json()["saved"] == 1
    assert MonthlyScheduleEntry.objects.get(employee=employee).shift_type.name == "Morning"


def test_upload_rejects_bad_file(auth_client):
    r = auth_client.post("/api/schedules/monthly/upload/", {"file": SimpleUploadedFile("a.txt", b"x")},
                         format="multipart")
    assert r.status_code == 400
    bad = SimpleUploadedFile("b.csv", "name,date\nx,2026-01-01\n".encode())
    assert auth_client.post("/api/schedules/monthly/upload/", {"file": bad}, format="multipart").status_code == 400


def test_bulk_grid_save_and_list(api_client, dept_head, employee, other_emp, morning):
    api_client.force_authenticate(dept_head)
    entries = [{"employee": employee.id, "date": "2026-03-01", "shift_type": morning.id},
               {"employee": employee.id, "date": "2026-03-02", "shift_type": None, "leave_note": "إجازة"},
               {"employee": other_emp.id, "date": "2026-03-01", "shift_type": morning.id}]
    r = api_client.post("/api/schedules/monthly/bulk/", {"entries": entries}, format="json")
    assert r.json()["saved"] == 2 and len(r.json()["errors"]) == 1
    r = api_client.post("/api/schedules/monthly/bulk/", {"entries": [
        {"employee": employee.id, "date": "2026-03-02", "clear": True}]}, format="json")
    assert r.json()["deleted"] == 1
    r = api_client.get(f"/api/schedules/monthly/?year=2026&month=3&employee_id={employee.employee_id}")
    assert r.status_code == 200 and r.json()["days"] == 31 and len(r.json()["entries"]) == 1
    t = api_client.get("/api/schedules/monthly/template/?year=2026&month=3&department_id=%d" % employee.department_id)
    assert t.status_code == 200
    ws = load_workbook(io.BytesIO(t.content)).active
    assert ws.max_row == 32


# ---------------------------------------------------------------- API: calculate / results / export
def test_calculate_results_export_and_scope(auth_client, api_client, dept_head, org, employee, other_emp, device, morning):
    for e in (employee, other_emp):
        entry(e, date(2025, 3, 2), morning)
    punch(device, employee, aware(date(2025, 3, 2), 9, 40)); punch(device, employee, aware(date(2025, 3, 2), 17))
    raw = AttendanceRawLog.objects.count()
    r = auth_client.post("/api/schedules/calculate/", {"department_id": org["d1"].id, "year": 2025, "month": 3},
                         format="json")
    assert r.status_code == 200, r.content
    assert r.json()["count"] == 1 and r.json()["results"][0]["total_late_minutes"] == 25
    r = auth_client.post("/api/schedules/calculate/", {"employee_ids": [other_emp.employee_id], "year": 2025, "month": 3},
                         format="json")
    assert r.json()["results"][0]["total_absent_days"] == 1
    assert AttendanceRawLog.objects.count() == raw

    api_client.force_authenticate(dept_head)
    res = api_client.get("/api/schedules/results/?year=2025&month=3").json()
    assert [x["employee_name"] for x in res] == ["أحمد علي"]
    assert api_client.post("/api/schedules/calculate/", {"department_id": org["d2"].id, "year": 2025, "month": 3},
                           format="json").status_code == 403
    assert api_client.post("/api/schedules/calculate/", {"employee_ids": [other_emp.employee_id], "year": 2025,
                                                         "month": 3}, format="json").status_code == 403
    det = api_client.get(f"/api/schedules/results/?year=2025&month=3&employee_id={employee.employee_id}&details=1")
    assert len(det.json()[0]["daily_details"]) == 31
    x = api_client.get("/api/schedules/results/export/?year=2025&month=3")
    assert x.status_code == 200
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.worksheets[0].max_row == 2 and wb.worksheets[0]["B2"].value == "أحمد علي"
    deps = api_client.get("/api/schedules/departments/").json()
    assert [d["id"] for d in deps] == [org["d1"].id]


def test_calculate_validation(auth_client):
    assert auth_client.post("/api/schedules/calculate/", {"year": 2025, "month": 13}, format="json").status_code == 400
    assert auth_client.post("/api/schedules/calculate/", {"year": 2025, "month": 3}, format="json").status_code == 400
