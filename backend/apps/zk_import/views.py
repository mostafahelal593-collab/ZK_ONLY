import logging
import os
import threading

from django.conf import settings
from django.db import connection

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import RolePermission

from . import mdb_reader
from .models import ImportJob
from .serializers import ImportJobSerializer, StartSerializer, UploadSerializer
from .services import _audit, run_import, run_preview

logger = logging.getLogger("apps.zk_import")


def _run_import_thread(job_id: int) -> None:
    try:
        run_import(job_id)
    except Exception:  # noqa: BLE001  (run_import يسجل الخطأ في المهمة نفسها)
        logger.exception("فشل الاستيراد في الخيط الخلفي للمهمة %s", job_id)
    finally:
        connection.close()


class CanImportZK(RolePermission):
    allowed_roles = ("hr_manager", "it_admin")


class ImportJobViewSet(viewsets.ReadOnlyModelViewSet):
    """استيراد قاعدة بيانات ZK: upload ← preview ← start ← (status عبر retrieve)."""
    serializer_class = ImportJobSerializer
    permission_classes = [IsAuthenticated, CanImportZK]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    queryset = ImportJob.objects.select_related("created_by")
    filterset_fields = ["status"]

    @action(detail=False, methods=["post"])
    def upload(self, request):
        s = UploadSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        f = s.validated_data["file"]
        job = ImportJob.objects.create(file=f, original_name=os.path.basename(f.name)[:255], file_size=f.size,
                                       created_by=request.user)
        _audit(job, "ZK_IMPORT_UPLOAD", f"رفع ملف قاعدة بيانات ZK: {job.original_name}", {"size": f.size})
        if str(request.query_params.get("preview", "true")).lower() != "false":
            run_preview(job)
        return Response(ImportJobSerializer(job).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get", "post"])
    def preview(self, request, pk=None):
        """GET: يعيد المعاينة المحفوظة (ويُنشئها إن لم توجد). POST: يعيد قراءة الملف."""
        job = self.get_object()
        if request.method == "POST" or not job.preview:
            job = run_preview(job)
        return Response(ImportJobSerializer(job).data)

    @action(detail=True, methods=["get"], url_path="status")
    def job_status(self, request, pk=None):
        """حالة مختصرة لاستطلاع التقدم كل ثانيتين."""
        job = self.get_object()
        return Response({"id": job.pk, "status": job.status, "status_display": job.get_status_display(),
                         "progress": job.progress, "current_step": job.current_step, "counters": job.counters,
                         "errors": job.errors[:50], "error_count": len(job.errors),
                         "started_at": job.started_at, "finished_at": job.finished_at,
                         "duration_seconds": job.duration_seconds})

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        job = self.get_object()
        if job.status == ImportJob.Status.RUNNING:
            return Response({"detail": "عملية الاستيراد قيد التشغيل بالفعل"}, status=409)
        if job.status in (ImportJob.Status.PENDING, ImportJob.Status.PREVIEWING):
            run_preview(job)
            if job.status == ImportJob.Status.FAILED:
                return Response(ImportJobSerializer(job).data, status=400)
        s = StartSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        job.options = s.to_options()
        job.status, job.progress, job.current_step = ImportJob.Status.RUNNING, 0, "في قائمة الانتظار"
        job.save(update_fields=["options", "status", "progress", "current_step", "updated_at"])
        sync = str(request.query_params.get("sync", "")).lower() == "true"
        if not sync and getattr(settings, "ZK_IMPORT_RUN_IN_THREAD", False):
            # ويندوز (بدون Celery/Redis): الاستيراد في خيط خلفي والواجهة تتابع التقدم عبر status
            threading.Thread(target=_run_import_thread, args=(job.pk,), daemon=True,
                             name=f"zk-import-{job.pk}").start()
            return Response(ImportJobSerializer(job).data, status=202)
        if not sync:
            try:
                from .tasks import run_zk_import
                job.task_id = run_zk_import.delay(job.pk).id or ""
                job.save(update_fields=["task_id", "updated_at"])
                job.refresh_from_db()
                return Response(ImportJobSerializer(job).data, status=202)
            except Exception as e:  # noqa: BLE001  (Redis/Celery غير متاح)
                logger.warning("Celery غير متاح، تشغيل الاستيراد متزامناً: %s", e)
        job = run_import(job.pk)
        return Response(ImportJobSerializer(job).data, status=200)

    @action(detail=False, methods=["get"])
    def tools(self, request):
        return Response(mdb_reader.tools_available())
