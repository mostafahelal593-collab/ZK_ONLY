"""منطق الاعتراضات: تعليق الخصومات أثناء المراجعة، والتصحيح التلقائي عند القبول، مع سجل تدقيق كامل."""
from datetime import datetime

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.leaves.services import audit

from .models import Objection

REVIEWER_ROLES = ("super_admin", "hr_manager", "hr_employee")
TYPE_VIOLATIONS = {"missing_punch": ["early_leave", "absence", "late"], "wrong_late": ["late"],
                   "undeserved_deduction": ["late", "early_leave", "absence", "admin"], "wrong_absence": ["absence"]}


def can_review(u) -> bool:
    return bool(u and u.is_authenticated and (u.is_superuser or u.role in REVIEWER_ROLES))


def _deductions(obj):
    from apps.deductions.models import DeductionResult
    return DeductionResult.objects.filter(employee=obj.employee, date=obj.date, is_locked=False,
                                          violation_type__in=TYPE_VIOLATIONS[obj.objection_type])


def _notify_reviewers(obj):
    from django.contrib.auth import get_user_model
    from apps.permits.services import notify
    users = get_user_model().objects.filter(is_active=True, role__in=["super_admin", "hr_manager"])
    notify(users, "اعتراض جديد", f"{obj.employee.name_ar} — {obj.get_objection_type_display()} {obj.date}", "/objection-reviews")


@transaction.atomic
def submit(request, obj: Objection) -> Objection:
    """إيقاف أي خصم معلق على اليوم المتنازع عليه (pending_review) حتى يُبت في الاعتراض."""
    held = []
    for r in _deductions(obj).filter(status="pending_approval"):
        r.status = "pending_review"
        r.save(update_fields=["status", "updated_at"])
        held.append(r.id)
    obj.held_deductions = held
    obj.submitted_by = request.user
    obj.save()
    audit(request, "objection_submit", obj, None, {"type": obj.objection_type, "date": str(obj.date),
                                                   "held_deductions": held})
    _notify_reviewers(obj)
    return obj


def _parse_dt(v, d):
    if not v:
        return None
    try:
        t = datetime.fromisoformat(v) if "T" in str(v) or len(str(v)) > 8 else datetime.combine(d, datetime.strptime(str(v)[:5], "%H:%M").time())
    except ValueError:
        raise ValidationError("صيغة الوقت غير صحيحة (HH:MM)")
    return timezone.make_aware(t) if timezone.is_naive(t) else t


@transaction.atomic
def decide(request, obj: Objection, accept: bool, note: str, data=None) -> Objection:
    from apps.attendance.models import AttendanceTransaction
    from apps.deductions.models import DeductionResult
    data = data or {}
    if not can_review(request.user):
        raise PermissionDenied("مراجعة الاعتراضات للموارد البشرية فقط")
    if obj.status != Objection.Status.PENDING:
        raise ValidationError("تم البت في هذا الاعتراض من قبل")
    note = (note or "").strip()
    if not note:
        raise ValidationError("الملاحظة مطلوبة")
    before = {"status": obj.status}
    correction = {}
    if accept:
        tx = AttendanceTransaction.objects.filter(employee=obj.employee, date=obj.date).first()
        if tx:
            tx_before = {"status": tx.status, "late_minutes": tx.late_minutes, "early": tx.early_departure_minutes,
                         "in": tx.check_in_time.isoformat() if tx.check_in_time else None,
                         "out": tx.check_out_time.isoformat() if tx.check_out_time else None}
            t = obj.objection_type
            if t == "missing_punch":
                cin, cout = _parse_dt(data.get("check_in_time"), obj.date), _parse_dt(data.get("check_out_time"), obj.date)
                if cin:
                    tx.check_in_time = cin
                if cout:
                    tx.check_out_time = cout
                tx.early_departure_minutes = 0
            if t in ("wrong_late", "missing_punch", "undeserved_deduction"):
                tx.late_minutes = 0
            if t == "undeserved_deduction":
                tx.early_departure_minutes = 0
            if tx.status in ("late", "absent", "missing_checkout", "early_departure"):
                tx.status = "present"
            expl = dict(tx.shift_match_explanation or {})
            expl.setdefault("manual_reviews", []).append({"by": request.user.username, "at": timezone.now().isoformat(),
                                                          "objection": obj.id, "note": note})
            tx.shift_match_explanation = expl
            tx.is_manually_reviewed, tx.requires_review = True, False
            tx.reviewed_by, tx.reviewed_at = request.user, timezone.now()
            tx.save()
            tx_after = {"status": tx.status, "late_minutes": tx.late_minutes, "early": tx.early_departure_minutes,
                        "in": tx.check_in_time.isoformat() if tx.check_in_time else None,
                        "out": tx.check_out_time.isoformat() if tx.check_out_time else None}
            audit(request, "attendance_corrected_by_objection", tx, tx_before, tx_after, f"اعتراض #{obj.id}: {note}")
            correction["transaction"] = {"id": tx.id, "before": tx_before, "after": tx_after}
        cancelled = []
        for r in _deductions(obj).exclude(status="rejected"):
            prev = r.status
            r.status, r.reviewed_by, r.reviewed_at = DeductionResult.Status.REJECTED, request.user, timezone.now()
            r.review_note = f"ألغي بقبول الاعتراض #{obj.id}: {note}"
            r.save()
            audit(request, "deduction_cancelled_by_objection", r, {"status": prev, "amount": str(r.deduction_amount)},
                  {"status": "rejected"}, f"اعتراض #{obj.id}")
            cancelled.append(r.id)
        correction["cancelled_deductions"] = cancelled
    else:
        # رفض الاعتراض: الخصومات الموقوفة تعود لانتظار اعتماد HR (لا تُعتمد تلقائياً)
        DeductionResult.objects.filter(pk__in=obj.held_deductions, status="pending_review").update(status="pending_approval")
    obj.status = Objection.Status.ACCEPTED if accept else Objection.Status.REJECTED
    obj.reviewed_by, obj.reviewed_at, obj.review_note, obj.correction = request.user, timezone.now(), note, correction
    obj.save()
    audit(request, "objection_accept" if accept else "objection_reject", obj, before,
          {"status": obj.status, "note": note, "correction": correction})
    if obj.employee.user_id:
        from apps.permits.services import notify
        notify([obj.employee.user], f"تم {'قبول' if accept else 'رفض'} اعتراضك", note, "/objections")
    return obj
