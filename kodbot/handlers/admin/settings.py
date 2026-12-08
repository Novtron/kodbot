"""
تنظیمات ربات: کانال (جریان تک‌کانالی قدیمی)، لینک دعوت، تعداد دعوت و قیمت‌ها.

هر تغییر هم در admin_settings ذخیره می‌شود و هم روی settings اعمال می‌شود؛ load_runtime_settings
همان مقادیر را در استارت دوباره بار می‌کند، پس اعتبارسنجی این‌جا با آن یکسان است.
"""

from kodbot.access.admins import is_admin
from kodbot.access.membership import get_required_channels, set_primary_channel
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.config import settings
from kodbot.config.plans import PLANS, duration_label
from kodbot.db.settings_store import get_setting, set_setting
from kodbot.db.user_state import clear_state, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup, parse_int_input
from kodbot.utils.files import _md_code

MAX_REQUIRED_INVITES = 1000
MAX_PRICE = 10 ** 10
_SETTINGS_BACK = [[("🔙 تنظیمات", "admin_settings")]]


def _editable_subscription(plan_key: str, duration: str):
    """اشتراک قابل قیمت‌گذاری یا None (پلن رایگان/سازمانی، مدت ناموجود یا غیرقابل‌فروش)."""
    if plan_key in ("free", "enterprise"):
        return None
    sub = PLANS.get(plan_key, {}).get("subscriptions", {}).get(duration)
    if not sub or sub.get("price") == -1:
        return None
    return sub


def _current_price(plan_key: str, duration: str, default: int) -> int:
    value = parse_int_input(get_setting(f"price_{plan_key}_{duration}", str(default)), 0, MAX_PRICE)
    return default if value is None else value


def handle_admin_settings(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    channels = get_required_channels()
    channels_text = f"`{_md_code(', '.join(channels))}`" if channels else "— (غیرفعال)"
    edit_message(chat_id, msg_id,
        f"⚙️ *تنظیمات ربات*\n\n"
        f"📢 کانال‌های اجباری: {channels_text}\n"
        f"👥 دعوت لازم: `{settings.REQUIRED_INVITES}`",
        reply_markup=inline_keyboard([
            [("📢 مدیریت کانال ها", "admin_channels_menu"), ("🔗 تغییر لینک دعوت", "change_invite_base")],
            [("👥 تعداد نیاز دعوت", "change_required_invites"), ("👤 مدیریت مدیران", "admin_managers_menu")],
            [("🔙 پنل مدیریت", "admin_panel")]
        ])
    )


def handle_change_channel(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "admin_change_channel")
    edit_message(chat_id, msg_id,
                 "📢 *تغییر کانال*\n\nیوزرنیم کانال جدید را ارسال کنید:\n(مثال: `@my_channel`)",
                 reply_markup=cancel_markup())


def handle_change_invite_base(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "admin_change_invite_base")
    edit_message(chat_id, msg_id,
                 f"🔗 *تغییر لینک پایه دعوت*\n\nلینک فعلی: `{_md_code(settings.INVITE_BASE)}`\n\nلینک جدید را ارسال کنید:",
                 reply_markup=cancel_markup())


def handle_change_required_invites(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "admin_change_required_invites")
    edit_message(chat_id, msg_id,
                 f"👥 *تعداد دعوت لازم برای فعال‌سازی*\n\nمقدار فعلی: *{settings.REQUIRED_INVITES}*\n\nعدد جدید را ارسال کنید:",
                 reply_markup=cancel_markup())


def handle_change_channel_input(message: dict):
    """کانال اصلی (اولین کانال اجباری) را عوض می‌کند. فقط channel_username کافی نیست: وقتی
    required_channels در دیتابیس هست، آن مرجع بررسی عضویت است."""
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    channels = set_primary_channel(message.get("text"))
    if channels is None:
        send_message(chat_id, "❌ یوزرنیم کانال معتبر نیست (مثال: `@my_channel`).", reply_markup=cancel_markup())
        return
    channel = channels[0]
    set_setting("channel_username", channel)
    settings.CHANNEL_USERNAME = channel
    clear_state(admin_id)
    audit_admin_action(admin_id, "change_channel", channel)
    send_message(chat_id, f"✅ کانال تغییر کرد به: `{channel}`", reply_markup=inline_keyboard(_SETTINGS_BACK))


def handle_invite_base_input(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    link = (message.get("text") or "").strip()
    if not link.startswith(("https://", "http://")) or any(ch.isspace() for ch in link) or len(link) > 256:
        send_message(chat_id, "❌ لینک باید با https:// شروع شود و فاصله نداشته باشد.", reply_markup=cancel_markup())
        return
    set_setting("invite_base", link)
    settings.INVITE_BASE = link
    clear_state(admin_id)
    audit_admin_action(admin_id, "change_invite_base", link)
    send_message(chat_id, f"✅ لینک دعوت تغییر کرد به: `{_md_code(link)}`", reply_markup=inline_keyboard(_SETTINGS_BACK))


def handle_required_invites_input(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    val = parse_int_input(message.get("text"), 0, MAX_REQUIRED_INVITES)
    if val is None:
        send_message(chat_id, f"❌ یک عدد صحیح بین ۰ و {MAX_REQUIRED_INVITES} وارد کنید.", reply_markup=cancel_markup())
        return
    set_setting("required_invites", str(val))
    settings.REQUIRED_INVITES = val
    clear_state(admin_id)
    audit_admin_action(admin_id, "change_required_invites", val)
    send_message(chat_id, f"✅ تعداد دعوت لازم به *{val}* تغییر کرد.", reply_markup=inline_keyboard(_SETTINGS_BACK))


def handle_change_prices(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    buttons = []
    for plan_key, plan_data in PLANS.items():
        if plan_key in ("free", "enterprise"):
            continue
        buttons.append([(f"{plan_data['name']}", f"change_plan_price:{plan_key}")])
    buttons.append([("🔙 تنظیمات", "admin_settings")])
    edit_message(chat_id, msg_id,
                 "💰 *تغییر قیمت‌ها*\n\nپلن مورد نظر را انتخاب کنید:",
                 reply_markup=inline_keyboard(buttons))


def handle_change_plan_price(query: dict, plan_key: str):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    plan = PLANS.get(plan_key)
    if not plan or plan_key in ("free", "enterprise"):
        answer_callback(query["id"], "پلن یافت نشد!", True)
        return
    buttons = []
    for dur, sub in plan["subscriptions"].items():
        if sub["price"] != -1:
            current_price = _current_price(plan_key, dur, sub["price"])
            buttons.append([(f"✏️ {duration_label(dur)} (فعلی: {current_price:,}T)",
                              f"edit_price:{plan_key}:{dur}")])
    buttons.append([("🔙 تغییر قیمت‌ها", "change_prices")])
    edit_message(chat_id, msg_id,
                 f"💰 *تغییر قیمت پلن {plan['name']}*\n\nدوره مورد نظر را انتخاب کنید:",
                 reply_markup=inline_keyboard(buttons))


def handle_edit_price(query: dict, plan_key: str, duration: str):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    sub = _editable_subscription(plan_key, duration)
    if not sub:
        answer_callback(query["id"], "پلن یا دوره نامعتبر است!", True)
        return
    current = _current_price(plan_key, duration, sub["price"])
    set_state(admin_id, "admin_edit_price", {"plan_key": plan_key, "duration": duration})
    edit_message(chat_id, msg_id,
                 f"💰 *تغییر قیمت*\n\nپلن: *{PLANS[plan_key]['name']}*\n"
                 f"دوره: *{duration_label(duration)}*\n"
                 f"قیمت فعلی: *{current:,} تومان*\n\n"
                 f"قیمت جدید (تومان) را ارسال کنید:",
                 reply_markup=cancel_markup())


def handle_edit_price_input(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    data = state.get("data") or {}
    plan_key, duration = data.get("plan_key"), data.get("duration")
    sub = _editable_subscription(plan_key, duration)
    if not sub:
        clear_state(admin_id)
        send_message(chat_id, "❌ پلن یا دوره نامعتبر است؛ دوباره از «تغییر قیمت‌ها» شروع کنید.")
        return
    new_price = parse_int_input(message.get("text"), 1, MAX_PRICE)
    if new_price is None:
        send_message(chat_id, "❌ یک عدد صحیح مثبت (تومان) وارد کنید.", reply_markup=cancel_markup())
        return
    set_setting(f"price_{plan_key}_{duration}", str(new_price))
    sub["price"] = new_price
    clear_state(admin_id)
    audit_admin_action(admin_id, "change_price", f"{plan_key}:{duration}", f"price={new_price}")
    send_message(chat_id,
                 f"✅ قیمت پلن *{PLANS[plan_key]['name']}* ({duration_label(duration)}) "
                 f"به *{new_price:,} تومان* تغییر کرد.",
                 reply_markup=inline_keyboard([[("🔙 تغییر قیمت‌ها", "change_prices")]]))
