"""معالج استثناءات موحّد يعيد استجابات خطأ بصيغة ثابتة."""
import logging

from rest_framework.views import exception_handler

logger = logging.getLogger("apps.core")


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("خطأ غير متوقع: %s", exc)
        return None

    data = response.data
    if isinstance(data, dict) and "detail" in data:
        message = str(data["detail"])
        errors = {k: v for k, v in data.items() if k != "detail"} or None
    else:
        message = "البيانات المُدخلة غير صالحة"
        errors = data

    response.data = {
        "success": False,
        "status_code": response.status_code,
        "message": message,
        "errors": errors,
    }
    return response
