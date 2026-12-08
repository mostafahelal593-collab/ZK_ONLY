"""B5: اختبارات محرك المرتبات — الحساب ≠ الاعتماد ≠ الصرف + Payroll Lock + إعادة الفتح بسجل تدقيق."""
from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.models import AuditLog
from apps.deductions.models import DeductionResult
from apps.payroll import engine
from apps.payroll.models import AdvanceInstallment, EmployeeAdvance, MonthlyPayroll, SalaryStructure
from apps.schedules.models import AttendanceCalculationResult, OvertimeMultiplier

pytestmark = pytest.mark.django_db
Y, M = 2026, 11


@pytest.fixture
def setup(employee, admin_user):
    OvertimeMultiplier.objects.all().delete()
    OvertimeMultiplier.objects.create(name="عادي", kind="regular", multiplier=Decimal("1.5"))
    OvertimeMultiplier.objects.create(name="جمعة", kind="friday", multiplier=Decimal("2"))
    SalaryStructure.objects.create(employee=employee, basic_salary=Decimal("6000"), housing_allowance=Decimal("500"),
                                   transport_allowance=Decimal("300"), daily_hours=Decimal("8"),
                                   effective_from=date(2026, 1, 1))
    AttendanceCalculationResult.objects.create(employee=employee, year=Y, month=M, total_overtime_minutes=180,
                                               overtime_breakdown={"regular": 120, "friday": 60})
    DeductionResult.objects.create(employee=employee, date=date(Y, M, 3), violation_type="late",
                                   deduction_amount=Decimal("40"), status="approved")
    DeductionResult.objects.create(employee=employee, date=date(Y, M, 4), violation_type="early_leave",
                                   deduction_amount=Decimal("99"), status="pending_approval")
    DeductionResult.objects.create(employee=employee, date=date(Y, M, 5), violation_type="absence",
                                   deduction_amount=Decimal("200"), status="rejected")
    adv = EmployeeAdvance.objects.create(employee=employee, amount=Decimal("1200"), date=date(Y, 10, 20),
                                         installment_months=3, monthly_installment=Decimal("400"),
                                         remaining_amount=Decimal("1200"), start_year=Y, start_month=M)
    return employee, admin_user, adv


def test_basic_allowances_overtime_and_net(setup):
    emp, user, _ = setup
    p = engine.calculate_monthly_payroll(emp, Y, M, user)
    assert p.basic_salary == Decimal("6000.00")
    assert p.total_allowances == Decimal("800.00")
    # قيمة الساعة = 6000 ÷ 30 ÷ 8 = 25 ؛ (120×1.5 + 60×2) ÷ 60 × 25 = 125
    assert p.overtime_value == Decimal("125.00")
    assert p.overtime_hours == Decimal("3.00")
    assert p.gross_salary == Decimal("6925.00")
    # الخصم المعتمد فقط (40) + قسط السلفة (400)
    assert p.total_deductions == Decimal("440.00")
    assert p.net_salary == Decimal("6485.00")
    assert p.status == "calculated"
    assert AuditLog.objects.filter(action="payroll_calculate", object_id=p.pk).exists()


def test_only_approved_deductions_are_included(setup):
    emp, user, _ = setup
    p = engine.calculate_monthly_payroll(emp, Y, M, user)
    ded = list(p.items.filter(item_type__startswith="deduction_").values_list("amount", flat=True))
    assert ded == [Decimal("-40.00")]


def test_recalculation_is_idempotent_and_keeps_manual(setup):
    emp, user, _ = setup
    p = engine.calculate_monthly_payroll(emp, Y, M, user)
    engine.add_manual_item(p, user, "bonus", "حافز", Decimal("200"))
    p = engine.calculate_monthly_payroll(emp, Y, M, user)
    assert p.net_salary == Decimal("6685.00")
    assert p.items.filter(is_auto=False).count() == 1
    assert AdvanceInstallment.objects.filter(payroll=p).count() == 1


def test_lock_blocks_edits_and_recalculation(setup, auth_client):
    emp, user, adv = setup
    p = engine.calculate_monthly_payroll(emp, Y, M, user)
    engine.approve_payroll(p, user)
    engine.lock_payroll(p, user)
    p.refresh_from_db()
    adv.refresh_from_db()
    assert p.is_locked and p.status == "locked"
    assert not p.items.filter(is_locked=False).exists()
    assert adv.remaining_amount == Decimal("800.00")
    with pytest.raises(ValidationError):
        engine.calculate_monthly_payroll(emp, Y, M, user)
    with pytest.raises(ValidationError):
        engine.add_manual_item(p, user, "bonus", "x", 10)
    r = auth_client.post(f"/api/payroll/{p.id}/items/", {"item_type": "bonus", "amount": "50"}, format="json")
    assert r.status_code == 400
    r = auth_client.post("/api/payroll/calculate/", {"year": Y, "month": M}, format="json")
    assert r.status_code == 200 and r.data["skipped_locked"][0]["id"] == emp.id
    p.refresh_from_db()
    assert p.net_salary == Decimal("6485.00")


def test_reopen_requires_permission_and_writes_audit(setup, api_client, django_user_model):
    emp, user, adv = setup
    p = engine.calculate_monthly_payroll(emp, Y, M, user)
    engine.approve_payroll(p, user)
    engine.lock_payroll(p, user)
    hr = django_user_model.objects.create_user(username="hr_emp", password="x-Pass-123", role="hr_employee")
    api_client.force_authenticate(hr)
    assert api_client.post(f"/api/payroll/{p.id}/reopen/", {"reason": "خطأ"}, format="json").status_code == 403
    api_client.force_authenticate(user)
    assert api_client.post(f"/api/payroll/{p.id}/reopen/", {}, format="json").status_code == 400
    r = api_client.post(f"/api/payroll/{p.id}/reopen/", {"reason": "تصحيح خصم"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "calculated" and not r.data["is_locked"]
    log = AuditLog.objects.filter(action="payroll_reopen", object_id=p.pk).latest("id")
    assert log.previous_data["net"] == "6485.00" and log.previous_data["is_locked"] is True
    assert log.new_data["previous_net"] == "6485.00" and log.new_data["reason"] == "تصحيح خصم"
    assert log.new_data["reopened_by"] == "admin_t" and "timestamp" in log.new_data
    adv.refresh_from_db()
    assert adv.remaining_amount == Decimal("1200.00")


def test_api_month_list_payslip_and_export(setup, auth_client):
    emp, user, _ = setup
    r = auth_client.post("/api/payroll/calculate/", {"year": Y, "month": M}, format="json")
    assert r.status_code == 200 and r.data["calculated"] == 1
    r = auth_client.get(f"/api/payroll/{Y}/{M}/")
    assert r.data["summary"]["count"] == 1 and r.data["results"][0]["net_salary"] == "6485.00"
    pid = r.data["results"][0]["id"]
    r = auth_client.get(f"/api/payroll/{emp.id}/{Y}/{M}/")
    assert r.status_code == 200 and r.data["id"] == pid
    r = auth_client.get(f"/api/payroll/{pid}/payslip/")
    assert len(r.data["earnings"]) == 5 and len(r.data["deductions"]) == 2
    r = auth_client.get(f"/api/payroll/{Y}/{M}/export/")
    assert r.status_code == 200 and "spreadsheetml" in r["Content-Type"]
    assert auth_client.post(f"/api/payroll/{Y}/{M}/approve-all/").data["done"] == 1
    assert auth_client.post(f"/api/payroll/{Y}/{M}/lock-all/").data["done"] == 1
    assert MonthlyPayroll.objects.get(pk=pid).is_locked


def test_advance_api_computes_installment(employee, auth_client):
    r = auth_client.post("/api/advances/", {"employee": employee.id, "amount": "1000", "date": "2026-11-01",
                                            "installment_months": 4, "start_year": 2026, "start_month": 12},
                         format="json")
    assert r.status_code == 201, r.data
    assert r.data["monthly_installment"] == "250.00" and r.data["remaining_amount"] == "1000.00"
    assert len(r.data["schedule"]) == 4
