"""
فروشگاه آیتم با امتیاز.
"""

from kodbot.access.plans import get_effective_plan_key
from kodbot.bale.client import answer_callback, edit_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.config.plans import SHOP_ITEM_COLUMNS, SHOP_ITEMS
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.users import get_user
from kodbot.services.points import get_points


def handle_shop_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    u = get_user(user_id)
    points = u["points"] if u else 0
    plan = get_effective_plan_key(u)

    text = f"🏪 *فروشگاه آیتم*\n\n💰 امتیاز شما: *{points}*\n\n"
    buttons = []
    for key, item in SHOP_ITEMS.items():
        cost = item["points"].get(plan)
        if cost is None:
            continue
        btn_text = f"{item['name']} - {cost} امتیاز"
        buttons.append([(btn_text, f"buy_item:{key}")])

    buttons.append([("🔙 بازگشت", "main_menu")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_buy_item(query: dict, item_key: str):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    u = get_user(user_id)
    plan = get_effective_plan_key(u)
    item = SHOP_ITEMS.get(item_key)

    if not item:
        answer_callback(query["id"], "آیتم یافت نشد!", True)
        return

    cost = item["points"].get(plan)
    if cost is None:
        answer_callback(query["id"], "در پلن شما این آیتم موجود نیست!", True)
        return

    column, amount = item.get("column"), item.get("amount")
    if column not in SHOP_ITEM_COLUMNS or not isinstance(amount, int) or amount <= 0:
        log.error(f"آیتم فروشگاه {item_key!r} ستون/مقدار معتبر ندارد؛ خرید انجام نشد.")
        answer_callback(query["id"], "این آیتم در حال حاضر قابل خرید نیست.", True)
        return

    if not u or u["points"] < cost:
        edit_message(
            chat_id, msg_id,
            f"❌ امتیاز کافی ندارید!\n\nنیاز: *{cost}*\nموجودی: *{u['points'] if u else 0}*",
            reply_markup=inline_keyboard([[("🔙 فروشگاه", "shop_menu")]])
        )
        return

    # کسر امتیاز و تحویل آیتم در یک UPDATE شرطی: یا هر دو انجام می‌شوند یا هیچ‌کدام.
    # نام ستون فقط از allowlist ثابت SHOP_ITEM_COLUMNS می‌آید.
    with get_db() as conn:
        cur = conn.execute(
            f"UPDATE users SET points = points - ?, {column} = {column} + ? WHERE user_id=? AND points >= ?",
            (cost, amount, user_id, cost)
        )
        bought = cur.rowcount == 1
    if not bought:
        answer_callback(query["id"], "خطا در کسر امتیاز!", True)
        return

    edit_message(
        chat_id, msg_id,
        f"✅ *آیتم خریداری شد!*\n\n{item['name']} به حساب شما اضافه شد.\n💰 امتیاز باقی‌مانده: *{get_points(user_id)}*",
        reply_markup=inline_keyboard([[("🔙 فروشگاه", "shop_menu")]])
    )
