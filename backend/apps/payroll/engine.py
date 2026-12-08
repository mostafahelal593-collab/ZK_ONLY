"""B5: محرك حساب المرتبات — مستقل، يستهلك نتائج محرك الحضور والخصومات المعتمدة والإجازات والسلف.

الحساب ≠ الاعتماد ≠ الصرف:
- calculate_monthly_payroll: يحسب فقط (status=calculated) — idempotent، يحذف البنود الآلية ويُبقي اليدوية.
- approve_payroll: اعتماد HR.
- lock_payroll: الصرف/الإقفال — يُعلِّم الأقساط مدفوعة ويقفل كل البنود.
- reopen_payroll: صلاحية PAYROLL_REOPEN + سجل تدقيق.
"""
from calendar import monthrange
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import (D0, AdvanceInstallment, EmployeeAdvance, MonthlyPayroll, MonthlySalaryItem, PayrollSettings,
                     SalaryStructure)

HR_APPROVER_ROLES = ("super_admin", "hr_manager")
VIOLATION_ITEM = {"late": "deduction_late", "early_leave": "deduction_early", "absence": "deduction_absence",
                  "admin": "deduction_admin"}
VIOLATION_LABEL = {"late": "خصم تأخير", "early_leave": "خصم خروج مبكر", "absence": "خصم غياب", "admin": "خصم إداري"}
OT_LABEL = {"regular": "إضافي عادي", "night": "إضافي ليلي", "friday": "إضافي جمعة"}


def q2(v) -> Decimal:
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def can_approve(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_superuser or user.role in HR_APPROVER_ROLES))


def can_reopen(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_superuser or user.role == "super_admin"
                                                     or user.has_perm("payroll.reopen_payroll")))


def payroll_snapshot(p: MonthlyPayroll) -> dict:
    return {"employee": p.employee_id, "year": p.year, "month": p.month, "status": p.status, "is_locked": p.is_locked,
            "gross": str(p.gross_salary), "deductions": str(p.total_deductions), "net": str(p.net_salary)}


def _audit(user, action, obj, before, after, description=""):
    from apps.accounts.models import AuditLog
    AuditLog.objects.create(user=user if user and user.is_authenticated else None, action=action,
                            model_name=f"{obj._meta.app_label}.{obj.__class__.__name__}", object_id=obj.pk,
                            previous_data=before, new_data=after, description=description)


def _structure(employee):
    s = SalaryStructure.objects.filter(employee=employee).first()
    if s:
        return s
    if employee.monthly_salary:  # احتياطي: الراتب الشهري المسجل على الموظف (بدون بدلات)
        return SalaryStructure(employee=employee, basic_salary=employee.monthly_salary,
                               daily_hours=PayrollSettings.get().default_daily_hours, effective_from=date(2000, 1, 1))
    return None


def _month_index(y, m) -> int:
    return int(y) * 12 + int(m)


def recompute_totals(p: MonthlyPayroll):
    items = list(p.items.all())
    gross = sum((i.amount for i in items if i.amount > 0), D0)
    ded = sum((-i.amount for i in items if i.amount < 0), D0)
    p.basic_salary = sum((i.amount for i in items if i.item_type == "basic"), D0)
    p.total_allowances = sum((i.amount for i in items if i.item_type == "allowance"), D0)
    p.gross_salary, p.total_deductions, p.net_salary = q2(gross), q2(ded), q2(gross - ded)
    p.save(update_fields=["basic_salary", "total_allowances", "gross_salary", "total_deductions", "net_salary",
                          "updated_at"])


def ensure_editable(p: MonthlyPayroll):
    if p.is_locked or p.status in (MonthlyPayroll.Status.APPROVED, MonthlyPayroll.Status.LOCKED):
        raise ValidationError("المرتب معتمد/مقفول — لا يمكن تعديله إلا بإعادة الفتح بصلاحية خاصة")


@transaction.atomic
def calculate_monthly_payroll(employee, year: int, month: int, user=None) -> MonthlyPayroll:
    from apps.deductions.models import DeductionResult
    from apps.leaves.models import LeaveRequest
    from apps.schedules.calculator import Multipliers
    from apps.schedules.models import AttendanceCalculationResult

    year, month = int(year), int(month)
    if not (1 <= month <= 12 and 2000 <= year <= 2100):
        raise ValidationError("السنة أو الشهر غير صحيح")
    st = _structure(employee)
    if st is None:
        raise ValidationError(f"لا يوجد هيكل راتب للموظف {employee.name_ar}")
    cfg = PayrollSettings.get()
    p, _c = MonthlyPayroll.objects.select_for_update().get_or_create(employee=employee, year=year, month=month)
    ensure_editable(p)
    before = payroll_snapshot(p) if p.calculated_at else None

    p.items.filter(is_auto=True).delete()
    AdvanceInstallment.objects.filter(payroll=p, is_paid=False).delete()
    items, details = [], {}

    def add(t, desc, amount, ref=None):
        amount = q2(amount)
        if amount:
            items.append(MonthlySalaryItem(payroll=p, item_type=t, description=desc, amount=amount, is_auto=True,
                                           reference_id=ref, created_by=user if user and user.is_authenticated else None))

    basic = Decimal(st.basic_salary)
    add("basic", "الراتب الأساسي", basic)
    for name, val in st.allowances():
        add("allowance", name, val)

    # الإضافي: الدقائق × المعامل (من شاشة معاملات الإضافي) ÷ 60 × قيمة الساعة
    hour_value = st.hour_value(cfg.month_days_divisor)
    ot_minutes, ot_value = 0, D0
    acr = AttendanceCalculationResult.objects.filter(employee=employee, year=year, month=month).first()
    if acr and cfg.include_overtime:
        mult = Multipliers.load()
        bd = acr.overtime_breakdown or {}
        if not bd and acr.total_overtime_minutes:
            bd = {"regular": acr.total_overtime_minutes}
        ot_rows = []
        for kind in ("regular", "night", "friday"):
            mins = int(bd.get(kind) or 0)
            if not mins:
                continue
            m = Decimal(getattr(mult, kind))
            val = Decimal(mins) * m / Decimal(60) * hour_value
            ot_minutes += mins
            ot_value += val
            ot_rows.append({"kind": kind, "minutes": mins, "multiplier": str(m), "value": str(q2(val))})
            add("overtime", f"{OT_LABEL[kind]}: {mins} د × {m}", val)
        details["overtime"] = ot_rows
    p.overtime_hours = q2(Decimal(ot_minutes) / Decimal(60))
    p.overtime_value = q2(ot_value)

    # الخصومات المعتمدة فقط من HR (لا خصم تلقائي بدون اعتماد)
    last = monthrange(year, month)[1]
    m_start, m_end = date(year, month, 1), date(year, month, last)
    for r in DeductionResult.objects.filter(employee=employee, date__range=(m_start, m_end),
                                            status=DeductionResult.Status.APPROVED).order_by("date", "id"):
        if r.deduction_amount:
            add(VIOLATION_ITEM.get(r.violation_type, "other_deduction"),
                f"{VIOLATION_LABEL.get(r.violation_type, 'خصم')} {r.date:%Y-%m-%d}", -Decimal(r.deduction_amount), r.id)

    # إجازات بدون أجر معتمدة
    if cfg.deduct_unpaid_leave:
        day_value = basic / Decimal(cfg.month_days_divisor)
        for lr in LeaveRequest.objects.filter(employee=employee, status="approved", leave_type__is_paid=False,
                                              start_date__lte=m_end, end_date__gte=m_start).select_related("leave_type"):
            s, e = max(lr.start_date, m_start), min(lr.end_date, m_end)
            days = (e - s).days + 1
            if days > 0:
                add("deduction_unpaid_leave", f"إجازة بدون أجر ({lr.leave_type}) {days} يوم", -(day_value * days), lr.id)

    # أقساط السلف المستحقة
    idx = _month_index(year, month)
    for adv in EmployeeAdvance.objects.filter(employee=employee, status=EmployeeAdvance.Status.ACTIVE):
        if _month_index(adv.start_year, adv.start_month) > idx or adv.remaining_amount <= 0:
            continue
        amt = q2(min(Decimal(adv.monthly_installment), Decimal(adv.remaining_amount)))
        if amt > 0:
            AdvanceInstallment.objects.create(advance=adv, payroll=p, amount=amt)
            add("installment", f"قسط سلفة #{adv.id}", -amt, adv.id)

    MonthlySalaryItem.objects.bulk_create(items)
    details.update({"hour_value": str(q2(hour_value)), "divisor": cfg.month_days_divisor,
                    "daily_hours": str(st.daily_hours), "has_attendance": bool(acr),
                    "structure": "salary_structure" if st.pk else "employee.monthly_salary"})
    p.calculation_details = details
    p.status = MonthlyPayroll.Status.CALCULATED
    p.calculated_at = timezone.now()
    p.calculated_by = user if user and user.is_authenticated else None
    p.save()
    recompute_totals(p)
    _audit(user, "payroll_calculate", p, before, payroll_snapshot(p))
    return p


def calculate_month(year, month, user=None, department_id=None) -> dict:
    from apps.employees.models import Employee
    qs = Employee.objects.filter(is_deleted=False, is_active=True)
    if department_id:
        qs = qs.filter(department_id=department_id)
    out = {"calculated": 0, "skipped_locked": [], "skipped_no_salary": []}
    for emp in qs.select_related("department"):
        if not _structure(emp):
            out["skipped_no_salary"].append({"id": emp.id, "name": emp.name_ar})
            continue
        try:
            calculate_monthly_payroll(emp, year, month, user)
            out["calculated"] += 1
        except ValidationError:
            out["skipped_locked"].append({"id": emp.id, "name": emp.name_ar})
    return out


@transaction.atomic
def approve_payroll(p: MonthlyPayroll, user):
    if not can_approve(user):
        raise PermissionDenied("اعتماد المرتبات لمدير الموارد البشرية فقط")
    if p.status != MonthlyPayroll.Status.CALCULATED:
        raise ValidationError("لا يُعتمد إلا مرتب محسوب")
    before = payroll_snapshot(p)
    p.status, p.approved_by, p.approved_at = MonthlyPayroll.Status.APPROVED, user, timezone.now()
    p.save()
    p.items.filter(approved_by__isnull=True).update(approved_by=user)
    _audit(user, "payroll_approve", p, before, payroll_snapshot(p))
    return p


@transaction.atomic
def lock_payroll(p: MonthlyPayroll, user):
    if not can_approve(user):
        raise PermissionDenied("إقفال المرتبات لمدير الموارد البشرية فقط")
    if p.status != MonthlyPayroll.Status.APPROVED:
        raise ValidationError("لا يُقفل إلا مرتب معتمد")
    before = payroll_snapshot(p)
    p.status, p.is_locked, p.locked_by, p.locked_at = MonthlyPayroll.Status.LOCKED, True, user, timezone.now()
    p.save()
    p.items.update(is_locked=True)
    for inst in p.installments.select_related("advance").filter(is_paid=False):
        adv = EmployeeAdvance.objects.select_for_update().get(pk=inst.advance_id)
        adv.remaining_amount = max(D0, Decimal(adv.remaining_amount) - inst.amount)
        if adv.remaining_amount <= 0:
            adv.status = EmployeeAdvance.Status.COMPLETED
        adv.save(update_fields=["remaining_amount", "status", "updated_at"])
        inst.is_paid = True
        inst.save(update_fields=["is_paid"])
    _audit(user, "payroll_lock", p, before, payroll_snapshot(p))
    return p


@transaction.atomic
def reopen_payroll(p: MonthlyPayroll, user, reason: str):
    if not can_reopen(user):
        raise PermissionDenied("إعادة فتح المرتب تتطلب صلاحية PAYROLL_REOPEN")
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError("سبب إعادة الفتح مطلوب")
    if p.status not in (MonthlyPayroll.Status.APPROVED, MonthlyPayroll.Status.LOCKED):
        raise ValidationError("المرتب غير معتمد/مقفول")
    before = payroll_snapshot(p)
    for inst in p.installments.select_related("advance").filter(is_paid=True):
        adv = EmployeeAdvance.objects.select_for_update().get(pk=inst.advance_id)
        adv.remaining_amount = Decimal(adv.remaining_amount) + inst.amount
        if adv.status == EmployeeAdvance.Status.COMPLETED:
            adv.status = EmployeeAdvance.Status.ACTIVE
        adv.save(update_fields=["remaining_amount", "status", "updated_at"])
        inst.is_paid = False
        inst.save(update_fields=["is_paid"])
    p.items.update(is_locked=False)
    p.status, p.is_locked = MonthlyPayroll.Status.CALCULATED, False
    p.approved_by = p.approved_at = p.locked_by = p.locked_at = None
    p.save()
    after = payroll_snapshot(p)
    after.update({"action": "payroll_reopen", "employee": p.employee_id, "year": p.year, "month": p.month,
                  "reopened_by": user.username, "reason": reason, "previous_net": str(before["net"]),
                  "timestamp": timezone.now().isoformat()})
    _audit(user, "payroll_reopen", p, before, after, reason)
    return p


@transaction.atomic
def add_manual_item(p: MonthlyPayroll, user, item_type: str, description: str = "", amount=0) -> MonthlySalaryItem:
    ensure_editable(p)
    valid = dict(MonthlySalaryItem.TYPES)
    if item_type not in valid:
        raise ValidationError("نوع بند غير صحيح")
    amount = abs(q2(Decimal(str(amount))))
    if not amount:
        raise ValidationError("المبلغ مطلوب")
    if item_type not in MonthlySalaryItem.EARNINGS:
        amount = -amount
    item = MonthlySalaryItem.objects.create(payroll=p, item_type=item_type, description=description or str(valid[item_type]),
                                            amount=amount, is_auto=False, created_by=user)
    before = payroll_snapshot(p)
    recompute_totals(p)
    _audit(user, "payroll_manual_item", p, before,
           {**payroll_snapshot(p), "item": {"id": item.id, "type": item_type, "amount": str(amount), "desc": item.description}})
    return item


@transaction.atomic
def delete_manual_item(item: MonthlySalaryItem, user):
    p = item.payroll
    ensure_editable(p)
    if item.is_auto:
        raise ValidationError("البنود الآلية لا تُحذف — أعد الحساب")
    before = payroll_snapshot(p)
    data = {"id": item.id, "type": item.item_type, "amount": str(item.amount)}
    item.delete()
    recompute_totals(p)
    _audit(user, "payroll_manual_item_delete", p, {**before, "item": data}, payroll_snapshot(p))


def advance_schedule(adv: EmployeeAdvance) -> list:
    """جدول الاستحقاق الشهري المتوقع للسلفة."""
    out, remaining = [], Decimal(adv.amount)
    paid = {(i.payroll.year, i.payroll.month): i for i in adv.installments.select_related("payroll")}
    y, m = adv.start_year, adv.start_month
    n = 0
    while remaining > 0 and n < 240:
        amt = q2(min(Decimal(adv.monthly_installment) or remaining, remaining))
        inst = paid.get((y, m))
        out.append({"year": y, "month": m, "amount": str(amt), "status": "paid" if inst and inst.is_paid else
                    ("deducted" if inst else "due")})
        remaining -= amt
        m += 1
        if m > 12:
            y, m = y + 1, 1
        n += 1
    return out

