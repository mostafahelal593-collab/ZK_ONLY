"""B10: نسخ احتياطي (SQLite كامل بأمان أثناء التشغيل + media/) في ZIP بتاريخ ووقت."""
import logging
import os
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)


def backup_dir() -> Path:
    d = Path(getattr(settings, "BACKUP_DIR", "") or (Path(settings.BASE_DIR).parent / "backups"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _db_path():
    db = settings.DATABASES["default"]
    if "sqlite" not in db["ENGINE"]:
        return None
    return Path(str(db["NAME"]))


def create_backup(label: str = "manual") -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir() / f"tarabut_backup_{label}_{stamp}.zip"
    db = _db_path()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        if db and db.exists():
            # sqlite backup API: نسخة متسقة حتى مع WAL والكتابة المتزامنة
            fd, tmp = tempfile.mkstemp(suffix=".db", dir=str(backup_dir()))
            os.close(fd)
            try:
                src, dst = sqlite3.connect(str(db)), sqlite3.connect(tmp)
                with dst:
                    src.backup(dst)
                src.close()
                dst.close()
                z.write(tmp, f"database/{db.name}")
            finally:
                os.remove(tmp)
        else:
            z.writestr("database/README.txt", "Database is not SQLite - use the DB server backup tools (pg_dump).")
        media = Path(settings.MEDIA_ROOT)
        if media.exists():
            for f in media.rglob("*"):
                if f.is_file() and "tmp_uploads" not in f.parts:
                    z.write(f, f"media/{f.relative_to(media).as_posix()}")
        z.writestr("backup_info.txt", f"TARABUT TECH backup\ncreated: {datetime.now().isoformat()}\nlabel: {label}\n")
    return target


def list_backups() -> list:
    out = []
    for f in sorted(backup_dir().glob("tarabut_backup_*.zip"), reverse=True):
        st = f.stat()
        out.append({"name": f.name, "size": st.st_size, "created": datetime.fromtimestamp(st.st_mtime).isoformat()})
    return out


def daily_backup_if_due(keep: int = 30) -> Path | None:
    """تُستدعى من مجدول run_windows.py — نسخة واحدة يومياً، والاحتفاظ بآخر `keep` نسخة يومية."""
    today = datetime.now().strftime("%Y%m%d")
    if any(backup_dir().glob(f"tarabut_backup_daily_{today}_*.zip")):
        return None
    p = create_backup("daily")
    daily = sorted(backup_dir().glob("tarabut_backup_daily_*.zip"))
    for old in daily[:-keep]:
        old.unlink(missing_ok=True)
    logger.info("Daily backup created: %s", p.name)
    return p
