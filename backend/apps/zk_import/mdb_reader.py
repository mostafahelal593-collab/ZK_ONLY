"""قارئ قواعد بيانات Microsoft Access (.mdb/.accdb) الخاصة ببرامج ZKTeco (Att2000 / ZKTime / ZK Access).

يعتمد على أدوات mdbtools (mdb-tables / mdb-export / mdb-count) عبر subprocess مع قراءة CSV متدفقة
(لا يُحمَّل الجدول كاملاً في الذاكرة)، وعلى unar لفك أرشيفات RAR (بما فيها RAR5).

على ويندوز (أو عند غياب mdbtools) يُستخدم قارئ Python خالص (mdb_pure / access-parser) بنفس الواجهة،
ولفك RAR يُجرَّب tar.exe المدمج في ويندوز 10/11 إن لم يوجد unar.
يمكن فرض القارئ عبر متغير البيئة ZK_MDB_BACKEND = auto | mdbtools | pure.
"""
import csv
import io
import logging
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Dict, Iterator, List, Optional

logger = logging.getLogger("apps.zk_import")

MDB_EXTENSIONS = (".mdb", ".accdb")
ARCHIVE_EXTENSIONS = (".zip", ".rar")
ALLOWED_EXTENSIONS = MDB_EXTENSIONS + ARCHIVE_EXTENSIONS
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"

csv.field_size_limit(1024 * 1024 * 1024)


class MDBError(Exception):
    """خطأ أثناء قراءة قاعدة البيانات أو فك الأرشيف."""


def _require(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise MDBError(f"الأداة '{tool}' غير مثبتة على الخادم (ثبّت الحزمة mdbtools / unar)")
    return path


def tools_available() -> Dict[str, bool]:
    from . import mdb_pure
    d = {t: bool(shutil.which(t)) for t in ("mdb-tables", "mdb-export", "mdb-count", "unar", "tar")}
    d["access-parser"] = mdb_pure.AVAILABLE
    d["backend"] = backend_name()
    return d


def backend_name() -> str:
    """القارئ المستخدم فعلياً: mdbtools أو pure."""
    from . import mdb_pure
    forced = os.environ.get("ZK_MDB_BACKEND", "auto").strip().lower()
    has_tools = all(shutil.which(t) for t in ("mdb-tables", "mdb-export"))
    if forced == "mdbtools":
        return "mdbtools"
    if forced == "pure" or not has_tools:
        if not mdb_pure.AVAILABLE:
            raise MDBError("لا يوجد قارئ لملفات MDB على الخادم: ثبّت الحزمة access-parser (أو أدوات mdbtools)")
        return "pure"
    return "mdbtools"


def _pure(mdb_path: str):
    from .mdb_pure import PureMDB
    try:
        return PureMDB.open(mdb_path)
    except Exception as e:  # noqa: BLE001
        raise MDBError(f"تعذر فتح قاعدة البيانات: {e}") from e


# ---------------------------------------------------------------------------
# فك الأرشيف
# ---------------------------------------------------------------------------
def _find_mdb(folder: Path) -> Optional[Path]:
    found = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in MDB_EXTENSIONS]
    # الأكبر حجماً أولاً (قاعدة البيانات الرئيسية عادةً)
    return max(found, key=lambda p: p.stat().st_size) if found else None


def _safe_zip_extract(zf: zipfile.ZipFile, dest: Path) -> None:
    root = dest.resolve()
    for member in zf.infolist():
        target = (dest / member.filename).resolve()
        if not str(target).startswith(str(root)):
            raise MDBError(f"مسار غير آمن داخل الأرشيف: {member.filename}")
    zf.extractall(dest)


def prepare_mdb(source_path: str, work_dir: str) -> str:
    """يعيد مسار ملف .mdb جاهزاً للقراءة. يفك .zip/.rar داخل work_dir عند الحاجة."""
    src = Path(source_path)
    if not src.exists():
        raise MDBError(f"الملف غير موجود: {src.name}")
    ext = src.suffix.lower()
    if ext in MDB_EXTENSIONS:
        return str(src)
    dest = Path(work_dir)
    dest.mkdir(parents=True, exist_ok=True)
    existing = _find_mdb(dest)
    if existing:  # فُكّ سابقاً (مثلاً في مرحلة المعاينة)
        return str(existing)
    if ext == ".zip":
        try:
            with zipfile.ZipFile(src) as zf:
                _safe_zip_extract(zf, dest)
        except zipfile.BadZipFile as e:
            raise MDBError(f"ملف ZIP تالف: {e}") from e
    elif ext == ".rar":
        unar, tar = shutil.which("unar"), shutil.which("tar")
        if unar:
            cmd = [unar, "-quiet", "-force-overwrite", "-no-directory", "-output-directory", str(dest), str(src)]
        elif tar and os.name == "nt":  # tar.exe (bsdtar) المدمج في ويندوز 10/11 يدعم RAR
            cmd = [tar, "-xf", str(src), "-C", str(dest)]
        else:
            raise MDBError("لا يمكن فك ملفات RAR على هذا الجهاز. من فضلك ارفع ملف att2000.mdb مباشرةً "
                           "أو اضغطه بصيغة ZIP ثم أعد المحاولة.")
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        if res.returncode != 0 or not _find_mdb(dest):
            raise MDBError("فشل فك أرشيف RAR. من فضلك ارفع ملف att2000.mdb مباشرةً أو بصيغة ZIP. "
                           f"التفاصيل: {(res.stderr or res.stdout or '').strip()[:200]}")
    else:
        raise MDBError(f"امتداد غير مدعوم: {ext}. المسموح: {', '.join(ALLOWED_EXTENSIONS)}")
    mdb = _find_mdb(dest)
    if not mdb:
        raise MDBError("لم يتم العثور على ملف .mdb داخل الأرشيف")
    return str(mdb)


# ---------------------------------------------------------------------------
# قراءة الجداول
# ---------------------------------------------------------------------------
def list_tables(mdb_path: str) -> List[str]:
    if backend_name() == "pure":
        return _pure(mdb_path).list_tables()
    res = subprocess.run([_require("mdb-tables"), "-1", mdb_path], capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise MDBError(f"تعذر قراءة الجداول: {res.stderr.strip()[:300]}")
    return [t.strip() for t in res.stdout.splitlines() if t.strip()]


def count_rows(mdb_path: str, table: str) -> int:
    if backend_name() == "pure":
        try:
            return _pure(mdb_path).count_rows(table)
        except KeyError as e:
            raise MDBError(f"الجدول غير موجود: {table}") from e
    res = subprocess.run([_require("mdb-count"), mdb_path, table], capture_output=True, text=True, timeout=300)
    try:
        return int(res.stdout.strip())
    except ValueError:
        return sum(1 for _ in iter_rows(mdb_path, table))


def table_columns(mdb_path: str, table: str) -> List[str]:
    if backend_name() == "pure":
        return _pure(mdb_path).columns(table)
    cmd = [_require("mdb-export"), "-b", "strip", mdb_path, table]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        header = proc.stdout.readline().decode("utf-8", "replace")
    finally:
        proc.kill()
        proc.wait()
    return next(csv.reader([header]), [])


def iter_rows(mdb_path: str, table: str, binary: bool = False) -> Iterator[Dict[str, str]]:
    """يقرأ جدولاً صفاً صفاً كقواميس نصية.

    binary=True: تُصدَّر الحقول الثنائية (BLOB) بصيغة hex (تُفك لاحقاً بـ hex_to_bytes)،
    وإلا تُحذف (strip) لتفادي بيانات ثنائية داخل CSV.
    """
    if backend_name() == "pure":
        try:
            yield from _pure(mdb_path).iter_rows(table, binary=binary)
        except KeyError as e:
            raise MDBError(f"الجدول غير موجود: {table}") from e
        return
    cmd = [_require("mdb-export"), "-b", "hex" if binary else "strip", "-T", DATETIME_FORMAT, "-D", DATE_FORMAT,
           mdb_path, table]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        reader = csv.DictReader(io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="replace", newline=""))
        for row in reader:
            yield {k: (v if v is not None else "") for k, v in row.items() if k is not None}
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        stderr = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        if proc.returncode not in (0, -9) and stderr:
            logger.warning("mdb-export %s: %s", table, stderr.strip()[:300])


def hex_to_bytes(value: str) -> bytes:
    value = (value or "").strip()
    if not value:
        return b""
    try:
        return bytes.fromhex(value)
    except ValueError:
        return value.encode("latin-1", "ignore")


def file_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0
