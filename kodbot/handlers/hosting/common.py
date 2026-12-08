"""
ثابت‌ها و توابع مشترک هندلرهای مدیریت ربات، و لغو عمومی جریان‌های FSM.

لغو جریان: abort_any_flow(user_id) هر state را پاک می‌کند (برای جریان‌های میزبانی، staging را هم).
دکمه‌های «انصراف» همه‌ی جریان‌ها باید callback_data = CANCEL_FLOW_CALLBACK ("cancel_flow") داشته باشند؛
handlers/router.py آن را پیش از جدول‌های مسیر پردازش می‌کند (لغو + نمایش منوی اصلی).
"""

from typing import Optional

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, send_message
from kodbot.bale.messaging import md_escape
from kodbot.core.logger import log
from kodbot.db.user_state import clear_state, get_state, set_state
from kodbot.services.hosting.project import get_bot_row
from kodbot.services.hosting.staging import remove_staging


CANCEL_FLOW_CALLBACK = "cancel_flow"

BOT_STATUS_MAP = {
    "running": "🟢 در حال اجرا",
    "stopped": "🔴 متوقف",
    "pending": "🟡 در انتظار تایید",
    "rejected": "❌ رد شده",
    "error": "⚠️ خطا",
}

# stateهایی که ممکن است staging یا داده‌ی موقت داشته باشند
MANAGED_FLOW_STATES = {
    "deploy_file", "deploy_confirm", "deploy_pick_entry",
    "bot_update_wait_file", "bot_update_confirm", "bot_update_pick_entry",
    "bot_db_pick", "bot_db_confirm", "bot_db_wait_file", "bot_db_confirm_apply",
    "bot_env_wait_text", "bot_env_wait_file",
}
_UPLOAD_FLOWS = {
    "new": {"wait": "deploy_file", "confirm": "deploy_confirm", "pick": "deploy_pick_entry",
            "submit": "deploy_submit"},
    "update": {"wait": "bot_update_wait_file", "confirm": "bot_update_confirm",
               "pick": "bot_update_pick_entry", "submit": "bot_update_submit"},
}


def _status_dot(status: str) -> str:
    return {"running": "🟢", "error": "⚠️"}.get(status, "🔴")


def _drop_flow(user_id: int, st: dict) -> None:
    # staging فقط در جریان‌های میزبانی متعلق به خود کاربر است؛ stateهای مدیر (مثل رد آپدیت)
    # ممکن است به staging درخواست کاربر دیگری اشاره کنند و نباید آن را پاک کنند.
    if st["state"] in MANAGED_FLOW_STATES:
        sid = st["data"].get("staging_id")
        if sid:
            remove_staging(sid)
    clear_state(user_id)


def _abort_managed_flow(user_id: int) -> bool:
    """اگر کاربر وسط یکی از جریان‌های مدیریت ربات است، staging را پاک و state را خالی می‌کند"""
    st = get_state(user_id)
    if st["state"] in MANAGED_FLOW_STATES:
        _drop_flow(user_id, st)
        return True
    return False


def abort_any_flow(user_id: int) -> Optional[str]:
    """لغو هر جریان FSM کاربر: staging جریان‌های میزبانی پاک و سپس state (هر چه باشد) حذف می‌شود.
    خروجی: نام state لغوشده یا None اگر کاربر در هیچ جریانی نبود."""
    st = get_state(user_id)
    if st["state"] is None:
        return None
    _drop_flow(user_id, st)
    return st["state"]


def start_managed_flow(user_id: int, state: str, data: dict = None) -> None:
    """شروع یک جریان جدید (نقطه‌ی ورود): جریان قبلی و staging آن لغو و سپس state تازه ثبت می‌شود.
    برای گذار بین مراحل همان جریان (که staging را نگه می‌دارد) از set_state استفاده کنید."""
    abort_any_flow(user_id)
    set_state(user_id, state, data)


def _load_bot_for_actor(query: dict, bot_id: int):
    """ربات را فقط برای صاحبش یا ادمین برمی‌گرداند"""
    uid = query["from"]["id"]
    bot = get_bot_row(bot_id)
    if not bot or (bot["user_id"] != uid and not is_admin(uid)):
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return None
    return bot


def _back_cb(uid: int, bot) -> str:
    return f"bot_info:{bot['id']}" if bot["user_id"] == uid else f"admin_bot_detail:{bot['id']}"


def _log_cb(uid: int, bot) -> str:
    return f"view_log:{bot['id']}" if bot["user_id"] == uid else f"admin_view_bot_log:{bot['id']}"


def _notify_owner_of_admin_action(actor_id: int, bot, what: str):
    """وقتی ادمین روی ربات دیگری عملیات انجام می‌دهد: لاگ + پیام به صاحب ربات"""
    if bot["user_id"] == actor_id:
        return
    log.info(f"مدیر {actor_id} روی ربات {bot['id']} ({bot['bot_name']!r}) عملیات «{what}» انجام داد.")
    send_message(bot["user_id"], f"ℹ️ مدیر کدبات روی ربات *{md_escape(bot['bot_name'])}* عملیات «{what}» انجام داد.")
