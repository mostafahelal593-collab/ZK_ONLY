"""واجهة المحول الأساسي لأجهزة ZKTeco"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional


@dataclass
class RawAttendanceRecord:
    """سجل بصمة خام من الجهاز"""
    device_user_id: int
    timestamp: datetime
    punch_type: int  # 0=check_in, 1=check_out, 255=unknown
    raw_data: dict
    device_record_id: str = ""
    error: str = ""  # لو غير فارغ: السجل تالف ويُحفظ كسجل فاشل بالسبب


@dataclass
class DeviceUser:
    """مستخدم مسجل على الجهاز"""
    device_user_id: int
    name: str
    privilege: int = 0
    card: str = ""


@dataclass
class DeviceInfo:
    serial_number: str
    platform: str
    firmware_version: str
    mac_address: str
    user_count: int
    fingerprint_count: int


class BaseZKAdapter(ABC):
    """المحول الأساسي - جميع المحولات يجب أن ترث منه"""
    ADAPTER_NAME = "base"
    SUPPORTED_PROTOCOLS: list = []
    IS_SIMULATION = False

    def __init__(self, device_config: dict):
        self.ip = device_config.get("ip_address")
        self.port = device_config.get("port") or 4370
        pwd = device_config.get("password") or 0
        try:
            self.password = int(pwd)
        except (TypeError, ValueError):
            self.password = 0
        self.timeout = device_config.get("timeout_seconds") or 30
        self.is_connected = False

    @abstractmethod
    def connect(self) -> bool: ...

    @abstractmethod
    def disconnect(self): ...

    @abstractmethod
    def get_attendance_logs(self, start_date: Optional[datetime] = None) -> List[RawAttendanceRecord]: ...

    @abstractmethod
    def get_device_info(self) -> Optional[DeviceInfo]: ...

    @abstractmethod
    def test_connection(self) -> bool: ...

    def get_users(self) -> List[DeviceUser]:
        """قائمة المستخدمين المسجلين على الجهاز (تُعاد قائمة فارغة إن لم يدعمها المحول)."""
        return []

    def clear_logs(self) -> bool:
        return False

    def sync_clock(self) -> Optional[float]:
        """ضبط ساعة الجهاز على ساعة السيرفر. يُرجع فرق الساعة (ثانية) قبل الضبط أو None إن لم يدعمها المحول."""
        return None

    def __enter__(self):
        if not self.connect():
            raise ConnectionError(f"فشل الاتصال بالجهاز {self.ip}:{self.port}")
        return self

    def __exit__(self, *args):
        self.disconnect()
