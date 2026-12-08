"""
لینک دعوت، ثبت دعوت و فعال‌سازی کاربر.
"""

from kodbot.bale.client import send_message
from kodbot.config import settings
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.services.points import _credit

INVITE_POINTS = 5
_MAX_SQLITE_INT = 2 ** 63 - 1


def get_invite_link(user_id: int) -> str:
    return f"{settings.INVITE_BASE}{user_id}"


def process_invite(new_user_id: int, inviter_id: int) -> bool:
    """ثبت دعوت برای کاربری که تازه ساخته شده (فراخوان باید جدید بودن را تضمین کند).

    فقط اگر دعوت‌کننده در users وجود دارد و مسدود نیست و دعوت‌شونده هنوز invited_by ندارد.
    ثبت invited_by، افزایش invite_count و امتیاز در یک تراکنش؛ ارسال پیام فعال‌سازی بیرون از آن
    (کندی بله نباید ثبت دعوت‌های دیگر را معطل کند). خروجی: True اگر دعوت ثبت شد.
    """
    if inviter_id == new_user_id or not 0 < inviter_id <= _MAX_SQLITE_INT:
        return False
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        inviter = conn.execute(
            "SELECT is_blocked FROM users WHERE user_id=?", (inviter_id,)
        ).fetchone()
        if not inviter or inviter["is_blocked"]:
            return False
        cur = conn.execute(
            "UPDATE users SET invited_by=? WHERE user_id=? AND (invited_by IS NULL OR invited_by=0)",
            (inviter_id, new_user_id)
        )
        if cur.rowcount != 1:
            return False
        conn.execute(
            "UPDATE users SET invite_count = invite_count + 1 WHERE user_id=?",
            (inviter_id,)
        )
        _credit(conn, inviter_id, INVITE_POINTS)
        inviter = conn.execute(
            "SELECT invite_count, is_active, channel_joined FROM users WHERE user_id=?", (inviter_id,)
        ).fetchone()
        should_activate = (
            inviter["invite_count"] >= settings.REQUIRED_INVITES
            and not inviter["is_active"] and inviter["channel_joined"]
        )

    log.info(f"دعوت ثبت شد: {new_user_id} توسط {inviter_id} (+{INVITE_POINTS} امتیاز)")
    if should_activate:
        activate_user(inviter_id)
    return True


def activate_user(user_id: int):
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET is_active=1 WHERE user_id=?",
            (user_id,)
        )
    send_message(user_id, "🎉 *تبریک!* ربات برای شما فعال شد!\nاکنون می‌توانید از تمام امکانات استفاده کنید.")
