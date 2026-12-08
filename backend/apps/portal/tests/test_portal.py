"""B6-B10: الاعتراضات، بوابة الموظف، لوحة الإدارة، الفروع، PDF، النسخ الاحتياطي، استيراد الموظفين، فلترة سجل التدقيق."""
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from openpyxl import load_workbook

from apps.accounts.models import AuditLog
from apps.attendance.models import AttendanceTransaction
from apps.deductions.models import DeductionResult
from apps.portal.models import Objection

pytestmark = pytest.mark.django_db
D = timezone.localdate() - timedelta(days=2)


@pytest.fixture
def late_day(employee):
    tx = AttendanceTransaction.objects.create(employee=employee, date=D, status="late", late_minutes=25)
    ded = DeductionResult.objects.create(employee=employee, date=D, violation_type="late", raw_minutes=25,
                                         deduction_amount=Decimal("50"), status="pending_approval")
    return tx, ded


def _submit(client, employee, typ="wrong_late"):
    r = client.post("/api/objections/", {"employee": employee.id, "objection_type": typ, "date": D.isoformat(),
                                         "description": "كنت في مهمة عمل"}, format="multipart")
    assert r.status_code == 201, r.data
    return r.data["id"]


def test_objection_holds_deduction_then_accept_corrects(auth_client, employee, late_day):
    tx, ded = late_day
    oid = _submit(auth_client, employee)
    ded.refresh_from_db()
    assert ded.status == "pending_review"  # لا خصم أثناء المراجعة
    assert auth_client.post(f"/api/objections/{oid}/accept/", {}, format="json").status_code == 400  # الملاحظة مطلوبة
    r = auth_client.post(f"/api/objections/{oid}/accept/", {"note": "ثبت بالمستند"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "accepted"
    tx.refresh_from_db()
    ded.refresh_from_db()
    assert tx.late_minutes == 0 and tx.status == "present" and tx.is_manually_reviewed
    assert ded.status == "rejected"
    assert AuditLog.objects.filter(action="attendance_corrected_by_objection", object_id=tx.pk).exists()
    log = AuditLog.objects.get(action="deduction_cancelled_by_objection", object_id=ded.pk)
    assert log.previous_data["status"] == "pending_review"
    assert auth_client.post(f"/api/objections/{oid}/reject/", {"note": "x"}, format="json").status_code == 400


def test_objection_reject_returns_deduction_to_hr(auth_client, employee, late_day):
    _, ded = late_day
    oid = _submit(auth_client, employee)
    r = auth_client.post(f"/api/objections/{oid}/reject/", {"note": "البصمة صحيحة"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "rejected"
    ded.refresh_from_db()
    assert ded.status == "pending_approval"  # يرجع لاعتماد HR، لا يُعتمد تلقائياً
    assert AuditLog.objects.filter(action="objection_reject", object_id=oid).exists()


def test_missing_punch_sets_times(auth_client, employee):
    tx = AttendanceTransaction.objects.create(employee=employee, date=D, status="missing_checkout")
    oid = _submit(auth_client, employee, "missing_punch")
    r = auth_client.post(f"/api/objections/{oid}/accept/", {"note": "نسي البصمة", "check_in_time": "09:00",
                                                            "check_out_time": "17:00"}, format="json")
    assert r.status_code == 200
    tx.refresh_from_db()
    assert timezone.localtime(tx.check_out_time).strftime("%H:%M") == "17:00" and tx.status == "present"


def test_employee_cannot_review(api_client, employee, django_user_model, late_day):
    u = django_user_model.objects.create_user(username="emp1", password="x-Pass-123", role="employee")
    employee.user = u
    employee.save()
    api_client.force_authenticate(u)
    oid = _submit(api_client, employee)
    assert api_client.get("/api/objections/?mine=true").data["count"] == 1
    assert api_client.post(f"/api/objections/{oid}/accept/", {"note": "x"}, format="json").status_code == 403
    assert Objection.objects.get(pk=oid).status == "pending"


def test_portal_dashboard_branches(auth_client, employee, late_day, admin_user):
    employee.user = admin_user
    employee.save()
    r = auth_client.get(f"/api/my-portal/?year={D.year}&month={D.month}")
    assert r.status_code == 200 and r.data["employee"]["id"] == employee.id
    assert r.data["totals"]["late_minutes"] == 25 and r.data["totals"]["deductions_pending"] == "50.00"
    r = auth_client.get("/api/dashboard/admin/")
    assert r.status_code == 200 and r.data["kpi"]["total"] == 1 and len(r.data["trend"]) == 30
    assert r.data["kpi"]["pending_deductions"] == 1
    r = auth_client.get(f"/api/branches-summary/?year={D.year}&month={D.month}")
    assert r.status_code == 200
    b1 = next(b for b in r.data["branches"] if b["code"] == "BR1")
    assert b1["employees"] == 1 and b1["late_days"] == 1


def test_pdfs(auth_client, employee):
    from apps.payroll import engine
    from apps.payroll.models import SalaryStructure
    SalaryStructure.objects.create(employee=employee, basic_salary=Decimal("6000"), effective_from=date(2026, 1, 1))
    p = engine.calculate_monthly_payroll(employee, 2026, 11, None)
    for url in ("/api/pdf/attendance/2026/11/", "/api/pdf/payroll/2026/11/", f"/api/pdf/payslip/{p.id}/"):
        r = auth_client.get(url)
        assert r.status_code == 200 and r["Content-Type"] == "application/pdf", url
        assert r.content[:4] == b"%PDF"


def test_backup_create_list_download(auth_client, settings, tmp_path):
    settings.BACKUP_DIR = str(tmp_path)
    r = auth_client.post("/api/system/backups/")
    assert r.status_code == 201
    name = r.data["name"]
    assert auth_client.get("/api/system/backups/").data["backups"][0]["name"] == name
    r = auth_client.get(f"/api/system/backups/{name}/")
    assert r.status_code == 200
    z = zipfile.ZipFile(BytesIO(b"".join(r.streaming_content)))
    assert "backup_info.txt" in z.namelist()
    assert auth_client.get("/api/system/backups/..%2Fx/").status_code in (400, 404)
    from apps.portal.backup import daily_backup_if_due
    assert daily_backup_if_due() is not None and daily_backup_if_due() is None  # مرة واحدة يومياً


def test_import_template_preview_commit(auth_client, org, employee):
    r = auth_client.get("/api/employees-import/template/")
    assert r.status_code == 200
    wb = load_workbook(BytesIO(r.content))
    ws = wb.active
    ws.append(["سارة محمود", 2002, "المبيعات", "BR1", "", 5000, "", ""])
    ws.append(["", 101, "قسم وهمي", "", "", "abc", "", ""])  # بلا اسم + رقم بصمة مستخدم + قسم خطأ + راتب خطأ
    ws.delete_rows(2)  # حذف صف المثال
    buf = BytesIO()
    wb.save(buf)
    f = SimpleUploadedFile("emps.xlsx", buf.getvalue())
    r = auth_client.post("/api/employees-import/preview/", {"file": f}, format="multipart")
    assert r.status_code == 200, r.data
    assert r.data["valid"] == 1 and r.data["invalid"] == 1
    bad = next(x for x in r.data["rows"] if not x["ok"])
    assert len(bad["errors"]) == 4
    r = auth_client.post("/api/employees-import/commit/", {"rows": r.data["rows"]}, format="json")
    assert r.data["created"] == 1 and r.data["failed"] == 1
    from apps.employees.models import Employee
    e = Employee.objects.get(device_user_id=2002)
    assert e.department == org["d1"] and e.monthly_salary == Decimal("5000")


def test_audit_log_date_filter(auth_client, admin_user):
    a = AuditLog.objects.create(user=admin_user, action="x", model_name="m")
    AuditLog.objects.filter(pk=a.pk).update(timestamp=timezone.now() - timedelta(days=10))
    AuditLog.objects.create(user=admin_user, action="y", model_name="m")
    today = timezone.localdate().isoformat()
    r = auth_client.get(f"/api/audit-logs/?from_date={today}&model_name=m")
    assert r.status_code == 200
    actions = [x["action"] for x in r.data["results"]]
    assert "y" in actions and "x" not in actions
