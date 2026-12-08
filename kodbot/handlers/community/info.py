"""
اخبار، درباره ما، راهنما و منوهای اطلاعاتی.
"""

from kodbot.bale.client import edit_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.config.constants import DEFAULT_HELP_GUIDE
from kodbot.db.settings_store import get_setting
from kodbot.services.content import _render_about_text, _render_news_text


def handle_news_main(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    edit_message(chat_id, msg_id, _render_news_text(), reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]]))


def handle_about_main(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    edit_message(chat_id, msg_id, _render_about_text(), reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]]))


def handle_help_guide(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    content = get_setting("help_guide_content", DEFAULT_HELP_GUIDE)
    edit_message(chat_id, msg_id, content, reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]]))


def handle_assistant_code_menu(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    buttons = [
        [("🤖 مدیریت ربات‌ها", "bots_menu"), ("🚀 استقرار جدید", "deploy_new")],
        [("📦 نصب کتابخانه", "install_lib"), ("🔑 کتابخانه اختصاصی", "custom_lib")],
        [("🌐 دستیار سایت", "web_site_assistant")],
        [("🪄 بازو استور", "bot_store"), ("🎭 سرگرمی یونیکد", "unicode_fun_menu")],
        [("🔙 بازگشت", "main_menu")]
    ]

    edit_message(chat_id, msg_id,
        "🤖 *دستیار کد* 💻\n\n"
        "ربات بساز، کتابخانه نصب کن، وب‌سایت بساز\n"
        "و با ایموجی‌ها سرگرم شو!\n\n"
        "📌 *یکی را انتخاب کنید:*",
        reply_markup=inline_keyboard(buttons))


def handle_contact_team_menu(query: dict):
    """زیرمنوی ارتباط با تیم کدبات"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    edit_message(chat_id, msg_id, "📞 *ارتباط با تیم کدبات* 💬\n\nآخرین اخبار، پرسش‌های متداول و پشتیبانی مستقیم!\nما ۲۴/۷ برای کمک به شما اینجا هستیم.\n\n📌 *انتخاب کنید:*", reply_markup=inline_keyboard([
        [("📰 اخبار", "news_main"), ("ℹ️ درباره ما", "about_main")],
        [("🎫 تیکت پشتیبانی", "ticket_menu")],
        [("🔙 بازگشت", "main_menu")]
    ]))
