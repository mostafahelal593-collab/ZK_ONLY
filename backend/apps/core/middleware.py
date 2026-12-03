"""Middleware لتسجيل IP وسجل المراجعة التلقائي."""
import json
import logging

from django.conf import settings

from .threadlocal import clear_current_request, set_current_request
from .utils import get_client_ip

logger = logging.getLogger("apps.core")
SENSITIVE = {"password", "old_password", "new_password", "token", "refresh", "access"}


class RequestIPMiddleware:
    """يحفظ IP العميل على الطلب ويخزن الطلب في thread-local."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.client_ip = get_client_ip(request)
        set_current_request(request)
        try:
            return self.get_response(request)
        finally:
            clear_current_request()


class AuditLogMiddleware:
    """يسجل كل عمليات التعديل (POST/PUT/PATCH/DELETE) الناجحة في AuditLog."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        body = None
        if request.method in settings.AUDIT_LOG_METHODS and request.content_type == "application/json":
            try:
                body = json.loads(request.body or b"{}")
                if isinstance(body, dict):
                    body = {k: ("***" if k in SENSITIVE else v) for k, v in body.items()}
            except (ValueError, UnicodeDecodeError):
                body = None
        response = self.get_response(request)
        try:
            self._log(request, response, body)
        except Exception:  # لا يجب أن يفشل الطلب بسبب التسجيل
            logger.exception("فشل تسجيل سجل المراجعة")
        return response

    def _log(self, request, response, body):
        if request.method not in settings.AUDIT_LOG_METHODS or response.status_code >= 400:
            return
        if any(request.path.startswith(p) for p in settings.AUDIT_LOG_EXCLUDED_PATHS):
            return
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated) and not request.path.startswith("/api/"):
            return
        from apps.accounts.models import AuditLog

        parts = [p for p in request.path.strip("/").split("/") if p]
        object_id = next((int(p) for p in reversed(parts) if p.isdigit()), None)
        AuditLog.objects.create(
            user=user if user and user.is_authenticated else None,
            action=request.method,
            model_name=parts[1] if len(parts) > 1 else request.path,
            object_id=object_id,
            new_data=body if isinstance(body, (dict, list)) else None,
            ip_address=getattr(request, "client_ip", None),
            description=f"{request.method} {request.path} -> {response.status_code}",
        )
