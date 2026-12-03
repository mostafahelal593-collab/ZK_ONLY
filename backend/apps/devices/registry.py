"""سجل المحولات - يربط نوع البروتوكول بالمحول المناسب"""
from .adapters.base import BaseZKAdapter
from .adapters.mock_adapter import MockZKAdapter
from .adapters.tcp_adapter import TCPZKAdapter

ADAPTER_REGISTRY = {
    "tcp_ip": TCPZKAdapter,
    "mock": MockZKAdapter,
    # "adms": ADMSAdapter,  # لاحقاً
    # "push": PushAdapter,  # لاحقاً
}


def get_adapter(device) -> BaseZKAdapter:
    cls = ADAPTER_REGISTRY.get(device.protocol)
    if not cls:
        raise ValueError(f"لا يوجد محول لبروتوكول: {device.protocol}")
    return cls({"ip_address": device.ip_address, "port": device.port, "password": device.password,
                "timeout_seconds": device.timeout_seconds})
