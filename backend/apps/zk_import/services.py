"""منطق تشغيل عملية الاستيراد (مشترك بين مهمة Celery وأمر الإدارة وواجهة API)."""
import logging

from django.db import close_old_connections
from django.utils import timezone

from . import mdb_reader
from .importer import ZKImporter, build_preview
from .models import ImportJob

logger = logging.getLogger("apps.zk_import")


def _audit(job: ImportJob, action: str, description: str, data=None):
    try:
        from apps.accounts.models import AuditLog
        AuditLog.objects.create(user=job.created_by, action=action, model_name="zk_import", object_id=job.pk,
                                new_data=data, description=description)
    except Exception:  # noqa: BLE001
        logger.exception("تعذر تسجيل AuditLog لعملية الاستيراد %s", job.pk)


def ensure_mdb(job: ImportJob) -> str:
    if job.mdb_path and mdb_reader.file_size(job.mdb_path):
        return job.mdb_path
    job.mdb_path = mdb_reader.prepare_mdb(job.source_file_path, job.work_dir)
    job.save(update_fields=["mdb_path", "updated_at"])
    return job.mdb_path


def run_preview(job: ImportJob) -> ImportJob:
    job.status, job.current_step = ImportJob.Status.PREVIEWING, "قراءة الملف"
    job.save(update_fields=["status", "current_step", "updated_at"])
    try:
        mdb = ensure_mdb(job)
        job.preview = build_preview(mdb)
        job.status = ImportJob.Status.READY if job.preview.get("is_valid") else ImportJob.Status.FAILED
        if not job.preview.get("is_valid"):
            job.errors = [{"step": "preview", "message": "جداول مفقودة: " + ", ".join(job.preview["missing_tables"])}]
        job.current_step = ""
    except Exception as e:  # noqa: BLE001
        logger.exception("فشل معاينة ملف ZK %s", job.pk)
        job.status, job.errors = ImportJob.Status.FAILED, [{"step": "preview", "message": str(e)[:500]}]
    job.save()
    return job


def run_import(job_id: int) -> ImportJob:
    close_old_connections()
    job = ImportJob.objects.get(pk=job_id)
    job.status, job.started_at, job.finished_at = ImportJob.Status.RUNNING, timezone.now(), None
    job.progress, job.errors, job.counters, job.current_step = 0, [], {}, "بدء"
    job.save()
    _audit(job, "ZK_IMPORT_START", f"بدء استيراد قاعدة بيانات ZK: {job.original_name}", job.options)
    state = {"last": -1}

    def on_progress(pct, step, importer):
        if pct == state["last"] and pct not in (0, 100):
            return
        state["last"] = pct
        ImportJob.objects.filter(pk=job.pk).update(progress=pct, current_step=step[:100], counters=importer.counters,
                                                   updated_at=timezone.now())

    try:
        mdb = ensure_mdb(job)
        result = ZKImporter(mdb, job.options, progress_cb=on_progress, job_id=job.pk).run()
        job.refresh_from_db()
        job.counters, job.errors = result["counters"], result["errors"]
        job.log = [{"timings": result["timings"], "error_count": result["error_count"]}]
        job.status, job.progress, job.current_step = ImportJob.Status.COMPLETED, 100, "اكتمل"
    except Exception as e:  # noqa: BLE001
        logger.exception("فشل استيراد ملف ZK %s", job.pk)
        job.refresh_from_db()
        job.status, job.current_step = ImportJob.Status.FAILED, "فشل"
        job.errors = (job.errors or []) + [{"step": "import", "message": str(e)[:1000]}]
    job.finished_at = timezone.now()
    job.save()
    _audit(job, "ZK_IMPORT_" + job.status.upper(), f"انتهاء استيراد ZK ({job.status}) خلال {job.duration_seconds} ث",
           job.counters)
    return job
