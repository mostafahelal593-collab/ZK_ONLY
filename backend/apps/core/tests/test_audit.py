"""اختبار سجل المراجعة."""
import pytest

from apps.accounts.models import AuditLog


@pytest.mark.django_db
def test_audit_log_created_on_save(auth_client, employee, admin_user):
    before = AuditLog.objects.count()
    r = auth_client.patch(f"/api/employees/{employee.id}/", {"phone": "01000000000"}, format="json")
    assert r.status_code == 200, r.content
    log = AuditLog.objects.order_by("-id").first()
    assert AuditLog.objects.count() == before + 1
    assert log.action == "PATCH" and log.model_name == "employees"
    assert log.object_id == employee.id and log.user == admin_user
    assert log.new_data["phone"] == "01000000000"


@pytest.mark.django_db
def test_health_endpoint_public(api_client):
    r = api_client.get("/api/health/")
    assert r.status_code == 200
    assert r.json()["database"] is True
