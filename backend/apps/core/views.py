"""فحص صحة النظام: يُستخدم من docker healthcheck و nginx والمراقبة."""
from django.db import connection
from django.http import JsonResponse
from django.utils import timezone


def health(request):
    db_ok = True
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
    except Exception:  # noqa: BLE001
        db_ok = False
    return JsonResponse(
        {"status": "ok" if db_ok else "degraded", "database": db_ok, "time": timezone.now().isoformat()},
        status=200 if db_ok else 503,
    )


def spa_index(request, *args, **kwargs):
    """يعيد frontend/dist/index.html لأي مسار للواجهة (React Router) — يُفعَّل في إعدادات ويندوز."""
    from django.conf import settings
    from django.http import HttpResponse, HttpResponseNotFound

    index = getattr(settings, "FRONTEND_DIST", None)
    index = index / "index.html" if index else None
    if not index or not index.exists():
        return HttpResponseNotFound("الواجهة غير مبنية: frontend/dist/index.html غير موجود")
    resp = HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")
    resp["Cache-Control"] = "no-cache"
    return resp
