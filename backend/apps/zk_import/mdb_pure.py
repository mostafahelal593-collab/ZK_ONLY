"""قارئ MDB بلغة Python فقط (بدون mdbtools) — يُستخدم على ويندوز أو عند غياب mdbtools.

مبني على الحزمة access-parser مع إصلاحين مهمين:
1) تحليل الصف بمنطق mdbtools: الأعمدة المتغيرة حسب variable_column_number وطول null bitmap
   من الصف نفسه — الحزمة الأصلية تُزيح القيم بين الأعمدة (مثل sn و WorkCode) وتفقد قيماً.
2) القراءة متدفقة صفاً بصف (صفحة بصفحة) مع عزل كل صف، بدلاً من تحميل الجدول كاملاً،
   حتى لا يؤدي فشل صف واحد إلى إزاحة باقي الصفوف.
"""
import datetime as _dt
import logging
import struct
from typing import Dict, Iterator, List

logger = logging.getLogger("apps.zk_import")

try:  # الحزمة اختيارية على لينكس (mdbtools هو الأساس هناك)
    from access_parser import AccessParser
    from access_parser.access_parser import AccessTable
    from access_parser.parsing_primitives import parse_data_page_header
    AVAILABLE = True
except Exception:  # noqa: BLE001
    AVAILABLE = False

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


TYPE_BOOLEAN, TYPE_OLE, TYPE_MEMO = 1, 11, 12


def _parse_record(table, rec: bytes) -> Dict[str, object]:
    """تحليل صف بتنسيق Jet4 (Access 2000+) بنفس منطق mdbtools.

    - طول خريطة القيم الفارغة (null bitmap) يُحسب من عدد الأعمدة المخزن في الصف نفسه.
    - الأعمدة متغيرة الطول تُقرأ بفهرس variable_column_number في جدول الإزاحات.
    """
    from access_parser.utils import parse_type

    v = table.version
    hdr = 2 if v > 3 else 1
    row_cols = struct.unpack_from("<H" if v > 3 else "<B", rec)[0]
    nb = (row_cols + 7) // 8
    if nb >= len(rec):
        raise ValueError("null bitmap")
    bitmap = rec[-nb:]

    def not_null(cid):
        return cid < row_cols and bool(bitmap[cid // 8] & (1 << (cid % 8)))

    end = len(rec) - 1  # فهرس آخر بايت
    if v > 3:
        row_var = struct.unpack_from("<H", rec, end - nb - 1)[0]
        offs = [struct.unpack_from("<H", rec, end - nb - 3 - i * 2)[0] for i in range(row_var + 1)]
    else:  # Jet3 (نادر في برامج ZK) — دعم مبسط بدون جداول القفز
        row_var = rec[end - nb]
        offs = [rec[end - nb - 1 - i] for i in range(row_var + 1)]

    out: Dict[str, object] = {}
    for _, col in table.columns.items():
        name, cid, ctype = col.col_name_str, col.column_id, col.type
        if ctype == TYPE_BOOLEAN:
            out[name] = not_null(cid)
            continue
        if not not_null(cid):
            out[name] = None
            continue
        if col.column_flags.fixed_length:
            start = hdr + col.fixed_offset
            out[name] = parse_type(ctype, rec[start:], version=v, props=col.extra_props or None)
            continue
        j = col.variable_column_number
        if j >= row_var:
            out[name] = None
            continue
        a, b = offs[j], offs[j + 1]
        data = rec[a:b]
        if not data:
            out[name] = ""
        elif ctype in (TYPE_MEMO, TYPE_OLE):
            try:
                out[name] = table._parse_memo(data, return_raw=(ctype == TYPE_OLE))
            except Exception:  # noqa: BLE001
                out[name] = None
        else:
            out[name] = parse_type(ctype, data, len(data), version=v)
    return out


def _iter_records(table: "AccessTable") -> Iterator[bytes]:
    for page in table.table.linked_pages or []:
        hdr = parse_data_page_header(page, version=table.version)
        last_offset = None
        for rec_offset in hdr.record_offsets:
            if rec_offset & 0x8000:  # صف محذوف
                last_offset = rec_offset & 0xFFF
                continue
            if rec_offset & 0x4000:  # صف في صفحة فائضة
                ptr = rec_offset & 0xFFF
                last_offset = ptr
                rec = table._get_overflow_record(struct.unpack("<I", page[ptr:ptr + 4])[0])
                if rec:
                    yield rec
                continue
            rec = page[rec_offset:] if not last_offset else page[rec_offset:last_offset]
            last_offset = rec_offset
            if rec:
                yield rec


def _to_text(value, binary: bool) -> str:
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex().upper() if binary else ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, _dt.datetime):
        return value.strftime(DATETIME_FORMAT)
    if isinstance(value, str) and value.startswith("(Invalid"):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


class PureMDB:
    """واجهة مبسطة: list_tables / columns / iter_rows / count_rows."""

    _cache: Dict[str, "PureMDB"] = {}

    def __init__(self, path: str):
        if not AVAILABLE:
            raise RuntimeError("access-parser غير مثبتة")
        self.path = path
        self.db = AccessParser(path)

    @classmethod
    def open(cls, path: str) -> "PureMDB":
        inst = cls._cache.get(path)
        if inst is None:
            cls._cache.clear()  # ملف واحد في الذاكرة في أي وقت
            inst = cls._cache[path] = cls(path)
        return inst

    def list_tables(self) -> List[str]:
        return [t for t in self.db.catalog.keys() if not t.startswith("MSys") and not t.startswith("~")]

    def _table(self, name: str):
        real = next((t for t in self.db.catalog if t.lower() == name.lower()), None)
        if real is None:
            raise KeyError(name)
        return self.db.get_table(real)

    def columns(self, name: str) -> List[str]:
        t = self._table(name)
        return [c.col_name_str for _, c in sorted(t.columns.items())]

    def iter_rows(self, name: str, binary: bool = False) -> Iterator[Dict[str, str]]:
        t = self._table(name)
        cols = [c.col_name_str for _, c in sorted(t.columns.items())]
        bad = 0
        for rec in _iter_records(t):
            try:
                p = _parse_record(t, rec)
            except Exception:  # noqa: BLE001
                bad += 1
                continue
            yield {c: _to_text(p.get(c), binary) for c in cols}
        if bad:
            logger.warning("access-parser: تعذر قراءة %s صفاً من الجدول %s", bad, name)

    def count_rows(self, name: str) -> int:
        """عدد الصفوف غير المحذوفة (بدون تحليل محتواها)."""
        return sum(1 for _ in _iter_records(self._table(name)))
