"""
نشانگر مشترک مسیرهای دامنه و parse امن callback_data.

NOT_HANDLED یعنی «این مسیر مربوط به من نیست»: هر route_* دامنه اگر هیچ شاخه‌ای منطبق نشود
همین شیء را برمی‌گرداند و روتر سراغ دامنه‌ی بعدی می‌رود.

callback_data کاملاً در اختیار کاربر است؛ به‌جای int(data.split(":")[1]) از cb_int / cb_parts
استفاده کنید و برای None پاسخ «درخواست نامعتبر» بدهید.
"""

import re
from typing import List, Optional


NOT_HANDLED = object()

_UINT_RE = re.compile(r"[0-9]{1,18}")
_INT_RE = re.compile(r"-?[0-9]{1,18}")


def cb_parts(data: str, count: int, sep: str = ":") -> Optional[List[str]]:
    """data را حداکثر به count بخش تقسیم می‌کند (بخش آخر می‌تواند sep داشته باشد)؛
    اگر کمتر از count بخش باشد None. مثال: cb_parts("bot_env_show:5:KEY", 3) → ["bot_env_show", "5", "KEY"]."""
    if not isinstance(data, str) or count < 1:
        return None
    parts = data.split(sep, count - 1)
    return parts if len(parts) == count else None


def cb_int(data: str, index: int = 1, sep: str = ":", allow_negative: bool = False) -> Optional[int]:
    """عدد صحیح بخش index از callback_data؛ اگر بخش نباشد یا عدد دهدهی ساده نباشد None.
    مثال: cb_int("view_request:12") → 12؛ cb_int("view_request:x") → None."""
    if not isinstance(data, str) or index < 0:
        return None
    parts = data.split(sep)
    if index >= len(parts):
        return None
    token = parts[index]
    if not (_INT_RE if allow_negative else _UINT_RE).fullmatch(token):
        return None
    return int(token)
