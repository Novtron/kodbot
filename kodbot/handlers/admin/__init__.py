"""
پنل مدیریت.

ابزارهای مشترک هندلرهای مدیر:
- parse_int_input: ورودی عددی امن (ارقام فارسی/عربی، جداکننده‌ی هزارگان، بازه‌ی مجاز).
- cancel_markup: دکمه‌ی «انصراف» مشترک جریان‌های ورودی (cancel_flow؛ state را روتر پاک می‌کند).
- audit_admin_action: ردپای اقدامات حساس مدیر در لاگ (هرگز راز/توکن در detail نگذارید).
"""

import re
from typing import Optional

from kodbot.bale.keyboards import inline_keyboard
from kodbot.core.logger import log
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_INT_RE = re.compile(r"[0-9]{1,15}")


def parse_int_input(text, min_value: int = 0, max_value: int = 10 ** 9) -> Optional[int]:
    """عدد صحیح ورودی مدیر یا None. str.isdigit کافی نیست ('²' را می‌پذیرد ولی int() خطا می‌دهد)."""
    s = str(text or "").strip().translate(_DIGITS).replace(",", "").replace("٬", "")
    if not _INT_RE.fullmatch(s):
        return None
    value = int(s)
    return value if min_value <= value <= max_value else None


def cancel_markup(label: str = "❌ انصراف"):
    return inline_keyboard([[(label, CANCEL_FLOW_CALLBACK)]])


def audit_admin_action(admin_id: int, action: str, target=None, detail: str = "") -> None:
    log.info(f"AUDIT admin={admin_id} action={action} target={target!r} {detail}".rstrip())
