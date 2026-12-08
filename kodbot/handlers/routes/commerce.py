"""
جدول مسیر دامنه‌ی فروشگاه/اشتراک.
"""

from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.db.user_state import clear_state, set_state
from kodbot.handlers.commerce.shop import handle_buy_item, handle_shop_menu
from kodbot.handlers.commerce.subscription import (
    handle_checkout,
    handle_pay_now,
    handle_sub_menu,
    handle_view_plan,
)
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow
from kodbot.handlers.routes.base import NOT_HANDLED, cb_parts
from kodbot.services.discounts import create_discount_code, discount_amount_off, validate_discount_code
from kodbot.services.payments import get_purchasable_subscription
from kodbot.services.points import spend_points

_INVALID_REQUEST = "درخواست نامعتبر است."


def route_callback(query, user_id, data, chat_id, msg_id, u):
    """مسیریابی callbackهای فروشگاه، اشتراک، پرداخت و کد تخفیف کاربر.

    اگر callback به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if data == "shop_menu":
        handle_shop_menu(query)
    elif data.startswith("buy_item:"):
        parts = cb_parts(data, 2)
        if not parts:
            answer_callback(query["id"], _INVALID_REQUEST, True)
            return
        handle_buy_item(query, parts[1])
    elif data == "sub_menu":
        handle_sub_menu(query)
    elif data.startswith("view_plan:"):
        parts = cb_parts(data, 2)
        if not parts:
            answer_callback(query["id"], _INVALID_REQUEST, True)
            return
        handle_view_plan(query, parts[1])
    elif data.startswith("checkout:"):
        parts = cb_parts(data, 3)
        if not parts:
            answer_callback(query["id"], _INVALID_REQUEST, True)
            return
        handle_checkout(query, parts[1], parts[2])
    elif data == "pay_now":
        handle_pay_now(query)
    elif data == "redeem_points_discount":
        if not u or u["points"] < 50:
            answer_callback(query["id"], "حداقل ۵۰ امتیاز نیاز است!", True)
            return
        if spend_points(user_id, 50):
            dc = create_discount_code("points_redemption", 10, True, user_id, max_uses=1)
            answer_callback(query["id"], f"✅ کد تخفیف: {dc}", True)
            send_message(chat_id, f"🎟 کد تخفیف ۱۰٪ شما:\n`{dc}`\n\nاین کد یک‌بار مصرف است.")
    elif data.startswith("enter_discount:"):
        parts = cb_parts(data, 3)
        # plan/duration از callback فقط وقتی پذیرفته می‌شود که همان گارد checkout را پاس کند (قیمت مثبت).
        if not parts or not get_purchasable_subscription(parts[1], parts[2]):
            answer_callback(query["id"], "پلن یا دوره‌ی اشتراک نامعتبر است.", True)
            return
        start_managed_flow(user_id, "enter_discount_code", {"plan": parts[1], "duration": parts[2]})
        edit_message(chat_id, msg_id, "🎟 کد تخفیف خود را وارد کنید:",
                     reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]]))
    else:
        return NOT_HANDLED


def route_state(message, user, user_id, chat_id, text, username, full_name, u, state, st):
    """مسیریابی state ورود کد تخفیف.

    اگر state به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if st == "enter_discount_code":
        plan = state["data"].get("plan")
        duration = state["data"].get("duration")
        sub = get_purchasable_subscription(plan, duration)
        if not sub:
            clear_state(user_id)
            send_message(chat_id, "❌ جلسه‌ی خرید نامعتبر است. دوباره از منوی اشتراک اقدام کنید.")
            return
        code = (text or "").strip().upper()[:64]
        valid, discount_val, dc_obj = validate_discount_code(code, user_id, plan)
        if valid and isinstance(dc_obj, dict):
            # کد اینجا مصرف نمی‌شود (انصراف نباید کد را بسوزاند)؛ هنگام صدور فاکتور و pre_checkout دوباره
            # اعتبارسنجی و فقط هنگام فعال‌سازی، اتمی مصرف می‌شود.
            amount_off = discount_amount_off(dc_obj, sub["price"])
            final_price = sub["price"] - amount_off
            set_state(user_id, "awaiting_payment", {
                "plan": plan, "duration": duration,
                "final_price": final_price, "discount_code_id": dc_obj["id"], "amount_off": amount_off
            })
            send_message(
                chat_id,
                f"✅ کد تخفیف اعمال شد!\n\n"
                f"تخفیف: *{discount_val}{'٪' if dc_obj['is_percent'] else ' تومان'}*\n"
                f"قیمت نهایی: *{final_price:,} تومان*",
                reply_markup=inline_keyboard([
                    [("💰 پرداخت", "pay_now")],
                    [("❌ انصراف", CANCEL_FLOW_CALLBACK)]
                ])
            )
            return
        send_message(chat_id, f"❌ {dc_obj if isinstance(dc_obj, str) else 'کد نامعتبر'}")
        clear_state(user_id)
    else:
        return NOT_HANDLED
