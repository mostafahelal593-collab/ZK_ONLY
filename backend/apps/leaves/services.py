"""دورة حياة طلبات الإجازة وتحديث الأرصدة (ذرّياً) + سجل التدقيق."""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import LeaveBalance, LeaveRequest, PublicHoliday, WeeklyOff, to_spec_weekday

RS = LeaveRequest.Status


def audit(request, action, obj, before, after, description=""):
    from apps.accounts.models import AuditLog
    AuditLog.objects.create(user=request.user if request and request.user.is_authenticated else None, action=action,
                            model_name=f"{obj._meta.app_label}.{obj.__class__.__name__}", object_id=obj.pk,
                            previous_data=before, new_data=after, description=description,
                            ip_address=request.META.get("REMOTE_ADDR") if request else None)


def working_days(employee, start, end) -> int:
    """أيام الإجازة الفعلية = أيام الفترة ناقص العطلات الرسمية وأيام الراحة الأسبوعية للموظف."""
    off = WeeklyOff.weekdays_for(employee)
    n, d = 0, start
    while d <= end:
        if to_spec_weekday(d) not in off and not PublicHoliday.for_date(d):
            n += 1
        d += timedelta(days=1)
    return n


def get_balance(employee, leave_type, year, lock=False) -> LeaveBalance:
    qs = LeaveBalance.objects.select_for_update() if lock else LeaveBalance.objects
    bal = qs.filter(employee=employee, leave_type=leave_type, year=year).first()
    if not bal:
        bal = LeaveBalance.objects.create(employee=employee, leave_type=leave_type, year=year,
                                          allocated=Decimal(leave_type.max_days_per_year or 0))
        if lock:
            bal = LeaveBalance.objects.select_for_update().get(pk=bal.pk)
    return bal


def balance_dict(b: LeaveBalance) -> dict:
    return {"allocated": str(b.allocated), "used": str(b.used), "pending": str(b.pending), "remaining": str(b.remaining)}


def _limited(lt) -> bool:
    return lt.deduct_from_balance and lt.max_days_per_year is not None


def _reprocess(req: LeaveRequest):
    from apps.devices.reconciliation import dispatch_processing
    today = timezone.localdate()
    pairs, d = [], req.start_date
    while d <= min(req.end_date, today):
        pairs.append((req.employee_id, d.isoformat()))
        d += timedelta(days=1)
    if pairs:
        dispatch_processing(pairs)


@transaction.atomic
def create_request(request, employee, leave_type, start, end, reason="", total_days=None) -> LeaveRequest:
    if end < start:
        raise ValidationError({"end_date": ["تاريخ النهاية قبل البداية"]})
    if start.year != end.year:
        raise ValidationError({"end_date": ["الطلب يجب أن يكون داخل سنة واحدة (قسّمه لطلبين)"]})
    if not leave_type.is_active:
        raise ValidationError({"leave_type": ["نوع الإجازة غير نشط"]})
    overlap = LeaveRequest.objects.filter(employee=employee, status__in=[RS.PENDING, RS.APPROVED],
                                          start_date__lte=end, end_date__gte=start).first()
    if overlap:
        raise ValidationError({"start_date": [f"يوجد طلب آخر متداخل ({overlap.start_date} → {overlap.end_date})"]})
    days = Decimal(working_days(employee, start, end))
    if total_days not in (None, ""):
        td = Decimal(str(total_days))
        if td <= 0 or td > days:
            raise ValidationError({"total_days": [f"عدد الأيام يجب أن يكون أكبر من صفر ولا يزيد عن {days}"]})
        days = td
    if days <= 0:
        raise ValidationError({"start_date": ["كل أيام الفترة عطلات أو أيام راحة"]})
    bal = get_balance(employee, leave_type, start.year, lock=True)
    if _limited(leave_type) and bal.remaining < days:
        raise ValidationError({"total_days": [f"الرصيد غير كافٍ: المتبقي {bal.remaining} يوم والمطلوب {days}"]})
    req = LeaveRequest.objects.create(employee=employee, leave_type=leave_type, start_date=start, end_date=end,
                                      total_days=days, reason=reason, created_by=request.user)
    before = balance_dict(bal)
    if leave_type.requires_approval:
        bal.pending += days
    else:
        bal.used += days
        req.status, req.approved_by, req.approved_at = RS.APPROVED, request.user, timezone.now()
        req.save(update_fields=["status", "approved_by", "approved_at"])
    bal.save()
    audit(request, "leave_request_create", req, {"balance": before},
          {"status": req.status, "days": str(days), "balance": balance_dict(bal)}, f"طلب إجازة {leave_type.name}")
    if req.status == RS.APPROVED:
        transaction.on_commit(lambda: _reprocess(req))
    return req


@transaction.atomic
def approve(request, req: LeaveRequest) -> LeaveRequest:
    req = LeaveRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != RS.PENDING:
        raise ValidationError({"status": ["لا يمكن اعتماد طلب غير معلق"]})
    bal = get_balance(req.employee, req.leave_type, req.start_date.year, lock=True)
    before = balance_dict(bal)
    bal.pending = max(Decimal("0"), bal.pending - req.total_days)
    if _limited(req.leave_type) and bal.remaining < req.total_days:
        raise ValidationError({"total_days": [f"الرصيد غير كافٍ للاعتماد: المتبقي {bal.remaining}"]})
    bal.used += req.total_days
    bal.save()
    req.status, req.approved_by, req.approved_at = RS.APPROVED, request.user, timezone.now()
    req.save(update_fields=["status", "approved_by", "approved_at"])
    audit(request, "leave_request_approve", req, {"status": RS.PENDING, "balance": before},
          {"status": RS.APPROVED, "balance": balance_dict(bal)}, "اعتماد طلب إجازة")
    transaction.on_commit(lambda: _reprocess(req))
    return req


@transaction.atomic
def reject(request, req: LeaveRequest, reason: str) -> LeaveRequest:
    if not (reason or "").strip():
        raise ValidationError({"rejection_reason": ["سبب الرفض مطلوب"]})
    req = LeaveRequest.objects.select_for_update().get(pk=req.pk)
    if req.status != RS.PENDING:
        raise ValidationError({"status": ["لا يمكن رفض طلب غير معلق"]})
    bal = get_balance(req.employee, req.leave_type, req.start_date.year, lock=True)
    before = balance_dict(bal)
    bal.pending = max(Decimal("0"), bal.pending - req.total_days)
    bal.save()
    req.status, req.rejection_reason, req.approved_by, req.approved_at = RS.REJECTED, reason.strip(), request.user, timezone.now()
    req.save(update_fields=["status", "rejection_reason", "approved_by", "approved_at"])
    audit(request, "leave_request_reject", req, {"status": RS.PENDING, "balance": before},
          {"status": RS.REJECTED, "reason": reason, "balance": balance_dict(bal)}, "رفض طلب إجازة")
    return req


@transaction.atomic
def cancel(request, req: LeaveRequest) -> LeaveRequest:
    req = LeaveRequest.objects.select_for_update().get(pk=req.pk)
    if req.status not in (RS.PENDING, RS.APPROVED):
        raise ValidationError({"status": ["الطلب ملغى أو مرفوض بالفعل"]})
    was = req.status
    bal = get_balance(req.employee, req.leave_type, req.start_date.year, lock=True)
    before = balance_dict(bal)
    if was == RS.PENDING:
        bal.pending = max(Decimal("0"), bal.pending - req.total_days)
    else:
        bal.used = max(Decimal("0"), bal.used - req.total_days)
    bal.save()
    req.status = RS.CANCELLED
    req.save(update_fields=["status"])
    audit(request, "leave_request_cancel", req, {"status": was, "balance": before},
          {"status": RS.CANCELLED, "balance": balance_dict(bal)}, "إلغاء طلب إجازة")
    if was == RS.APPROVED:
        transaction.on_commit(lambda: _reprocess(req))
    return req
