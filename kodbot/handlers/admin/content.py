"""
ویرایش اخبار، درباره ما و راهنما.
"""

from datetime import datetime

from kodbot.access.admins import is_admin
from kodbot.bale.client import edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.config.constants import DEFAULT_HELP_GUIDE
from kodbot.db.connection import get_db
from kodbot.db.settings_store import get_setting, set_setting
from kodbot.db.user_state import clear_state, get_state, pop_state_if, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup
from kodbot.services.broadcast import start_broadcast

_PANEL_BACK = [[("🔙 پنل مدیریت", "admin_panel")]]
_CONTENT_PROMPTS = {
    "admin_edit_news": "✏️ *تغییر اخبار*\n\nمتن خبر جدید را ارسال کنید:",
    "admin_broadcast_news": "📣 *ارسال خبر همگانی*\n\nمتن خبر را ارسال کنید (فقط متن؛ برای رسانه از «پیام همگانی» استفاده کنید):",
    "admin_edit_about": "✏️ *تغییر درباره ما*\n\nمتن جدید را ارسال کنید:",
}


def handle_admin_news_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    latest = get_setting("news_content", "هنوز خبری ثبت نشده است.")
    edit_message(chat_id, msg_id, f"📰 *مدیریت اخبار*\n\nآخرین خبر:\n{latest}", reply_markup=inline_keyboard([
        [("✏️ تغییر اخبار", "admin_edit_news"), ("📣 پیام", "admin_broadcast_news")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))


def handle_admin_about_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    current = get_setting("about_us_content", "هنوز محتوایی ثبت نشده است.")
    edit_message(chat_id, msg_id, f"ℹ️ *مدیریت درباره ما*\n\nمحتوای فعلی:\n{current}", reply_markup=inline_keyboard([
        [("✏️ تغییر محتوا", "admin_edit_about")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))


def handle_admin_content_prompt(query: dict, state: str):
    """شروع جریان‌های admin_edit_news / admin_broadcast_news / admin_edit_about."""
    admin_id = query["from"]["id"]
    if not is_admin(admin_id) or state not in _CONTENT_PROMPTS:
        return
    set_state(admin_id, state)
    edit_message(query["message"]["chat"]["id"], query["message"]["message_id"], _CONTENT_PROMPTS[state],
                 reply_markup=cancel_markup())


def _record_news(text: str, broadcasted: bool):
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute("INSERT INTO news_items (content, broadcasted, created_at, broadcasted_at) VALUES (?,?,?,?)",
                     (text, 1 if broadcasted else 0, now, now if broadcasted else None))


def handle_admin_news_input(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    text = (message.get("text") or message.get("caption") or "").strip()
    if not is_admin(admin_id):
        return False
    state = get_state(admin_id)["state"]
    if state not in ("admin_edit_news", "admin_broadcast_news", "admin_edit_about", "admin_edit_help_guide"):
        return False
    if not text:
        # رسانه‌ی بدون کپشن/استیکر نباید محتوای فعلی را پاک یا خبر خالی را همگانی کند.
        send_message(chat_id, "❌ متن معتبر نیست؛ متن را ارسال کنید.", reply_markup=cancel_markup())
        return True
    if state == "admin_edit_news":
        set_setting("news_content", text)
        set_setting("news_updated_at", datetime.now().isoformat())
        _record_news(text, broadcasted=False)
        audit_admin_action(admin_id, "edit_news")
        send_message(chat_id, "✅ اخبار بروزرسانی شد.", reply_markup=inline_keyboard(_PANEL_BACK))
        clear_state(admin_id)
        return True
    if state == "admin_broadcast_news":
        # تصاحب اتمی: از چند پیام هم‌زمان فقط یکی همگانی می‌شود.
        if pop_state_if(admin_id, "admin_broadcast_news") is None:
            return True
        set_setting("news_content", text)
        set_setting("news_updated_at", datetime.now().isoformat())
        audit_admin_action(admin_id, "broadcast_news")
        send_message(chat_id, "⏳ ارسال خبر همگانی در پس‌زمینه شروع شد؛ نتیجه پس از پایان اعلام می‌شود.",
                     reply_markup=inline_keyboard(_PANEL_BACK))
        start_broadcast(f"📰 *خبر جدید*\n\n{text}", parse_mode="Markdown", retries=3,
                        notify_chat_id=chat_id, label="خبر همگانی",
                        on_done=lambda ok, fail: _record_news(text, broadcasted=ok > 0))
        return True
    if state == "admin_edit_about":
        set_setting("about_us_content", text)
        set_setting("about_updated_at", datetime.now().isoformat())
        with get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO about_pages (id, content, updated_at) VALUES (1, ?, ?)", (text, datetime.now().isoformat()))
        audit_admin_action(admin_id, "edit_about")
        send_message(chat_id, "✅ محتوای درباره ما بروزرسانی شد.", reply_markup=inline_keyboard(_PANEL_BACK))
        clear_state(admin_id)
        return True
    set_setting("help_guide_content", text)
    audit_admin_action(admin_id, "edit_help_guide")
    send_message(chat_id, "✅ محتوای راهنما بروزرسانی شد.",
                 reply_markup=inline_keyboard([[("🔙 تنظیمات", "admin_settings")]]))
    clear_state(admin_id)
    return True


def handle_admin_edit_help_guide(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    current = get_setting("help_guide_content", DEFAULT_HELP_GUIDE)
    preview = current[:200] + "..." if len(current) > 200 else current
    set_state(admin_id, "admin_edit_help_guide")
    # پیش‌نمایش بریده‌شده ممکن است وسط یک موجودیت Markdown قطع شود؛ escape می‌شود تا پیام رد نشود.
    edit_message(chat_id, msg_id,
                 f"❓ *مدیریت راهنما*\n\nمحتوای فعلی (۲۰۰ کاراکتر اول):\n{md_escape(preview)}\n\nمتن جدید را ارسال کنید:",
                 reply_markup=cancel_markup())
