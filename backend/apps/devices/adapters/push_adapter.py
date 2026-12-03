"""
محول ZKTeco Push SDK (TCP/UDP Push).

هذه المحولات توفر الهيكل والواجهة. ADMS يعمل مباشرة عند ضبط إعدادات الجهاز لترسيل إلى
/api/devices/adms/push/. Push يحتاج تفعيل listener على السيرفر الإنتاجي.

الجهاز يرسل البصمات فور حدوثها عبر TCP push، والسيرفر يستمع على port 4370 (افتراضي ZKTeco).
الـ listener الفعلي (عملية خلفية دائمة) خارج نطاق هذا المحول؛ المحول يقرأ من buffer مؤقت
يُغذّى عبر PushAdapter.push_to_buffer() من الـ listener.
"""
import logging
import threading
from collections import defaultdict, deque
from datetime import datetime
from typing import List, Optional

from .base import BaseZKAdapter, RawAttendanceRecord

logger = logging.getLogger("devices.push_adapter")


class PushAdapter(BaseZKAdapter):
    ADAPTER_NAME = "push"
    adapter_type = "PUSH"
    SUPPORTED_PROTOCOLS = ["push"]
    DEFAULT_PORT = 4370

    # buffer مشترك على مستوى العملية: مفتاحه (ip, port)
    _buffers = defaultdict(lambda: deque(maxlen=10000))
    _lock = threading.Lock()

    def __init__(self, device_config: dict):
        super().__init__(device_config)
        self.port = device_config.get("port") or self.DEFAULT_PORT

    @property
    def _key(self):
        return (self.ip, self.port)

    def connect(self) -> bool:
        # الاستماع على المنفذ (نظري - يحتاج deployment حقيقي): هنا نجهّز الـ buffer فقط
        logger.info("Push adapter جاهز لاستقبال البيانات على المنفذ %s", self.port)
        self.is_connected = True
        return True

    def disconnect(self):
        self.is_connected = False
        return True

    def test_connection(self):
        return {"success": True, "mode": "push", "port": self.port, "buffered": len(self._buffers[self._key])}

    @classmethod
    def push_to_buffer(cls, ip, port, record: RawAttendanceRecord):
        """يستدعيه الـ listener عند وصول بصمة."""
        with cls._lock:
            cls._buffers[(ip, port or cls.DEFAULT_PORT)].append(record)

    def sync_records(self, since=None) -> List[RawAttendanceRecord]:
        # يقرأ من buffer مؤقت ويفرّغه
        with self._lock:
            buf = self._buffers[self._key]
            items = list(buf)
            buf.clear()
        if since:
            items = [r for r in items if r.timestamp >= since]
        return items

    def get_attendance_logs(self, start_date: Optional[datetime] = None) -> List[RawAttendanceRecord]:
        return self.sync_records(start_date)

    def get_device_info(self):
        return {"type": "PUSH", "mode": "push", "port": self.port}
