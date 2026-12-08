"""
سیستم امتیاز کاربران.

مقدار امتیاز همیشه باید عدد صحیح مثبت باشد: مقدار صفر/منفی (مثلاً از callback_data دستکاری‌شده)
رد می‌شود تا «خرج کردن» منفی به افزایش امتیاز تبدیل نشود.
"""

from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.users import get_user


def _valid_amount(amount) -> bool:
    return isinstance(amount, int) and not isinstance(amount, bool) and amount > 0


def _credit(conn, user_id: int, amount: int) -> bool:
    """افزودن امتیاز داخل تراکنش فراخوان. False اگر مقدار نامعتبر یا کاربر نباشد."""
    if not _valid_amount(amount):
        return False
    cur = conn.execute("UPDATE users SET points = points + ? WHERE user_id=?", (amount, user_id))
    return cur.rowcount == 1


def _debit(conn, user_id: int, amount: int) -> bool:
    """کسر اتمی امتیاز داخل تراکنش فراخوان؛ فقط اگر موجودی کافی باشد."""
    if not _valid_amount(amount):
        return False
    cur = conn.execute(
        "UPDATE users SET points = points - ? WHERE user_id=? AND points >= ?",
        (amount, user_id, amount)
    )
    return cur.rowcount == 1


def add_points(user_id: int, amount: int, reason: str = "") -> bool:
    with get_db() as conn:
        ok = _credit(conn, user_id, amount)
    if ok:
        log.info(f"امتیاز {amount} به {user_id} داده شد: {reason}")
    else:
        log.warning(f"افزودن امتیاز رد شد (کاربر {user_id}، مقدار {amount!r}): {reason}")
    return ok


def get_points(user_id: int) -> int:
    u = get_user(user_id)
    return u["points"] if u else 0


def spend_points(user_id: int, amount: int) -> bool:
    with get_db() as conn:
        return _debit(conn, user_id, amount)
