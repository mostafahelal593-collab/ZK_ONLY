"""
مولّدات التقارير (13 تقريراً) مع تصدير Excel (openpyxl) وPDF (reportlab).

كل مولّد يوفّر:
    get_data(filters) -> {"columns": [...], "rows": [...], "summary": {...}}
    to_excel(filters) -> BytesIO
    to_pdf(filters)   -> BytesIO

الفلاتر المدعومة (حسب التقرير): date, date_from, date_to, branch, department, employee, device, month (YYYY-MM)
"""
from __future__ import annotations

import calendar
import os
from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.utils import timezone

BRAND_NAVY = "0A1F5C"
BRAND_BLUE = "0078D7"
BRAND_SKY = "00AEEF"
PDF_HEADER_TEXT = "TARABUT TECH | نظام الحضور"
FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")


# ====================== أدوات مساعدة ======================
def _parse_date(v, default=None):
    if not v:
        return default
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v))


def _period(filters) -> tuple[date, date]:
    """يحدد الفترة: month=YYYY-MM أو date_from/date_to (افتراضي آخر 30 يوماً)."""
    if filters.get("month"):
        y, m = map(int, str(filters["month"]).split("-"))
        return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    today = timezone.localdate()
    end = _parse_date(filters.get("date_to"), today)
    start = _parse_date(filters.get("date_from"), end - timedelta(days=29))
    if start > end:
        start, end = end, start
    return start, end


def _fmt_time(dt):
    return timezone.localtime(dt).strftime("%H:%M") if dt else "-"


def _mins_to_hm(m):
    m = int(m or 0)
    return f"{m // 60:02d}:{m % 60:02d}"


def _scope_employees(qs, filters, prefix="employee__"):
    """تطبيق فلاتر الفرع/القسم/الموظف على QuerySet."""
    if filters.get("branch"):
        qs = qs.filter(**{f"{prefix}branch_id": filters["branch"]})
    if filters.get("department"):
        qs = qs.filter(**{f"{prefix}department_id": filters["department"]})
    if filters.get("employee"):
        qs = qs.filter(**{f"{prefix}id" if prefix else "id": filters["employee"]})
    return qs


def _active_employees(filters):
    from apps.employees.models import Employee

    qs = Employee.objects.filter(is_active=True).select_related("branch", "department")
    return _scope_employees(qs, filters, prefix="")


def _ar(text) -> str:
    """تشكيل النص العربي لعرضه بشكل صحيح في PDF."""
    text = "" if text is None else str(text)
    if not any("\u0600" <= c <= "\u06FF" for c in text):
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except ImportError:  # pragma: no cover
        return text


_FONTS_READY = False


def _register_fonts():
    global _FONTS_READY
    if _FONTS_READY:
        return "ArabicFont"
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    regular = os.path.join(FONT_DIR, "DejaVuSans.ttf")
    bold = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")
    if os.path.exists(regular):
        pdfmetrics.registerFont(TTFont("ArabicFont", regular))
        pdfmetrics.registerFont(TTFont("ArabicFont-Bold", bold if os.path.exists(bold) else regular))
        _FONTS_READY = True
        return "ArabicFont"
    return "Helvetica"


# ====================== القاعدة ======================
class BaseReport:
    key = "base"
    title_ar = ""
    title_en = ""
    description = ""
    filters_supported: list[str] = ["date_from", "date_to", "branch", "department"]
    columns: list[tuple[str, str]] = []  # (key, label)

    def rows(self, filters) -> list[dict]:  # pragma: no cover - abstract
        raise NotImplementedError

    def summary(self, rows, filters) -> dict:
        return {"total_rows": len(rows)}

    # ---- API ----
    def get_data(self, filters=None) -> dict:
        filters = dict(filters or {})
        rows = self.rows(filters)
        return {
            "key": self.key, "title": self.title_ar, "title_en": self.title_en,
            "columns": [{"key": k, "label": lbl} for k, lbl in self.columns],
            "rows": rows, "summary": self.summary(rows, filters), "filters": {k: str(v) for k, v in filters.items()},
            "generated_at": timezone.localtime().isoformat(timespec="seconds"),
        }

    @classmethod
    def meta(cls) -> dict:
        return {"key": cls.key, "title": cls.title_ar, "title_en": cls.title_en, "description": cls.description,
                "filters": cls.filters_supported, "columns": [{"key": k, "label": lbl} for k, lbl in cls.columns],
                "formats": ["excel", "pdf"]}

    # ---- Excel ----
    def to_excel(self, filters=None) -> BytesIO:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter

        data = self.get_data(filters)
        wb = Workbook()
        ws = wb.active
        ws.title = self.key[:31]
        ws.sheet_view.rightToLeft = True
        ncols = max(1, len(self.columns))

        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
        ws.cell(1, 1, PDF_HEADER_TEXT).font = Font(bold=True, size=14, color=BRAND_NAVY)
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
        ws.cell(2, 1, self.title_ar).font = Font(bold=True, size=12, color=BRAND_BLUE)
        ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=ncols)
        fl = " | ".join(f"{k}: {v}" for k, v in data["filters"].items()) or "بدون فلاتر"
        ws.cell(3, 1, f"تاريخ الإنشاء: {data['generated_at']}  —  {fl}").font = Font(size=9, color="666666")

        header_fill = PatternFill("solid", fgColor=BRAND_NAVY)
        thin = Side(style="thin", color="D0D7E2")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        hr = 5
        for i, (_, label) in enumerate(self.columns, start=1):
            c = ws.cell(hr, i, label)
            c.fill, c.font, c.border = header_fill, Font(bold=True, color="FFFFFF"), border
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        alt = PatternFill("solid", fgColor="F5F7FA")
        for r, row in enumerate(data["rows"], start=hr + 1):
            for i, (k, _) in enumerate(self.columns, start=1):
                c = ws.cell(r, i, row.get(k))
                c.border = border
                c.alignment = Alignment(horizontal="center")
                if (r - hr) % 2 == 0:
                    c.fill = alt
        for i, (k, label) in enumerate(self.columns, start=1):
            width = max([len(str(label))] + [len(str(row.get(k, ""))) for row in data["rows"][:200]]) + 4
            ws.column_dimensions[get_column_letter(i)].width = min(max(width, 10), 45)
        ws.freeze_panes = ws.cell(hr + 1, 1)

        sr = hr + len(data["rows"]) + 2
        for k, v in data["summary"].items():
            ws.cell(sr, 1, str(k)).font = Font(bold=True, color=BRAND_NAVY)
            ws.cell(sr, 2, v if isinstance(v, (int, float)) else str(v))
            sr += 1
        out = BytesIO()
        wb.save(out)
        out.seek(0)
        return out

    # ---- PDF ----
    def to_pdf(self, filters=None) -> BytesIO:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        data = self.get_data(filters)
        font = _register_fonts()
        bold = f"{font}-Bold" if font == "ArabicFont" else "Helvetica-Bold"
        out = BytesIO()
        page = landscape(A4) if len(self.columns) > 6 else A4
        navy, blue, sky = (colors.HexColor(f"#{c}") for c in (BRAND_NAVY, BRAND_BLUE, BRAND_SKY))

        def header(canvas, doc):
            canvas.saveState()
            w, h = page
            canvas.setFillColor(navy)
            canvas.rect(0, h - 18 * mm, w, 18 * mm, fill=1, stroke=0)
            canvas.setFillColor(sky)
            canvas.rect(0, h - 19.5 * mm, w, 1.5 * mm, fill=1, stroke=0)
            canvas.setFillColor(colors.white)
            canvas.setFont(bold, 14)
            canvas.drawRightString(w - 12 * mm, h - 11 * mm, _ar(PDF_HEADER_TEXT))
            canvas.setFont(font, 8)
            canvas.drawString(12 * mm, h - 11 * mm, data["generated_at"])
            canvas.setFillColor(colors.grey)
            canvas.drawCentredString(w / 2, 8 * mm, f"{doc.page}")
            canvas.restoreState()

        doc = SimpleDocTemplate(out, pagesize=page, topMargin=26 * mm, bottomMargin=15 * mm,
                                leftMargin=10 * mm, rightMargin=10 * mm, title=self.title_en or self.key)
        title_style = ParagraphStyle("t", fontName=bold, fontSize=13, textColor=blue, alignment=2, spaceAfter=4)
        small = ParagraphStyle("s", fontName=font, fontSize=8, textColor=colors.grey, alignment=2)
        cell = ParagraphStyle("c", fontName=font, fontSize=7.5, alignment=1, leading=9)
        head = ParagraphStyle("h", fontName=bold, fontSize=8, alignment=1, textColor=colors.white, leading=10)

        story = [Paragraph(_ar(self.title_ar), title_style)]
        fl = " | ".join(f"{k}: {v}" for k, v in data["filters"].items())
        if fl:
            story.append(Paragraph(_ar(fl), small))
        story.append(Spacer(1, 4 * mm))

        # RTL: نعكس ترتيب الأعمدة ليبدأ الجدول من اليمين
        cols = list(reversed(self.columns))
        table_data = [[Paragraph(_ar(lbl), head) for _, lbl in cols]]
        for row in data["rows"]:
            table_data.append([Paragraph(_ar(row.get(k, "")), cell) for k, _ in cols])
        if len(table_data) == 1:
            table_data.append([Paragraph(_ar("لا توجد بيانات"), cell)] + [""] * (len(cols) - 1))
        avail = page[0] - 20 * mm
        t = Table(table_data, repeatRows=1, colWidths=[avail / max(1, len(cols))] * len(cols))
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D0D7E2")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(t)
        if data["summary"]:
            story.append(Spacer(1, 5 * mm))
            srows = [[Paragraph(_ar(str(v)), cell), Paragraph(_ar(str(k)), head)] for k, v in data["summary"].items()]
            st = Table(srows, colWidths=[50 * mm, 60 * mm], hAlign="RIGHT")
            st.setStyle(TableStyle([("BACKGROUND", (1, 0), (1, -1), blue),
                                    ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D0D7E2"))]))
            story.append(st)
        doc.build(story, onFirstPage=header, onLaterPages=header)
        out.seek(0)
        return out


def _tx_qs(filters, start=None, end=None):
    from apps.attendance.models import AttendanceTransaction

    qs = AttendanceTransaction.objects.select_related("employee", "employee__branch", "employee__department", "shift")
    if start and end:
        qs = qs.filter(date__range=(start, end))
    return _scope_employees(qs, filters)


# ====================== التقارير الـ 13 ======================
class DailyAttendanceReport(BaseReport):
    key = "daily_attendance"
    title_ar = "تقرير الحضور اليومي"
    title_en = "Daily Attendance"
    description = "حضور كل موظف في يوم محدد: الدخول والخروج والحالة"
    filters_supported = ["date", "branch", "department"]
    columns = [("employee_id", "رقم الموظف"), ("name", "الاسم"), ("department", "القسم"), ("shift", "الوردية"),
               ("check_in", "الدخول"), ("check_out", "الخروج"), ("status", "الحالة"), ("late_minutes", "تأخير (د)")]

    def rows(self, filters):
        day = _parse_date(filters.get("date"), timezone.localdate())
        txs = {t.employee_id: t for t in _tx_qs(filters).filter(date=day)}
        out = []
        for e in _active_employees(filters):
            t = txs.get(e.id)
            out.append({"employee_id": e.employee_id, "name": e.name_ar,
                        "department": e.department.name_ar if e.department else "-",
                        "shift": t.shift.name_ar if t and t.shift else "-",
                        "check_in": _fmt_time(t.check_in_time) if t else "-",
                        "check_out": _fmt_time(t.check_out_time) if t else "-",
                        "status": t.get_status_display() if t else "لا توجد بيانات",
                        "late_minutes": t.late_minutes if t else 0})
        return out

    def summary(self, rows, filters):
        c = defaultdict(int)
        for r in rows:
            c[r["status"]] += 1
        return {"إجمالي الموظفين": len(rows), **dict(c)}


class MonthlyAttendanceSummaryReport(BaseReport):
    key = "monthly_summary"
    title_ar = "الملخص الشهري للحضور"
    title_en = "Monthly Attendance Summary"
    description = "ملخص شهري لكل موظف (أيام الحضور والتأخير والغياب وساعات العمل)"
    filters_supported = ["month", "branch", "department"]
    columns = [("employee_id", "رقم الموظف"), ("name", "الاسم"), ("present", "حضور"), ("late", "تأخير"),
               ("absent", "غياب"), ("leave", "إجازة"), ("late_minutes", "دقائق التأخير"),
               ("work_hours", "ساعات العمل"), ("overtime", "إضافي (س:د)")]

    def rows(self, filters):
        if not filters.get("month") and not filters.get("date_from"):
            filters["month"] = timezone.localdate().strftime("%Y-%m")
        start, end = _period(filters)
        agg = defaultdict(lambda: defaultdict(int))
        for t in _tx_qs(filters, start, end):
            a = agg[t.employee_id]
            a[t.status] += 1
            a["late_minutes"] += t.late_minutes
            a["work"] += t.actual_work_minutes
            a["ot"] += t.overtime_minutes
        out = []
        for e in _active_employees(filters):
            a = agg.get(e.id, {})
            out.append({"employee_id": e.employee_id, "name": e.name_ar,
                        "present": a.get("present", 0) + a.get("early_departure", 0) + a.get("missing_checkout", 0),
                        "late": a.get("late", 0), "absent": a.get("absent", 0), "leave": a.get("leave", 0),
                        "late_minutes": a.get("late_minutes", 0), "work_hours": round(a.get("work", 0) / 60, 1),
                        "overtime": _mins_to_hm(a.get("ot", 0))})
        return out

    def summary(self, rows, filters):
        return {"عدد الموظفين": len(rows), "إجمالي الغياب": sum(r["absent"] for r in rows),
                "إجمالي التأخيرات": sum(r["late"] for r in rows)}


class AbsenceReport(BaseReport):
    key = "absence"
    title_ar = "تقرير الغياب"
    title_en = "Absence Report"
    description = "أيام الغياب خلال فترة مع تفصيل السبب"
    columns = [("date", "التاريخ"), ("employee_id", "رقم الموظف"), ("name", "الاسم"), ("department", "القسم"),
               ("reason", "السبب"), ("excused", "بعذر؟")]

    def rows(self, filters):
        from apps.attendance.models import Leave

        start, end = _period(filters)
        out = []
        for t in _tx_qs(filters, start, end).filter(status__in=["absent", "leave"]).prefetch_related("violations").order_by("date"):
            if t.status == "leave":
                lv = Leave.objects.filter(employee=t.employee, start_date__lte=t.date, end_date__gte=t.date,
                                          status="approved").first()
                reason, excused = f"إجازة {lv.get_leave_type_display()}" if lv else "إجازة", "نعم"
            else:
                v = next((v for v in t.violations.all() if v.violation_type == "absent"), None)
                excused = "نعم" if v and v.is_excused else "لا"
                reason = (v.excuse_reason if v and v.excuse_reason else "غياب بدون بصمة")
            out.append({"date": t.date.isoformat(), "employee_id": t.employee.employee_id, "name": t.employee.name_ar,
                        "department": t.employee.department.name_ar if t.employee.department else "-",
                        "reason": reason, "excused": excused})
        return out

    def summary(self, rows, filters):
        return {"إجمالي أيام الغياب": len(rows), "بدون عذر": sum(1 for r in rows if r["excused"] == "لا")}


class LatenessReport(BaseReport):
    key = "lateness"
    title_ar = "تقرير التأخيرات"
    title_en = "Lateness Report"
    description = "التأخيرات بالتاريخ والمدة والوردية"
    columns = [("date", "التاريخ"), ("employee_id", "رقم الموظف"), ("name", "الاسم"), ("shift", "الوردية"),
               ("shift_start", "بداية الوردية"), ("check_in", "وقت الدخول"), ("late_minutes", "مدة التأخير (د)")]

    def rows(self, filters):
        start, end = _period(filters)
        return [{"date": t.date.isoformat(), "employee_id": t.employee.employee_id, "name": t.employee.name_ar,
                 "shift": t.shift.name_ar if t.shift else "-",
                 "shift_start": (t.shift.start_time or t.shift.window_end).strftime("%H:%M")
                 if t.shift and (t.shift.start_time or t.shift.window_end) else "-",
                 "check_in": _fmt_time(t.check_in_time), "late_minutes": t.late_minutes}
                for t in _tx_qs(filters, start, end).filter(late_minutes__gt=0).order_by("date")]

    def summary(self, rows, filters):
        total = sum(r["late_minutes"] for r in rows)
        return {"عدد مرات التأخير": len(rows), "إجمالي دقائق التأخير": total,
                "متوسط التأخير (د)": round(total / len(rows), 1) if rows else 0}


class OvertimeReport(BaseReport):
    key = "overtime"
    title_ar = "تقرير العمل الإضافي"
    title_en = "Overtime Report"
    description = "الوقت الإضافي بعد نهاية الوردية"
    columns = [("date", "التاريخ"), ("employee_id", "رقم الموظف"), ("name", "الاسم"), ("shift", "الوردية"),
               ("check_out", "وقت الخروج"), ("work", "ساعات العمل"), ("overtime_minutes", "إضافي (د)")]

    def rows(self, filters):
        start, end = _period(filters)
        return [{"date": t.date.isoformat(), "employee_id": t.employee.employee_id, "name": t.employee.name_ar,
                 "shift": t.shift.name_ar if t.shift else "-", "check_out": _fmt_time(t.check_out_time),
                 "work": _mins_to_hm(t.actual_work_minutes), "overtime_minutes": t.overtime_minutes}
                for t in _tx_qs(filters, start, end).filter(overtime_minutes__gt=0).order_by("date")]

    def summary(self, rows, filters):
        return {"عدد الأيام": len(rows), "إجمالي الإضافي (س:د)": _mins_to_hm(sum(r["overtime_minutes"] for r in rows))}


class DeductionSummaryReport(BaseReport):
    key = "deductions"
    title_ar = "ملخص الخصومات"
    title_en = "Deduction Summary"
    description = "الخصومات قبل وبعد الموافقة لكل موظف"
    columns = [("employee_id", "رقم الموظف"), ("name", "الاسم"), ("pending_count", "معلّقة"),
               ("pending_amount", "مبلغ معلّق"), ("approved_count", "معتمدة"), ("approved_amount", "مبلغ معتمد"),
               ("rejected_count", "مرفوضة")]

    def rows(self, filters):
        from apps.attendance.models import DeductionRequest

        start, end = _period(filters)
        qs = _scope_employees(DeductionRequest.objects.filter(created_at__date__range=(start, end)), filters)
        agg = qs.values("employee_id", "employee__employee_id", "employee__name_ar").annotate(
            pending_count=Count("id", filter=Q(status="pending")),
            pending_amount=Sum("deduction_amount", filter=Q(status="pending")),
            approved_count=Count("id", filter=Q(status="approved")),
            approved_amount=Sum("deduction_amount", filter=Q(status="approved")),
            rejected_count=Count("id", filter=Q(status="rejected")))
        return [{"employee_id": a["employee__employee_id"], "name": a["employee__name_ar"],
                 "pending_count": a["pending_count"], "pending_amount": float(a["pending_amount"] or 0),
                 "approved_count": a["approved_count"], "approved_amount": float(a["approved_amount"] or 0),
                 "rejected_count": a["rejected_count"]} for a in agg.order_by("employee__employee_id")]

    def summary(self, rows, filters):
        return {"إجمالي المعلّق": round(sum(r["pending_amount"] for r in rows), 2),
                "إجمالي المعتمد": round(sum(r["approved_amount"] for r in rows), 2)}


class _GroupComparison(BaseReport):
    group_field = ""
    group_label = ""

    def rows(self, filters):
        start, end = _period(filters)
        name_field = f"employee__{self.group_field}__name_ar"
        agg = _tx_qs(filters, start, end).values(name_field).annotate(
            total=Count("id"),
            present=Count("id", filter=Q(status__in=["present", "early_departure", "missing_checkout"])),
            late=Count("id", filter=Q(status="late")), absent=Count("id", filter=Q(status="absent")),
            late_minutes=Sum("late_minutes"))
        out = []
        for a in agg.order_by(name_field):
            total = a["total"] or 1
            out.append({"group": a[name_field] or "غير محدد", "total": a["total"], "present": a["present"],
                        "late": a["late"], "absent": a["absent"], "late_minutes": a["late_minutes"] or 0,
                        "attendance_rate": f"{(a['present'] + a['late']) / total * 100:.1f}%"})
        return out


class AttendanceByDepartmentReport(_GroupComparison):
    key = "by_department"
    title_ar = "مقارنة الحضور بين الأقسام"
    title_en = "Attendance by Department"
    description = "نسب الحضور والتأخير والغياب لكل قسم"
    group_field = "department"
    filters_supported = ["date_from", "date_to", "branch"]
    columns = [("group", "القسم"), ("total", "إجمالي السجلات"), ("present", "حضور"), ("late", "تأخير"),
               ("absent", "غياب"), ("late_minutes", "دقائق التأخير"), ("attendance_rate", "نسبة الحضور")]


class AttendanceByBranchReport(_GroupComparison):
    key = "by_branch"
    title_ar = "مقارنة الحضور بين الفروع"
    title_en = "Attendance by Branch"
    description = "نسب الحضور والتأخير والغياب لكل فرع"
    group_field = "branch"
    filters_supported = ["date_from", "date_to"]
    columns = [("group", "الفرع"), ("total", "إجمالي السجلات"), ("present", "حضور"), ("late", "تأخير"),
               ("absent", "غياب"), ("late_minutes", "دقائق التأخير"), ("attendance_rate", "نسبة الحضور")]


class EmployeeLeaveReport(BaseReport):
    key = "leaves"
    title_ar = "تقرير الإجازات"
    title_en = "Employee Leave Report"
    description = "الإجازات المستهلكة والمتبقية لكل موظف خلال السنة"
    filters_supported = ["year", "branch", "department"]
    columns = [("employee_id", "رقم الموظف"), ("name", "الاسم"), ("annual_used", "سنوية مستهلكة"),
               ("sick_used", "مرضية"), ("other_used", "أخرى"), ("entitlement", "الرصيد السنوي"),
               ("remaining", "المتبقي")]

    def rows(self, filters):
        from apps.attendance.models import Leave

        year = int(filters.get("year") or timezone.localdate().year)
        entitlement = getattr(settings, "ANNUAL_LEAVE_DAYS", 21)
        used = defaultdict(lambda: defaultdict(int))
        for lv in Leave.objects.filter(status="approved", start_date__year=year):
            used[lv.employee_id][lv.leave_type] += lv.days_count
        out = []
        for e in _active_employees(filters):
            u = used.get(e.id, {})
            annual = u.get("annual", 0)
            out.append({"employee_id": e.employee_id, "name": e.name_ar, "annual_used": annual,
                        "sick_used": u.get("sick", 0),
                        "other_used": sum(v for k, v in u.items() if k not in ("annual", "sick")),
                        "entitlement": entitlement, "remaining": max(0, entitlement - annual)})
        return out


class ShiftComplianceReport(BaseReport):
    key = "shift_compliance"
    title_ar = "تقرير الالتزام بالورديات"
    title_en = "Shift Compliance"
    description = "مدى التزام كل موظف بمواعيد ورديته (نسبة الأيام بدون تأخير أو انصراف مبكر)"
    columns = [("employee_id", "رقم الموظف"), ("name", "الاسم"), ("days", "أيام العمل"), ("on_time", "في الموعد"),
               ("late", "متأخر"), ("early", "انصراف مبكر"), ("compliance", "نسبة الالتزام")]

    def rows(self, filters):
        start, end = _period(filters)
        agg = defaultdict(lambda: defaultdict(int))
        for t in _tx_qs(filters, start, end).exclude(status__in=["absent", "leave", "holiday", "day_off"]):
            a = agg[t.employee_id]
            a["days"] += 1
            a["late"] += int(t.late_minutes > 0)
            a["early"] += int(t.early_departure_minutes > 0)
            a["on_time"] += int(t.late_minutes == 0 and t.early_departure_minutes == 0)
        out = []
        for e in _active_employees(filters):
            a = agg.get(e.id, {})
            days = a.get("days", 0)
            out.append({"employee_id": e.employee_id, "name": e.name_ar, "days": days, "on_time": a.get("on_time", 0),
                        "late": a.get("late", 0), "early": a.get("early", 0),
                        "compliance": f"{a.get('on_time', 0) / days * 100:.1f}%" if days else "-"})
        return out


class DeviceSyncReport(BaseReport):
    key = "device_sync"
    title_ar = "سجل مزامنة الأجهزة"
    title_en = "Device Sync Log"
    description = "عمليات مزامنة أجهزة البصمة (نجاح/فشل/عدد السجلات)"
    filters_supported = ["date_from", "date_to", "device", "branch"]
    columns = [("time", "الوقت"), ("device", "الجهاز"), ("status", "الحالة"), ("fetched", "سجلات مجلوبة"),
               ("new", "جديدة"), ("duplicate", "مكررة"), ("trigger", "المصدر"), ("error", "الخطأ")]

    def rows(self, filters):
        from apps.devices.models import DeviceSyncLog

        start, end = _period(filters)
        qs = DeviceSyncLog.objects.select_related("device").filter(sync_start__date__range=(start, end))
        if filters.get("device"):
            qs = qs.filter(device_id=filters["device"])
        if filters.get("branch"):
            qs = qs.filter(device__branch_id=filters["branch"])
        return [{"time": timezone.localtime(s.sync_start).strftime("%Y-%m-%d %H:%M"), "device": s.device.name,
                 "status": s.get_status_display(), "fetched": s.records_fetched, "new": s.records_new,
                 "duplicate": s.records_duplicate, "trigger": s.get_triggered_by_display(),
                 "error": (s.error_message or "")[:80]} for s in qs[:2000]]

    def summary(self, rows, filters):
        return {"عدد العمليات": len(rows), "ناجحة": sum(1 for r in rows if r["status"] == "ناجحة"),
                "فاشلة": sum(1 for r in rows if r["status"] == "فاشلة"),
                "إجمالي السجلات الجديدة": sum(r["new"] for r in rows)}


class ManualReviewReport(BaseReport):
    key = "manual_review"
    title_ar = "تقرير المراجعات اليدوية"
    title_en = "Manual Review Report"
    description = "البنود التي تمت مراجعتها يدوياً ومن قام بالمراجعة"
    columns = [("date", "التاريخ"), ("employee_id", "رقم الموظف"), ("name", "الاسم"), ("shift", "الوردية"),
               ("confidence", "ثقة المحرك"), ("status", "الحالة النهائية"), ("reviewer", "المراجِع"),
               ("reviewed_at", "وقت المراجعة"), ("notes", "ملاحظات")]

    def rows(self, filters):
        start, end = _period(filters)
        qs = _tx_qs(filters, start, end).filter(is_manually_reviewed=True).select_related("reviewed_by").order_by("-reviewed_at")
        return [{"date": t.date.isoformat(), "employee_id": t.employee.employee_id, "name": t.employee.name_ar,
                 "shift": t.shift.name_ar if t.shift else "-", "confidence": f"{t.shift_match_confidence}%",
                 "status": t.get_status_display(),
                 "reviewer": (t.reviewed_by.get_full_name() or t.reviewed_by.username) if t.reviewed_by else "-",
                 "reviewed_at": timezone.localtime(t.reviewed_at).strftime("%Y-%m-%d %H:%M") if t.reviewed_at else "-",
                 "notes": (t.notes or "")[:80]} for t in qs]


class EmployeeAttendanceDetailReport(BaseReport):
    key = "employee_detail"
    title_ar = "تفاصيل حضور موظف"
    title_en = "Employee Attendance Detail"
    description = "سجل حضور كامل لموظف واحد خلال فترة (يتطلب فلتر employee)"
    filters_supported = ["employee", "date_from", "date_to"]
    columns = [("date", "التاريخ"), ("shift", "الوردية"), ("check_in", "الدخول"), ("check_out", "الخروج"),
               ("status", "الحالة"), ("late", "تأخير (د)"), ("early", "انصراف مبكر (د)"), ("work", "ساعات العمل"),
               ("confidence", "الثقة")]

    def rows(self, filters):
        if not filters.get("employee"):
            raise ValueError("هذا التقرير يتطلب تحديد الموظف (employee)")
        start, end = _period(filters)
        return [{"date": t.date.isoformat(), "shift": t.shift.name_ar if t.shift else "-",
                 "check_in": _fmt_time(t.check_in_time), "check_out": _fmt_time(t.check_out_time),
                 "status": t.get_status_display(), "late": t.late_minutes, "early": t.early_departure_minutes,
                 "work": _mins_to_hm(t.actual_work_minutes), "confidence": f"{t.shift_match_confidence}%"}
                for t in _tx_qs(filters, start, end).order_by("date")]

    def summary(self, rows, filters):
        from apps.employees.models import Employee

        e = Employee.objects.filter(pk=filters.get("employee")).first()
        return {"الموظف": f"{e.employee_id} - {e.name_ar}" if e else "-", "عدد الأيام": len(rows),
                "إجمالي التأخير (د)": sum(r["late"] for r in rows)}


REPORTS: dict[str, type[BaseReport]] = {cls.key: cls for cls in (
    DailyAttendanceReport, MonthlyAttendanceSummaryReport, AbsenceReport, LatenessReport, OvertimeReport,
    DeductionSummaryReport, AttendanceByDepartmentReport, AttendanceByBranchReport, EmployeeLeaveReport,
    ShiftComplianceReport, DeviceSyncReport, ManualReviewReport, EmployeeAttendanceDetailReport,
)}


# أسماء بديلة تستخدمها الواجهة الأمامية
REPORT_ALIASES = {
    "deduction_summary": "deductions",
    "attendance_by_department": "by_department",
    "attendance_by_branch": "by_branch",
    "employee_leave": "leaves",
}


def get_report(key: str) -> BaseReport:
    key = REPORT_ALIASES.get(key, key)
    if key not in REPORTS:
        raise KeyError(key)
    return REPORTS[key]()
