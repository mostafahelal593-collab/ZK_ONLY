"""تخزين المستخدم وعنوان IP الحاليين لكل طلب (thread-local)."""
import threading

_state = threading.local()


def set_current_request(request):
    _state.request = request


def get_current_request():
    return getattr(_state, "request", None)


def get_current_user():
    request = get_current_request()
    return getattr(request, "user", None) if request is not None else None


def get_current_ip():
    request = get_current_request()
    return getattr(request, "client_ip", None) if request is not None else None


def clear_current_request():
    if hasattr(_state, "request"):
        del _state.request
