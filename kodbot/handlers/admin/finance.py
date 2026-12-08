"""
اشتراک‌ها، درآمد، توکن پرداخت و تخفیف‌ها.
"""

from datetime import datetime, timedelta

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, delete_message, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.config import settings
from kodbot.config.plans import PLANS
from kodbot.core.logger import register_secret
from kodbot.db.connection import get_db
from kodbot.db.settings_store import SettingsReadError, get_payment_token, is_test_payment_token, set_setting
from kodbot.db.user_state import clear_state, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup, parse_int_input
from kodbot.services.discounts import create_discount_code
from kodbot.services.notifications import _notify_admins
from kodbot.utils.files import _md_code

MAX_DISCOUNT_HOURS = 8760
DISCOUNT_PROMPTS = {
    "special": "🎟 ایجاد کد تخفیف ویژه\n\nمقدار تخفیف (درصد، ۱ تا ۱۰۰) را وارد کنید:\n(مثال: 20)",
    "hourly": "⏰ ایجاد کد تخفیف ساعتی\n\nمقدار تخفیف (درصد، ۱ تا ۱۰۰) را وارد کنید:",
    "occasion": "📅 ایجاد کد تخفیف مناسبتی\n\nمقدار تخفیف (درصد، ۱ تا ۱۰۰) را وارد کنید:",
}


def handle_subscription_mgmt(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    text = "💳 *مدیریت اشتراک‌ها*\n\n"
    buttons = []
    now = datetime.now().isoformat()
    with get_db() as conn:
        # «فعال» = پلن مؤثر (پلن پولیِ منقضی‌شده رایگان حساب می‌شود؛ NULL یعنی بدون انقضا).
        active_paid = {r["plan"]: r["c"] for r in conn.execute(
            "SELECT plan, COUNT(*) AS c FROM users WHERE plan != 'free' "
            "AND (plan_expires_at IS NULL OR plan_expires_at = '' OR plan_expires_at > ?) GROUP BY plan", (now,)).fetchall()}
        total_users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        for plan_key, plan_data in PLANS.items():
            total = conn.execute("SELECT COUNT(*) as c FROM payments WHERE plan=? AND status='paid'", (plan_key,)).fetchone()["c"]
            if plan_key == "free":
                active = total_users - sum(c for k, c in active_paid.items() if k in PLANS and k != "free")
            else:
                active = active_paid.get(plan_key, 0)
            revenue_row = conn.execute("SELECT SUM(amount) as s FROM payments WHERE plan=? AND status='paid'", (plan_key,)).fetchone()
            revenue = revenue_row["s"] or 0
            text += f"*{plan_data['name']}*\n  خریداری شده: {total} | فعال: {active} | درآمد: {revenue:,}T\n\n"
            buttons.append([(f"👥 خریداران {plan_data['name']}", f"plan_subscribers:{plan_key}:0")])

    buttons.append([("🔙 پنل مدیریت", "admin_panel")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_plan_subscribers(query: dict, plan_key: str, page: int = 0):
    """نمایش لیست کاربرانی که یک پلن خاص را خریداری کرده‌اند"""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    page_size = 20
    offset = page * page_size
    plan_name = PLANS.get(plan_key, {}).get("name", plan_key)

    with get_db() as conn:
        total_count = conn.execute(
            "SELECT COUNT(DISTINCT user_id) as c FROM payments WHERE plan=? AND status='paid'", (plan_key,)
        ).fetchone()["c"]
        subscribers = conn.execute(
            """SELECT u.user_id, u.full_name, u.username, u.plan, COUNT(p.id) as buy_count, SUM(p.amount) as total_paid
               FROM payments p JOIN users u ON p.user_id=u.user_id
               WHERE p.plan=? AND p.status='paid'
               GROUP BY p.user_id ORDER BY total_paid DESC LIMIT ? OFFSET ?""",
            (plan_key, page_size, offset)
        ).fetchall()

    if not subscribers:
        edit_message(chat_id, msg_id, f"هیچ خریداری برای پلن {plan_name} یافت نشد.",
                     reply_markup=inline_keyboard([[("🔙 مدیریت اشتراک", "subscription_mgmt")]]))
        return

    text = f"👥 *خریداران پلن {plan_name}*\n\n"
    buttons = []
    for sub in subscribers:
        uname = f"@{sub['username']}" if sub["username"] else str(sub["user_id"])
        text_btn = f"👤 {sub['full_name'] or sub['user_id']} | {uname} | {sub['buy_count']}× | {(sub['total_paid'] or 0):,}T"
        buttons.append([(text_btn, f"admin_user_detail:{sub['user_id']}")])

    total_pages = (total_count + page_size - 1) // page_size
    nav = []
    if page > 0:
        nav.append(("◀️ قبل", f"plan_subscribers:{plan_key}:{page - 1}"))
    if (page + 1) < total_pages:
        nav.append(("بعد ▶️", f"plan_subscribers:{plan_key}:{page + 1}"))
    if nav:
        buttons.append(nav)

    buttons.append([("🔙 مدیریت اشتراک", "subscription_mgmt")])
    text += f"صفحه {page + 1}/{total_pages} | کل: {total_count} خریدار"
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_revenue_panel(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    with get_db() as conn:
        total_rev_row = conn.execute("SELECT SUM(amount) as s FROM payments WHERE status='paid'").fetchone()
        total_revenue = total_rev_row["s"] or 0
        this_month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        month_rev_row = conn.execute(
            "SELECT SUM(amount) as s FROM payments WHERE status='paid' AND created_at>=?",
            (this_month_start,)
        ).fetchone()
        month_revenue = month_rev_row["s"] or 0
        this_week_start = (datetime.now() - timedelta(days=7)).isoformat()
        week_rev_row = conn.execute(
            "SELECT SUM(amount) as s FROM payments WHERE status='paid' AND created_at>=?",
            (this_week_start,)
        ).fetchone()
        week_revenue = week_rev_row["s"] or 0
        plan_breakdown = conn.execute(
            "SELECT plan, SUM(amount) as s, COUNT(*) as c FROM payments WHERE status='paid' GROUP BY plan"
        ).fetchall()

    text = (
        f"💰 *گزارش درآمد*\n\n"
        f"کل درآمد: *{total_revenue:,}* تومان\n"
        f"درآمد این ماه: *{month_revenue:,}* تومان\n"
        f"درآمد این هفته: *{week_revenue:,}* تومان\n\n"
        f"*جزئیات پلن‌ها:*\n"
    )
    for row in plan_breakdown:
        text += f"• {PLANS.get(row['plan'], {}).get('name', row['plan'])}: {(row['s'] or 0):,}T ({row['c']} تراکنش)\n"

    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_panel")]]))


def _mask_token(token: str) -> str:
    """فقط ۴ کاراکتر آخر؛ بقیه‌ی راز پرداخت نه به مدیران اضافه نشان داده می‌شود نه در تاریخچه‌ی چت می‌ماند."""
    token = token or ""
    return "…" + token[-4:] if len(token) > 8 else "****"


def handle_payment_token_panel(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    try:
        token = get_payment_token()
        status = f"`{_mask_token(token)}`" + (" (⚠️ توکن آزمایشی)" if is_test_payment_token(token) else "")
    except SettingsReadError:
        status = "⚠️ خواندن توکن ممکن نشد (خطای دیتابیس)"

    rows = []
    if admin_id in settings.BASE_ADMIN_IDS:
        rows.append([("✏️ تغییر توکن", "change_payment_token")])
    rows.append([("🔙 پنل مدیریت", "admin_panel")])
    edit_message(chat_id, msg_id, f"💳 *توکن پرداخت*\n\nتوکن فعلی: {status}", reply_markup=inline_keyboard(rows))


def handle_change_payment_token(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return
    if admin_id not in settings.BASE_ADMIN_IDS:
        answer_callback(query["id"], "⛔ فقط مدیران اصلی می‌توانند توکن پرداخت را تغییر دهند.", True)
        return

    set_state(admin_id, "change_payment_token")
    edit_message(
        chat_id, msg_id,
        "💳 *تغییر توکن پرداخت*\n\nتوکن جدید را ارسال کنید (پیام شما پس از ذخیره از چت پاک می‌شود):",
        reply_markup=cancel_markup()
    )


def handle_payment_token_input(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    if admin_id not in settings.BASE_ADMIN_IDS:
        clear_state(admin_id)
        send_message(chat_id, "⛔ فقط مدیران اصلی می‌توانند توکن پرداخت را تغییر دهند.")
        return
    token = (message.get("text") or "").strip()
    if not token or any(ch.isspace() for ch in token) or len(token) > 512:
        send_message(chat_id, "❌ توکن نامعتبر است (خالی یا دارای فاصله). دوباره بفرستید یا انصراف دهید.",
                     reply_markup=cancel_markup())
        return
    register_secret(token)
    set_setting("payment_token", token)
    clear_state(admin_id)
    delete_message(chat_id, message.get("message_id"))
    audit_admin_action(admin_id, "change_payment_token", None, f"suffix={_mask_token(token)}")
    _notify_admins(f"💳 توکن پرداخت توسط مدیر `{admin_id}` تغییر کرد.", exclude=admin_id)
    send_message(chat_id, f"✅ توکن پرداخت بروزرسانی شد ({_mask_token(token)}).")


def handle_discount_panel(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    edit_message(
        chat_id, msg_id,
        "🎟 *مدیریت کدهای تخفیف*",
        reply_markup=inline_keyboard([
            [("➕ کد تخفیف ویژه", "create_discount:special")],
            [("⏰ کد تخفیف ساعتی", "create_discount:hourly")],
            [("📅 تخفیف", "create_discount:occasion")],
            [("📋 لیست کدها", "list_discounts")],
            [("🔙 پنل مدیریت", "admin_panel")]
        ])
    )


def handle_create_discount_prompt(query: dict, dtype: str):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    if dtype not in DISCOUNT_PROMPTS:
        answer_callback(query["id"], "نوع تخفیف نامعتبر!", True)
        return
    set_state(admin_id, f"create_discount_{dtype}")
    send_message(query["message"]["chat"]["id"], DISCOUNT_PROMPTS[dtype], reply_markup=cancel_markup())


def handle_create_discount_value(message: dict, dtype: str):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    value = parse_int_input(message.get("text"), 1, 100)
    if value is None:
        send_message(chat_id, "❌ درصد معتبر (۱ تا ۱۰۰) وارد کنید.", reply_markup=cancel_markup())
        return
    if dtype == "hourly":
        set_state(admin_id, "create_discount_hourly_hours", {"value": value})
        send_message(chat_id, f"⏰ تا چند ساعت دیگر منقضی شود؟ (۱ تا {MAX_DISCOUNT_HOURS})", reply_markup=cancel_markup())
    elif dtype == "occasion":
        set_state(admin_id, "create_discount_occasion_date", {"value": value})
        send_message(chat_id, "📅 تاریخ مناسبت را وارد کنید: (مثال: 2025-03-21)", reply_markup=cancel_markup())
    else:
        code = create_discount_code(dtype, value, True, admin_id, max_uses=100)
        clear_state(admin_id)
        audit_admin_action(admin_id, "create_discount", code, f"type={dtype} value={value}")
        send_message(chat_id, f"✅ کد تخفیف ویژه ساخته شد!\n\n🎟 کد: `{code}`\nمقدار: {value}٪")


def _state_discount_value(state: dict):
    value = (state.get("data") or {}).get("value")
    return value if isinstance(value, int) and 1 <= value <= 100 else None


def handle_create_discount_hours(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    hours = parse_int_input(message.get("text"), 1, MAX_DISCOUNT_HOURS)
    if hours is None:
        send_message(chat_id, f"❌ عدد ساعت معتبر (۱ تا {MAX_DISCOUNT_HOURS}) وارد کنید.", reply_markup=cancel_markup())
        return
    value = _state_discount_value(state)
    clear_state(admin_id)
    if value is None:
        send_message(chat_id, "❌ اطلاعات جریان ناقص است؛ دوباره از پنل تخفیف شروع کنید.")
        return
    expires = (datetime.now() + timedelta(hours=hours)).isoformat()
    code = create_discount_code("hourly", value, True, admin_id, max_uses=1000, expires_at=expires)
    audit_admin_action(admin_id, "create_discount", code, f"type=hourly value={value} hours={hours}")
    send_message(chat_id, f"✅ کد تخفیف ساعتی ساخته شد!\n\n🎟 کد: `{code}`\nمقدار: {value}٪\n⏰ انقضا: {expires[:16]}")


def handle_create_discount_date(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    raw = (message.get("text") or "").strip()
    try:
        occasion_date = datetime.strptime(raw, "%Y-%m-%d")
    except ValueError:
        send_message(chat_id, "❌ فرمت تاریخ اشتباه است. مثال: 2025-03-21", reply_markup=cancel_markup())
        return
    value = _state_discount_value(state)
    clear_state(admin_id)
    if value is None:
        send_message(chat_id, "❌ اطلاعات جریان ناقص است؛ دوباره از پنل تخفیف شروع کنید.")
        return
    expires = occasion_date.isoformat()
    code = create_discount_code("occasion", value, True, admin_id, max_uses=1000, expires_at=expires)
    audit_admin_action(admin_id, "create_discount", code, f"type=occasion value={value} until={raw}")
    send_message(chat_id, f"✅ کد تخفیف مناسبتی ساخته شد!\n\n🎟 کد: `{code}`\nمقدار: {value}٪\n📅 انقضا: {raw}")


def handle_list_discounts(query: dict):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        codes = conn.execute("SELECT * FROM discount_codes ORDER BY id DESC LIMIT 20").fetchall()
    text = "🎟 *لیست کدهای تخفیف*\n\n"
    for c in codes:
        status_dc = "✅ فعال" if c["is_active"] else "❌ غیرفعال"
        text += f"`{_md_code(c['code'])}` - {c['value']}{'%' if c['is_percent'] else 'T'} - {status_dc} ({c['used_count']}/{c['max_uses']})\n"
    edit_message(query["message"]["chat"]["id"], query["message"]["message_id"], text,
                 reply_markup=inline_keyboard([[("🔙 تخفیف‌ها", "discount_panel")]]))
