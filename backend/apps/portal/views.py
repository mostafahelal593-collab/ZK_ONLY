"""B6-B10: بوابة الموظف، الاعتراضات، لوحة الإدارة، تقارير الفروع، PDF، النسخ الاحتياطي، استيراد الموظفين."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from django.core.exceptions import PermissionDenied as DjPermissionDenied
from django.core.exceptions import ValidationError as DjValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, parser_classes, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.leaves.services import audit
from apps.leaves.views import own_employee
from apps.schedules.permissions import has_full_access, scoped_employees

from . import backup, pdf, services
from .models import Objection

PRESENT = ["present", "late", "early_departure", "missing_checkout"]


def _err(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except DjPermissionDenied as e:
        raise PermissionDenied(str(e))
    except DjValidationError as e:
        raise ValidationError({"detail": e.messages[0] if e.messages else str(e)})


def _is_admin(u):
    return bool(u and u.is_authenticated and (u.is_superuser or u.role in ("super_admin", "hr_manager")))


# ---------------------------------------------------------------- الاعتراضات
class ObjectionSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.name_ar", read_only=True)
    employee_code = serializers.CharField(source="employee.employee_id", read_only=True)
    department_name = serializers.CharField(source="employee.department.name_ar", read_only=True, default="")
    objection_type_display = serializers.CharField(source="get_objection_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Objection
        fields = ["id", "employee", "employee_name", "employee_code", "department_name", "objection_type",
                  "objection_type_display", "date", "description", "attachment", "status", "status_display",
                  "reviewed_by_name", "reviewed_at", "review_note", "held_deductions", "correction", "created_at"]
        read_only_fields = ["status", "reviewed_at", "review_note", "held_deductions", "correction"]
        extra_kwargs = {"employee": {"required": False}}

    def get_reviewed_by_name(self, o):
        u = o.reviewed_by
        return (u.get_full_name() or u.username) if u else ""

    def validate_attachment(self, f):
        if f and f.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("الحد الأقصى للمرفق 5 ميجا")
        return f

    def validate_date(self, d):
        if d > timezone.localdate():
            raise serializers.ValidationError("لا يمكن الاعتراض على تاريخ مستقبلي")
        return d


class ObjectionViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ObjectionSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        u = self.request.user
        qs = Objection.objects.select_related("employee", "employee__department", "reviewed_by")
        me = own_employee(u)
        p = self.request.query_params
        if p.get("mine") == "true" or not (services.can_review(u) or scoped_employees(u).exists()):
            qs = qs.filter(employee=me) if me else qs.none()
        elif not services.can_review(u):
            qs = qs.filter(Q(employee__in=scoped_employees(u)) | (Q(employee=me) if me else Q(pk__in=[])))
        for f in ("status", "objection_type"):
            if p.get(f):
                qs = qs.filter(**{f: p[f]})
        if p.get("department"):
            qs = qs.filter(employee__department_id=p["department"])
        return qs

    def perform_create(self, serializer):
        me = own_employee(self.request.user)
        emp = serializer.validated_data.get("employee") or me
        if not emp:
            raise ValidationError({"detail": "حسابك غير مربوط بموظف"})
        if not (me and me.id == emp.id) and not services.can_review(self.request.user):
            raise PermissionDenied("يمكنك الاعتراض على سجلاتك فقط")
        obj = serializer.save(employee=emp)
        services.submit(self.request, obj)

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        o = _err(services.decide, request, self.get_object(), True, request.data.get("note", ""), request.data)
        return Response(ObjectionSerializer(o, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        o = _err(services.decide, request, self.get_object(), False, request.data.get("note", ""))
        return Response(ObjectionSerializer(o, context={"request": request}).data)


# ---------------------------------------------------------------- بوابة الموظف
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def my_portal(request):
    from apps.attendance.models import AttendanceTransaction
    from apps.deductions.models import DeductionResult
    from apps.leaves.models import LeaveBalance, LeaveRequest
    from apps.payroll.models import MonthlyPayroll
    from apps.permits.models import PermissionRequest
    me = own_employee(request.user)
    eid = request.query_params.get("employee_id")
    if eid and str(getattr(me, "id", "")) != str(eid):
        me = scoped_employees(request.user).filter(pk=eid).first()
        if not me:
            raise PermissionDenied("الموظف خارج صلاحياتك")
    if not me:
        return Response({"employee": None})
    today = timezone.localdate()
    y, m = int(request.query_params.get("year") or today.year), int(request.query_params.get("month") or today.month)
    start, end = date(y, m, 1), date(y, m, monthrange(y, m)[1])
    tx = AttendanceTransaction.objects.filter(employee=me, date__range=(start, end)).select_related("shift").order_by("-date")
    ded = DeductionResult.objects.filter(employee=me, date__range=(start, end)).order_by("-date")
    t = lambda v: timezone.localtime(v).strftime("%H:%M") if v else None  # noqa: E731
    return Response({
        "employee": {"id": me.id, "name": me.name_ar, "code": me.employee_id,
                     "department": getattr(me.department, "name_ar", ""), "branch": getattr(me.branch, "name_ar", "")},
        "year": y, "month": m,
        "attendance": [{"date": x.date, "status": x.status, "status_display": x.get_status_display(),
                        "shift": getattr(x.shift, "name_ar", ""), "check_in": t(x.check_in_time), "check_out": t(x.check_out_time),
                        "late_minutes": x.late_minutes, "early_minutes": x.early_departure_minutes,
                        "overtime_minutes": x.overtime_minutes} for x in tx],
        "deductions": [{"id": d.id, "date": d.date, "violation": d.get_violation_type_display(), "minutes": d.raw_minutes,
                        "amount": str(d.deduction_amount), "status": d.status, "status_display": d.get_status_display()}
                       for d in ded],
        "leave_balances": [{"leave_type": b.leave_type.name, "allocated": str(b.allocated), "used": str(b.used),
                            "pending": str(b.pending), "remaining": str(Decimal(b.allocated) - Decimal(b.used) - Decimal(b.pending))}
                           for b in LeaveBalance.objects.filter(employee=me, year=y).select_related("leave_type")],
        "leave_requests": [{"id": r.id, "type": str(r.leave_type), "from": r.start_date, "to": r.end_date,
                            "days": str(r.total_days), "status": r.status, "status_display": r.get_status_display()}
                           for r in LeaveRequest.objects.filter(employee=me).select_related("leave_type").order_by("-start_date")[:20]],
        "permission_requests": [{"id": r.id, "type": r.get_permission_type_display(), "date": r.date,
                                 "minutes": r.duration_minutes, "status": r.status, "status_display": r.get_status_display()}
                                for r in PermissionRequest.objects.filter(employee=me).order_by("-date")[:20]],
        "payrolls": [{"id": p.id, "year": p.year, "month": p.month, "net": str(p.net_salary), "status": p.status,
                      "status_display": p.get_status_display()}
                     for p in MonthlyPayroll.objects.filter(employee=me, status__in=["approved", "locked"])[:12]],
        "totals": {"late_minutes": sum(x.late_minutes for x in tx), "absent_days": sum(1 for x in tx if x.status == "absent"),
                   "deductions_approved": str(sum((d.deduction_amount for d in ded if d.status == "approved"), Decimal("0"))),
                   "deductions_pending": str(sum((d.deduction_amount for d in ded if d.status in ("pending_approval", "pending_review")), Decimal("0")))},
    })


# ---------------------------------------------------------------- لوحة الإدارة (B7)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def admin_dashboard(request):
    from apps.attendance.models import AttendanceRawLog, AttendanceTransaction
    from apps.deductions.models import DeductionResult
    from apps.leaves.models import LeaveRequest
    from apps.permits.models import PermissionRequest
    emps = scoped_employees(request.user).filter(is_active=True)
    if request.query_params.get("branch"):
        emps = emps.filter(branch_id=request.query_params["branch"])
    ids = list(emps.values_list("id", flat=True))
    today = timezone.localdate()
    tx_today = AttendanceTransaction.objects.filter(employee_id__in=ids, date=today)
    st = dict(tx_today.values_list("status").annotate(n=Count("id")))
    on_leave = LeaveRequest.objects.filter(employee_id__in=ids, status="approved", start_date__lte=today,
                                           end_date__gte=today).values("employee").distinct().count()
    present_now = tx_today.filter(check_in_time__isnull=False, check_out_time__isnull=True).count()
    kpi = {"total": len(ids), "present_now": present_now, "present_today": sum(st.get(s, 0) for s in PRESENT),
           "absent": st.get("absent", 0), "late": st.get("late", 0), "on_leave": max(on_leave, st.get("leave", 0)),
           "pending_permissions": PermissionRequest.objects.filter(employee_id__in=ids, status="pending").count(),
           "pending_deductions": DeductionResult.objects.filter(employee_id__in=ids,
                                                                status__in=["pending_approval", "pending_review"]).count(),
           "pending_objections": Objection.objects.filter(employee_id__in=ids, status="pending").count()}
    start = today - timedelta(days=29)
    daily = {d: {"p": 0, "t": 0} for d in (start + timedelta(days=i) for i in range(30))}
    for d, s, n in AttendanceTransaction.objects.filter(employee_id__in=ids, date__range=(start, today)).values_list(
            "date", "status").annotate(n=Count("id")):
        if s in ("holiday", "day_off", "leave"):
            continue
        daily[d]["t"] += n
        if s in PRESENT:
            daily[d]["p"] += n
    trend = [{"date": d.isoformat(), "rate": round(v["p"] * 100 / v["t"], 1) if v["t"] else 0, "present": v["p"]}
             for d, v in daily.items()]
    m0 = today.replace(day=1)
    top_late = list(AttendanceTransaction.objects.filter(employee_id__in=ids, date__range=(m0, today), late_minutes__gt=0)
                    .values("employee_id", "employee__name_ar").annotate(minutes=Sum("late_minutes"), days=Count("id"))
                    .order_by("-minutes")[:10])
    logs = AttendanceRawLog.objects.filter(Q(employee_id__in=ids) | Q(employee__isnull=True)).select_related(
        "employee", "device").order_by("-timestamp")[:10]
    from apps.permits.models import InAppNotification
    notes = InAppNotification.objects.filter(user=request.user).order_by("-created_at")[:10]
    return Response({
        "kpi": kpi, "trend": trend,
        "top_late": [{"employee_id": r["employee_id"], "name": r["employee__name_ar"], "minutes": r["minutes"],
                      "days": r["days"]} for r in top_late],
        "last_punches": [{"id": l.id, "employee": l.employee.name_ar if l.employee else f"#{l.device_user_id}",
                          "time": timezone.localtime(l.timestamp).strftime("%Y-%m-%d %H:%M:%S"),
                          "device": l.device.name, "punch_type": l.get_punch_type_display()} for l in logs],
        "notifications": [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "is_read": n.is_read,
                           "created_at": n.created_at} for n in notes],
        "new_permissions": [{"id": r.id, "employee": r.employee.name_ar, "type": r.get_permission_type_display(),
                             "date": r.date} for r in PermissionRequest.objects.filter(employee_id__in=ids, status="pending")
                            .select_related("employee").order_by("-id")[:5]],
        "new_objections": [{"id": o.id, "employee": o.employee.name_ar, "type": o.get_objection_type_display(),
                            "date": o.date} for o in Objection.objects.filter(employee_id__in=ids, status="pending")
                           .select_related("employee").order_by("-id")[:5]],
    })


# ---------------------------------------------------------------- الفروع (B8)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def branches_summary(request):
    from apps.attendance.models import AttendanceTransaction
    from apps.deductions.models import DeductionResult
    from apps.employees.models import Branch
    from apps.payroll.models import MonthlyPayroll
    today = timezone.localdate()
    y, m = int(request.query_params.get("year") or today.year), int(request.query_params.get("month") or today.month)
    start, end = date(y, m, 1), date(y, m, monthrange(y, m)[1])
    emps = scoped_employees(request.user).filter(is_active=True)
    out = []
    for b in Branch.objects.filter(is_deleted=False).select_related("manager", "company", "default_deduction_policy"):
        ids = list(emps.filter(branch=b).values_list("id", flat=True))
        tx = AttendanceTransaction.objects.filter(employee_id__in=ids, date__range=(start, end))
        agg = tx.aggregate(present=Count("id", filter=Q(status__in=PRESENT)), absent=Count("id", filter=Q(status="absent")),
                           late=Count("id", filter=Q(late_minutes__gt=0)), late_minutes=Sum("late_minutes"),
                           overtime=Sum("overtime_minutes"))
        work = (agg["present"] or 0) + (agg["absent"] or 0)
        out.append({
            "id": b.id, "name": b.name_ar, "code": b.code, "address": b.address,
            "manager": (b.manager.get_full_name() or b.manager.username) if b.manager else "",
            "company": b.company.name if b.company else "",
            "default_policy": b.default_deduction_policy.name if b.default_deduction_policy else "",
            "employees": len(ids), "departments": b.departments.filter(is_deleted=False).count(),
            "present_days": agg["present"] or 0, "absent_days": agg["absent"] or 0, "late_days": agg["late"] or 0,
            "late_minutes": agg["late_minutes"] or 0, "overtime_hours": round((agg["overtime"] or 0) / 60, 1),
            "attendance_rate": round((agg["present"] or 0) * 100 / work, 1) if work else 0,
            "approved_deductions": str(DeductionResult.objects.filter(employee_id__in=ids, date__range=(start, end),
                                                                      status="approved").aggregate(s=Sum("deduction_amount"))["s"] or 0),
            "payroll_net": str(MonthlyPayroll.objects.filter(employee_id__in=ids, year=y, month=m)
                               .aggregate(s=Sum("net_salary"))["s"] or 0),
        })
    return Response({"year": y, "month": m, "branches": out})


# ---------------------------------------------------------------- PDF (B9)
def _pdf_response(content: bytes, name: str):
    r = HttpResponse(content, content_type="application/pdf")
    r["Content-Disposition"] = f'attachment; filename="{name}"'
    return r


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def attendance_pdf(request, year, month):
    from apps.schedules.models import AttendanceCalculationResult
    qs = AttendanceCalculationResult.objects.filter(year=year, month=month,
                                                    employee__in=scoped_employees(request.user)).select_related(
        "employee", "employee__department")
    if request.query_params.get("department"):
        qs = qs.filter(employee__department_id=request.query_params["department"])
    rows = [{"code": r.employee.employee_id, "name": r.employee.name_ar, "dept": getattr(r.employee.department, "name_ar", ""),
             "sched": r.total_scheduled_days, "present": r.total_present_days, "absent": r.total_absent_days,
             "leave": r.total_leave_days, "late": r.total_late_minutes, "early": r.total_early_departure_minutes,
             "ot": round(r.total_overtime_minutes / 60, 2), "missing": r.missing_checkout_days} for r in qs]
    cols = [("code", "الكود"), ("name", "الموظف"), ("dept", "القسم"), ("sched", "أيام مجدولة"), ("present", "حضور"),
            ("absent", "غياب"), ("leave", "إجازة"), ("late", "تأخير (د)"), ("early", "خروج مبكر (د)"),
            ("ot", "إضافي (س)"), ("missing", "بدون انصراف")]
    summary = {"عدد الموظفين": len(rows), "إجمالي الغياب": sum(r["absent"] for r in rows),
               "إجمالي ساعات الإضافي": round(sum(r["ot"] for r in rows), 2)}
    return _pdf_response(pdf.table_pdf("تقرير الحضور الشهري", f"الشهر: {int(month):02d}/{year}", cols, rows, summary),
                         f"attendance_{year}_{int(month):02d}.pdf")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def payroll_pdf(request, year, month):
    from apps.payroll.models import MonthlyPayroll
    if not has_full_access(request.user):
        raise PermissionDenied("للموارد البشرية فقط")
    qs = MonthlyPayroll.objects.filter(year=year, month=month).select_related("employee", "employee__department")
    if request.query_params.get("department_id"):
        qs = qs.filter(employee__department_id=request.query_params["department_id"])
    rows = [{"code": p.employee.employee_id, "name": p.employee.name_ar, "dept": getattr(p.employee.department, "name_ar", ""),
             "basic": p.basic_salary, "allow": p.total_allowances, "oth": p.overtime_hours, "otv": p.overtime_value,
             "gross": p.gross_salary, "ded": p.total_deductions, "net": p.net_salary, "status": p.get_status_display()}
            for p in qs.order_by("employee__name_ar")]
    cols = [("code", "الكود"), ("name", "الموظف"), ("dept", "القسم"), ("basic", "الأساسي"), ("allow", "البدلات"),
            ("oth", "إضافي (س)"), ("otv", "قيمة الإضافي"), ("gross", "المستحقات"), ("ded", "الخصومات"),
            ("net", "الصافي"), ("status", "الحالة")]
    summary = {"عدد الموظفين": len(rows), "إجمالي المستحقات": f"{sum(r['gross'] for r in rows):,.2f}",
               "إجمالي الخصومات": f"{sum(r['ded'] for r in rows):,.2f}", "إجمالي الصافي": f"{sum(r['net'] for r in rows):,.2f}"}
    return _pdf_response(pdf.table_pdf("مسير المرتبات", f"الشهر: {int(month):02d}/{year}", cols, rows, summary),
                         f"payroll_{year}_{int(month):02d}.pdf")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def payslip_pdf(request, pk):
    from apps.payroll.views import _get
    from apps.payroll.serializers import PayrollDetailSerializer
    p = _get(request, pk)
    d = PayrollDetailSerializer(p).data
    d["earnings"] = [i for i in d["items"] if Decimal(i["amount"]) > 0]
    d["deductions"] = [{**i, "amount": str(-Decimal(i["amount"]))} for i in d["items"] if Decimal(i["amount"]) < 0]
    return _pdf_response(pdf.payslip_pdf(d), f"payslip_{p.employee.employee_id}_{p.year}_{p.month:02d}.pdf")


# ---------------------------------------------------------------- النسخ الاحتياطي (B10)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def backups(request):
    if not _is_admin(request.user):
        raise PermissionDenied("النسخ الاحتياطي لمدير النظام فقط")
    if request.method == "POST":
        path = backup.create_backup("manual")
        from apps.accounts.models import AuditLog
        AuditLog.objects.create(user=request.user, action="backup_create", model_name="system.Backup",
                                new_data={"file": path.name, "size": path.stat().st_size})
        return Response({"name": path.name, "size": path.stat().st_size}, status=201)
    return Response({"dir": str(backup.backup_dir()), "backups": backup.list_backups()})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def backup_download(request, name):
    if not _is_admin(request.user):
        raise PermissionDenied("النسخ الاحتياطي لمدير النظام فقط")
    f = backup.backup_dir() / name
    if "/" in name or "\\" in name or ".." in name or not name.startswith("tarabut_backup_") or not f.exists():
        raise ValidationError({"detail": "ملف غير موجود"})
    return FileResponse(open(f, "rb"), as_attachment=True, filename=name)


# ---------------------------------------------------------------- استيراد الموظفين (B9)
IMPORT_COLS = [("name_ar", "الاسم"), ("device_user_id", "رقم البصمة"), ("department", "القسم"), ("branch", "الفرع"),
               ("shift", "الشيفت"), ("monthly_salary", "الراتب"), ("national_id", "الرقم القومي"), ("phone", "الهاتف")]


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def import_template(request):
    wb = Workbook()
    ws = wb.active
    ws.title = "employees"
    ws.sheet_view.rightToLeft = True
    ws.append([lbl for _, lbl in IMPORT_COLS])
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0A1F5C")
    ws.append(["محمد أحمد", 1001, "الأشعة", "الفرع الرئيسي", "صباحي", 6000, "", "01000000000"])
    for col in "ABCDEFGH":
        ws.column_dimensions[col].width = 18
    out = BytesIO()
    wb.save(out)
    r = HttpResponse(out.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = 'attachment; filename="employees_template.xlsx"'
    return r


def _validate_rows(raw_rows):
    from apps.employees.models import Branch, Department, Employee
    from apps.shifts.models import Shift
    branches = {b.name_ar.strip(): b for b in Branch.objects.filter(is_deleted=False)}
    branches.update({b.code.strip(): b for b in branches.values()})
    depts = {d.name_ar.strip(): d for d in Department.objects.filter(is_deleted=False)}
    shifts = {s.name_ar.strip(): s for s in Shift.objects.all()}
    used_ids = set(Employee.all_objects.exclude(device_user_id__isnull=True).values_list("device_user_id", flat=True))
    seen, out = set(), []
    for i, r in enumerate(raw_rows, start=2):
        errs, row = [], {k: (str(r.get(k)).strip() if r.get(k) not in (None, "") else "") for k, _ in IMPORT_COLS}
        if not row["name_ar"]:
            errs.append("الاسم مطلوب")
        dev = None
        if row["device_user_id"]:
            try:
                dev = int(float(row["device_user_id"]))
                if dev in used_ids:
                    errs.append("رقم البصمة مستخدم لموظف آخر")
                if dev in seen:
                    errs.append("رقم البصمة مكرر في الملف")
                seen.add(dev)
            except ValueError:
                errs.append("رقم البصمة يجب أن يكون رقماً")
        if row["department"] and row["department"] not in depts:
            errs.append(f"القسم «{row['department']}» غير موجود")
        if row["branch"] and row["branch"] not in branches:
            errs.append(f"الفرع «{row['branch']}» غير موجود")
        if row["shift"] and row["shift"] not in shifts:
            errs.append(f"الشيفت «{row['shift']}» غير موجود")
        if row["monthly_salary"]:
            try:
                assert Decimal(row["monthly_salary"]) >= 0
            except Exception:  # noqa: BLE001
                errs.append("الراتب غير صحيح")
        out.append({"row": i, **row, "device_user_id": dev, "errors": errs, "ok": not errs})
    return out, branches, depts, shifts


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def import_preview(request):
    if not has_full_access(request.user):
        raise PermissionDenied("للموارد البشرية فقط")
    f = request.FILES.get("file")
    if not f or not f.name.lower().endswith(".xlsx"):
        raise ValidationError({"file": "ارفع ملف Excel بصيغة xlsx"})
    try:
        ws = load_workbook(f, read_only=True, data_only=True).active
    except Exception:  # noqa: BLE001
        raise ValidationError({"file": "ملف Excel غير صالح"})
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise ValidationError({"file": "الملف فارغ"})
    header = [str(h or "").strip() for h in rows[0]]
    key_by_label = {lbl: k for k, lbl in IMPORT_COLS} | {k: k for k, _ in IMPORT_COLS}
    idx = {key_by_label[h]: i for i, h in enumerate(header) if h in key_by_label}
    if "name_ar" not in idx:
        raise ValidationError({"file": "عمود «الاسم» غير موجود — استخدم النموذج"})
    raw = [{k: (r[i] if i < len(r) else None) for k, i in idx.items()} for r in rows[1:] if any(c not in (None, "") for c in r)]
    if len(raw) > 5000:
        raise ValidationError({"file": "الحد الأقصى 5000 صف في المرة"})
    data, *_ = _validate_rows(raw)
    return Response({"rows": data, "valid": sum(r["ok"] for r in data), "invalid": sum(not r["ok"] for r in data)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def import_commit(request):
    from apps.employees.models import Employee
    from apps.shifts.models import ShiftEligibility
    if not has_full_access(request.user):
        raise PermissionDenied("للموارد البشرية فقط")
    raw = request.data.get("rows") or []
    if not isinstance(raw, list) or not raw:
        raise ValidationError({"rows": "لا توجد بيانات"})
    data, branches, depts, shifts = _validate_rows(raw)
    created, failed = [], []
    for r in data:
        if not r["ok"]:
            failed.append({"row": r["row"], "name": r["name_ar"], "errors": r["errors"]})
            continue
        try:
            with transaction.atomic():
                dept = depts.get(r["department"])
                emp = Employee.objects.create(
                    name_ar=r["name_ar"], device_user_id=r["device_user_id"], department=dept,
                    branch=branches.get(r["branch"]) or (dept.branch if dept else None),
                    monthly_salary=Decimal(r["monthly_salary"]) if r["monthly_salary"] else None,
                    national_id=r["national_id"], phone=r["phone"], joining_date=timezone.localdate())
                if r["shift"]:
                    ShiftEligibility.objects.create(employee=emp, shift=shifts[r["shift"]], priority=1,
                                                    effective_from=timezone.localdate())
                created.append({"row": r["row"], "id": emp.id, "code": emp.employee_id, "name": emp.name_ar})
        except Exception as e:  # noqa: BLE001
            failed.append({"row": r["row"], "name": r["name_ar"], "errors": [str(e)]})
    from apps.accounts.models import AuditLog
    AuditLog.objects.create(user=request.user, action="employees_import", model_name="employees.Employee",
                            new_data={"created": len(created), "failed": len(failed),
                                      "ids": [c["id"] for c in created][:1000]})
    return Response({"created": len(created), "failed": len(failed), "created_rows": created, "failed_rows": failed})
