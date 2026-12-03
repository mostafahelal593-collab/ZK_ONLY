"""اختبارات المصادقة عبر JWT."""
import pytest

LOGIN = "/api/auth/login/"
REFRESH = "/api/auth/refresh/"
LOGOUT = "/api/auth/logout/"


@pytest.fixture
def user(db, django_user_model):
    return django_user_model.objects.create_user(username="hr1", password="Secret@123", role="hr_manager")


def _login(client, password="Secret@123"):
    return client.post(LOGIN, {"username": "hr1", "password": password}, format="json")


def test_login_success(api_client, user):
    r = _login(api_client)
    assert r.status_code == 200, r.content
    assert "access" in r.data and "refresh" in r.data


def test_login_wrong_password(api_client, user):
    r = _login(api_client, "wrong")
    assert r.status_code == 401


def test_token_refresh(api_client, user):
    tokens = _login(api_client).data
    r = api_client.post(REFRESH, {"refresh": tokens["refresh"]}, format="json")
    assert r.status_code == 200, r.content
    assert "access" in r.data


def test_logout_invalidates_token(api_client, user):
    tokens = _login(api_client).data
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    r = api_client.post(LOGOUT, {"refresh": tokens["refresh"]}, format="json")
    assert r.status_code == 205, r.content
    api_client.credentials()
    r = api_client.post(REFRESH, {"refresh": tokens["refresh"]}, format="json")
    assert r.status_code == 401
