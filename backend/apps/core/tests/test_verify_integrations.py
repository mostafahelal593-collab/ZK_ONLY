from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command

from apps.devices.models import ZKDevice


def _run(**kw):
    out = StringIO()
    with mock.patch("redis.Redis.from_url") as r:
        r.return_value.ping.return_value = True
        try:
            call_command("verify_integrations", stdout=out, **kw)
            code = 0
        except SystemExit as e:
            code = e.code
    return out.getvalue(), code


@pytest.mark.django_db
def test_weak_settings_fail_and_whatsapp_unconfigured(settings):
    settings.SECRET_KEY = "insecure-dev-key-change-me"
    settings.DEBUG = True
    settings.WHATSAPP_API_TOKEN = ""
    out, code = _run(skip_devices=True)
    assert code == 1
    assert "[FAIL] SECRET_KEY" in out and "[FAIL] DEBUG" in out
    assert "[WARN] WhatsApp" in out


@pytest.mark.django_db
def test_whatsapp_ok_and_devices(settings):
    settings.SECRET_KEY = "x" * 60
    settings.DEBUG = False
    settings.WHATSAPP_API_TOKEN = "tok"
    settings.WHATSAPP_PHONE_NUMBER_ID = "123"
    ZKDevice.objects.create(name="Sim", serial_number="SIM-1", protocol="mock")
    ZKDevice.objects.create(name="Gate", serial_number="TCP-1", protocol="tcp_ip", ip_address="10.0.0.5")
    resp = mock.Mock(status_code=200, headers={"content-type": "application/json"})
    resp.json.return_value = {"verified_name": "Misrscan", "display_phone_number": "+20 100"}
    with mock.patch("requests.get", return_value=resp), \
         mock.patch("apps.devices.registry.get_adapter") as ga:
        ga.return_value.test_connection.return_value = False
        out, code = _run()
    assert "[OK] WhatsApp" in out and "Misrscan" in out
    assert "[WARN] Sim" in out
    assert "[FAIL] Gate" in out and code == 1
