"""
Run the TARABUT TECH attendance server on Windows without Docker (Waitress instead of Gunicorn/Nginx).

- Loads ../.env.windows (created by setup.ps1)
- Serves the API + the prebuilt React frontend (frontend/dist) on 0.0.0.0:PORT (default 8000)
- Built-in light scheduler replaces Celery Beat: device sync every 5 min,
  daily attendance processing 01:30, daily absence report 08:00 (same times as Celery Beat;
  they run only if the PC is on at that time).
Console messages are English on purpose (Windows console encoding).
"""
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
os.chdir(BASE)
sys.path.insert(0, str(BASE))

env_file = ROOT / ".env.windows"
if env_file.exists():
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.windows")

import django  # noqa: E402

django.setup()

from django.core.wsgi import get_wsgi_application  # noqa: E402
from django.db import connection  # noqa: E402
from django.db.backends.signals import connection_created  # noqa: E402


def _sqlite_pragmas(sender, connection, **kwargs):
    """WAL lets the web pages keep reading while a long ZK import is writing."""
    if connection.vendor == "sqlite":
        with connection.cursor() as c:
            c.execute("PRAGMA journal_mode=WAL;")
            c.execute("PRAGMA synchronous=NORMAL;")


connection_created.connect(_sqlite_pragmas)


def _run_safe(name, func):
    try:
        func()
    except Exception as exc:  # noqa: BLE001
        print(f"[scheduler] {name} failed: {exc}", flush=True)
    finally:
        connection.close()


def _scheduler():
    from apps.devices.tasks import process_daily_attendance, sync_all_devices
    try:
        from apps.notifications.tasks import send_daily_absence_report
    except Exception:  # noqa: BLE001
        send_daily_absence_report = None
    from apps.leaves.tasks import freeze_daily_policies
    from apps.permits.tasks import auto_approve_due
    from apps.portal.backup import daily_backup_if_due
    interval = int(os.environ.get("DEVICE_SYNC_MINUTES", "5")) * 60
    last_sync, last_freeze, done = 0.0, 0.0, set()
    time.sleep(30)  # let the server start first
    while True:
        now = datetime.now()
        if os.environ.get("DISABLE_DEVICE_SYNC", "").lower() != "true" and time.time() - last_sync >= interval:
            last_sync = time.time()
            _run_safe("device sync", sync_all_devices)
        day = now.date().isoformat()
        if time.time() - last_freeze >= 600:  # daily policy snapshot (time set in settings screen; idempotent)
            last_freeze = time.time()
            _run_safe("daily policy freeze", freeze_daily_policies)
            _run_safe("permissions auto-approve", auto_approve_due)
        if (1, 30) <= (now.hour, now.minute) < (2, 30) and ("att", day) not in done:
            done.add(("att", day))
            _run_safe("daily attendance", process_daily_attendance)
        if send_daily_absence_report and (8, 0) <= (now.hour, now.minute) < (9, 0) and ("abs", day) not in done:
            done.add(("abs", day))
            _run_safe("absence report", send_daily_absence_report)
        if now.hour >= 3 and ("backup", day) not in done:  # daily backup into backups/ (idempotent per day)
            done.add(("backup", day))
            _run_safe("daily backup", daily_backup_if_due)
        time.sleep(30)


def main():
    from waitress import serve

    port = int(os.environ.get("PORT", "8000"))
    if os.environ.get("DISABLE_SCHEDULER", "").lower() != "true":
        threading.Thread(target=_scheduler, daemon=True, name="scheduler").start()
    print("=" * 60)
    print(" TARABUT TECH Attendance System is running")
    print(f" Open:  http://localhost:{port}/")
    print(f" From other PCs:  http://<this-PC-IP>:{port}/")
    print(" Close this window (or run stop.bat) to stop the server.")
    print("=" * 60, flush=True)
    serve(get_wsgi_application(), host=os.environ.get("HOST", "0.0.0.0"), port=port, threads=8,
          max_request_body_size=1024 * 1024 * 1024 + 10 * 1024 * 1024, channel_timeout=600)


if __name__ == "__main__":
    main()
