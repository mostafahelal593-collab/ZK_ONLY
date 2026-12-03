from celery import shared_task


@shared_task(bind=True, time_limit=6 * 3600, soft_time_limit=6 * 3600 - 60)
def run_zk_import(self, job_id: int):
    from .services import run_import
    job = run_import(job_id)
    return {"job": job.pk, "status": job.status}
