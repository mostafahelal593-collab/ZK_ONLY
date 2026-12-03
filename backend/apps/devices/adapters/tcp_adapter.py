"""محول TCP/IP لأجهزة ZKTeco عبر مكتبة pyzk (pip install pyzk)."""
import logging
from datetime import datetime
from typing import List, Optional

from .base import BaseZKAdapter, DeviceInfo, DeviceUser, RawAttendanceRecord

logger = logging.getLogger("devices.tcp_adapter")


class TCPZKAdapter(BaseZKAdapter):
    """يدعم معظم أجهزة ZKTeco الشبكية: ZK-F22, F18, X628, K14 ..."""
    ADAPTER_NAME = "tcp_ip"
    SUPPORTED_PROTOCOLS = ["tcp_ip"]

    def __init__(self, device_config: dict):
        super().__init__(device_config)
        self._conn = None

    def _get_zk_instance(self):
        try:
            from zk import ZK
        except ImportError:
            logger.error("مكتبة pyzk غير مثبّتة. شغّل: pip install pyzk")
            raise
        return ZK(self.ip, port=self.port, timeout=self.timeout, password=self.password, force_udp=False, ommit_ping=False)

    def connect(self) -> bool:
        try:
            self._conn = self._get_zk_instance().connect()
            if self._conn:
                self.is_connected = True
                self._conn.disable_device()
                logger.info("✅ اتصال ناجح بالجهاز %s:%s", self.ip, self.port)
                return True
        except Exception as e:  # noqa: BLE001
            logger.error("❌ فشل الاتصال بالجهاز %s:%s: %s", self.ip, self.port, e)
        self.is_connected = False
        return False

    def disconnect(self):
        try:
            if self._conn:
                self._conn.enable_device()
                self._conn.disconnect()
        except Exception as e:  # noqa: BLE001
            logger.warning("خطأ عند قطع الاتصال: %s", e)
        finally:
            self.is_connected, self._conn = False, None

    def get_attendance_logs(self, start_date: Optional[datetime] = None) -> List[RawAttendanceRecord]:
        if not self.is_connected or not self._conn:
            raise RuntimeError("الجهاز غير متصل")
        naive_start = start_date.replace(tzinfo=None) if start_date and start_date.tzinfo else start_date
        records = []
        for att in self._conn.get_attendance() or []:
            if naive_start and att.timestamp < naive_start:
                continue
            records.append(RawAttendanceRecord(
                device_user_id=int(att.user_id), timestamp=att.timestamp, punch_type=att.punch,
                raw_data={"user_id": att.user_id, "timestamp": att.timestamp.isoformat(), "punch": att.punch, "status": att.status}))
        logger.info("تم جلب %d سجل من الجهاز %s", len(records), self.ip)
        return records

    def get_users(self) -> List[DeviceUser]:
        if not self.is_connected or not self._conn:
            raise RuntimeError("الجهاز غير متصل")
        users = []
        for u in self._conn.get_users() or []:
            uid = str(getattr(u, "user_id", "") or "").strip()
            if not uid.isdigit():
                continue
            users.append(DeviceUser(device_user_id=int(uid), name=(getattr(u, "name", "") or "").strip(),
                                    privilege=int(getattr(u, "privilege", 0) or 0), card=str(getattr(u, "card", "") or "")))
        logger.info("تم جلب %d مستخدم من الجهاز %s", len(users), self.ip)
        return users

    def get_device_info(self) -> Optional[DeviceInfo]:
        if not self.is_connected or not self._conn:
            return None
        try:
            return DeviceInfo(serial_number=self._conn.get_serialnumber(), platform=self._conn.get_platform(),
                              firmware_version=self._conn.get_firmware_version(), mac_address=self._conn.get_mac(),
                              user_count=len(self._conn.get_users()), fingerprint_count=0)
        except Exception as e:  # noqa: BLE001
            logger.error("خطأ عند جلب معلومات الجهاز: %s", e)
            return None

    def test_connection(self) -> bool:
        try:
            conn = self._get_zk_instance().connect()
            if conn:
                conn.disconnect()
                return True
        except Exception:  # noqa: BLE001
            pass
        return False
