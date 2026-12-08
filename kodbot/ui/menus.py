"""
منوهای مشترک رابط کاربری: منوی اصلی و پیام/کیبورد عضویت در کانال.
"""

from kodbot.access.admins import is_admin
from kodbot.access.membership import get_required_channels
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import _send_md_safe, md_escape


def main_menu(user_id: int) -> dict:
    buttons = [
        [("🤖 دستیار کد", "assistant_code_menu"), ("🚀 ارتقای پلن", "upgrade_plan_menu")],
        [("🏆 کاربران برتر", "top_users"), ("🏅 چالش‌های کد", "challenge_lottery_menu")],
        [("🔑 API (به زودی)", "noop"), ("📞 ارتباط با ادمین", "contact_team_menu")],
        [("👤 درباره من", "about_me_menu"), ("❓ راهنما", "help_guide")],
    ]
    if is_admin(user_id):
        buttons.append([("⚙️ پنل مدیریت", "admin_panel")])
    return inline_keyboard(buttons)


def build_join_keyboard() -> dict:
    rows = [[("✅ عضو شدم", "joined_channel")]]
    for ch in get_required_channels():
        url = f"https://ble.ir/{ch.lstrip('@')}"
        rows.insert(0, [(f"📢 عضویت در {ch}", "url", url)])
    return inline_keyboard(rows)


def send_membership_prompt(chat_id: int, full_name: str, user_id: int):
    channels = get_required_channels()
    name = md_escape(full_name)
    if len(channels) == 1:
        text = (
            f"👋 *{name} عزیز خوش آمدید!*\n\n"
            f"برای فعال‌سازی ربات، باید در کانال زیر عضو شوید:\n"
            f"`{channels[0]}`"
        )
    else:
        text = (
            f"👋 *{name} عزیز خوش آمدید!*\n\n"
            f"برای فعال‌سازی ربات، باید در همه کانال‌های زیر عضو شوید:"
        )
    _send_md_safe(chat_id, text, reply_markup=build_join_keyboard())
