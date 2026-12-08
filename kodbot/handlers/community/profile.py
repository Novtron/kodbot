"""
امتیازها، پروفایل، کاربران برتر و «درباره من».
"""

from kodbot.access.plans import get_effective_plan_key
from kodbot.bale.client import answer_callback, edit_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.config.plans import PLANS
from kodbot.db.connection import get_db
from kodbot.db.users import get_user
from kodbot.services.invites import get_invite_link


def handle_points_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    u = get_user(user_id)

    text = (
        f"🎯 *سیستم امتیاز*\n\n"
        f"💰 امتیاز شما: *{u['points'] if u else 0}*\n\n"
        f"*روش‌های کسب امتیاز:*\n"
        f"• هر ۱۰۰۰ تومان خرید: ۱ امتیاز\n"
        f"• دعوت موفق: ۵ امتیاز\n"
        f"• برنده چالش: ۵۰ امتیاز\n"
        f"• برنده هفته (اول): ۳۰ امتیاز\n"
        f"• برنده هفته (دوم): ۲۰ امتیاز\n"
        f"• برنده هفته (سوم): ۱۰ امتیاز\n\n"
        f"*استفاده از امتیاز:*\n"
        f"• خرید آیتم از فروشگاه\n"
        f"• شرکت در قرعه‌کشی\n"
        f"• دریافت کد تخفیف یک‌بار مصرف"
    )

    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([
        [("🏪 فروشگاه آیتم", "shop_menu"), ("🎪 قرعه‌کشی", "lottery_menu")],
        [("🎟 تخفیف", "redeem_points_discount")],
        [("🔙 بازگشت", "main_menu")]
    ]))


def _plan_label(u: dict) -> str:
    """نام پلن مؤثر؛ اگر پلن ثبت‌شده منقضی شده باشد آن هم ذکر می‌شود."""
    key = get_effective_plan_key(u)
    label = f"*{PLANS[key]['name']}*"
    raw = u.get("plan")
    if raw and raw != key and raw in PLANS:
        label += f" (پلن {PLANS[raw]['name']} منقضی شده)"
    return label


def _profile_text(u: dict, user_id: int, title: str) -> str:
    with get_db() as conn:
        bot_count = conn.execute("SELECT COUNT(*) as c FROM deployed_bots WHERE user_id=?", (user_id,)).fetchone()["c"]
        lib_count = conn.execute("SELECT COUNT(*) as c FROM library_installs WHERE user_id=? AND status='installed'", (user_id,)).fetchone()["c"]
    return (
        f"👤 *{title}*\n\n"
        f"نام: *{md_escape(u['full_name'])}*\n"
        f"آیدی: `{user_id}`\n"
        f"پلن: {_plan_label(u)}\n"
        f"انقضای پلن: {u['plan_expires_at'][:10] if u['plan_expires_at'] else 'ندارد'}\n\n"
        f"💰 امتیاز: *{u['points']}*\n"
        f"🤖 ربات‌ها: *{bot_count}*\n"
        f"📦 کتابخانه‌ها: *{lib_count}*\n"
        f"👥 دعوت‌ها: *{u['invite_count']}*\n"
        f"💳 کل خرید: *{u['total_spent']:,}* تومان\n\n"
        f"📈 آیتم‌های اضافه:\n"
        f"• ربات: +{u['extra_bots']}\n"
        f"• حافظه: +{u['extra_memory_mb']} MB\n"
        f"• کتابخانه: +{u['extra_libraries']}\n"
    )


def handle_my_profile(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    u = get_user(user_id)
    if not u:
        answer_callback(query["id"], "خطا در دریافت اطلاعات!", True)
        return

    text = _profile_text(u, user_id, "پروفایل شما")
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]]))


def handle_top_users(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        top_points = conn.execute(
            "SELECT full_name, points FROM users WHERE is_active=1 ORDER BY points DESC LIMIT 10"
        ).fetchall()
        top_invites = conn.execute(
            "SELECT full_name, invite_count FROM users WHERE is_active=1 ORDER BY invite_count DESC LIMIT 5"
        ).fetchall()
        top_bots = conn.execute(
            "SELECT u.full_name, COUNT(b.id) as c FROM deployed_bots b JOIN users u ON b.user_id=u.user_id GROUP BY b.user_id ORDER BY c DESC LIMIT 5"
        ).fetchall()

    text = "🏆 *کاربران برتر*\n\n"
    text += "*🥇 برترین‌ها بر اساس امتیاز:*\n"
    medals = ["🥇", "🥈", "🥉"]
    for i, u in enumerate(top_points):
        medal = medals[i] if i < 3 else f"{i+1}."
        text += f"{medal} {md_escape(u['full_name'])}: *{u['points']}* امتیاز\n"

    text += "\n*👥 بیشترین دعوت:*\n"
    for i, u in enumerate(top_invites):
        text += f"{i+1}. {md_escape(u['full_name'])}: *{u['invite_count']}* نفر\n"

    text += "\n*🤖 بیشترین ربات:*\n"
    for i, u in enumerate(top_bots):
        text += f"{i+1}. {md_escape(u['full_name'])}: *{u['c']}* ربات\n"

    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]]))


def handle_about_me_menu(query: dict):
    """زیرمنوی درباره من (پروفایل + لینک دعوت)"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    u = get_user(user_id)
    if not u:
        answer_callback(query["id"], "خطا!", True)
        return
    text = _profile_text(u, user_id, "درباره من") + (
        f"\n🔗 لینک دعوت شما:\n`{get_invite_link(user_id)}`\n"
        f"امتیاز هر دعوت: *۵ امتیاز*"
    )
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([
        [("🔙 بازگشت", "main_menu")]
    ]))
