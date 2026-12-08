"""
هندلر /start.
"""

from datetime import datetime, timedelta
from typing import Optional

from kodbot.access.admins import is_admin, sync_admin_globals
from kodbot.access.membership import check_activation
from kodbot.bale.client import send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.config import settings
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.users import get_user, upsert_user
from kodbot.services.invites import get_invite_link, process_invite
from kodbot.ui.menus import main_menu, send_membership_prompt

# فقط وقتی فراخوان جدید بودن کاربر را اعلام نکرده (is_new_user=None) استفاده می‌شود.
_NEW_USER_WINDOW = timedelta(minutes=2)


def _joined_recently(user: Optional[dict]) -> bool:
    if not user or user.get("invited_by") or not user.get("joined_at"):
        return False
    try:
        joined = datetime.fromisoformat(user["joined_at"])
    except (TypeError, ValueError):
        return False
    return datetime.now() - joined <= _NEW_USER_WINDOW


def handle_start(message: dict, payload: str = "", is_new_user: Optional[bool] = None):
    """/start [payload]. دعوت (payload عددی) فقط برای کاربری ثبت می‌شود که با همین /start ساخته شده.

    is_new_user را router از خروجی upsert_user می‌دهد؛ اگر None باشد (فراخوان قدیمی) از joined_at
    اخیر کاربر استفاده می‌شود.
    """
    user_id = message["from"]["id"]
    username = message["from"].get("username", "")
    full_name = f"{message['from'].get('first_name','')} {message['from'].get('last_name','')}".strip()
    chat_id = message["chat"]["id"]
    created = upsert_user(user_id, username, full_name)
    if is_new_user is None:
        is_new_user = created or _joined_recently(get_user(user_id))

    # isdecimal (نه isdigit): ارقامی مثل «²» در isdigit درست‌اند ولی int() روی آن‌ها خطا می‌دهد.
    if payload and payload.isdecimal():
        inviter_id = int(payload)
        if inviter_id != user_id and is_new_user:
            process_invite(user_id, inviter_id)
        elif inviter_id != user_id:
            log.info(f"دعوت نادیده گرفته شد: کاربر {user_id} جدید نیست")

    name = md_escape(full_name)
    if is_admin(user_id):
        sync_admin_globals()
        with get_db() as conn:
            conn.execute("UPDATE users SET is_active=1, channel_joined=1 WHERE user_id=?", (user_id,))
        send_message(user_id, "👑 *خوش آمدید مدیر عزیز!*\n\nبه ربات *کدبات* خوش آمدید.\nاز منوی زیر انتخاب کنید:", reply_markup=main_menu(user_id))
        return

    ok, reason = check_activation(user_id)
    if ok:
        send_message(user_id, f"👋 *{name} عزیز، خوش آمدید!*\n\n🤖 به *کدبات* خوش آمدید.\nاز منوی زیر انتخاب کنید:", reply_markup=main_menu(user_id))
    elif reason.startswith("need_invites"):
        needed = reason.split(":")[1]
        invite_link = get_invite_link(user_id)
        u = get_user(user_id)
        send_message(user_id,
            f"👋 *{name} عزیز، خوش آمدید!*\n\n"
            f"برای فعال‌سازی ربات، باید *{needed} نفر دیگر* را دعوت کنید.\n\n"
            f"🔗 لینک دعوت شما:\n`{invite_link}`\n\n"
            f"تعداد دعوت‌های موفق: *{u['invite_count'] if u else 0}/{settings.REQUIRED_INVITES}*",
            reply_markup=inline_keyboard([[("🔗 کپی لینک دعوت", "my_invite")],[("✅ بررسی وضعیت", "check_activation")]])
        )
    else:
        send_membership_prompt(chat_id, full_name, user_id)
