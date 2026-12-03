"""اختبارات التقارير الـ 13 والتصدير."""
import pytest

from apps.reports.generators import REPORTS


def test_thirteen_reports_registered():
    assert len(REPORTS) == 13


@pytest.mark.django_db
@pytest.mark.parametrize("key", list(REPORTS))
def test_report_data_and_exports(auth_client, employee, key):
    params = {"employee": employee.id} if key == "employee_detail" else {}
    r = auth_client.get(f"/api/reports/{key}/", params)
    assert r.status_code == 200, r.content
    assert "rows" in r.data and "columns" in r.data
    for fmt, sig in (("excel", b"PK"), ("pdf", b"%PDF")):
        r = auth_client.get(f"/api/reports/{key}/export/", {**params, "format": fmt})
        assert r.status_code == 200, (fmt, r.content[:200])
        assert r.content[:4].startswith(sig)


@pytest.mark.django_db
def test_report_list(auth_client):
    r = auth_client.get("/api/reports/")
    assert r.status_code == 200 and len(r.data) == 13
