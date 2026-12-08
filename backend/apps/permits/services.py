"""دورة حياة الأذون: تقديم ← موافقة (مستوى أو مستويين حسب الإعدادات) ← رصيد شهري ← إعادة حساب الحضور."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import (ApprovalSettings, InAppNotification, MonthlyPermissionBalance, PermissionRequest,
                     PermissionSettings)

PS = PermissionRequest.Status
TYPE_FLAG = {"late_in": "allow_late_in", "early_out": "allow_early_out", "hours_during_day": "allow_hours_during_day"}


def audit(user, action, obj, before, after, description="", ip=None):
    from apps.accounts.models import AuditLog
    AuditLog.objects.create(user=user if user and getattr(user, "is_authenticated", False) else None, action=action,
                            model_name=f"{obj._meta.app_label}.{obj.__class__.__name__}", object_id=obj.pk,
                            previous_data=before, new_data=after, description=description, ip_address=ip)


def _ip(request):
    return request.META.get("REMOTE_ADDR") if request else None


def req_dict(r: PermissionRequest) -> dict:
    return {"status": r.status, "level": r.current_level, "type": r.permission_type, "date": r.date.isoformat(),
            "minutes": r.duration_minutes}


def get_balance(employee, year, month, lock=False) -> MonthlyPermissionBalance:
    allocated = PermissionSettings.for_employee(employee).max_monthly_permission_hours
    bal, _c = MonthlyPermissionBalance.objects.get_or_create(employee=employee, year=year, month=month,
                                                             defaults={"allocated_hours": allocated})
    if lock:
        bal = MonthlyPermissionBalance.objects.select_for_update().get(pk=bal.pk)
    return bal


def bal_dict(b) -> dict:
    return {"allocated": str(b.allocated_hours), "used": str(b.used_hours), "remaining": str(b.remaining_hours)}


# ---------- الصلاحيات ----------
def _role_ok(user, role, employee) -> bool:
    from apps.schedules.permissions import is_dept_head, scoped_employees
    if not role:
        return False
    if role == "dept_manager":
        return is_dept_head(user) and scoped_employees(user).filter(pk=employee.pk).exists()
    if role == "branch_manager":
        return user.role == "branch_manager" and user.branch_id and user.branch_id == employee.branch_id
    return user.role == role


def can_approve_level(user, req: PermissionRequest) -> bool:
    if not (user and user.is_authenticated):
        return False
    if user.is_superuser or user.role == "super_admin":
        return True
    cfg = ApprovalSettings.for_type("permission")
    role = cfg.level_1_role if req.current_level == 1 else cfg.level_2_role
    return bool(_role_ok(user, role, req.employee))


def approvers_for(req: PermissionRequest):
    cfg = ApprovalSettings.for_type("permission")
    role = cfg.level_1_role if req.current_level == 1 else cfg.level_2_role
    users = get_user_model().objects.filter(is_active=True)
    cands = users.filter(role=role) if role else users.none()
    if role == "dept_manager":
        from apps.schedules.permissions import DEPT_HEADS_GROUP
        cands = (users.filter(role=role) | users.filter(groups__name=DEPT_HEADS_GROUP)).distinct()
    return [u for u in cands if _role_ok(u, role, req.employee) and getattr(req.employee, "user_id", None) != u.id]


def notify(users, title, body="", link=""):
    InAppNotification.objects.bulk_create([InAppNotification(user=u, title=title, body=body, link=link)
                                           for u in {u.id: u for u in users if u}.values()])


def _reprocess(req: PermissionRequest):
    if req.date > timezone.localdate():
        return
    from apps.devices.reconciliation import dispatch_processing
    dispatch_processing([(req.employee_id, req.date.isoformat())])


# ---------- دورة الحياة ----------
@transaction.atomic
def create(request, employee, data: dict) -> PermissionRequest:
    ptype = data["permission_type"]
    cfg = PermissionSettings.for_employee(employee)
    if not getattr(cfg, TYPE_FLAG[ptype]):
        raise ValidationError({"permission_type": ["هذا النوع من الأذون غير مسموح في إعدادات القسم/الفرع"]})
    req = PermissionRequest(employee=employee, permission_type=ptype, date=data["date"],
                            start_time=data.get("start_time"), end_time=data.get("end_time"),
                            duration_minutes=data.get("duration_minutes") or 0, reason=data.get("reason", ""),
                            deduct_from_monthly_hours=data.get("deduct_from_monthly_hours", True),
                            created_by=request.user)
    if ptype == "hours_during_day" and not (req.start_time and req.end_time):
        raise ValidationError({"end_time": ["إذن الساعات يحتاج وقت البداية والنهاية"]})
    req.duration_minutes = req.compute_duration()
    if req.duration_minutes <= 0:
        raise ValidationError({"duration_minutes": ["المدة يجب أن تكون أكبر من صفر (حدد الوقت أو المدة)"]})
    if not req.reason.strip():
        raise ValidationError({"reason": ["السبب مطلوب"]})
    same_day = PermissionRequest.objects.filter(employee=employee, date=req.date, status__in=[PS.PENDING, PS.APPROVED]).count()
    if same_day >= cfg.max_permission_per_day:
        raise ValidationError({"date": [f"الحد الأقصى {cfg.max_permission_per_day} إذن في اليوم"]})
    if req.deduct_from_monthly_hours:
        bal = get_balance(employee, req.date.year, req.date.month)
        if req.hours > bal.remaining_hours:
            raise ValidationError({"duration_minutes": [f"رصيد الأذون غير كافٍ: المتبقي {bal.remaining_hours} ساعة والمطلوب {req.hours}"]})
    req.save()
    audit(request.user, "permission_request_create", req, None, req_dict(req), "تقديم طلب إذن", _ip(request))
    transaction.on_commit(lambda: notify(approvers_for(req), "طلب إذن جديد",
                                         f"{employee.name_ar}: {req.get_permission_type_display()} يوم {req.date} ({req.duration_minutes} د)",
                                         "/permission-approvals"))
    return req


def _final_approve(req: PermissionRequest, user, auto=False):
    if req.deduct_from_monthly_hours:
        bal = get_balance(req.employee, req.date.year, req.date.month, lock=True)
        if req.hours > bal.remaining_hours:
            raise ValidationError({"duration_minutes": [f"رصيد الأذون غير كافٍ للاعتماد: المتبقي {bal.remaining_hours} ساعة"]})
        before = bal_dict(bal)
        bal.used_hours += req.hours
        bal.save()
        req.balance_charged = True
        audit(user, "permission_balance_charge", bal, before, bal_dict(bal), f"خصم إذن #{req.pk} من الرصيد الشهري")
    req.status, req.approved_by, req.approved_at = PS.APPROVED, (None if auto else user), timezone.now()


@transaction.atomic
def approve(request, req: PermissionRequest, note="", auto=False) -> PermissionRequest:
    user = None if auto else request.user
    req = PermissionRequest.objects.select_for_update().select_related("employee").get(pk=req.pk)
    if req.status != PS.PENDING:
        raise ValidationError({"status": ["لا يمكن اعتماد طلب غير معلق"]})
    if not auto:
        if getattr(req.employee, "user_id", None) == user.id:
            raise PermissionDenied("لا يمكنك اعتماد طلبك الشخصي")
        if not can_approve_level(user, req):
            raise PermissionDenied("ليس لديك صلاحية الاعتماد في هذا المستوى")
    before = req_dict(req)
    cfg = ApprovalSettings.for_type("permission")
    req.approval_trail = list(req.approval_trail) + [{"level": req.current_level, "action": "auto_approve" if auto else "approve",
                                                      "user": getattr(user, "username", "system"), "at": timezone.now().isoformat(),
                                                      "note": note}]
    if req.current_level == 1 and cfg.level_2_role and not auto:
        req.current_level = 2
        req.save()
        audit(user, "permission_request_level1", req, before, req_dict(req), "موافقة المستوى الأول", _ip(request))
        transaction.on_commit(lambda: notify(approvers_for(req), "إذن بانتظار موافقة المستوى الثاني",
                                             f"{req.employee.name_ar}: {req.get_permission_type_display()} يوم {req.date}",
                                             "/permission-approvals"))
        return req
    _final_approve(req, user, auto)
    req.save()
    audit(user, "permission_request_auto_approve" if auto else "permission_request_approve", req, before, req_dict(req),
          "موافقة تلقائية" if auto else "اعتماد إذن", _ip(request))
    owner = req.employee.user if getattr(req.employee, "user_id", None) else None
    transaction.on_commit(lambda: (notify([owner, req.created_by], "تم اعتماد طلب الإذن",
                                          f"{req.get_permission_type_display()} يوم {req.date}", "/permission-requests"),
                                   _reprocess(req)))
    return req


@transaction.atomic
def reject(request, req: PermissionRequest, reason: str) -> PermissionRequest:
    if not (reason or "").strip():
        raise ValidationError({"rejection_reason": ["سبب الرفض مطلوب"]})
    req = PermissionRequest.objects.select_for_update().select_related("employee").get(pk=req.pk)
    if req.status != PS.PENDING:
        raise ValidationError({"status": ["لا يمكن رفض طلب غير معلق"]})
    if getattr(req.employee, "user_id", None) == request.user.id:
        raise PermissionDenied("لا يمكنك رفض طلبك الشخصي")
    if not can_approve_level(request.user, req):
        raise PermissionDenied("ليس لديك صلاحية القرار في هذا المستوى")
    before = req_dict(req)
    req.status, req.rejection_reason = PS.REJECTED, reason.strip()
    req.approved_by, req.approved_at = request.user, timezone.now()
    req.approval_trail = list(req.approval_trail) + [{"level": req.current_level, "action": "reject", "user": request.user.username,
                                                      "at": timezone.now().isoformat(), "note": reason.strip()}]
    req.save()
    audit(request.user, "permission_request_reject", req, before, {**req_dict(req), "reason": reason}, "رفض إذن", _ip(request))
    owner = req.employee.user if getattr(req.employee, "user_id", None) else None
    transaction.on_commit(lambda: notify([owner, req.created_by], "تم رفض طلب الإذن", reason.strip(), "/permission-requests"))
    return req


@transaction.atomic
def cancel(request, req: PermissionRequest) -> PermissionRequest:
    req = PermissionRequest.objects.select_for_update().get(pk=req.pk)
    if req.status not in (PS.PENDING, PS.APPROVED):
        raise ValidationError({"status": ["الطلب ملغى أو مرفوض بالفعل"]})
    was = req.status
    before = req_dict(req)
    if req.balance_charged:
        bal = get_balance(req.employee, req.date.year, req.date.month, lock=True)
        bb = bal_dict(bal)
        bal.used_hours = max(Decimal("0"), bal.used_hours - req.hours)
        bal.save()
        req.balance_charged = False
        audit(request.user, "permission_balance_refund", bal, bb, bal_dict(bal), f"إرجاع إذن #{req.pk} للرصيد")
    req.status = PS.CANCELLED
    req.save()
    audit(request.user, "permission_request_cancel", req, before, req_dict(req), "إلغاء إذن", _ip(request))
    if was == PS.APPROVED:
        transaction.on_commit(lambda: _reprocess(req))
    return req


def auto_approve_due() -> int:
    """موافقة تلقائية على الطلبات المعلقة بعد المدة المحددة في الإعدادات (إن وُجدت)."""
    cfg = ApprovalSettings.for_type("permission")
    if not cfg.auto_approve_after_hours:
        return 0
    cutoff = timezone.now() - timedelta(hours=cfg.auto_approve_after_hours)
    n = 0
    for r in PermissionRequest.objects.filter(status=PS.PENDING, created_at__lte=cutoff):
        try:
            approve(None, r, auto=True)
            n += 1
        except ValidationError:
            continue
    return n


def covered_minutes(employee, d) -> dict:
    """دقائق الأذون المعتمدة لليوم: late_in يغطي التأخير، early_out يغطي الخروج المبكر."""
    out = {"late": 0, "early_leave": 0}
    for t, m in PermissionRequest.objects.filter(employee=employee, date=d, status=PS.APPROVED,
                                                 permission_type__in=["late_in", "early_out"]).values_list(
            "permission_type", "duration_minutes"):
        out["late" if t == "late_in" else "early_leave"] += m
    return out
