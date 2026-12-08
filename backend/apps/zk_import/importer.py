"""محرك استيراد قاعدة بيانات ZKTeco (Att2000 / ZKTime Access) إلى النظام.

الترتيب: الفرع ← الأقسام (بالتسلسل الهرمي) ← الوظائف ← الموظفون ← قوالب البصمات ← الأجهزة ← سجلات البصمة الخام.
كل خطوة idempotent: إعادة استيراد نفس الملف لا تُنشئ أي تكرار (مفاتيح طبيعية + قيود unique + ignore_conflicts).
سجلات البصمة الخام لا تُحذف ولا تُعدّل أبداً - تُضاف الجديدة فقط.
"""
import base64
import hashlib
import ipaddress
import logging
import time
from datetime import date, datetime
from typing import Callable, Dict, Optional
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction

from apps.attendance.models import AttendanceRawLog
from apps.devices.models import FingerprintTemplate, ZKDevice
from apps.employees.models import Branch, Department, Employee, Position

from . import mdb_reader

logger = logging.getLogger("apps.zk_import")

DEFAULT_BRANCH_NAME = "الفرع الرئيسي"
DEFAULT_BRANCH_CODE = "MAIN"
UNKNOWN_DEVICE_SERIAL = "ZK-IMPORT-UNKNOWN"
MAX_ERRORS = 500
INT32_MAX = 2147483647
DATE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%m/%d/%y %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%Y-%m-%d", "%m/%d/%y", "%m/%d/%Y")
KEY_TABLES = ("DEPARTMENTS", "USERINFO", "TEMPLATE", "FaceTemp", "Machines", "CHECKINOUT")


# ---------------------------------------------------------------------------
# دوال التحويل (قابلة للاختبار منفردة)
# ---------------------------------------------------------------------------
def parse_datetime(value: str) -> Optional[datetime]:
    value = (value or "").strip()
    if not value:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def parse_date(value: str, min_year: int = 1920, max_year: Optional[int] = None) -> Optional[date]:
    dt = parse_datetime(value)
    if not dt:
        return None
    d = dt.date()
    max_year = max_year or date.today().year + 1
    if d.year > max_year and d.year - 100 >= min_year:  # سنة بخانتين فُسّرت خطأً (مثال 65 ← 2065)
        d = d.replace(year=d.year - 100)
    if d.year < min_year or d.year > max_year:
        return None
    return d


def normalize_gender(value: str) -> str:
    v = (value or "").strip().lower()
    if v in ("m", "male", "ذكر", "1"):
        return "M"
    if v in ("f", "female", "أنثى", "انثى", "0"):
        return "F"
    return ""


def parse_badge(value: str) -> Optional[int]:
    """رقم المستخدم على الجهاز (Badgenumber) - يجب أن يكون رقمياً."""
    v = (value or "").strip()
    if not v.isdigit():
        return None
    n = int(v)
    return n if 0 < n <= INT32_MAX else None


def parse_punch_type(value: str) -> str:
    v = (value or "").strip().upper()
    if v in ("I", "0"):
        return AttendanceRawLog.PunchType.CHECK_IN
    if v in ("O", "1"):
        return AttendanceRawLog.PunchType.CHECK_OUT
    return AttendanceRawLog.PunchType.UNKNOWN


def first_non_empty(*values: str) -> str:
    for v in values:
        v = (v or "").strip().strip("-").strip()
        if v:
            return v
    return ""


def clean_national_id(value: str) -> str:
    v = (value or "").strip()
    return v if v.isdigit() and len(v) == 14 else ""


def blob_to_b64(hex_value: str) -> str:
    raw = mdb_reader.hex_to_bytes(hex_value)
    if not raw or raw.strip(b"\x00") in (b"", b"NONE"):
        return ""
    return base64.b64encode(raw).decode("ascii")


# ---------------------------------------------------------------------------
# معاينة الملف
# ---------------------------------------------------------------------------
def build_preview(mdb_path: str, sample_size: int = 10) -> dict:
    tables = mdb_reader.list_tables(mdb_path)
    counts = {}
    for t in tables:
        try:
            counts[t] = mdb_reader.count_rows(mdb_path, t)
        except mdb_reader.MDBError:
            counts[t] = None
    missing = [t for t in ("USERINFO", "CHECKINOUT") if t not in tables]
    departments, users = [], []
    if "DEPARTMENTS" in tables:
        for i, r in enumerate(mdb_reader.iter_rows(mdb_path, "DEPARTMENTS")):
            if i >= 50:
                break
            departments.append({"id": r.get("DEPTID"), "name": r.get("DEPTNAME"), "parent": r.get("SUPDEPTID")})
    if "USERINFO" in tables:
        for i, r in enumerate(mdb_reader.iter_rows(mdb_path, "USERINFO")):
            if i >= sample_size:
                break
            users.append({"badge": r.get("Badgenumber"), "name": r.get("Name"), "department_id": r.get("DEFAULTDEPTID"),
                          "title": r.get("TITLE")})
    machines = []
    if "Machines" in tables:
        for r in mdb_reader.iter_rows(mdb_path, "Machines"):  # بدون كلمة مرور الاتصال
            machines.append({"name": r.get("MachineAlias"), "ip": r.get("IP"), "port": r.get("Port"),
                             "serial": r.get("sn"), "machine_number": r.get("MachineNumber"),
                             "has_password": bool((r.get("CommPassword") or "").strip())})
    return {
        "tables": [{"name": t, "rows": counts.get(t)} for t in tables],
        "summary": {
            "departments": counts.get("DEPARTMENTS") or 0, "users": counts.get("USERINFO") or 0,
            "templates": counts.get("TEMPLATE") or 0, "faces": counts.get("FaceTemp") or 0,
            "devices": counts.get("Machines") or 0, "logs": counts.get("CHECKINOUT") or 0,
        },
        "sample_departments": departments, "sample_users": users, "machines": machines,
        "missing_tables": missing, "is_valid": not missing,
    }


# ---------------------------------------------------------------------------
# المستورد
# ---------------------------------------------------------------------------
class ZKImporter:
    def __init__(self, mdb_path: str, options: Optional[dict] = None, progress_cb: Optional[Callable] = None,
                 job_id: Optional[int] = None):
        self.mdb_path = mdb_path
        self.options = {"import_logs": True, "import_templates": True, "import_positions": True,
                        "import_devices": True, "update_existing": True, "set_sync_checkpoint": True, **(options or {})}
        self.progress_cb = progress_cb
        self.job_id = job_id
        self.tz = ZoneInfo(settings.TIME_ZONE)
        self.batch_size = getattr(settings, "ZK_IMPORT_LOG_BATCH_SIZE", 5000)
        self.counters: Dict[str, Dict[str, int]] = {}
        self.errors: list = []
        self.error_count = 0
        self.tables: list = []
        self.branch: Optional[Branch] = None
        self.dept_map: Dict[str, Department] = {}
        self.position_map: Dict[str, Position] = {}
        self.userid_to_badge: Dict[str, int] = {}
        self.badge_to_emp: Dict[int, int] = {}
        self.device_by_serial: Dict[str, ZKDevice] = {}
        self.device_by_number: Dict[str, ZKDevice] = {}
        self.timings: Dict[str, float] = {}

    # ----------------------------- أدوات -----------------------------
    def _count(self, entity: str, key: str, n: int = 1):
        self.counters.setdefault(entity, {})
        self.counters[entity][key] = self.counters[entity].get(key, 0) + n

    def _error(self, step: str, message: str, row=None):
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append({"step": step, "row": row, "message": message})

    def _progress(self, pct: int, step: str):
        if self.progress_cb:
            self.progress_cb(min(max(int(pct), 0), 100), step, self)

    def _has(self, table: str) -> bool:
        return table in self.tables

    # ----------------------------- التشغيل -----------------------------
    def run(self) -> dict:
        t0 = time.monotonic()
        self.tables = mdb_reader.list_tables(self.mdb_path)
        if not self._has("USERINFO"):
            raise mdb_reader.MDBError("الملف لا يحتوي على جدول USERINFO - ليس قاعدة بيانات ZK صالحة")
        steps = [
            (2, "الفرع", self.import_branch),
            (5, "الأقسام", self.import_departments),
            (8, "الوظائف", self.import_positions),
            (12, "الموظفون", self.import_employees),
            (22, "قوالب البصمات", self.import_templates),
            (28, "الأجهزة", self.import_devices),
            (30, "سجلات البصمة", self.import_logs),
        ]
        for pct, name, fn in steps:
            self._progress(pct, name)
            s = time.monotonic()
            fn()
            self.timings[name] = round(time.monotonic() - s, 2)
        self.timings["الإجمالي"] = round(time.monotonic() - t0, 2)
        self._progress(100, "اكتمل")
        return {"counters": self.counters, "errors": self.errors, "error_count": self.error_count,
                "timings": self.timings}

    # ----------------------------- الفرع -----------------------------
    def import_branch(self):
        bid = self.options.get("branch_id")
        if bid:
            self.branch = Branch.objects.get(pk=bid)
            self._count("branch", "existing")
            return
        branch = (Branch.objects.filter(name_ar=DEFAULT_BRANCH_NAME).order_by("pk").first()
                  or Branch.all_objects.filter(code=DEFAULT_BRANCH_CODE).first())
        if branch:
            if branch.is_deleted:
                branch.restore()
            self._count("branch", "existing")
        else:
            branch = Branch.objects.create(name_ar=DEFAULT_BRANCH_NAME, name_en="Main Branch", code=DEFAULT_BRANCH_CODE)
            self._count("branch", "created")
        self.branch = branch

    # ----------------------------- الأقسام -----------------------------
    def _free_code(self, model, base: str) -> str:
        code, i = base[:20], 1
        while model.all_objects.filter(code=code).exists():
            i += 1
            code = f"{base[:17]}-{i}"
        return code

    def import_departments(self):
        if not self._has("DEPARTMENTS"):
            return
        rows = [r for r in mdb_reader.iter_rows(self.mdb_path, "DEPARTMENTS")]
        by_id = {r["DEPTID"].strip(): r for r in rows if r.get("DEPTID", "").strip()}
        existing = {}
        for d in Department.objects.filter(branch=self.branch):
            for n in (d.name_en, d.name_ar):
                if n:
                    existing.setdefault(n.strip().casefold(), d)

        # ترتيب طوبولوجي: الأب قبل الابن
        ordered, seen = [], set()

        def visit(did, chain=()):
            if did in seen or did not in by_id or did in chain:
                return
            parent = (by_id[did].get("SUPDEPTID") or "").strip()
            if parent and parent != did:
                visit(parent, chain + (did,))
            seen.add(did)
            ordered.append(did)

        for did in by_id:
            visit(did)

        for did in ordered:
            r = by_id[did]
            name = (r.get("DEPTNAME") or "").strip() or f"قسم {did}"
            parent_id = (r.get("SUPDEPTID") or "").strip()
            parent = self.dept_map.get(parent_id) if parent_id not in ("", "0", did) else None
            dept = existing.get(name.casefold())
            if dept is None:
                dept = Department.objects.create(
                    name_ar=name, name_en=name, branch=self.branch, parent_dept=parent,
                    code=self._free_code(Department, f"ZK{self.branch.pk}-{did}"))
                existing[name.casefold()] = dept
                self._count("departments", "created")
            elif self.options["update_existing"] and parent is not None and dept.parent_dept_id != parent.pk \
                    and parent.pk != dept.pk:
                dept.parent_dept = parent
                dept.save(update_fields=["parent_dept", "updated_at"])
                self._count("departments", "updated")
            else:
                self._count("departments", "unchanged")
            self.dept_map[did] = dept

    # ----------------------------- الوظائف -----------------------------
    def import_positions(self):
        if not self.options["import_positions"]:
            return
        titles = {}
        for r in mdb_reader.iter_rows(self.mdb_path, "USERINFO"):
            t = " ".join((r.get("TITLE") or "").split())
            if t:
                titles.setdefault(t.casefold(), t)
        existing = {}
        for p in Position.all_objects.all():
            for n in (p.name_en, p.name_ar):
                if n:
                    existing.setdefault(n.strip().casefold(), p)
        for key, title in titles.items():
            pos = existing.get(key)
            if pos is None:
                code = "ZKP-" + hashlib.md5(key.encode("utf-8")).hexdigest()[:12]
                pos = Position.all_objects.filter(code=code).first() or Position.objects.create(
                    name_ar=title[:150], name_en=title[:150], code=code)
                self._count("positions", "created")
            else:
                self._count("positions", "unchanged")
            self.position_map[key] = pos

    # ----------------------------- الموظفون -----------------------------
    def _next_employee_number(self) -> int:
        last = (Employee.all_objects.filter(employee_id__startswith="EMP-").order_by("-employee_id")
                .values_list("employee_id", flat=True).first())
        return int(last.split("-")[1]) + 1 if last and last.split("-")[1].isdigit() else 1

    def import_employees(self):
        update = self.options["update_existing"]
        existing = {e.device_user_id: e for e in Employee.all_objects.filter(device_user_id__isnull=False)}
        next_no = self._next_employee_number()
        to_create, to_update, seen_badges = [], [], set()
        upd_fields = {"name_en", "department", "position", "branch", "joining_date", "birth_date", "gender", "phone",
                      "card_number", "national_id", "name_ar"}
        for idx, r in enumerate(mdb_reader.iter_rows(self.mdb_path, "USERINFO"), start=1):
            uid = (r.get("USERID") or "").strip()
            badge = parse_badge(r.get("Badgenumber"))
            if badge is None:
                self._count("employees", "skipped")
                self._error("employees", f"رقم بصمة غير رقمي: '{r.get('Badgenumber')}' ({r.get('Name')})", idx)
                continue
            if uid:
                self.userid_to_badge[uid] = badge
            if badge in seen_badges:
                self._count("employees", "skipped")
                self._error("employees", f"رقم بصمة مكرر في الملف: {badge}", idx)
                continue
            seen_badges.add(badge)
            name = " ".join((r.get("Name") or "").split())[:200]
            title_key = " ".join((r.get("TITLE") or "").split()).casefold()
            data = {
                "name_en": name,
                "department": self.dept_map.get((r.get("DEFAULTDEPTID") or "").strip()),
                "position": self.position_map.get(title_key) if title_key else None,
                "branch": self.branch,
                "joining_date": parse_date(r.get("HIREDDAY"), min_year=1950),
                "birth_date": parse_date(r.get("BIRTHDAY"), min_year=1920),
                "gender": normalize_gender(r.get("Gender")),
                "phone": first_non_empty(r.get("PAGER"), r.get("OPHONE"), r.get("FPHONE"))[:20],
                "card_number": (r.get("CardNo") or "").strip()[:50],
                "national_id": clean_national_id(r.get("SSN")),
            }
            emp = existing.get(badge)
            if emp is None:
                emp = Employee(device_user_id=badge, name_ar=name or f"موظف {badge}", employee_id=f"EMP-{next_no:05d}",
                               **data)
                next_no += 1
                to_create.append(emp)
                continue
            if emp.is_deleted or not update:
                self._count("employees", "unchanged")
                continue
            changed = False
            for f, v in data.items():
                if v in (None, ""):
                    continue  # لا نمسح بيانات موجودة بقيمة فارغة من الملف
                cur = getattr(emp, f + "_id" if f in ("department", "position", "branch") else f)
                new = v.pk if f in ("department", "position", "branch") else v
                if cur != new:
                    setattr(emp, f, v)
                    changed = True
            if not emp.name_ar and name:
                emp.name_ar, changed = name, True
            if changed:
                to_update.append(emp)
            else:
                self._count("employees", "unchanged")
        with transaction.atomic():
            Employee.objects.bulk_create(to_create, batch_size=500)
            if to_update:
                Employee.objects.bulk_update(to_update, list(upd_fields), batch_size=500)
        self._count("employees", "created", len(to_create))
        self._count("employees", "updated", len(to_update))
        self.badge_to_emp = dict(Employee.all_objects.filter(device_user_id__isnull=False)
                                 .values_list("device_user_id", "id"))

    # ----------------------------- قوالب البصمات -----------------------------
    def import_templates(self):
        if not self.options["import_templates"] or not self._has("TEMPLATE"):
            return
        existing = {(t.employee_id, t.finger_index): t for t in FingerprintTemplate.objects.all()}
        to_create, to_update = [], []
        for idx, r in enumerate(mdb_reader.iter_rows(self.mdb_path, "TEMPLATE", binary=True), start=1):
            badge = self.userid_to_badge.get((r.get("USERID") or "").strip())
            emp_id = self.badge_to_emp.get(badge) if badge else None
            if not emp_id:
                self._count("templates", "skipped")
                continue
            variants = {k: blob_to_b64(r.get(k, "")) for k in ("TEMPLATE4", "TEMPLATE3", "TEMPLATE", "TEMPLATE1",
                                                                 "TEMPLATE2")}
            variants = {k: v for k, v in variants.items() if v}
            if not variants:
                self._count("templates", "skipped")
                continue
            primary_key = next(iter(variants))
            version = {"TEMPLATE4": "zk10", "TEMPLATE3": "zk9"}.get(primary_key, "legacy")
            tpl = variants[primary_key]
            try:
                finger = int((r.get("FINGERID") or "0").strip() or 0)
                flag = int((r.get("Flag") or "1").strip() or 1)
            except ValueError:
                self._error("templates", f"FINGERID غير صالح: {r.get('FINGERID')}", idx)
                self._count("templates", "skipped")
                continue
            extra = {"zk_template_id": r.get("TEMPLATEID"), "source_column": primary_key,
                     "others": {k: v for k, v in variants.items() if k != primary_key}}
            size = len(base64.b64decode(tpl))
            cur = existing.get((emp_id, finger))
            if cur is None:
                obj = FingerprintTemplate(employee_id=emp_id, finger_index=finger, template=tpl, version=version,
                                          source="zk_mdb", flag=flag, size_bytes=size, extra=extra)
                existing[(emp_id, finger)] = obj
                to_create.append(obj)
            elif cur.template != tpl or cur.version != version:
                cur.template, cur.version, cur.flag, cur.size_bytes, cur.extra = tpl, version, flag, size, extra
                if cur.pk:
                    to_update.append(cur)
            else:
                self._count("templates", "unchanged")
        with transaction.atomic():
            FingerprintTemplate.objects.bulk_create(to_create, batch_size=500, ignore_conflicts=True)
            if to_update:
                FingerprintTemplate.objects.bulk_update(to_update, ["template", "version", "flag", "size_bytes", "extra",
                                                                    "updated_at"], batch_size=500)
        self._count("templates", "created", len(to_create))
        self._count("templates", "updated", len(to_update))

    # ----------------------------- الأجهزة -----------------------------
    def import_devices(self):
        if self.options["import_devices"] and self._has("Machines"):
            for idx, r in enumerate(mdb_reader.iter_rows(self.mdb_path, "Machines"), start=1):
                ip_raw = (r.get("IP") or "").strip()
                try:
                    ip = str(ipaddress.ip_address(ip_raw)) if ip_raw else None
                except ValueError:
                    ip = None
                    self._error("devices", f"عنوان IP غير صالح: {ip_raw}", idx)
                number = (r.get("MachineNumber") or "").strip()
                serial = (r.get("sn") or "").strip()[:50] or f"ZK-{ip or 'NOIP'}-{number or idx}"
                try:
                    port = int((r.get("Port") or "4370").strip() or 4370)
                except ValueError:
                    port = 4370
                password = (r.get("CommPassword") or "").strip()[:50]
                dev = ZKDevice.all_objects.filter(serial_number=serial).first()
                if dev is None:
                    dev = ZKDevice.objects.create(
                        name=((r.get("MachineAlias") or "").strip() or f"جهاز {ip or serial}")[:100],
                        serial_number=serial, device_model=(r.get("ProductType") or "").strip()[:50], ip_address=ip,
                        port=port, branch=self.branch, protocol=ZKDevice.Protocol.TCP_IP, password=password,
                        notes=f"مستورد من قاعدة بيانات ZK - رقم الجهاز (MachineNumber): {number}")
                    self._count("devices", "created")
                else:
                    changed = []
                    for f, v in (("ip_address", ip), ("port", port), ("password", password)):
                        if v not in (None, "") and getattr(dev, f) != v:
                            setattr(dev, f, v)
                            changed.append(f)
                    if changed and self.options["update_existing"]:
                        dev.save(update_fields=changed + ["updated_at"])
                        self._count("devices", "updated")
                    else:
                        self._count("devices", "unchanged")
                self.device_by_serial[serial] = dev
                if number:
                    self.device_by_number[number] = dev
        for d in ZKDevice.all_objects.all():
            self.device_by_serial.setdefault(d.serial_number, d)

    def _unknown_device(self) -> ZKDevice:
        dev = ZKDevice.all_objects.filter(serial_number=UNKNOWN_DEVICE_SERIAL).first()
        if dev is None:
            dev = ZKDevice.objects.create(name="سجلات مستوردة - جهاز غير محدد", serial_number=UNKNOWN_DEVICE_SERIAL,
                                          protocol=ZKDevice.Protocol.TCP_IP, is_active=False, branch=self.branch,
                                          notes="جهاز افتراضي لسجلات قاعدة بيانات ZK التي لا تحمل رقماً تسلسلياً معروفاً")
            self._count("devices", "created_placeholder")
        self.device_by_serial[UNKNOWN_DEVICE_SERIAL] = dev
        return dev

    # ----------------------------- سجلات البصمة -----------------------------
    def import_logs(self):
        if not self.options["import_logs"] or not self._has("CHECKINOUT"):
            return
        d_from = self.options.get("date_from")
        d_to = self.options.get("date_to")
        d_from = date.fromisoformat(d_from) if isinstance(d_from, str) and d_from else d_from
        d_to = date.fromisoformat(d_to) if isinstance(d_to, str) and d_to else d_to
        total = mdb_reader.count_rows(self.mdb_path, "CHECKINOUT") or 1
        batch_id = f"zkimp-{self.job_id or 'cli'}"
        before = AttendanceRawLog.objects.count()
        max_ts: Dict[int, datetime] = {}
        batch, valid = [], 0
        for idx, r in enumerate(mdb_reader.iter_rows(self.mdb_path, "CHECKINOUT"), start=1):
            self._count("logs", "read")
            badge = self.userid_to_badge.get((r.get("USERID") or "").strip())
            if badge is None:
                self._count("logs", "skipped_unknown_user")
                continue
            naive = parse_datetime(r.get("CHECKTIME"))
            if naive is None:
                self._count("logs", "skipped_bad_time")
                self._error("logs", f"وقت غير صالح: {r.get('CHECKTIME')}", idx)
                continue
            if (d_from and naive.date() < d_from) or (d_to and naive.date() > d_to):
                self._count("logs", "skipped_out_of_range")
                continue
            sn = (r.get("sn") or "").strip()
            dev = self.device_by_serial.get(sn) if sn else None
            if dev is None:
                dev = self.device_by_number.get((r.get("SENSORID") or "").strip())
            if dev is None and sn:
                dev = ZKDevice.objects.create(name=f"جهاز {sn}"[:100], serial_number=sn[:50], branch=self.branch,
                                              protocol=ZKDevice.Protocol.TCP_IP,
                                              notes="أنشئ تلقائياً من سجلات قاعدة بيانات ZK (بدون IP)")
                self.device_by_serial[sn] = dev
                self._count("devices", "created_from_logs")
            if dev is None:
                dev = self.device_by_serial.get(UNKNOWN_DEVICE_SERIAL) or self._unknown_device()
            ts = naive.replace(tzinfo=self.tz)
            raw = {"src": "zk_mdb", "type": r.get("CHECKTYPE", ""), "verify": r.get("VERIFYCODE", ""),
                   "sensor": r.get("SENSORID", ""), "sn": sn, "workcode": r.get("WorkCode", "")}
            if (r.get("Memoinfo") or "").strip():
                raw["memo"] = r["Memoinfo"].strip()[:200]
            emp_id = self.badge_to_emp.get(badge)
            batch.append(AttendanceRawLog(device=dev, employee_id=emp_id, device_user_id=badge,
                                          timestamp=ts, punch_type=parse_punch_type(r.get("CHECKTYPE")),
                                          raw_data=raw, sync_batch_id=batch_id,
                                          device_record_id=AttendanceRawLog.make_record_id(badge, ts),
                                          match_status="matched" if emp_id else "unmatched"))
            valid += 1
            if dev.pk not in max_ts or ts > max_ts[dev.pk]:
                max_ts[dev.pk] = ts
            if len(batch) >= self.batch_size:
                AttendanceRawLog.objects.bulk_create(batch, batch_size=self.batch_size, ignore_conflicts=True)
                batch = []
                self._progress(30 + 69 * idx / total, f"سجلات البصمة ({idx:,} / {total:,})")
        if batch:
            AttendanceRawLog.objects.bulk_create(batch, batch_size=self.batch_size, ignore_conflicts=True)
        created = AttendanceRawLog.objects.count() - before
        self._count("logs", "created", created)
        self._count("logs", "already_existing", valid - created)
        if self.options["set_sync_checkpoint"]:
            # نقطة بداية المزامنة من الجهاز = آخر بصمة مستوردة (لتسريع أول سحب مباشر من الجهاز)
            for dev_id, ts in max_ts.items():
                ZKDevice.all_objects.filter(pk=dev_id, last_sync_at__isnull=True).update(last_sync_at=ts)
