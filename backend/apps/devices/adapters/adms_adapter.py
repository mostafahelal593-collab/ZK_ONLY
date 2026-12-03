"""
محول ADMS (Automatic Data Master Server) لأجهزة ZKTeco.

هذه المحولات توفر الهيكل والواجهة. ADMS يعمل مباشرة عند ضبط إعدادات الجهاز لترسيل إلى
/api/devices/adms/push/. Push يحتاج تفعيل listener على السيرفر الإنتاجي.

الجهاز يرسل البصمات تلقائياً إلى السيرفر عبر HTTP POST:
    endpoint: /api/devices/adms/push/{device_id}/
السيرفر يستقبل ويحفظ ولا يتصل بالجهاز (انظر devices.views.ADMSPushView).
"""
from datetime import datetime
from typing import List, Optional

from django.utils import timezone

from .base import BaseZKAdapter, DeviceInfo, RawAttendanceRecord


class ADMSAdapter(BaseZKAdapter):
    ADAPTER_NAME = "adms"
    adapter_type = "ADMS"
    SUPPORTED_PROTOCOLS = ["adms"]

    def connect(self) -> bool:
        self.is_connected = True  # الجهاز يتصل بنا نحن
        return True

    def disconnect(self):
        self.is_connected = False
        return True

    def test_connection(self):
        return {"success": True, "mode": "push"}

    def sync_records(self, since=None) -> list:
        return []  # البيانات تأتي تلقائياً عبر ADMSPushView

    def get_attendance_logs(self, start_date: Optional[datetime] = None) -> List[RawAttendanceRecord]:
        return self.sync_records(start_date)

    def get_device_info(self):
        return {"type": "ADMS", "mode": "push"}

    # ===== تحليل حمولة ADMS =====
    @staticmethod
    def parse_payload(data) -> List[RawAttendanceRecord]:
        """
        يقبل صيغتين:
        1) JSON: {"records": [{"user_id": 5, "timestamp": "2026-12-03 09:01:00", "punch": 0}, ...]}
        2) نص ATTLOG (صيغة ZKTeco iclock): سطر لكل بصمة "PIN\\tYYYY-MM-DD HH:MM:SS\\tSTATUS\\t..."
        """
        records: List[RawAttendanceRecord] = []
        if isinstance(data, dict):
            for r in data.get("records", []):
                ts = datetime.fromisoformat(str(r["timestamp"]).replace("T", " "))
                records.append(RawAttendanceRecord(int(r["user_id"]), ts, int(r.get("punch", 255)),
                                                   {"source": "ADMS", **r}))
        elif isinstance(data, str):
            for line in data.strip().splitlines():
                parts = line.strip().split("\t")
                if len(parts) < 2:
                    continue
                ts = datetime.strptime(parts[1].strip(), "%Y-%m-%d %H:%M:%S")
                punch = int(parts[2]) if len(parts) > 2 and parts[2].strip().isdigit() else 255
                records.append(RawAttendanceRecord(int(parts[0]), ts, punch, {"source": "ADMS", "line": line}))
        for r in records:
            if timezone.is_naive(r.timestamp):
                r.timestamp = timezone.make_aware(r.timestamp)
        return records
