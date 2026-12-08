"""
روتر اصلی آپدیت‌ها: پیش‌پردازش مشترک (ثبت کاربر، بررسی مسدودی، دستورات، لغو جریان)،
سپس واگذاری به route_* هر دامنه به ترتیب ثابت، و در نهایت fallback.

/start، /menu، callback «main_menu» و callback مشترک «cancel_flow» هر جریان FSM نیمه‌کاره را
لغو می‌کنند (abort_any_flow) تا پیام بعدی کاربر به عملیات قبلی اعمال نشود.
"""

from kodbot.access.admins import is_admin
from kodbot.access.membership import check_activation, is_active_user
from kodbot.bale.client import answer_callback, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.core.logger import log
from kodbot.db.user_state import get_state
from kodbot.db.users import get_user, upsert_user
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, abort_any_flow
from kodbot.handlers.routes import admin as admin_routes
from kodbot.handlers.routes import commerce as commerce_routes
from kodbot.handlers.routes import community as community_routes
from kodbot.handlers.routes import fun as fun_routes
from kodbot.handlers.routes import hosting as hosting_routes
from kodbot.handlers.routes import libraries as libraries_routes
from kodbot.handlers.routes import web as web_routes
from kodbot.handlers.routes.base import NOT_HANDLED
from kodbot.handlers.start import handle_start
from kodbot.services.invites import get_invite_link
from kodbot.ui.menus import build_join_keyboard, main_menu


CALLBACK_ROUTES = (
    hosting_routes.route_callback,
    libraries_routes.route_callback,
    commerce_routes.route_callback,
    community_routes.route_callback,
    admin_routes.route_callback,
    web_routes.route_callback,
    fun_routes.route_callback,
)

STATE_ROUTES = (
    hosting_routes.route_state,
    libraries_routes.route_state,
    commerce_routes.route_state,
    community_routes.route_state,
    admin_routes.route_state,
    web_routes.route_state,
    fun_routes.route_state,
)

HELP_TEXT = (
    "🤖 *راهنمای کدبات*\n\n"
    "• /start - شروع ربات\n"
    "• /menu - منوی اصلی\n"
    "• /help - همین راهنما"
)
INVALID_CALLBACK_TEXT = "⚠️ درخواست نامعتبر است یا منقضی شده. از منوی اصلی دوباره تلاش کنید."


def _safe_data(data) -> str:
    """نسخه‌ی کوتاه و تک‌خطی داده‌ی کاربر برای لاگ (جلوگیری از تزریق خط جعلی)."""
    return repr(str(data)[:64])


def handle_callback_query(update: dict):
    query = update["callback_query"]
    user_id = query["from"]["id"]
    data = query.get("data") or ""

    answer_callback(query["id"])

    message = query.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    msg_id = message.get("message_id")
    if chat_id is None or msg_id is None:
        # callback پیام inline: هندلرها به query["message"] نیاز دارند.
        log.warning(f"callback بدون message از کاربر {user_id}: {_safe_data(data)}")
        return

    u = get_user(user_id)
    if u and u["is_blocked"] and not is_admin(user_id):
        send_message(chat_id, f"❌ حساب شما مسدود است.\nدلیل: {u['block_reason'] or 'نامشخص'}")
        return

    if data in ("main_menu", CANCEL_FLOW_CALLBACK):
        abort_any_flow(user_id)
        # «انصراف» همان منوی اصلی را نشان می‌دهد (هندلر main_menu در دامنه‌ی community).
        data = "main_menu"

    try:
        for route in CALLBACK_ROUTES:
            if route(query, user_id, data, chat_id, msg_id, u) is not NOT_HANDLED:
                return
    except (ValueError, IndexError, KeyError):
        # callback_data ناقص/دستکاری‌شده (int()/split) — با traceback ثبت می‌شود تا باگ واقعی پنهان نماند.
        log.warning(f"callback نامعتبر از کاربر {user_id}: {_safe_data(data)}", exc_info=True)
        send_message(chat_id, INVALID_CALLBACK_TEXT)
        return

    if data != "noop":
        log.warning(f"Unhandled callback from {user_id}: {_safe_data(data)}")


def handle_message(update):
    message = update.get("message", {})

    # پیام‌های کانال/سرویس فیلد from ندارند.
    if "from" not in message:
        return

    user = message["from"]
    user_id = user["id"]
    chat_id = message["chat"]["id"]
    text = message.get("text", "")

    username = message["from"].get("username", "")
    full_name = f"{message['from'].get('first_name','')} {message['from'].get('last_name','')}".strip()
    created = upsert_user(user_id, username, full_name)

    u = get_user(user_id)
    if u and u["is_blocked"] and not is_admin(user_id):
        send_message(chat_id, f"❌ حساب شما مسدود است.\nدلیل: {u['block_reason'] or 'نامشخص'}")
        return

    if text.startswith("/start"):
        abort_any_flow(user_id)
        payload = text.split(" ")[1] if " " in text else ""
        handle_start(message, payload, is_new_user=created)
        return

    if text == "/help":
        send_message(chat_id, HELP_TEXT, reply_markup=main_menu(user_id))
        return

    if text == "/menu":
        abort_any_flow(user_id)
        send_message(chat_id, "🏠 *منوی اصلی*", reply_markup=main_menu(user_id))
        return

    state = get_state(user_id)
    st = state["state"]

    for route in STATE_ROUTES:
        if route(message, user, user_id, chat_id, text, username, full_name, u, state, st) is not NOT_HANDLED:
            return

    if is_active_user(user_id) or is_admin(user_id):
        send_message(chat_id, "از منوی زیر انتخاب کنید:", reply_markup=main_menu(user_id))
    else:
        ok, reason = check_activation(user_id)
        if ok:
            send_message(chat_id, "از منوی زیر انتخاب کنید:", reply_markup=main_menu(user_id))
        elif reason.startswith("need_invites"):
            needed = reason.split(":")[1]
            send_message(
                chat_id,
                f"برای استفاده از ربات، ابتدا *{needed} نفر* را دعوت کنید.\n\n"
                f"🔗 لینک دعوت: `{get_invite_link(user_id)}`",
                reply_markup=inline_keyboard([[("🔗 لینک دعوت", "my_invite"), ("✅ بررسی", "check_activation")]])
            )
        elif reason == "need_channel":
            # کانال‌ها از تنظیمات ذخیره‌شده (required_channels/channel_username)، مثل پیام /start.
            send_message(chat_id, "برای فعال‌سازی باید در کانال عضو شوید:", reply_markup=build_join_keyboard())
