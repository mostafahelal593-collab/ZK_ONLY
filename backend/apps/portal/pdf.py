"""تقارير PDF بلوجو TARABUT TECH (reportlab + تشكيل عربي من مولّد التقارير الحالي)."""
from io import BytesIO
from pathlib import Path

from apps.reports.generators import BRAND_BLUE, BRAND_NAVY, BRAND_SKY, _ar, _register_fonts

LOGO = Path(__file__).resolve().parent / "assets" / "tt_logo.png"


def _base(landscape_mode=False):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    font = _register_fonts()
    bold = f"{font}-Bold" if font == "ArabicFont" else "Helvetica-Bold"
    page = landscape(A4) if landscape_mode else A4
    navy, blue, sky = (colors.HexColor(f"#{c}") for c in (BRAND_NAVY, BRAND_BLUE, BRAND_SKY))
    return font, bold, page, navy, blue, sky


def _header_fn(page, bold, font, navy, sky, title):
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    def header(canvas, doc):
        canvas.saveState()
        w, h = page
        canvas.setFillColor(colors.white)
        canvas.rect(0, h - 24 * mm, w, 24 * mm, fill=1, stroke=0)
        if LOGO.exists():
            canvas.drawImage(str(LOGO), 10 * mm, h - 21 * mm, width=36 * mm, height=17.7 * mm, mask="auto",
                             preserveAspectRatio=True)
        canvas.setFillColor(navy)
        canvas.setFont(bold, 14)
        canvas.drawRightString(w - 10 * mm, h - 12 * mm, _ar(title))
        canvas.setFont(font, 8)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(w - 10 * mm, h - 18 * mm, _ar("TARABUT TECH | نظام الحضور الذكي"))
        canvas.setFillColor(sky)
        canvas.rect(0, h - 25.5 * mm, w, 1.2 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.grey)
        canvas.setFont(font, 8)
        canvas.drawCentredString(w / 2, 8 * mm, str(doc.page))
        canvas.restoreState()
    return header


def table_pdf(title: str, subtitle: str, columns: list, rows: list, summary: dict | None = None) -> bytes:
    """columns: [(key, label)] بترتيب القراءة العربي؛ تُعكس للعرض من اليمين."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font, bold, page, navy, blue, sky = _base(len(columns) > 6)
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=page, topMargin=30 * mm, bottomMargin=15 * mm, leftMargin=8 * mm,
                            rightMargin=8 * mm, title=title)
    small = ParagraphStyle("s", fontName=font, fontSize=9, textColor=blue, alignment=2)
    cell = ParagraphStyle("c", fontName=font, fontSize=7.5, alignment=1, leading=9)
    head = ParagraphStyle("h", fontName=bold, fontSize=8, alignment=1, textColor=colors.white, leading=10)
    story = [Paragraph(_ar(subtitle), small), Spacer(1, 3 * mm)] if subtitle else []
    cols = list(reversed(columns))
    data = [[Paragraph(_ar(lbl), head) for _, lbl in cols]]
    for r in rows:
        data.append([Paragraph(_ar(str(r.get(k, "") if r.get(k) is not None else "")), cell) for k, _ in cols])
    if len(data) == 1:
        data.append([Paragraph(_ar("لا توجد بيانات"), cell)] + [""] * (len(cols) - 1))
    avail = page[0] - 16 * mm
    t = Table(data, repeatRows=1, colWidths=[avail / len(cols)] * len(cols))
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), navy),
                           ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D0D7E2")),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(t)
    if summary:
        story.append(Spacer(1, 5 * mm))
        srows = [[Paragraph(_ar(str(v)), cell), Paragraph(_ar(str(k)), head)] for k, v in summary.items()]
        st = Table(srows, colWidths=[50 * mm, 60 * mm], hAlign="RIGHT")
        st.setStyle(TableStyle([("BACKGROUND", (1, 0), (1, -1), blue),
                                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D0D7E2"))]))
        story.append(st)
    hdr = _header_fn(page, bold, font, navy, sky, title)
    doc.build(story, onFirstPage=hdr, onLaterPages=hdr)
    return out.getvalue()


def payslip_pdf(d: dict) -> bytes:
    """كشف حساب موظف: مستحقات وخصومات جنباً لجنب + الصافي."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font, bold, page, navy, blue, sky = _base(False)
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=page, topMargin=32 * mm, bottomMargin=15 * mm, leftMargin=12 * mm,
                            rightMargin=12 * mm, title="Payslip")
    p = lambda t, size=9, b=False, color=colors.black, al=2: Paragraph(  # noqa: E731
        _ar(str(t)), ParagraphStyle("x", fontName=bold if b else font, fontSize=size, textColor=color, alignment=al,
                                    leading=size + 3))
    info = [[p(d.get("employee_code", "")), p("الكود", b=True), p(d.get("employee_name", "")), p("الموظف", b=True)],
            [p(d.get("position_name", "") or "—"), p("الوظيفة", b=True), p(d.get("department_name", "") or "—"), p("القسم", b=True)],
            [p(d.get("status_display", "")), p("الحالة", b=True), p(f"{d['month']:02d}/{d['year']}"), p("الشهر", b=True)]]
    ti = Table(info, colWidths=[45 * mm, 25 * mm, 70 * mm, 25 * mm])
    ti.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D0D7E2")),
                            ("BACKGROUND", (1, 0), (1, -1), colors.HexColor("#F5F7FA")),
                            ("BACKGROUND", (3, 0), (3, -1), colors.HexColor("#F5F7FA"))]))

    def side(title, items, color):
        rows = [[p("القيمة", b=True, color=colors.white, al=1), p(title, b=True, color=colors.white)]]
        for i in items:
            rows.append([p(i["amount"], al=1), p(i["description"])])
        total = sum(float(i["amount"]) for i in items)
        rows.append([p(f"{total:,.2f}", b=True, al=1), p("الإجمالي", b=True)])
        t = Table(rows, colWidths=[28 * mm, 54 * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), color),
                               ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#D0D7E2")),
                               ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F5F7FA")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    both = Table([[side("الخصومات", d["deductions"], colors.HexColor("#B91C1C")),
                   side("المستحقات", d["earnings"], navy)]], colWidths=[85 * mm, 85 * mm])
    both.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    net = Table([[p(f"{float(d['net_salary']):,.2f}", 18, True, colors.white, 1), p("صافي المرتب", 14, True, colors.white)]],
                colWidths=[85 * mm, 85 * mm])
    net.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), blue), ("TOPPADDING", (0, 0), (-1, -1), 8),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story = [ti, Spacer(1, 5 * mm), both, Spacer(1, 6 * mm), net, Spacer(1, 5 * mm)]
    story.append(p(f"ساعات الإضافي: {d.get('overtime_hours', 0)} — قيمة الإضافي: {d.get('overtime_value', 0)}", 9))
    if d.get("approved_at"):
        story.append(p(f"تاريخ الاعتماد: {str(d['approved_at'])[:10]} — المعتمد: {d.get('approved_by_name', '')}", 9))
    else:
        story.append(p("غير معتمد بعد", 9, color=colors.HexColor("#B45309")))
    hdr = _header_fn(page, bold, font, navy, sky, "كشف حساب مرتب")
    doc.build(story, onFirstPage=hdr, onLaterPages=hdr)
    return out.getvalue()
