"""اختبارات استيراد قاعدة بيانات ZK (بيانات وهمية صغيرة بدلاً من mdb-export)."""
import base64
import io
import zipfile
from datetime import date, datetime

import pytest

from apps.attendance.models import AttendanceRawLog
from apps.devices.models import FingerprintTemplate, ZKDevice
from apps.employees.models import Branch, Department, Employee, Position
from apps.zk_import import importer, mdb_reader
from apps.zk_import.importer import (ZKImporter, blob_to_b64, normalize_gender, parse_badge, parse_date,
                                     parse_datetime, parse_punch_type)
from apps.zk_import.models import ImportJob

TPL_BYTES = b"\xa1\xca\x32\x81\x00\xffZKTPL"
FAKE = {
    "DEPARTMENTS": [
        {"DEPTID": "1", "DEPTNAME": "OUR COMPANY", "SUPDEPTID": "0"},
        {"DEPTID": "23", "DEPTNAME": "Nermin Khalid", "SUPDEPTID": "2"},  # الابن قبل الأب عمداً
        {"DEPTID": "2", "DEPTNAME": "Doctors", "SUPDEPTID": "1"},
        {"DEPTID": "5", "DEPTNAME": "Nurses", "SUPDEPTID": "1"},
    ],
    "USERINFO": [
        {"USERID": "1", "Badgenumber": "378", "Name": "Dr. Rehab", "DEFAULTDEPTID": "2", "Gender": "F", "TITLE": "Doctor",
         "HIREDDAY": "2015-12-11 00:00:00", "BIRTHDAY": "1979-11-24 00:00:00", "PAGER": "01100681169-", "CardNo": "",
         "SSN": ""},
        {"USERID": "2", "Badgenumber": "589", "Name": "Islam Saber", "DEFAULTDEPTID": "23", "Gender": "Male",
         "TITLE": "doctor ", "HIREDDAY": "2020-02-15 00:00:00", "BIRTHDAY": "1900-01-01 00:00:00", "PAGER": "",
         "OPHONE": "0100", "CardNo": "12345", "SSN": "29001011234567"},
        {"USERID": "3", "Badgenumber": "ABC", "Name": "Bad Badge", "DEFAULTDEPTID": "5", "Gender": "", "TITLE": ""},
    ],
    "TEMPLATE": [
        {"TEMPLATEID": "1", "USERID": "1", "FINGERID": "0", "TEMPLATE": "4E4F4E45", "TEMPLATE3": TPL_BYTES.hex().upper(),
         "TEMPLATE4": "", "Flag": "1"},
        {"TEMPLATEID": "2", "USERID": "2", "FINGERID": "6", "TEMPLATE": "4E4F4E45", "TEMPLATE3": "", "TEMPLATE4": "",
         "Flag": "1"},
    ],
    "Machines": [
        {"MachineAlias": "old", "IP": "10.0.0.40", "Port": "4370", "MachineNumber": "1", "CommPassword": "S3cr3t",
         "sn": "2283360230183", "ProductType": ""},
        {"MachineAlias": "new", "IP": "10.0.0.240", "Port": "4370", "MachineNumber": "102", "CommPassword": "",
         "sn": "BRC7221760794", "ProductType": ""},
    ],
    "CHECKINOUT": [
        {"USERID": "1", "CHECKTIME": "2026-12-01 08:01:00", "CHECKTYPE": "I", "VERIFYCODE": "1", "SENSORID": "1",
         "sn": "2283360230183", "WorkCode": "0", "Memoinfo": ""},
        {"USERID": "1", "CHECKTIME": "2026-12-01 16:05:00", "CHECKTYPE": "o", "VERIFYCODE": "1", "SENSORID": "102",
         "sn": "BRC7221760794", "WorkCode": "0", "Memoinfo": ""},
        {"USERID": "2", "CHECKTIME": "2026-12-01 09:00:00", "CHECKTYPE": "i", "VERIFYCODE": "15", "SENSORID": "1",
         "sn": "", "WorkCode": "0", "Memoinfo": ""},  # بدون sn ← يُربط بالجهاز حسب MachineNumber
        {"USERID": "999", "CHECKTIME": "2026-12-01 09:00:00", "CHECKTYPE": "I", "VERIFYCODE": "1", "SENSORID": "1",
         "sn": "2283360230183", "WorkCode": "0", "Memoinfo": ""},  # مستخدم غير معروف
        {"USERID": "2", "CHECKTIME": "2020-01-01 09:00:00", "CHECKTYPE": "I", "VERIFYCODE": "1", "SENSORID": "1",
         "sn": "2283360230183", "WorkCode": "0", "Memoinfo": ""},
    ],
}


@pytest.fixture
def fake_mdb(monkeypatch):
    def iter_rows(path, table, binary=False):
        for r in FAKE.get(table, []):
            yield dict(r)

    monkeypatch.setattr(mdb_reader, "list_tables", lambda p: list(FAKE.keys()))
    monkeypatch.setattr(mdb_reader, "iter_rows", iter_rows)
    monkeypatch.setattr(mdb_reader, "count_rows", lambda p, t: len(FAKE.get(t, [])))
    return "/fake/att2000.mdb"


# ----------------------------- التحويلات -----------------------------
def test_parse_datetime_formats():
    assert parse_datetime("2022-07-21 16:20:59") == datetime(2022, 7, 21, 16, 20, 59)
    assert parse_datetime("07/21/22 16:20:59") == datetime(2022, 7, 21, 16, 20, 59)
    assert parse_datetime("") is None and parse_datetime("garbage") is None


def test_parse_date_sanity():
    assert parse_date("1979-11-24 00:00:00") == date(1979, 11, 24)
    assert parse_date("1900-01-01 00:00:00") is None  # تاريخ افتراضي من ZK
    assert parse_date("11/24/65 00:00:00", min_year=1920) == date(1965, 11, 24)  # 2065 ← 1965


def test_gender_badge_punch():
    assert [normalize_gender(g) for g in ("F", "Female", "M", "Male", "", "x")] == ["F", "F", "M", "M", "", ""]
    assert parse_badge("378") == 378 and parse_badge(" 0042 ") == 42
    assert parse_badge("ABC") is None and parse_badge("") is None and parse_badge("99999999999") is None
    assert parse_punch_type("I") == "check_in" and parse_punch_type("o") == "check_out"
    assert parse_punch_type("") == "unknown"


def test_blob_to_b64():
    assert blob_to_b64("4E4F4E45") == ""  # "NONE"
    assert base64.b64decode(blob_to_b64(TPL_BYTES.hex())) == TPL_BYTES


# ----------------------------- الاستيراد -----------------------------
def _snapshot():
    return {"branches": Branch.objects.count(), "departments": Department.objects.count(),
            "positions": Position.objects.count(), "employees": Employee.objects.count(),
            "templates": FingerprintTemplate.objects.count(), "devices": ZKDevice.objects.count(),
            "logs": AttendanceRawLog.objects.count()}


@pytest.mark.django_db
def test_full_import_and_idempotency(fake_mdb):
    r1 = ZKImporter(fake_mdb).run()
    s1 = _snapshot()
    assert s1 == {"branches": 1, "departments": 4, "positions": 1, "employees": 2, "templates": 1, "devices": 2,
                  "logs": 4}
    # الهيكل الهرمي
    nermin = Department.objects.get(name_en="Nermin Khalid")
    assert nermin.parent_dept.name_en == "Doctors" and nermin.parent_dept.parent_dept.name_en == "OUR COMPANY"
    # الموظفون
    e1 = Employee.objects.get(device_user_id=378)
    assert e1.department.name_en == "Doctors" and e1.gender == "F" and e1.birth_date == date(1979, 11, 24)
    assert e1.phone == "01100681169" and e1.joining_date == date(2015, 12, 11) and e1.position.name_en == "Doctor"
    e2 = Employee.objects.get(device_user_id=589)
    assert e2.birth_date is None and e2.gender == "M" and e2.card_number == "12345"
    assert e2.national_id == "29001011234567" and e2.position_id == e1.position_id  # doctor/Doctor = وظيفة واحدة
    assert r1["counters"]["employees"]["skipped"] == 1 and any("ABC" in e["message"] for e in r1["errors"])
    # البصمات
    tpl = FingerprintTemplate.objects.get()
    assert base64.b64decode(tpl.template) == TPL_BYTES and tpl.version == "zk9" and tpl.finger_index == 0
    # الأجهزة (كلمة المرور محفوظة في الحقل فقط)
    old = ZKDevice.objects.get(serial_number="2283360230183")
    assert old.ip_address == "10.0.0.40" and old.port == 4370 and old.protocol == "tcp_ip" and old.password == "S3cr3t"
    # السجلات: السجل بدون sn يُربط بالجهاز رقم 1، وتجاهل المستخدم غير المعروف
    no_sn = AttendanceRawLog.objects.get(device_user_id=589, timestamp__year=2026)
    assert no_sn.device == old and no_sn.punch_type == "check_in" and no_sn.employee == e2
    assert r1["counters"]["logs"]["skipped_unknown_user"] == 1 and r1["counters"]["logs"]["created"] == 4
    assert old.raw_logs.filter(timestamp__year=2026).exists()

    # التشغيل الثاني: لا تكرار
    r2 = ZKImporter(fake_mdb).run()
    assert _snapshot() == s1
    assert r2["counters"]["logs"]["created"] == 0 and r2["counters"]["logs"]["already_existing"] == 4
    assert r2["counters"]["employees"].get("created", 0) == 0
    assert r2["counters"]["departments"].get("created", 0) == 0


@pytest.mark.django_db
def test_import_options_branch_and_date_range(fake_mdb, org):
    ZKImporter(fake_mdb, {"branch_id": org["b2"].pk, "date_from": "2026-01-01", "import_templates": False}).run()
    assert Department.objects.filter(branch=org["b2"], name_en="Doctors").exists()
    assert AttendanceRawLog.objects.count() == 3 and FingerprintTemplate.objects.count() == 0
    assert not Branch.objects.filter(code="MAIN").exists()


@pytest.mark.django_db
def test_existing_employee_keeps_arabic_name(fake_mdb, org):
    Employee.objects.create(name_ar="رحاب أبو المعاطي", device_user_id=378, branch=org["b1"])
    ZKImporter(fake_mdb).run()
    e = Employee.objects.get(device_user_id=378)
    assert e.name_ar == "رحاب أبو المعاطي" and e.name_en == "Dr. Rehab" and e.department.name_en == "Doctors"
    assert Employee.objects.filter(device_user_id=378).count() == 1


@pytest.mark.django_db
def test_raw_logs_never_deleted_on_reimport(fake_mdb):
    ZKImporter(fake_mdb).run()
    ids = set(AttendanceRawLog.objects.values_list("id", flat=True))
    ZKImporter(fake_mdb, {"date_from": "2030-01-01"}).run()
    assert set(AttendanceRawLog.objects.values_list("id", flat=True)) == ids


# ----------------------------- الأرشيف -----------------------------
def test_prepare_mdb_from_zip(tmp_path):
    zpath = tmp_path / "db.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("folder/att2000.mdb", b"fake-mdb-content")
    out = mdb_reader.prepare_mdb(str(zpath), str(tmp_path / "work"))
    assert out.endswith("att2000.mdb") and open(out, "rb").read() == b"fake-mdb-content"
    # المرة الثانية تعيد نفس الملف دون فك جديد
    assert mdb_reader.prepare_mdb(str(zpath), str(tmp_path / "work")) == out


def test_prepare_mdb_rejects_bad_extension(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("x")
    with pytest.raises(mdb_reader.MDBError):
        mdb_reader.prepare_mdb(str(p), str(tmp_path / "w"))


def test_zip_without_mdb(tmp_path):
    zpath = tmp_path / "db.zip"
    with zipfile.ZipFile(zpath, "w") as z:
        z.writestr("readme.txt", b"x")
    with pytest.raises(mdb_reader.MDBError):
        mdb_reader.prepare_mdb(str(zpath), str(tmp_path / "work"))


# ----------------------------- API -----------------------------
@pytest.mark.django_db
def test_api_upload_preview_start(auth_client, fake_mdb, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("att2000.mdb", b"fake")
    buf.seek(0)
    buf.name = "att2000.zip"
    r = auth_client.post("/api/zk-import/jobs/upload/", {"file": buf}, format="multipart")
    assert r.status_code == 201, r.data
    assert r.data["status"] == "ready" and r.data["preview"]["summary"]["users"] == 3
    assert "CommPassword" not in str(r.data) and "S3cr3t" not in str(r.data)
    job_id = r.data["id"]
    r = auth_client.post(f"/api/zk-import/jobs/{job_id}/start/", {"import_logs": True}, format="json")
    assert r.status_code in (200, 202), r.data
    job = ImportJob.objects.get(pk=job_id)
    assert job.status == "completed" and job.progress == 100
    assert job.counters["employees"]["created"] == 2
    r = auth_client.get(f"/api/zk-import/jobs/{job_id}/")
    assert r.status_code == 200 and r.data["counters"]["logs"]["created"] == 4
    assert auth_client.get("/api/zk-import/jobs/").status_code == 200
    from apps.accounts.models import AuditLog
    assert AuditLog.objects.filter(model_name="zk_import", object_id=job_id).count() >= 2


@pytest.mark.django_db
def test_api_rejects_bad_extension_and_forbidden_role(auth_client, api_client, django_user_model):
    f = io.BytesIO(b"x")
    f.name = "evil.exe"
    assert auth_client.post("/api/zk-import/jobs/upload/", {"file": f}, format="multipart").status_code == 400
    u = django_user_model.objects.create_user(username="emp_t", password="x-Pass-12345", role="dept_manager")
    api_client.force_authenticate(u)
    assert api_client.get("/api/zk-import/jobs/").status_code == 403


# ----------------------------- الأجهزة بالـ IP -----------------------------
@pytest.mark.django_db
def test_add_device_by_ip_only_and_pull_users(auth_client):
    r = auth_client.post("/api/devices/", {"ip_address": "10.0.0.50", "protocol": "mock"}, format="json")
    assert r.status_code == 201, r.data
    assert r.data["serial_number"] == "IP-10.0.0.50-4370" and r.data["port"] == 4370 and "password" not in r.data
    dup = auth_client.post("/api/devices/", {"ip_address": "10.0.0.50", "protocol": "mock"}, format="json")
    assert dup.status_code == 400
    dev_id = r.data["id"]
    r = auth_client.post(f"/api/devices/{dev_id}/pull_users/", {}, format="json")
    assert r.status_code == 200 and r.data["is_simulation"] is True and r.data["employees_created"] == 8
    r = auth_client.post(f"/api/devices/{dev_id}/pull_users/", {}, format="json")
    assert r.data["employees_created"] == 0
    r = auth_client.post(f"/api/devices/{dev_id}/sync/", {"full": "true"}, format="json")
    assert r.status_code == 200 and r.data["records_new"] > 0


def test_unknown_device_constant():
    assert importer.UNKNOWN_DEVICE_SERIAL == "ZK-IMPORT-UNKNOWN"


@pytest.mark.django_db
def test_api_status_and_get_preview(auth_client, fake_mdb, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("att2000.mdb", b"fake")
    buf.seek(0)
    buf.name = "att2000.zip"
    job_id = auth_client.post("/api/zk-import/jobs/upload/", {"file": buf}, format="multipart").data["id"]
    r = auth_client.get(f"/api/zk-import/jobs/{job_id}/preview/")
    assert r.status_code == 200 and r.data["preview"]["summary"]["logs"] == 5
    r = auth_client.get(f"/api/zk-import/jobs/{job_id}/status/")
    assert r.status_code == 200 and r.data["status"] == "ready" and r.data["progress"] == 0


@pytest.mark.django_db
def test_device_pull_logs(auth_client):
    dev = ZKDevice.objects.create(name="M", serial_number="SN-PL", protocol="mock")
    r = auth_client.post(f"/api/devices/{dev.pk}/pull_logs/", {"full": "true"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "success" and r.data["records_fetched"] == 16
