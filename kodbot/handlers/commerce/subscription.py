"""
اشتراک، پرداخت و ارتقای پلن.
"""

from kodbot.access.plans import get_effective_plan_key
from kodbot.bale.client import answer_callback, api, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.config.plans import PLANS, duration_label
from kodbot.core.logger import log
from kodbot.db.user_state import pop_state_if, set_state
from kodbot.db.users import get_user
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow
from kodbot.services.payments import (
    cancel_invoice,
    complete_free_invoice,
    create_invoice,
    get_purchasable_subscription,
    process_successful_payment,
    send_invoice,
    validate_pre_checkout,
)


def handle_sub_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    current_plan = get_effective_plan_key(get_user(user_id))

    text = f"💳 *خرید اشتراک*\n\nپلن فعلی: *{PLANS[current_plan]['name']}*\n\nپلن مورد نظر را انتخاب کنید:"
    buttons = []
    for plan_key, plan_data in PLANS.items():
        if plan_key == "free":
            continue
        if plan_key == "enterprise":
            buttons.append([(f"{plan_data['name']} - مذاکره‌ای", f"view_plan:{plan_key}")])
        else:
            min_price = min(v["price"] for v in plan_data["subscriptions"].values())
            buttons.append([(f"{plan_data['name']} - از {min_price:,} تومان", f"view_plan:{plan_key}")])

    buttons.append([("🔙 بازگشت", "main_menu")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_view_plan(query: dict, plan_key: str):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    plan = PLANS.get(plan_key)
    if not plan:
        answer_callback(query["id"], "پلن یافت نشد!", True)
        return

    text = f"*{plan['name']}*\n\n"
    text += f"🤖 حداکثر ربات: {'نامحدود' if plan['max_bots']==-1 else plan['max_bots']}\n"
    text += f"💾 حافظه: {plan['max_memory_mb']} MB\n"
    text += f"📋 نگهداری لاگ: {plan['log_retention_days']} روز\n"
    text += f"📦 کتابخانه: {'نامحدود' if plan['max_libraries']==-1 else plan['max_libraries']}\n"
    text += f"🌐 پهنای باند: {plan['monthly_bandwidth_gb']} GB/ماه\n\n"
    text += "💰 *قیمت‌ها:*\n"

    buttons = []
    for dur, sub in plan["subscriptions"].items():
        label = duration_label(dur)
        price = sub["price"]
        if price == -1:
            text += f"• {label}: مذاکره‌ای\n"
        else:
            fake_price = int(price * 1.05)
            text += f"• {label}: ~~{fake_price:,}~~ *{price:,}* تومان 🏷\n"
            buttons.append([(f"خرید {label} - {price:,}T", f"checkout:{plan_key}:{dur}")])

    if plan_key == "enterprise":
        buttons.append([("📞 تماس با مدیر", "enterprise_request")])

    buttons.append([("🔙 بازگشت", "sub_menu")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_checkout(query: dict, plan_key: str, duration: str):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    plan = PLANS.get(plan_key)
    if not plan:
        answer_callback(query["id"], "پلن یافت نشد!", True)
        return

    sub = get_purchasable_subscription(plan_key, duration)
    if not sub:
        answer_callback(query["id"], "قیمت نامعتبر!", True)
        return
    price = sub["price"]

    # امنیت: هیچ مبلغ/تخفیفی در callback_data قرار نمی‌گیرد؛ فقط در state سمت سرور.
    start_managed_flow(user_id, "awaiting_payment", {
        "plan": plan_key, "duration": duration,
        "final_price": price, "discount_code_id": None, "amount_off": 0
    })

    edit_message(
        chat_id, msg_id,
        f"💳 *خرید اشتراک*\n\n"
        f"پلن: *{plan['name']}*\n"
        f"مدت: *{duration_label(duration)}*\n"
        f"قیمت: *{price:,} تومان*\n\n"
        f"آیا کد تخفیف دارید؟",
        reply_markup=inline_keyboard([
            [("🎟 وارد کردن کد تخفیف", f"enter_discount:{plan_key}:{duration}")],
            [("💰 پرداخت بدون تخفیف", "pay_now")],
            [("🔙 بازگشت", f"view_plan:{plan_key}")]
        ])
    )


def handle_pay_now(query: dict):
    """مبلغ و کد تخفیف فقط از state سمت سرور و قیمت فعلی پلن خوانده می‌شوند (نه callback_data).
    state با pop_state_if یک‌بار تصاحب می‌شود: کلیک‌های تکراری/هم‌زمان فاکتور یا فعال‌سازی دوم نمی‌سازند."""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    data = pop_state_if(user_id, "awaiting_payment")
    if data is None:
        answer_callback(query["id"], "جلسه پرداخت منقضی شده. دوباره از منوی اشتراک اقدام کنید.", True)
        return

    plan_key = data.get("plan")
    duration = data.get("duration")
    if not get_purchasable_subscription(plan_key, duration):
        answer_callback(query["id"], "پلن یا دوره‌ی اشتراک نامعتبر است.", True)
        return
    plan = PLANS[plan_key]

    invoice, error = create_invoice(user_id, plan_key, duration, data.get("discount_code_id"))
    if error:
        # کد تخفیف دیگر معتبر نیست: امکان پرداخت بدون تخفیف حفظ می‌شود.
        price = PLANS[plan_key]["subscriptions"][duration]["price"]
        set_state(user_id, "awaiting_payment", {
            "plan": plan_key, "duration": duration,
            "final_price": price, "discount_code_id": None, "amount_off": 0
        })
        send_message(
            chat_id, f"❌ {error}\n\nقیمت بدون تخفیف: *{price:,} تومان*",
            reply_markup=inline_keyboard([
                [("💰 پرداخت بدون تخفیف", "pay_now")],
                [("❌ انصراف", CANCEL_FLOW_CALLBACK)]
            ])
        )
        return

    # قیمت صفر (تخفیف ۱۰۰٪) به درگاه نمی‌رود؛ همان فعال‌سازی مشترک با مبلغ صفر.
    if invoice["amount"] <= 0:
        status = complete_free_invoice(invoice)
        if status == "activated":
            answer_callback(query["id"], "✅ به لطف تخفیف ۱۰۰٪، اشتراک شما رایگان فعال شد!")
        elif status == "duplicate":
            answer_callback(query["id"], "این اشتراک قبلاً فعال شده است.", True)
        else:
            answer_callback(query["id"], "❌ کد تخفیف دیگر قابل استفاده نیست. دوباره از منوی اشتراک اقدام کنید.", True)
        return

    result = send_invoice(
        chat_id,
        title=f"اشتراک {plan['name']}",
        description=f"خرید اشتراک {duration_label(duration)} - {plan['name']}",
        payload=invoice["nonce"],
        prices=[{"label": f"اشتراک {plan['name']}", "amount": invoice["total_amount"]}]
    )
    if not result.get("ok"):
        # خطای شبکه ممکن است بعد از تحویل فاکتور رخ داده باشد؛ فقط ردِ قطعی فاکتور را لغو می‌کند.
        if not result.get("network_error"):
            cancel_invoice(invoice["id"])
        set_state(user_id, "awaiting_payment", data)
        log.error(f"صدور فاکتور {invoice['id']} برای کاربر {user_id} ناموفق: "
                  f"{result.get('error_code')} {str(result.get('description') or result.get('error') or '')[:120]}")
        answer_callback(query["id"], "❌ صدور فاکتور ممکن نشد. چند لحظه دیگر دوباره «پرداخت» را بزنید.", True)


def handle_pre_checkout(update: dict):
    query = update.get("pre_checkout_query") or {}
    query_id = query.get("id")
    if not query_id:
        log.warning("pre_checkout_query بدون id نادیده گرفته شد.")
        return
    ok, error = validate_pre_checkout(query)
    answer = {"pre_checkout_query_id": query_id, "ok": ok}
    if not ok:
        answer["error_message"] = error
    api("answerPreCheckoutQuery", answer)


def handle_successful_payment(message: dict):
    user_id = (message.get("from") or {}).get("id")
    process_successful_payment(user_id, message.get("successful_payment") or {})


def handle_upgrade_plan_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    u = get_user(user_id)
    points = u["points"] if u else 0
    edit_message(chat_id, msg_id, f"🚀 *ارتقای پلن*\n\n💰 امتیاز شما: *{points}*\n\nانتخاب کنید:", reply_markup=inline_keyboard([
        [("🏪 فروشگاه آیتم", "shop_menu"), ("💳 خرید اشتراک", "sub_menu")],
        [("🎯 امتیازها", "points_menu")],
        [("🔙 بازگشت", "main_menu")]
    ]))
