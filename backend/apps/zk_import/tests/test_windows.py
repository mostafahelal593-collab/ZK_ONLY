"""اختبارات مسار ويندوز: قارئ MDB بلغة Python واختيار القارئ وعرض الواجهة من Django."""
import os
from pathlib import Path

import pytest

from apps.zk_import import mdb_pure, mdb_reader

REAL_MDB = Path(os.environ.get("ZK_TEST_MDB", "/home/ubuntu/Uploads/att2000_extracted/att2000.mdb"))


def test_backend_forced_pure(monkeypatch):
    monkeypatch.setenv("ZK_MDB_BACKEND", "pure")
    assert mdb_reader.backend_name() == "pure"
    assert mdb_reader.tools_available()["access-parser"] is mdb_pure.AVAILABLE


def test_backend_falls_back_to_pure_without_mdbtools(monkeypatch):
    monkeypatch.setenv("ZK_MDB_BACKEND", "auto")
    monkeypatch.setattr(mdb_reader.shutil, "which", lambda name: None)
    assert mdb_reader.backend_name() == "pure"


def test_rar_without_tools_gives_clear_message(monkeypatch, tmp_path):
    p = tmp_path / "x.rar"
    p.write_bytes(b"Rar!\x1a\x07\x00")
    monkeypatch.setattr(mdb_reader.shutil, "which", lambda name: None)
    with pytest.raises(mdb_reader.MDBError, match="ZIP"):
        mdb_reader.prepare_mdb(str(p), str(tmp_path / "w"))


@pytest.mark.skipif(not REAL_MDB.exists() or not mdb_pure.AVAILABLE, reason="ملف att2000.mdb الحقيقي غير متاح")
def test_pure_reader_matches_mdbtools_on_real_file(monkeypatch):
    path = str(REAL_MDB)
    cols = {"DEPARTMENTS": ("DEPTID", "DEPTNAME", "SUPDEPTID"),
            "USERINFO": ("USERID", "Badgenumber", "Name", "Gender", "DEFAULTDEPTID", "CardNo")}
    results = {}
    for backend in ("mdbtools", "pure"):
        if backend == "mdbtools" and not mdb_reader.shutil.which("mdb-export"):
            pytest.skip("mdbtools غير مثبت")
        monkeypatch.setenv("ZK_MDB_BACKEND", backend)
        results[backend] = {
            t: sorted(tuple(r.get(c, "") for c in cs) for r in mdb_reader.iter_rows(path, t)) for t, cs in cols.items()
        }
        results[backend]["logs"] = [(r["USERID"], r["CHECKTIME"], r["sn"])
                                    for _, r in zip(range(2000), mdb_reader.iter_rows(path, "CHECKINOUT"))]
    assert results["pure"] == results["mdbtools"]
    assert len(results["pure"]["USERINFO"]) == 945


@pytest.mark.django_db
def test_spa_index_served(settings, tmp_path, client):
    from apps.core.views import spa_index
    (tmp_path / "index.html").write_text("<html>TARABUT</html>", encoding="utf-8")
    settings.FRONTEND_DIST = tmp_path
    resp = spa_index(None)
    assert resp.status_code == 200 and b"TARABUT" in resp.content
    settings.FRONTEND_DIST = tmp_path / "missing"
    assert spa_index(None).status_code == 404
