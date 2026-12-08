import calendar
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.forms.models import model_to_dict
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from apps.schedules.permissions import has_full_access, is_dept_head, scoped_employees

from . import services, snapshot
from .models import (AttendancePolicySettings, DailyAttendancePolicy, LeaveBalance, LeaveRequest, LeaveType,
                     PublicHoliday, ShiftOverride, WeeklyOff)
from .serializers import (DailyAttendancePolicySerializer, LeaveBalanceSerializer, LeaveRequestSerializer,
                          LeaveTypeSerializer, PolicySettingsSerializer, PublicHolidaySerializer,
                          ShiftOverrideSerializer, WeeklyOffSerializer)

ADMIN_ROLES = ("super_admin", "hr_manager")


def is_admin(u) -> bool:
    return bool(u and u.is_authenticated and (u.is_superuser or u.role in ADMIN_ROLES))


class AdminWriteOrRead(BasePermission):
    message = "التعديل لمسؤولي النظام/الموارد البشرية فقط"

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated and u.is_active):
            return False
        return request.method in SAFE_METHODS or is_admin(u)


def own_employee(user):
    from apps.employees.models import Employee
    return Employee.objects.filter(user=user, is_deleted=False).first()


def visible_employee_ids(user):
    """من يراه المستخدم: كل الموظفين (أدمن/HR) أو قسمه (رئيس قسم) + نفسه دائماً."""
    qs = scoped_employees(user).values_list("id", flat=True)
    me = own_employee(user)
    return Q(employee_id__in=qs) | (Q(employee_id=me.id) if me else Q(pk__in=[]))


def _ser_obj(o):
    d = model_to_dict(o)
    return {k: (str(v) if not isinstance(v, (int, bool, type(None), list, dict)) else v) for k, v in d.items()}


class AuditedModelViewSet(viewsets.ModelViewSet):
    audit_prefix = ""

    def perform_create(self, serializer):
        extra = {"created_by": self.request.user} if hasattr(serializer.Meta.model, "created_by") else {}
        obj = serializer.save(**extra)
        services.audit(self.request, f"{self.audit_prefix}_create", obj, None, _ser_obj(obj))

    def perform_update(self, serializer):
        before = _ser_obj(serializer.instance)
        obj = serializer.save()
        services.audit(self.request, f"{self.audit_prefix}_update", obj, before, _ser_obj(obj))

    def perform_destroy(self, instance):
        services.audit(self.request, f"{self.audit_prefix}_delete", instance, _ser_obj(instance), None)
        instance.delete()


class PublicHolidayViewSet(AuditedModelViewSet):
    serializer_class = PublicHolidaySerializer
    permission_classes = [IsAuthenticated, AdminWriteOrRead]
    audit_prefix = "public_holiday"
    pagination_class = None

    def get_queryset(self):
        qs = PublicHoliday.objects.all()
        y = self.request.query_params.get("year")
        if y and y.isdigit():
            qs = qs.filter(Q(date__year=int(y)) | Q(is_recurring=True))
        return qs


class WeeklyOffViewSet(AuditedModelViewSet):
    serializer_class = WeeklyOffSerializer
    permission_classes = [IsAuthenticated, AdminWriteOrRead]
    audit_prefix = "weekly_off"
    pagination_class = None
    queryset = WeeklyOff.objects.select_related("employee", "department")
    filterset_fields = ["employee", "department"]


class LeaveTypeViewSet(AuditedModelViewSet):
    serializer_class = LeaveTypeSerializer
    permission_classes = [IsAuthenticated, AdminWriteOrRead]
    audit_prefix = "leave_type"
    pagination_class = None
    queryset = LeaveType.objects.all()

    def perform_destroy(self, instance):
        if instance.requests.exists() or instance.balances.exists():
            raise ValidationError({"detail": "النوع مستخدم في طلبات/أرصدة — عطّله بدلاً من حذفه"})
        super().perform_destroy(instance)


class LeaveBalanceViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                          mixins.CreateModelMixin, viewsets.GenericViewSet):
    """الرصيد يُحسب لحظياً (remaining = allocated - used - pending). تعديل المستحق للأدمن فقط."""
    serializer_class = LeaveBalanceSerializer
    permission_classes = [IsAuthenticated, AdminWriteOrRead]
    filterset_fields = ["employee", "leave_type", "year"]

    def get_queryset(self):
        qs = LeaveBalance.objects.select_related("employee", "leave_type").filter(visible_employee_ids(self.request.user))
        dept = self.request.query_params.get("department")
        if dept and dept.isdigit():
            qs = qs.filter(employee__department_id=int(dept))
        return qs

    @action(detail=False, methods=["get"])
    def employee(self, request):
        """رصيد موظف لكل أنواع الإجازات النشطة لسنة (ينشئ الأرصدة الناقصة بالمستحق الافتراضي)."""
        emp_id = request.query_params.get("employee_id")
        me = own_employee(request.user)
        emp = scoped_employees(request.user).filter(pk=emp_id).first() if emp_id else me
        if not emp and me and str(me.id) == str(emp_id):
            emp = me
        if not emp:
            raise ValidationError({"employee_id": ["اختر موظفاً ضمن صلاحياتك"]})
        year = int(request.query_params.get("year") or timezone.localdate().year)
        rows = [services.get_balance(emp, lt, year) for lt in LeaveType.objects.filter(is_active=True)]
        return Response({"employee": emp.id, "employee_name": emp.name_ar, "year": year,
                         "balances": LeaveBalanceSerializer(rows, many=True).data})

    def perform_create(self, serializer):
        obj = serializer.save()
        services.audit(self.request, "leave_balance_create", obj, None, services.balance_dict(obj))

    def perform_update(self, serializer):
        before = services.balance_dict(serializer.instance)
        obj = serializer.save()
        services.audit(self.request, "leave_balance_update", obj, before, services.balance_dict(obj))


class LeaveRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                          viewsets.GenericViewSet):
    serializer_class = LeaveRequestSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["employee", "status", "leave_type"]

    def get_queryset(self):
        qs = (LeaveRequest.objects.select_related("employee", "employee__department", "leave_type", "approved_by")
              .filter(visible_employee_ids(self.request.user)))
        p = self.request.query_params
        if p.get("mine") == "true":
            me = own_employee(self.request.user)
            qs = qs.filter(employee=me) if me else qs.none()
        if p.get("from_date"):
            qs = qs.filter(end_date__gte=p["from_date"])
        if p.get("to_date"):
            qs = qs.filter(start_date__lte=p["to_date"])
        return qs

    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        emp = s.validated_data["employee"]
        me = own_employee(request.user)
        if not ((me and me.id == emp.id) or scoped_employees(request.user).filter(pk=emp.pk).exists()):
            raise PermissionDenied("لا يمكنك تقديم طلب لهذا الموظف")
        v = s.validated_data
        req = services.create_request(request, emp, v["leave_type"], v["start_date"], v["end_date"],
                                      v.get("reason", ""), v.get("total_days"))
        return Response(LeaveRequestSerializer(req).data, status=201)

    def _can_decide(self, req):
        u = self.request.user
        me = own_employee(u)
        if me and me.id == req.employee_id and not is_admin(u):
            raise PermissionDenied("لا يمكنك اعتماد/رفض طلبك الشخصي")
        if not (has_full_access(u) or (is_dept_head(u) and scoped_employees(u).filter(pk=req.employee_id).exists())):
            raise PermissionDenied("الاعتماد لرئيس القسم أو الموارد البشرية فقط")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        req = self.get_object()
        self._can_decide(req)
        return Response(LeaveRequestSerializer(services.approve(request, req)).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        req = self.get_object()
        self._can_decide(req)
        return Response(LeaveRequestSerializer(services.reject(request, req, request.data.get("rejection_reason", ""))).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        req = self.get_object()
        me = own_employee(request.user)
        owner = bool(me and me.id == req.employee_id)
        if not (owner and req.status == LeaveRequest.Status.PENDING):
            self._can_decide(req)  # إلغاء إجازة معتمدة أو طلب موظف آخر: رئيس القسم/الموارد البشرية
        return Response(LeaveRequestSerializer(services.cancel(request, req)).data)


class ShiftOverrideViewSet(viewsets.ModelViewSet):
    serializer_class = ShiftOverrideSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["employee", "is_active"]

    def get_queryset(self):
        return (ShiftOverride.objects.select_related("employee", "new_shift", "swapped_with")
                .filter(visible_employee_ids(self.request.user)))

    def _check(self, emp_ids):
        u = self.request.user
        if not (has_full_access(u) or is_dept_head(u)):
            raise PermissionDenied("تبديل الورديات لرئيس القسم أو الموارد البشرية فقط")
        allowed = set(scoped_employees(u).filter(pk__in=emp_ids).values_list("id", flat=True))
        if set(emp_ids) - allowed:
            raise PermissionDenied("الموظف خارج نطاق صلاحياتك")

    def _refreeze_frozen(self, ov, reason):
        """التبديل قرار صريح لأيام محددة: يُعاد تجميد الأيام المجمدة بالفعل ضمن فترته (مع قبل/بعد في التدقيق)."""
        changes = []
        for p in DailyAttendancePolicy.objects.filter(employee=ov.employee, date__range=(ov.start_date, ov.end_date)):
            before, after = snapshot.refreeze(ov.employee, p.date, "override")
            changes.append({"date": str(p.date), "before": before, "after": after})
        if changes:
            services.audit(self.request, "daily_policy_refreeze", ov, {"days": [c["before"] for c in changes]},
                           {"days": [c["after"] for c in changes]}, reason)
            from apps.devices.reconciliation import dispatch_processing
            today = timezone.localdate()
            dispatch_processing([(ov.employee_id, c["date"]) for c in changes if c["date"] <= today.isoformat()])

    @transaction.atomic
    def perform_create(self, serializer):
        v = serializer.validated_data
        self._check([v["employee"].id] + ([v["swapped_with"].id] if v.get("swapped_with") else []))
        mirror_shift = None
        if v.get("swapped_with"):
            mine, *_ = snapshot.resolve_shifts(v["employee"], v["start_date"])
            if not mine:
                raise ValidationError({"swapped_with": ["لا توجد وردية حالية للموظف لإعطائها للزميل في التبديل"]})
            mirror_shift = mine[0]
        ov = serializer.save(approved_by=self.request.user)
        services.audit(self.request, "shift_override_create", ov, None, _ser_obj(ov), "تبديل وردية مؤقت")
        self._refreeze_frozen(ov, "تبديل وردية")
        if mirror_shift:
            m = ShiftOverride.objects.create(employee=ov.swapped_with, start_date=ov.start_date, end_date=ov.end_date,
                                             new_shift=mirror_shift, reason=f"تبديل مع {ov.employee.name_ar}: {ov.reason}",
                                             approved_by=self.request.user, swapped_with=ov.employee, mirror_of=ov)
            services.audit(self.request, "shift_override_create", m, None, _ser_obj(m), "الطرف الآخر في التبديل")
            self._refreeze_frozen(m, "تبديل وردية (الطرف الآخر)")

    @transaction.atomic
    def perform_update(self, serializer):
        self._check([serializer.instance.employee_id])
        before = _ser_obj(serializer.instance)
        ov = serializer.save()
        services.audit(self.request, "shift_override_update", ov, before, _ser_obj(ov))
        self._refreeze_frozen(ov, "تعديل تبديل وردية")

    @transaction.atomic
    def perform_destroy(self, instance):
        """الإلغاء = تعطيل (لا حذف) + تعطيل الطرف الآخر، ثم إعادة تجميد الأيام المتأثرة."""
        self._check([instance.employee_id])
        for ov in [instance, *instance.mirrors.all()]:
            before = _ser_obj(ov)
            ov.is_active = False
            ov.save(update_fields=["is_active", "updated_at"])
            services.audit(self.request, "shift_override_cancel", ov, before, _ser_obj(ov))
            self._refreeze_frozen(ov, "إلغاء تبديل وردية")


class DailyPolicyViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DailyAttendancePolicySerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["employee", "date", "is_holiday", "is_weekly_off"]

    def get_queryset(self):
        return DailyAttendancePolicy.objects.select_related("employee").filter(visible_employee_ids(self.request.user))

    @action(detail=False, methods=["post"])
    def refreeze(self, request):
        """إعادة تجميد صريحة لفترة (أدمن فقط) — بعد تعديل عطلة/وردية بأثر رجعي. body: from_date, to_date, employee_id?"""
        if not is_admin(request.user):
            raise PermissionDenied("إعادة التجميد لمسؤولي النظام فقط")
        f, t = _parse_range(request.data)
        if (t - f).days > 62:
            raise ValidationError({"to_date": ["الحد الأقصى 62 يوماً في المرة"]})
        from apps.employees.models import Employee
        emps = Employee.objects.filter(is_active=True, is_deleted=False)
        if request.data.get("employee_id"):
            emps = emps.filter(pk=request.data["employee_id"])
        changed, pairs = 0, []
        befores, afters = [], []
        d = f
        while d <= t:
            for e in emps:
                b, a = snapshot.refreeze(e, d)
                if b != a:
                    changed += 1
                    befores.append({"employee": e.id, **(b or {})})
                    afters.append({"employee": e.id, **a})
                pairs.append((e.id, d.isoformat()))
            d += timedelta(days=1)
        services.audit(request, "daily_policy_refreeze", AttendancePolicySettings.get(), {"from": str(f), "to": str(t), "changed": befores[:500]},
                       {"changed": afters[:500], "count": changed}, "إعادة تجميد السياسة اليومية")
        from apps.devices.reconciliation import dispatch_processing
        today = timezone.localdate().isoformat()
        mode = dispatch_processing([p for p in pairs if p[1] <= today])
        return Response({"detail": f"تمت إعادة التجميد — {changed} يوم تغيّر", "changed": changed,
                         "days_to_process": len(pairs), "processing": mode})


def _parse_range(data):
    try:
        f = date.fromisoformat(str(data.get("from_date")))
        t = date.fromisoformat(str(data.get("to_date")))
    except (TypeError, ValueError):
        raise ValidationError({"from_date": ["التاريخ بصيغة YYYY-MM-DD مطلوب (من/إلى)"]})
    if t < f:
        raise ValidationError({"to_date": ["تاريخ النهاية قبل البداية"]})
    return f, t


@api_view(["GET", "PUT", "PATCH"])
@permission_classes([IsAuthenticated])
def policy_settings(request):
    obj = AttendancePolicySettings.get()
    if request.method == "GET":
        return Response(PolicySettingsSerializer(obj).data)
    if not is_admin(request.user):
        raise PermissionDenied("الإعدادات لمسؤولي النظام فقط")
    before = PolicySettingsSerializer(obj).data
    s = PolicySettingsSerializer(obj, data=request.data, partial=True)
    s.is_valid(raise_exception=True)
    s.save(updated_by=request.user)
    services.audit(request, "policy_settings_update", obj, dict(before), dict(s.data), "تعديل إعدادات سياسة الحضور")
    return Response(s.data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def leave_calendar(request):
    """تقويم شهري: لكل يوم ← عمل/عطلة/راحة أسبوعية/إجازة (+ الوردية). بدون employee_id: العطلات فقط.
    الأيام المجمدة تُعرض من التجميد؛ غيرها يُحسب للعرض فقط بدون حفظ."""
    try:
        y = int(request.query_params.get("year") or timezone.localdate().year)
        m = int(request.query_params.get("month") or timezone.localdate().month)
        assert 1 <= m <= 12
    except (ValueError, AssertionError):
        raise ValidationError({"month": ["شهر غير صالح"]})
    first, last = date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    emp_id = request.query_params.get("employee_id")
    emp = None
    if emp_id:
        me = own_employee(request.user)
        emp = me if me and str(me.id) == str(emp_id) else scoped_employees(request.user).filter(pk=emp_id).first()
        if not emp:
            raise ValidationError({"employee_id": ["الموظف خارج نطاق صلاحياتك"]})
    frozen = {p.date: p for p in DailyAttendancePolicy.objects.filter(employee=emp, date__range=(first, last))} if emp else {}
    leaves = list(LeaveRequest.objects.filter(employee=emp, status__in=["approved", "pending"], start_date__lte=last,
                                              end_date__gte=first).select_related("leave_type")) if emp else []
    days, d = [], first
    while d <= last:
        h = PublicHoliday.for_date(d)
        row = {"date": d.isoformat(), "weekday": (d.weekday() + 1) % 7, "holiday": h.name if h else None,
               "kind": "holiday" if h else "work"}
        if emp:
            p = frozen.get(d) or snapshot.build_policy(emp, d, "preview")
            lv = next((x for x in leaves if x.start_date <= d <= x.end_date), None)
            row.update({"frozen": d in frozen, "shift": p.shift_name, "shift_id": p.shift_id,
                        "start_time": p.start_time.strftime("%H:%M") if p.start_time else None,
                        "end_time": p.end_time.strftime("%H:%M") if p.end_time else None,
                        "source": p.source, "is_weekly_off": p.is_weekly_off})
            if p.is_holiday:
                row["kind"], row["holiday"] = "holiday", p.holiday_name or row["holiday"]
            elif lv:
                row["kind"] = "leave" if lv.status == "approved" else "leave_pending"
                row["leave"] = lv.leave_type.name
            elif p.is_weekly_off:
                row["kind"] = "weekly_off"
            elif not p.shift_id:
                row["kind"] = "no_shift"
        days.append(row)
        d += timedelta(days=1)
    return Response({"year": y, "month": m, "employee": emp.id if emp else None,
                     "employee_name": emp.name_ar if emp else None, "days": days})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def leaves_me(request):
    u = request.user
    me = own_employee(u)
    return Response({"employee_id": me.id if me else None, "employee_name": me.name_ar if me else None,
                     "is_admin": is_admin(u), "can_approve": has_full_access(u) or is_dept_head(u),
                     "full_access": has_full_access(u)})
