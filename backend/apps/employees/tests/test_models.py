"""اختبارات نماذج الموظفين: النقل، إلغاء التفعيل، وفترة الاختبار."""
from datetime import date, timedelta

import pytest

from apps.employees.models import Employee, EmployeeStatusHistory, EmployeeTransfer


@pytest.mark.django_db
def test_employee_transfer(auth_client, employee, org):
    url = f"/api/employees/{employee.id}/transfer/"
    r = auth_client.post(url, {"to_department": org["d3"].id, "transfer_date": "2026-12-01", "reason": "إعادة هيكلة"},
                         format="json")
    assert r.status_code == 201, r.content
    employee.refresh_from_db()
    assert employee.department == org["d3"] and employee.branch == org["b2"]
    tr = EmployeeTransfer.objects.get(employee=employee)
    assert tr.from_department == org["d1"] and tr.from_branch == org["b1"]
    assert tr.to_department == org["d3"]
    hist = auth_client.get(f"/api/employees/{employee.id}/history/").json()
    assert len(hist["transfers"]) == 1


@pytest.mark.django_db
def test_employee_deactivate(auth_client, employee):
    r = auth_client.post(f"/api/employees/{employee.id}/deactivate/", {"reason": "انتهاء عقد"}, format="json")
    assert r.status_code == 200, r.content
    emp = Employee.all_objects.get(pk=employee.pk)  # السجل ما زال موجوداً
    assert emp.is_active is False
    assert emp.employment_status == Employee.Status.INACTIVE
    assert emp.is_deleted is False
    assert EmployeeStatusHistory.objects.filter(employee=emp, new_status="inactive").exists()

    # الحذف ناعم أيضاً
    emp.delete()
    assert Employee.all_objects.filter(pk=emp.pk, is_deleted=True).exists()
    assert not Employee.objects.filter(pk=emp.pk).exists()


@pytest.mark.django_db
def test_employee_eligibility(employee, settings):
    settings.PROBATION_PERIOD_DAYS = 90
    employee.joining_date = date(2026, 9, 1)
    employee.save()
    assert employee.probation_end_date == date(2026, 9, 1) + timedelta(days=90)
    assert employee.is_on_probation(date(2026, 10, 15)) is True
    assert employee.is_eligible(date(2026, 10, 15)) is False
    assert employee.is_on_probation(date(2026, 11, 30)) is False
    assert employee.is_eligible(date(2026, 11, 30)) is True
    employee.joining_date = None
    assert employee.probation_end_date is None and not employee.is_eligible()


@pytest.mark.django_db
def test_employee_list_includes_shift_name(auth_client, employee):
    from datetime import date, time
    from apps.shifts.models import Shift, ShiftEligibility
    s = Shift.objects.create(name_ar="صباحية", code="M1", start_time=time(8), end_time=time(16))
    ShiftEligibility.objects.create(employee=employee, shift=s, effective_from=date(2026, 1, 1))
    r = auth_client.get("/api/employees/")
    assert r.status_code == 200
    assert r.json()["results"][0]["shift_name"] == "صباحية"
