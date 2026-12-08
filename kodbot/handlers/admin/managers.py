"""
مدیریت مدیران و کانال‌های اجباری.

افزودن/حذف مدیر فقط برای مدیران پایه (ADMIN_IDS محیطی) مجاز است تا یک حساب مدیرِ اضافه‌ی لو رفته
نتواند مدیر دیگری بسازد یا مدیران سالم را حذف کند؛ تغییرات فقط از طریق access.admins انجام می‌شود.
"""

from kodbot.access.admins import add_extra_admin, get_admin_ids, is_admin, remove_extra_admin
from kodbot.access.membership import add_required_channel, get_required_channels, normalize_channel, remove_required_channel
from kodbot.bale.client import answer_callback, api, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.config import settings
from kodbot.db.user_state import clear_state, get_state, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup, parse_int_input
from kodbot.services.notifications import _notify_admins

MAX_USER_ID = 10 ** 15
BASE_ONLY_TEXT = "⛔ فقط مدیران اصلی (تعریف‌شده در ADMIN_IDS) می‌توانند مدیران را تغییر دهند."


def _add_result_text(result: str, t: int) -> str:
    return {
        "added": f"✅ کاربر `{t}` به عنوان مدیر افزوده شد.",
        "already_admin": f"ℹ️ کاربر `{t}` از قبل مدیر است.",
    }.get(result, "❌ آیدی عددی معتبر نیست.")


def _remove_result_text(result: str, t: int) -> str:
    return {
        "removed": f"✅ کاربر `{t}` از مدیران حذف شد.",
        "base_admin": "❌ مدیر اصلی (از ADMIN_IDS) از پنل قابل حذف نیست.",
        "not_admin": f"ℹ️ کاربر `{t}` مدیر اضافه نیست.",
    }.get(result, "❌ آیدی عددی معتبر نیست.")


def _is_base_admin(user_id: int) -> bool:
    return user_id in settings.BASE_ADMIN_IDS


def handle_admin_make_manager(query: dict, user_id: int):
    """مرحله‌ی تأیید «افزودن به عنوان مدیر» از کارت کاربر (یک کلیک اشتباه کاربر را مدیر نکند)."""
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    if not _is_base_admin(admin_id):
        answer_callback(query["id"], BASE_ONLY_TEXT, True)
        return
    send_message(query["message"]["chat"]["id"],
                 f"⚠️ کاربر `{user_id}` دسترسی کامل مدیر (پرداخت، کاربران، ربات‌ها) خواهد داشت. تأیید می‌کنید؟",
                 reply_markup=inline_keyboard([[("✅ بله، مدیر شود", f"admin_make_manager_ok:{user_id}"),
                                                ("❌ انصراف", "admin_managers_menu")]]))


def handle_admin_make_manager_ok(query: dict, user_id: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    if not _is_base_admin(admin_id):
        answer_callback(query["id"], BASE_ONLY_TEXT, True)
        return
    result = add_extra_admin(user_id, actor_id=admin_id)
    if result == "added":
        audit_admin_action(admin_id, "add_manager", user_id)
        _notify_admins(f"👤 کاربر `{user_id}` توسط مدیر `{admin_id}` به مدیران افزوده شد.", exclude=admin_id)
    answer_callback(query["id"], _add_result_text(result, user_id).replace("`", ""), True)


def handle_admin_channels_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    chans = get_required_channels()
    text = "📢 *مدیریت کانال‌ها*\n\n" + ("\n".join([f"• `{c}`" for c in chans]) if chans else "هیچ کانالی ثبت نشده است.")
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([
        [("➕ افزودن کانال", "admin_add_channel"), ("➖ حذف کانال", "admin_remove_channel")],
        [("🔙 تنظیمات", "admin_settings")]
    ]))


def handle_admin_managers_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    lines = [f"• `{a}`" + (" (اصلی)" if _is_base_admin(a) else "") for a in get_admin_ids()]
    text = "👤 *مدیریت مدیران*\n\n" + "\n".join(lines) + "\n"
    rows = []
    if _is_base_admin(admin_id):
        rows.append([("➕ افزودن مدیر", "admin_add_manager"), ("➖ حذف مدیر", "admin_remove_manager")])
    rows.append([("🔙 تنظیمات", "admin_settings")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(rows))


def handle_admin_add_manager_prompt(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    if not _is_base_admin(admin_id):
        answer_callback(query["id"], BASE_ONLY_TEXT, True)
        return
    set_state(admin_id, "admin_add_manager")
    edit_message(chat_id, msg_id, "➕ *افزودن مدیر*\n\nآیدی عددی مدیر جدید را ارسال کنید:", reply_markup=cancel_markup())


def handle_admin_remove_manager_prompt(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    if not _is_base_admin(admin_id):
        answer_callback(query["id"], BASE_ONLY_TEXT, True)
        return
    set_state(admin_id, "admin_remove_manager")
    edit_message(chat_id, msg_id, "➖ *حذف مدیر*\n\nآیدی عددی مدیر را ارسال کنید:", reply_markup=cancel_markup())


def handle_admin_add_channel_prompt(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "admin_add_channel")
    edit_message(chat_id, msg_id, "➕ *افزودن کانال*\n\nیوزرنیم کانال را ارسال کنید (مثال: `@my_channel`):\n"
                                  "ربات باید عضو (ترجیحاً مدیر) کانال باشد.", reply_markup=cancel_markup())


def handle_admin_remove_channel_prompt(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "admin_remove_channel")
    edit_message(chat_id, msg_id, "➖ *حذف کانال*\n\nیوزرنیم کانال را ارسال کنید:", reply_markup=cancel_markup())


def _manager_target(message: dict, expected_state: str):
    """(admin_id, chat_id, target|None) یا None اگر پیام به این جریان مربوط نباشد."""
    admin_id = message["from"]["id"]
    if not is_admin(admin_id) or get_state(admin_id)["state"] != expected_state:
        return None
    return admin_id, message["chat"]["id"], parse_int_input(message.get("text"), 1, MAX_USER_ID)


def handle_admin_add_manager(message: dict):
    ctx = _manager_target(message, "admin_add_manager")
    if ctx is None:
        return False
    admin_id, chat_id, target = ctx
    if not _is_base_admin(admin_id):
        clear_state(admin_id)
        send_message(chat_id, BASE_ONLY_TEXT)
        return True
    if target is None:
        send_message(chat_id, "❌ آیدی عددی معتبر نیست.", reply_markup=cancel_markup())
        return True
    result = add_extra_admin(target, actor_id=admin_id)
    if result == "added":
        audit_admin_action(admin_id, "add_manager", target)
        _notify_admins(f"👤 کاربر `{target}` توسط مدیر `{admin_id}` به مدیران افزوده شد.", exclude=admin_id)
    send_message(chat_id, _add_result_text(result, target),
                 reply_markup=inline_keyboard([[("🔙 مدیریت مدیران", "admin_managers_menu")]]))
    clear_state(admin_id)
    return True


def handle_admin_remove_manager(message: dict):
    ctx = _manager_target(message, "admin_remove_manager")
    if ctx is None:
        return False
    admin_id, chat_id, target = ctx
    if not _is_base_admin(admin_id):
        clear_state(admin_id)
        send_message(chat_id, BASE_ONLY_TEXT)
        return True
    if target is None:
        send_message(chat_id, "❌ آیدی عددی معتبر نیست.", reply_markup=cancel_markup())
        return True
    result = remove_extra_admin(target, actor_id=admin_id)
    if result == "removed":
        audit_admin_action(admin_id, "remove_manager", target)
        _notify_admins(f"👤 کاربر `{target}` توسط مدیر `{admin_id}` از مدیران حذف شد.", exclude=admin_id)
    send_message(chat_id, _remove_result_text(result, target),
                 reply_markup=inline_keyboard([[("🔙 مدیریت مدیران", "admin_managers_menu")]]))
    clear_state(admin_id)
    return True


def handle_admin_add_channel(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return False
    state = get_state(admin_id)
    if state["state"] != "admin_add_channel":
        return False
    ch = normalize_channel(message.get("text"))
    if ch is None:
        send_message(chat_id, "❌ یوزرنیم معتبر نیست (مثال: `@my_channel`).", reply_markup=cancel_markup())
        return True
    # کانال ناموجود یا بدون دسترسی ربات، بررسی عضویت همه‌ی کاربران را شکست می‌دهد (قفل کامل سرویس).
    res = api("getChat", {"chat_id": ch})
    if not res.get("ok"):
        send_message(chat_id, f"❌ ربات به کانال `{ch}` دسترسی ندارد یا کانال وجود ندارد؛ ذخیره نشد.\n"
                              "ربات را عضو/مدیر کانال کنید و دوباره بفرستید.", reply_markup=cancel_markup())
        return True
    status, ch = add_required_channel(ch)
    if status == "invalid":
        send_message(chat_id, "❌ یوزرنیم معتبر نیست (مثال: `@my_channel`).", reply_markup=cancel_markup())
        return True
    clear_state(admin_id)
    if status == "exists":
        send_message(chat_id, f"ℹ️ کانال `{ch}` از قبل در فهرست است.",
                     reply_markup=inline_keyboard([[("🔙 تنظیمات", "admin_settings")]]))
        return True
    audit_admin_action(admin_id, "add_channel", ch)
    send_message(chat_id, f"✅ کانال `{ch}` افزوده شد.", reply_markup=inline_keyboard([[("🔙 تنظیمات", "admin_settings")]]))
    return True


def handle_admin_remove_channel(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return False
    state = get_state(admin_id)
    if state["state"] != "admin_remove_channel":
        return False
    status, ch = remove_required_channel(message.get("text"))
    if status == "invalid":
        send_message(chat_id, "❌ یوزرنیم معتبر نیست.", reply_markup=cancel_markup())
        return True
    if status == "not_found":
        send_message(chat_id, f"❌ کانال `{ch}` در فهرست کانال‌های اجباری نیست.", reply_markup=cancel_markup())
        return True
    clear_state(admin_id)
    audit_admin_action(admin_id, "remove_channel", ch)
    extra = "" if get_required_channels() else "\nعضویت اجباری اکنون غیرفعال است."
    send_message(chat_id, f"✅ کانال `{ch}` حذف شد.{extra}",
                 reply_markup=inline_keyboard([[("🔙 تنظیمات", "admin_settings")]]))
    return True
