"""
محرك الخصومات (B3).

القواعد الملزمة:
1. net = raw - grace (أو raw كاملة عند from_shift_start) — فقط إذا تجاوز raw السماح.
2. بعد انتهاء السماح مفيش سماح تاني (ولا سماح على ما تبقى بعد إذن معتمد).
3. التقريب (دقيقة / ربع ساعة لأعلى).
4. المعامل يُطبَّق على الدقائق: multiplied = rounded × multiplier (وليس على المبلغ).
5. الخصم بالطريقة المختارة على multiplied_minutes.
6. السقف اليومي والشهري.
7. وردية غير مؤكدة ← pending_review (بدون خصم تلقائي).
8. كل خصم يحتاج اعتماد HR ← pending_approval (لا يوجد اعتماد تلقائي).
"""
import math
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction as db_tx
from django.db.models import Q, Sum
from django.forms.models import model_to_dict

from .models import DeductionPolicy, DeductionResult

D0 = Decimal("0")
RS = DeductionResult.Status
CENT = Decimal("0.01")


def _q(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def policy_snapshot(p: DeductionPolicy) -> dict:
    d = model_to_dict(p)
    out = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in d.items()}
    out.update({"id": p.id, "level": p.level})
    return out


def resolve_policy(employee, violation_type: str, shift_id=None):
    """أعلى سياسة نشطة أولوية: موظف ← وردية ← قسم ← فرع ← عامة."""
    qs = DeductionPolicy.objects.filter(is_active=True)
    cands = [
        qs.filter(employee=employee),
        qs.filter(employee__isnull=True, shift_id=shift_id) if shift_id else qs.none(),
        qs.filter(employee__isnull=True, shift__isnull=True, department_id=employee.department_id) if employee.department_id else qs.none(),
        qs.filter(employee__isnull=True, shift__isnull=True, department__isnull=True, branch_id=employee.branch_id) if employee.branch_id else qs.none(),
        qs.filter(employee__isnull=True, shift__isnull=True, department__isnull=True, branch__isnull=True),
    ]
    for c in cands:
        for p in c.order_by("-id"):
            if not p.applies_to or violation_type in p.applies_to:
                return p
    return None


def _apply_method(method: str, value, minutes: int, salary) -> tuple:
    value = Decimal(str(value or 0))
    if method == "per_minute":
        return value * minutes, f"{minutes} د × {value} = {_q(value * minutes)}"
    if method == "per_hour":
        amt = value * Decimal(minutes) / Decimal(60)
        return amt, f"{minutes}/60 س × {value} = {_q(amt)}"
    if method == "percentage":
        if not salary:
            return D0, "نسبة من الراتب: لا يوجد راتب مسجل للموظف ← 0"
        amt = Decimal(str(salary)) * value / Decimal(100)
        return amt, f"{value}% × راتب {salary} = {_q(amt)}"
    if method == "fixed_amount":
        return value, f"مبلغ ثابت = {_q(value)}"
    return D0, f"طريقة غير معروفة ({method})"


def compute(policy: DeductionPolicy, raw_minutes: int, violation_type: str, salary=None,
            permission_minutes: int = 0) -> dict:
    """حساب خالص بدون قاعدة بيانات (يُستخدم للمعاينة والاختبارات)."""
    steps = []
    raw = max(0, int(raw_minutes))
    steps.append(f"الدقائق الفعلية: {raw}")
    covered = min(raw, max(0, int(permission_minutes or 0)))
    grace = 0
    if violation_type in ("absence", "admin"):
        net = raw
        steps.append("غياب/مخالفة إدارية: لا سماح")
    elif covered:
        net = raw - covered
        steps.append(f"إذن معتمد يغطي {covered} د ← المتبقي {net} د بدون سماح إضافي")
    else:
        grace = int(policy.grace_minutes or 0)
        if raw <= grace:
            net = 0
            steps.append(f"داخل السماح ({grace} د) ← لا خصم")
        elif policy.grace_behavior == DeductionPolicy.GraceBehavior.FROM_SHIFT_START:
            net = raw
            steps.append(f"تجاوز السماح ({grace} د) ← تُحسب كل الدقائق من بداية الوردية = {net}")
        else:
            net = raw - grace
            steps.append(f"تجاوز السماح ← {raw} − {grace} = {net}")
    if policy.rounding_unit == DeductionPolicy.Rounding.QUARTER and net > 0:
        rounded = int(math.ceil(net / 15.0) * 15)
        steps.append(f"تقريب لربع ساعة ← {rounded}")
    else:
        rounded = net
    mult = Decimal(str(policy.multiplier or 1))
    multiplied = int((Decimal(rounded) * mult).to_integral_value(rounding=ROUND_HALF_UP))
    steps.append(f"المعامل على الدقائق: {rounded} × {mult} = {multiplied}")

    method = policy.deduction_method
    amount = D0
    if multiplied > 0 or violation_type in ("absence", "admin"):
        if method == "tiered":
            tiers = sorted(policy.tiers or [], key=lambda t: (t.get("up_to_minutes") is None, t.get("up_to_minutes") or 0))
            tier = next((t for t in tiers if t.get("up_to_minutes") in (None, "") or multiplied <= int(t["up_to_minutes"])), None)
            if tier:
                amount, txt = _apply_method(tier.get("method"), tier.get("value"), multiplied, salary)
                steps.append(f"شريحة حتى {tier.get('up_to_minutes') or '∞'} د: {txt}")
            else:
                steps.append("لا توجد شريحة مطابقة ← 0")
        else:
            value = {"per_minute": policy.per_minute_value, "per_hour": policy.per_hour_value,
                     "percentage": policy.percentage_value, "fixed_amount": policy.fixed_amount_value}.get(method)
            amount, txt = _apply_method(method, value, multiplied, salary)
            steps.append(txt)
    amount = _q(amount)
    return {"raw_minutes": raw, "grace_minutes": grace, "net_minutes": net, "rounded_minutes": rounded,
            "multiplied_minutes": multiplied, "deduction_amount": amount, "deduction_method": method, "steps": steps}


def _apply_caps(policy, employee, d: date, amount: Decimal, exclude_id, steps) -> Decimal:
    base = DeductionResult.objects.filter(employee=employee).exclude(status=RS.REJECTED)
    if exclude_id:
        base = base.exclude(pk=exclude_id)
    if policy.max_daily_deduction is not None:
        used = base.filter(date=d).aggregate(s=Sum("deduction_amount"))["s"] or D0
        room = max(D0, Decimal(policy.max_daily_deduction) - used)
        if amount > room:
            steps.append(f"السقف اليومي {policy.max_daily_deduction} (مستخدم {used}) ← {room}")
            amount = room
    if policy.max_monthly_deduction is not None:
        used = base.filter(date__year=d.year, date__month=d.month).aggregate(s=Sum("deduction_amount"))["s"] or D0
        room = max(D0, Decimal(policy.max_monthly_deduction) - used)
        if amount > room:
            steps.append(f"السقف الشهري {policy.max_monthly_deduction} (مستخدم {used}) ← {room}")
            amount = room
    return _q(amount)


def _audit(action, obj, before, after, user=None, description=""):
    from apps.accounts.models import AuditLog
    AuditLog.objects.create(user=user, action=action, model_name="deductions.DeductionResult", object_id=obj.pk,
                            previous_data=before, new_data=after, description=description)


def result_dict(r: DeductionResult) -> dict:
    return {"status": r.status, "amount": str(r.deduction_amount), "raw": r.raw_minutes,
            "multiplied": r.multiplied_minutes, "locked": r.is_locked}


@db_tx.atomic
def upsert_result(employee, d: date, violation_type: str, raw_minutes: int, *, shift_confirmed: bool,
                  shift_id=None, transaction=None, permission_minutes: int = 0):
    """ينشئ/يحدّث نتيجة خصم (Idempotent). النتائج المعتمدة/المرفوضة/المقفلة لا تُلمس."""
    existing = DeductionResult.objects.select_for_update().filter(employee=employee, date=d,
                                                                  violation_type=violation_type).first()
    if existing and existing.is_final:
        return existing
    policy = resolve_policy(employee, violation_type, shift_id)
    if policy is None:
        if existing:
            _audit("deduction_result_delete", existing, result_dict(existing), None, description="لا توجد سياسة خصم مطبقة")
            existing.delete()
        return None
    c = compute(policy, raw_minutes, violation_type, getattr(employee, "monthly_salary", None), permission_minutes)
    if c["net_minutes"] <= 0 and violation_type != "absence":
        if existing:
            _audit("deduction_result_delete", existing, result_dict(existing), None, description="لم تعد هناك مخالفة")
            existing.delete()
        return None
    steps = c["steps"]
    if not policy.repeat_on_repeat_violation:
        prior = DeductionResult.objects.filter(employee=employee, violation_type=violation_type, date__lt=d,
                                               date__year=d.year, date__month=d.month).exclude(status=RS.REJECTED)
        if prior.exists():
            c["deduction_amount"] = D0
            steps.append("السياسة لا تكرر الخصم عند تكرار المخالفة في نفس الشهر ← 0")
    amount = _apply_caps(policy, employee, d, c["deduction_amount"], existing.pk if existing else None, steps)
    if not shift_confirmed:
        status = RS.PENDING_REVIEW
        steps.append("الوردية غير مؤكدة ← مراجعة يدوية (بدون خصم تلقائي)")
    elif policy.escalate_to_review:
        status = RS.PENDING_REVIEW
        steps.append("السياسة ترحّل المخالفات للمراجعة")
    else:
        status = RS.PENDING_APPROVAL
        steps.append("ينتظر اعتماد الموارد البشرية")
    vals = {k: c[k] for k in ("raw_minutes", "grace_minutes", "net_minutes", "rounded_minutes", "multiplied_minutes",
                              "deduction_method")}
    vals.update(deduction_amount=amount, steps=steps, status=status, policy=policy, policy_snapshot=policy_snapshot(policy),
                transaction=transaction)
    before = result_dict(existing) if existing else None
    if existing:
        for k, v in vals.items():
            setattr(existing, k, v)
        existing.save()
        obj = existing
    else:
        obj = DeductionResult.objects.create(employee=employee, date=d, violation_type=violation_type, **vals)
    if before != result_dict(obj):
        _audit("deduction_result_update" if before else "deduction_result_create", obj, before, result_dict(obj),
               description="حساب تلقائي من محرك الخصومات")
    return obj


def clear_results(employee, d: date, keep=()):
    """حذف النتائج المعلقة (غير النهائية) لأنواع لم تعد موجودة في اليوم."""
    qs = (DeductionResult.objects.filter(employee=employee, date=d, is_locked=False,
                                         status__in=[RS.PENDING_REVIEW, RS.PENDING_APPROVAL])
          .exclude(violation_type__in=list(keep) + ["admin"]))
    for r in qs:
        _audit("deduction_result_delete", r, result_dict(r), None, description="لم تعد هناك مخالفة")
        r.delete()


def sync_for_transaction(tx, items: dict, *, shift_confirmed: bool, rest_day: bool, permission_cover: dict):
    """
    يُستدعى من معالج الحضور بعد حفظ المعاملة.
    items: {"late": raw_minutes, "early_leave": raw_minutes, "absence": raw_minutes} (الدقائق الخام قبل السماح).
    """
    if rest_day:
        clear_results(tx.employee, tx.date)
        return []
    out, keep = [], []
    for vtype, raw in items.items():
        if raw and raw > 0:
            r = upsert_result(tx.employee, tx.date, vtype, raw, shift_confirmed=shift_confirmed, shift_id=tx.shift_id,
                              transaction=tx, permission_minutes=permission_cover.get(vtype, 0))
            if r is not None:
                keep.append(vtype)
                out.append(r)
    clear_results(tx.employee, tx.date, keep)
    return out


@db_tx.atomic
def decide(result: DeductionResult, user, approve: bool, note: str = "") -> DeductionResult:
    from rest_framework.exceptions import ValidationError
    r = DeductionResult.objects.select_for_update().get(pk=result.pk)
    if r.is_locked:
        raise ValidationError({"detail": "الشهر مغلق — لا يمكن تعديل هذا الخصم"})
    if r.status not in (RS.PENDING_REVIEW, RS.PENDING_APPROVAL):
        raise ValidationError({"detail": "تم اتخاذ قرار في هذا الخصم بالفعل"})
    if not approve and not (note or "").strip():
        raise ValidationError({"review_note": ["سبب الرفض مطلوب"]})
    from django.utils import timezone
    before = result_dict(r)
    r.status = RS.APPROVED if approve else RS.REJECTED
    r.reviewed_by, r.reviewed_at, r.review_note = user, timezone.now(), (note or "").strip()
    r.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
    _audit("deduction_approve" if approve else "deduction_reject", r, before, {**result_dict(r), "note": r.review_note},
           user=user, description="اعتماد خصم" if approve else "رفض خصم")
    return r


@db_tx.atomic
def lock_month(year: int, month: int, user) -> int:
    from apps.accounts.models import AuditLog
    qs = DeductionResult.objects.filter(date__year=year, date__month=month, is_locked=False)
    n = qs.update(is_locked=True)
    AuditLog.objects.create(user=user, action="deduction_month_lock", model_name="deductions.DeductionResult",
                            previous_data={"locked": False}, new_data={"year": year, "month": month, "count": n},
                            description=f"إغلاق شهر {month}/{year} للخصومات")
    return n


def pending_q():
    return Q(status__in=[RS.PENDING_REVIEW, RS.PENDING_APPROVAL])
