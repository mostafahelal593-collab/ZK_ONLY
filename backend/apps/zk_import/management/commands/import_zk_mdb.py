"""استيراد قاعدة بيانات ZK من سطر الأوامر.

مثال: python manage.py import_zk_mdb /path/att2000.rar --branch 1 --from 2025-01-01 --no-logs
"""
import json
import os
import time

from django.core.management.base import BaseCommand, CommandError

from apps.zk_import.mdb_reader import ALLOWED_EXTENSIONS
from apps.zk_import.models import ImportJob
from apps.zk_import.services import run_import, run_preview


class Command(BaseCommand):
    help = "استيراد قاعدة بيانات ZKTeco Att2000 / ZKTime (.mdb أو .rar/.zip) - قابل للتكرار دون تكرار البيانات"

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--branch", type=int, help="معرّف الفرع (افتراضي: الفرع الرئيسي)")
        parser.add_argument("--no-logs", action="store_true", help="عدم استيراد سجلات البصمة")
        parser.add_argument("--no-templates", action="store_true", help="عدم استيراد قوالب البصمات")
        parser.add_argument("--from", dest="date_from", help="استيراد السجلات من تاريخ YYYY-MM-DD")
        parser.add_argument("--to", dest="date_to", help="حتى تاريخ YYYY-MM-DD")
        parser.add_argument("--preview-only", action="store_true")

    def handle(self, *args, **o):
        path = os.path.abspath(o["path"])
        if not os.path.isfile(path):
            raise CommandError(f"الملف غير موجود: {path}")
        if os.path.splitext(path)[1].lower() not in ALLOWED_EXTENSIONS:
            raise CommandError(f"امتداد غير مدعوم. المسموح: {', '.join(ALLOWED_EXTENSIONS)}")
        job = ImportJob.objects.create(source_path=path, original_name=os.path.basename(path),
                                       file_size=os.path.getsize(path))
        t0 = time.monotonic()
        run_preview(job)
        self.stdout.write(f"المعاينة ({time.monotonic() - t0:.1f} ث): " + json.dumps(job.preview.get("summary"),
                                                                                  ensure_ascii=False))
        if job.status == ImportJob.Status.FAILED:
            raise CommandError(json.dumps(job.errors, ensure_ascii=False))
        if o["preview_only"]:
            return
        job.options = {"branch_id": o["branch"], "import_logs": not o["no_logs"],
                       "import_templates": not o["no_templates"], "date_from": o["date_from"], "date_to": o["date_to"]}
        job.save(update_fields=["options"])
        job = run_import(job.pk)
        self.stdout.write(json.dumps({"job": job.pk, "status": job.status, "duration_seconds": job.duration_seconds,
                                      "counters": job.counters, "errors_sample": job.errors[:10],
                                      "log": job.log}, ensure_ascii=False, indent=2))
        if job.status != ImportJob.Status.COMPLETED:
            raise CommandError("فشل الاستيراد")
