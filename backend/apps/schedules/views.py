"""واجهات الشيفتات والجداول الشهرية والحساب الشهري."""
import calendar
import csv
import io
from datetime import date, datetime

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.employees.models import Department, Employee

from .calculator import MonthlyCalculator
from .models import (AttendanceCalculationResult, EmployeeShiftAssignment, MonthlyScheduleEntry, OvertimeMultiplier,
                     ShiftType)
from .permissions import (CanManageSchedules, IsScheduleAdminOrReadOnly, has_full_access, managed_department_ids,
                          scoped_employees)
from .serializers import (AssignmentSerializer, MonthlyEntrySerializer, MultiplierSerializer, ResultListSerializer,
                          ResultSerializer, ShiftTypeSerializer)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
UPLOAD_COLUMNS = ["employee_id", "date", "shift_name", "leave_note"]


# ---------------------------------------------------------------- helpers
def _year_month(data):
    try:
        y, m = int(data.get("year")), int(data.get("month"))
    except (TypeError, ValueError):
        raise ValidationError({"detail": "يجب تحديد السنة والشهر"})
    if not (1 <= m <= 12 and 2000 <= y <= 2100):
        raise ValidationError({"detail": "السنة أو الشهر غير صحيح"})
    return y, m


def _find_employee(value, qs):
    """رقم الموظف (الكود) أو رقم المستخدم على جهاز البصمة."""
    v = str(value or "").strip()
    if v.endswith(".0"):
        v = v[:-2]
    if not v:
        return None
    emp = qs.filter(employee_id=v).first()
    if emp is None and v.lstrip("-").isdigit():
        emp = qs.filter(device_user_id=int(v)).first()
    return emp


def _employees_from_request(request, data):
    """employee_id / employee_ids / department_id ضمن نطاق صلاحية المستخدم."""
    qs = scoped_employees(request.user)
    ids = data.get("employee_ids")
    if ids is None and data.get("employee_id") not in (None, ""):
        ids = [data.get("employee_id")]
    if isinstance(ids, str):
        ids = [x for x in ids.split(",") if x.strip()]
    if ids:
        emps, missing = [], []
        for v in ids:
            e = _find_employee(v, qs)
            (emps.append(e) if e else missing.append(str(v)))
        if missing:
            raise PermissionDenied(f"موظفون غير موجودين أو خارج صلاحيتك: {', '.join(missing[:10])}")
        return emps
    dep = data.get("department_id")
    if dep not in (None, ""):
        try:
            dep = int(dep)
        except (TypeError, ValueError):
            raise ValidationError({"department_id": "قيمة غير صحيحة"})
        if not has_full_access(request.user) and dep not in managed_department_ids(request.user):
            raise PermissionDenied("هذا القسم خارج صلاحيتك")
        return list(qs.filter(department_id=dep).order_by("name_ar"))
    if has_full_access(request.user):
        raise ValidationError({"detail": "حدد موظفاً أو قسماً"})
    return list(qs.order_by("name_ar"))


def _parse_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _read_upload(f):
    """يعيد صفوفاً كقواميس من ملف xlsx أو csv."""
    name = (f.name or "").lower()
    raw = f.read()
    if name.endswith(".csv"):
        text = raw.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
    elif name.endswith((".xlsx", ".xlsm")):
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        rows = [list(r) for r in wb.active.iter_rows(values_only=True)]
    else:
        raise ValidationError({"file": "الصيغ المدعومة: xlsx أو csv"})
    if not rows:
        raise ValidationError({"file": "الملف فارغ"})
    header = [str(h or "").strip().lower() for h in rows[0]]
    missing = [c for c in ("employee_id", "date") if c not in header]
    if missing:
        raise ValidationError({"file": f"أعمدة ناقصة: {', '.join(missing)}. الأعمدة المطلوبة: {', '.join(UPLOAD_COLUMNS)}"})
    idx = {c: header.index(c) for c in UPLOAD_COLUMNS if c in header}
    out = []
    for n, r in enumerate(rows[1:], start=2):
        if not any(c not in (None, "") for c in r):
            continue
        get = lambda c: (r[idx[c]] if c in idx and idx[c] < len(r) else None)  # noqa: E731
        out.append((n, {c: get(c) for c in UPLOAD_COLUMNS}))
    return out


def _xlsx_response(wb, filename):
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{filename}"'
    return resp


def _hm(minutes):
    minutes = int(minutes or 0)
    return f"{minutes // 60}:{minutes % 60:02d}"


HEADER_FILL = PatternFill("solid", fgColor="0A1F5C")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def _style_header(ws):
    for c in ws[1]:
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(horizontal="center")
    ws.sheet_view.rightToLeft = True


# ---------------------------------------------------------------- shifts
class ShiftTypeViewSet(viewsets.ModelViewSet):
    serializer_class = ShiftTypeSerializer
    permission_classes = [IsScheduleAdminOrReadOnly]
    pagination_class = None

    def get_queryset(self):
        qs = ShiftType.objects.select_related("department")
        u = self.request.user
        if not has_full_access(u):
            qs = qs.filter(Q(department__isnull=True) | Q(department_id__in=managed_department_ids(u)), is_active=True)
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs

    def perform_destroy(self, instance):
        if instance.assignments.exists() or instance.schedule_entries.exists():
            instance.is_active = False  # مستخدم في جداول سابقة: تعطيل بدل الحذف
            instance.save(update_fields=["is_active", "updated_at"])
        else:
            instance.delete()


class MultiplierViewSet(viewsets.ModelViewSet):
    serializer_class = MultiplierSerializer
    permission_classes = [IsScheduleAdminOrReadOnly]
    pagination_class = None
    queryset = OvertimeMultiplier.objects.all()


# ---------------------------------------------------------------- assignments
class AssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = AssignmentSerializer
    permission_classes = [CanManageSchedules]
    pagination_class = None
    http_method_names = ["get", "post", "put", "patch", "delete"]

    def get_queryset(self):
        qs = EmployeeShiftAssignment.objects.select_related("employee", "shift_type").filter(
            employee__in=scoped_employees(self.request.user))
        p = self.request.query_params
        if p.get("employee_id"):
            emp = _find_employee(p["employee_id"], scoped_employees(self.request.user))
            qs = qs.filter(employee=emp) if emp else qs.none()
        if p.get("department_id"):
            qs = qs.filter(employee__department_id=p["department_id"])
        return qs.order_by("employee__name_ar")

    def _check(self, data):
        emp = data.get("employee")
        if emp and not scoped_employees(self.request.user).filter(pk=emp.pk).exists():
            raise PermissionDenied("هذا الموظف خارج صلاحيتك")
        sh = data.get("shift_type")
        if sh and not sh.is_active:
            raise ValidationError({"shift_type": "الشيفت غير نشط"})

    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        self._check(s.validated_data)
        d = dict(s.validated_data)
        obj, created = EmployeeShiftAssignment.objects.update_or_create(employee=d.pop("employee"), defaults=d)
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def perform_update(self, serializer):
        self._check(serializer.validated_data)
        serializer.save()


# ---------------------------------------------------------------- monthly schedule
class MonthlyScheduleViewSet(viewsets.ViewSet):
    permission_classes = [CanManageSchedules]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def list(self, request):
        """?year&month + (employee_id أو department_id). يعيد الموظفين والخلايا لعرض الجدول التفاعلي."""
        y, m = _year_month(request.query_params)
        p = request.query_params
        if p.get("employee_id") or p.get("department_id"):
            emps = _employees_from_request(request, p)
        else:
            emps = list(scoped_employees(request.user).order_by("name_ar")) if not has_full_access(request.user) else []
        last = calendar.monthrange(y, m)[1]
        entries = MonthlyScheduleEntry.objects.filter(
            employee__in=emps, date__gte=date(y, m, 1), date__lte=date(y, m, last)).select_related("shift_type")
        fixed = {a.employee_id: a for a in EmployeeShiftAssignment.objects.filter(employee__in=emps).select_related("shift_type")}
        return Response({
            "year": y, "month": m, "days": last,
            "employees": [{
                "id": e.id, "employee_id": e.employee_id, "name": e.name_ar, "device_user_id": e.device_user_id,
                "fixed_shift": fixed[e.id].shift_type.name if e.id in fixed else "",
            } for e in emps],
            "entries": MonthlyEntrySerializer(entries, many=True).data,
        })

    @action(detail=False, methods=["post"], url_path="bulk")
    def bulk(self, request):
        """حفظ خلايا الجدول التفاعلي: entries=[{employee, date, shift_type|null, leave_note, clear?}]."""
        items = request.data.get("entries")
        if not isinstance(items, list) or not items:
            raise ValidationError({"entries": "لا توجد خلايا للحفظ"})
        if len(items) > 20000:
            raise ValidationError({"entries": "عدد كبير جداً من الخلايا"})
        allowed = set(scoped_employees(request.user).values_list("id", flat=True))
        shifts = {s.id: s for s in ShiftType.objects.filter(is_active=True)}
        saved = deleted = 0
        errors = []
        with transaction.atomic():
            for i, it in enumerate(items):
                try:
                    emp_id = int(it.get("employee"))
                except (TypeError, ValueError):
                    errors.append({"index": i, "error": "موظف غير صحيح"})
                    continue
                d = _parse_date(it.get("date"))
                if emp_id not in allowed:
                    errors.append({"index": i, "error": "الموظف خارج صلاحيتك"})
                    continue
                if d is None:
                    errors.append({"index": i, "error": "تاريخ غير صحيح"})
                    continue
                if it.get("clear"):
                    deleted += MonthlyScheduleEntry.objects.filter(employee_id=emp_id, date=d).delete()[0]
                    continue
                sid = it.get("shift_type")
                if sid not in (None, ""):
                    try:
                        sid = int(sid)
                    except (TypeError, ValueError):
                        sid = -1
                    if sid not in shifts:
                        errors.append({"index": i, "error": "شيفت غير موجود أو غير نشط"})
                        continue
                else:
                    sid = None
                note = str(it.get("leave_note") or "").strip()[:100]
                MonthlyScheduleEntry.objects.update_or_create(
                    employee_id=emp_id, date=d,
                    defaults={"shift_type_id": sid, "leave_note": note, "created_by": request.user})
                saved += 1
        return Response({"saved": saved, "deleted": deleted, "errors": errors})

    @action(detail=False, methods=["post"], url_path="upload")
    def upload(self, request):
        f = request.FILES.get("file")
        if not f:
            raise ValidationError({"file": "أرفق ملف Excel أو CSV"})
        if f.size > MAX_UPLOAD_BYTES:
            raise ValidationError({"file": "حجم الملف أكبر من 10 ميجابايت"})
        rows = _read_upload(f)
        qs = scoped_employees(request.user)
        shifts = {s.name.strip().lower(): s for s in ShiftType.objects.filter(is_active=True)}
        cache, errors, saved, absent = {}, [], 0, 0
        with transaction.atomic():
            for n, r in rows:
                key = str(r["employee_id"] or "").strip()
                if key not in cache:
                    cache[key] = _find_employee(key, qs)
                emp = cache[key]
                if emp is None:
                    errors.append({"row": n, "error": f"الموظف '{key}' غير موجود أو خارج صلاحيتك"})
                    continue
                d = _parse_date(r["date"])
                if d is None:
                    errors.append({"row": n, "error": f"تاريخ غير صحيح '{r['date']}' (الصيغة YYYY-MM-DD)"})
                    continue
                sname = str(r["shift_name"] or "").strip()
                sh = None
                if sname:
                    sh = shifts.get(sname.lower())
                    if sh is None:
                        errors.append({"row": n, "error": f"الشيفت '{sname}' غير معرّف"})
                        continue
                note = str(r["leave_note"] or "").strip()[:100]
                if sh is None and not note:
                    absent += 1
                MonthlyScheduleEntry.objects.update_or_create(
                    employee=emp, date=d, defaults={"shift_type": sh, "leave_note": note, "created_by": request.user})
                saved += 1
        return Response({"total_rows": len(rows), "saved": saved, "absent_cells": absent,
                         "error_count": len(errors), "errors": errors[:500]})

    @action(detail=False, methods=["get"], url_path="template")
    def template(self, request):
        """قالب Excel لشهر معيّن لموظفي القسم (أو بدون صفوف)."""
        p = request.query_params
        wb = Workbook()
        ws = wb.active
        ws.title = "schedule"
        ws.append(UPLOAD_COLUMNS)
        if p.get("year") and p.get("month") and (p.get("department_id") or p.get("employee_id")):
            y, m = _year_month(p)
            for e in _employees_from_request(request, p):
                for d in range(1, calendar.monthrange(y, m)[1] + 1):
                    ws.append([e.employee_id, date(y, m, d).isoformat(), "", ""])
        _style_header(ws)
        ws.sheet_view.rightToLeft = False
        for col, w in zip("ABCD", (14, 14, 22, 30)):
            ws.column_dimensions[col].width = w
        info = wb.create_sheet("shifts")
        info.append(["shift_name", "start", "end"])
        for s in ShiftType.objects.filter(is_active=True):
            info.append([s.name, s.start_time.strftime("%H:%M"), s.end_time.strftime("%H:%M")])
        return _xlsx_response(wb, "schedule_template.xlsx")


# ---------------------------------------------------------------- calculation & results
@api_view(["POST"])
@permission_classes([CanManageSchedules])
def calculate_view(request):
    y, m = _year_month(request.data)
    emps = _employees_from_request(request, request.data)
    if not emps:
        raise ValidationError({"detail": "لا يوجد موظفون للحساب"})
    if len(emps) > 3000:
        raise ValidationError({"detail": "عدد الموظفين كبير جداً في طلب واحد"})
    results = MonthlyCalculator(y, m, user=request.user).calculate(emps)
    return Response({"count": len(results), "results": ResultListSerializer(results, many=True).data})


class ResultViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [CanManageSchedules]
    pagination_class = None

    def get_serializer_class(self):
        return ResultSerializer if self.action == "retrieve" or self.request.query_params.get("details") == "1" \
            else ResultListSerializer

    def get_queryset(self):
        qs = AttendanceCalculationResult.objects.select_related("employee", "employee__department").filter(
            employee__in=scoped_employees(self.request.user))
        p = self.request.query_params
        if p.get("year"):
            qs = qs.filter(year=p["year"])
        if p.get("month"):
            qs = qs.filter(month=p["month"])
        if p.get("department_id"):
            qs = qs.filter(employee__department_id=p["department_id"])
        if p.get("employee_id"):
            emp = _find_employee(p["employee_id"], scoped_employees(self.request.user))
            qs = qs.filter(employee=emp) if emp else qs.none()
        return qs.order_by("employee__name_ar")

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        _year_month(request.query_params)
        qs = self.get_queryset()
        wb = Workbook()
        ws = wb.active
        ws.title = "ملخص"
        ws.append(["رقم الموظف", "الموظف", "القسم", "أيام مجدولة", "أيام الحضور", "أيام الغياب", "الإجازات",
                   "تأخير (دقيقة)", "خروج مبكر (دقيقة)", "إضافي (ساعة:دقيقة)", "إضافي عادي (د)", "سهر (د)",
                   "جمعة (د)", "إضافي مرجّح (ساعة:دقيقة)", "أيام ببصمة واحدة"])
        for r in qs:
            b = r.overtime_breakdown or {}
            ws.append([r.employee.employee_id, r.employee.name_ar,
                       r.employee.department.name_ar if r.employee.department else "",
                       r.total_scheduled_days, r.total_present_days, r.total_absent_days, r.total_leave_days,
                       r.total_late_minutes, r.total_early_departure_minutes, _hm(r.total_overtime_minutes),
                       b.get("regular", 0), b.get("night", 0), b.get("friday", 0),
                       _hm(r.weighted_overtime_minutes), r.missing_checkout_days])
        _style_header(ws)
        ws.column_dimensions["B"].width = 30
        ws.column_dimensions["C"].width = 22
        det = wb.create_sheet("تفاصيل يومية")
        det.append(["رقم الموظف", "الموظف", "التاريخ", "الحالة", "الشيفت", "الحضور", "الانصراف", "تأخير",
                    "خروج مبكر", "إضافي", "ملاحظة"])
        for r in qs:
            for d in r.daily_details or []:
                det.append([r.employee.employee_id, r.employee.name_ar, d.get("date"), d.get("status_display"),
                            d.get("shift"), d.get("check_in"), d.get("check_out"), d.get("late_minutes"),
                            d.get("early_minutes"), d.get("overtime_minutes"), d.get("note")])
        _style_header(det)
        p = request.query_params
        return _xlsx_response(wb, f"attendance_{p.get('year')}_{int(p.get('month')):02d}.xlsx")


@api_view(["GET"])
@permission_classes([CanManageSchedules])
def departments_view(request):
    """الأقسام المتاحة للمستخدم (لرئيس القسم: أقسامه فقط)."""
    qs = Department.objects.filter(is_deleted=False, is_active=True)
    if not has_full_access(request.user):
        qs = qs.filter(id__in=managed_department_ids(request.user))
    return Response([{"id": d.id, "name": d.name_ar, "code": d.code} for d in qs.order_by("name_ar")])


@api_view(["GET"])
@permission_classes([CanManageSchedules])
def me_view(request):
    return Response({"full_access": has_full_access(request.user),
                     "can_edit_shifts": request.user.is_superuser or request.user.role in ("super_admin", "hr_manager"),
                     "today": timezone.localdate().isoformat()})
