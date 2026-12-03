"""إعدادات مشتركة للاختبارات."""
import pytest
from rest_framework.test import APIClient


@pytest.fixture(autouse=True)
def _test_settings(settings):
    # تعطيل حدود الطلبات وتشغيل Celery متزامناً أثناء الاختبار
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": ()}
    settings.CELERY_TASK_ALWAYS_EAGER = True
    from config.celery import app
    app.conf.task_always_eager = True
    app.conf.task_eager_propagates = True
    from rest_framework.settings import api_settings
    api_settings.reload()
    yield
    api_settings.reload()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_user(db, django_user_model):
    return django_user_model.objects.create_user(username="admin_t", password="Pass@12345", role="super_admin",
                                                 is_staff=True)


@pytest.fixture
def auth_client(api_client, admin_user):
    api_client.force_authenticate(admin_user)
    return api_client


@pytest.fixture
def org(db):
    from apps.employees.models import Branch, Department
    b1 = Branch.objects.create(name_ar="الفرع الرئيسي", code="BR1")
    b2 = Branch.objects.create(name_ar="فرع الإسكندرية", code="BR2")
    d1 = Department.objects.create(name_ar="المبيعات", code="D1", branch=b1)
    d2 = Department.objects.create(name_ar="الحسابات", code="D2", branch=b1)
    d3 = Department.objects.create(name_ar="المخازن", code="D3", branch=b2)
    return {"b1": b1, "b2": b2, "d1": d1, "d2": d2, "d3": d3}


@pytest.fixture
def employee(org):
    from apps.employees.models import Employee
    return Employee.objects.create(name_ar="أحمد علي", branch=org["b1"], department=org["d1"], device_user_id=101)
