"""⚠️ محول محاكاة - للاختبار والتطوير فقط - لا يتصل بأجهزة حقيقية ⚠️"""
import logging
import random
from datetime import datetime, timedelta
from typing import List, Optional

from django.utils import timezone

from .base import BaseZKAdapter, DeviceInfo, DeviceUser, RawAttendanceRecord

logger = logging.getLogger("devices.mock_adapter")


class MockZKAdapter(BaseZKAdapter):
    """⚠️ يولّد بيانات حضور اصطناعية. استخدم TCPZKAdapter مع الأجهزة الحقيقية."""
    ADAPTER_NAME = "mock"
    SUPPORTED_PROTOCOLS = ["mock"]
    IS_SIMULATION = True
    MOCK_USERS = [1, 2, 3, 4, 5, 10, 15, 20]

    def connect(self) -> bool:
        logger.warning("⚠️ MOCK: اتصال محاكاة - ليس جهازاً حقيقياً")
        self.is_connected = True
        return True

    def disconnect(self):
        self.is_connected = False

    def get_attendance_logs(self, start_date: Optional[datetime] = None) -> List[RawAttendanceRecord]:
        logger.warning("⚠️ MOCK: إرجاع بيانات حضور اصطناعية")
        base = timezone.localtime(start_date) if start_date else timezone.localtime() - timedelta(days=1)
        records = []
        for uid in self.MOCK_USERS:
            ci = base.replace(hour=random.randint(8, 9), minute=random.randint(0, 30), second=0, microsecond=0)
            co = ci + timedelta(hours=random.randint(7, 9))
            for ts, p in ((ci, 0), (co, 1)):
                records.append(RawAttendanceRecord(device_user_id=uid, timestamp=ts, punch_type=p,
                                                   raw_data={"source": "MOCK", "user_id": uid}))
        return records

    def get_users(self) -> List[DeviceUser]:
        logger.warning("⚠️ MOCK: إرجاع مستخدمين اصطناعيين")
        return [DeviceUser(device_user_id=u, name=f"MOCK User {u}") for u in self.MOCK_USERS]

    def get_device_info(self) -> DeviceInfo:
        return DeviceInfo("MOCK-001", "Mock Platform", "0.0.1-mock", "00:00:00:00:00:00",
                          len(self.MOCK_USERS), len(self.MOCK_USERS))

    def test_connection(self) -> bool:
        return True

    def sync_clock(self) -> Optional[float]:
        return 0.0
