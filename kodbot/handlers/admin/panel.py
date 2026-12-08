"""
پنل مدیریت و زیرمنوهای آن.
"""

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message
from kodbot.bale.keyboards import inline_keyboard


def handle_admin_panel(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(user_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return
    edit_message(chat_id, msg_id, "⚙️ *پنل مدیریت سیستم* 🛠️\n\nمدیریت کامل سیستم: کاربران، پرداخت، گزارش‌ها و ویژگی‌ها!\nفقط برای مدیران سیستم.\n\n📌 *یکی از بخش‌های زیر را انتخاب کنید:*", reply_markup=inline_keyboard([
        [("🗂 مدیریت", "admin_manage_menu"), ("💬 ارتباط با کاربران", "admin_communication_menu")],
        [("🏅 چالش و قرعه‌کشی", "admin_challenge_lottery_menu"), ("📊 آمار", "admin_stats_menu")],
        [("💰 مدیریت پرداخت", "admin_payment_menu"), ("✅ درخواست‌ها", "pending_requests")],
        [("⚙️ تنظیمات", "admin_settings"), ("🔙 بازگشت", "main_menu")]
    ]))


def handle_admin_stats_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    edit_message(chat_id, msg_id, "📊 *آمار*\n\nانتخاب کنید:", reply_markup=inline_keyboard([
        [("📊 آمار لحظه‌ای", "realtime_stats"), ("📈 آمار هفتگی", "weekly_stats")],
        [("💰 درآمد", "revenue_panel"), ("📉 داشبورد گرافیکی", "stats_dashboard")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))


def handle_admin_payment_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    edit_message(chat_id, msg_id, "💰 *مدیریت پرداخت*\n\nانتخاب کنید:", reply_markup=inline_keyboard([
        [("💳 توکن پرداخت", "payment_token_panel"), ("🎟 کدهای تخفیف", "discount_panel")],
        [("💰 تغییر قیمت‌ها", "change_prices")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))


def handle_admin_manage_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    edit_message(chat_id, msg_id, "🗂 *مدیریت*\n\nانتخاب کنید:", reply_markup=inline_keyboard([
        [("📰 مدیریت اخبار", "admin_news_menu"), ("ℹ️ مدیریت درباره ما", "admin_about_menu")],
        [("🤖 مدیریت ربات‌ها", "admin_bots_menu"), ("📦 مدیریت کتابخانه‌ها", "admin_libraries_menu")],
        [("👥 مدیریت کاربران", "user_management"), ("🪄 بازو استور", "admin_bot_store")],
        [("💳 مدیریت اشتراک", "subscription_mgmt"), ("❓ مدیریت راهنما", "admin_edit_help_guide")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))


def handle_admin_communication_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    edit_message(chat_id, msg_id, "💬 *ارتباط با کاربران*\n\nانتخاب کنید:", reply_markup=inline_keyboard([
        [("📢 پیام همگانی", "broadcast_msg"), ("🎫 تیکت‌ها", "tickets_admin")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))


def handle_admin_challenge_lottery_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    edit_message(chat_id, msg_id, "🏅 *چالش‌های کد و قرعه‌کشی* 🎯\n\nدر مسابقات برنامه‌نویسی شرکت کنید و جوایز بگیرید!\nهر چالش حل‌شده = امتیاز و جایزه!\n\n📌 *انتخاب کنید:*", reply_markup=inline_keyboard([
        [("🏆 چالش‌های کد", "challenge_admin"), ("🎪 قرعه‌کشی", "lottery_admin")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))
