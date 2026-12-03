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
