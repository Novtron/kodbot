"""
فروشگاه ربات سمت کاربر.
"""

from datetime import datetime

from kodbot.access.admins import get_admin_ids, is_admin
from kodbot.access.membership import is_active_user
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.db.user_state import get_state, pop_state_if, set_state
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow
from kodbot.utils.files import _md_code

DISPLAY_NAME_MAX = 64
PROMO_TEXT_MAX = 500
DESCRIPTION_MAX = 1000


def handle_bot_store_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not (is_active_user(user_id) or is_admin(user_id)):
        answer_callback(query["id"], "ابتدا باید فعال باشید.", True)
        return
    edit_message(chat_id, msg_id, "🪄 *بازو استور*\n\nیکی از گزینه‌ها را انتخاب کنید:", reply_markup=inline_keyboard([
        [("📝 کاندید", "bot_store_candidate"), ("⭐ بازوهای منتخب", "bot_store_selected")],
        [("🔙 بازگشت", "main_menu")]
    ]))


def handle_bot_store_candidate(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    with get_db() as conn:
        bots = conn.execute("SELECT * FROM deployed_bots WHERE user_id=? AND status='running' ORDER BY id DESC", (user_id,)).fetchall()
    if not bots:
        edit_message(chat_id, msg_id, "هیچ ربات مستقرِ موفقی برای کاندید کردن پیدا نشد.", reply_markup=inline_keyboard([[("🔙 بازگشت", "bot_store")]]))
        return
    buttons = [[(f"{b['bot_name']}", f"bot_store_pick:{b['id']}")] for b in bots]
    buttons.append([("🔙 بازگشت", "bot_store")])
    edit_message(chat_id, msg_id, "ربات مورد نظر را انتخاب کنید:", reply_markup=inline_keyboard(buttons))


def handle_bot_store_pick(query: dict, bot_id: int):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    with get_db() as conn:
        bot = conn.execute("SELECT * FROM deployed_bots WHERE id=? AND user_id=? AND status='running'", (bot_id, user_id)).fetchone()
    if not bot:
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return
    start_managed_flow(user_id, "bot_store_display_name", {"bot_id": bot_id, "bot_name": bot["bot_name"], "file_path": bot["file_path"]})
    edit_message(
        chat_id, msg_id,
        f"✅ ربات `{_md_code(bot['bot_name'])}` انتخاب شد.\n\nاسم نمایشی/تبلیغاتی را ارسال کنید (حداکثر {DISPLAY_NAME_MAX} کاراکتر):",
        reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]])
    )


def handle_bot_store_selected(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM featured_bots ORDER BY approved_at DESC LIMIT 30").fetchall()
    if not rows:
        edit_message(chat_id, msg_id, "هنوز بازوی منتخبی ثبت نشده است.", reply_markup=inline_keyboard([[("🔙 بازگشت", "bot_store")]]))
        return
    buttons = [[(f"⭐ {r['display_name']}", f"bot_store_featured:{r['id']}")] for r in rows]
    buttons.append([("🔙 بازگشت", "bot_store")])
    edit_message(chat_id, msg_id, "⭐ *بازوهای منتخب*\n\nیکی را انتخاب کنید:", reply_markup=inline_keyboard(buttons))


def _read_text_field(message: dict, max_len: int, error: str):
    """متن پیام کاربر یا None (پس از ارسال پیام خطا) اگر خالی یا بلندتر از سقف باشد."""
    value = (message.get("text") or "").strip()
    if not value:
        send_message(message["chat"]["id"], error)
        return None
    if len(value) > max_len:
        send_message(message["chat"]["id"], f"❌ حداکثر {max_len} کاراکتر مجاز است؛ کوتاه‌تر ارسال کنید.")
        return None
    return value


def handle_bot_store_display_name(message: dict):
    user_id = message["from"]["id"]
    st = get_state(user_id)
    if st["state"] != "bot_store_display_name":
        return False
    name = _read_text_field(message, DISPLAY_NAME_MAX, "❌ نام معتبر نیست.")
    if name is None:
        return True
    st["data"]["display_name"] = name
    set_state(user_id, "bot_store_promo_text", st["data"])
    send_message(message["chat"]["id"], f"متن تبلیغاتی را ارسال کنید (حداکثر {PROMO_TEXT_MAX} کاراکتر):")
    return True


def handle_bot_store_promo_text(message: dict):
    user_id = message["from"]["id"]
    st = get_state(user_id)
    if st["state"] != "bot_store_promo_text":
        return False
    promo = _read_text_field(message, PROMO_TEXT_MAX, "❌ متن تبلیغاتی معتبر نیست.")
    if promo is None:
        return True
    st["data"]["promo_text"] = promo
    set_state(user_id, "bot_store_description", st["data"])
    send_message(message["chat"]["id"], f"توضیح ربات و مشکلی که حل می‌کند را بنویسید (حداکثر {DESCRIPTION_MAX} کاراکتر):")
    return True


def handle_bot_store_description(message: dict):
    user_id = message["from"]["id"]
    st = get_state(user_id)
    if st["state"] != "bot_store_description":
        return False
    desc = _read_text_field(message, DESCRIPTION_MAX, "❌ توضیح معتبر نیست.")
    if desc is None:
        return True
    data = st["data"]
    data["description"] = desc
    set_state(user_id, "bot_store_confirm", data)
    text = (
        f"🪄 *تأیید کاندید بازو*\n\n"
        f"ربات: `{_md_code(data.get('bot_name'))}`\n"
        f"اسم نمایشی: `{_md_code(data.get('display_name'))}`\n"
        f"متن تبلیغاتی: {md_escape(data.get('promo_text'))}\n"
        f"توضیح: {md_escape(desc)}\n\n"
        f"روی تأیید بزنید:"
    )
    send_message(message["chat"]["id"], text, reply_markup=inline_keyboard([[("✅ تایید", "bot_store_submit"), ("❌ انصراف", CANCEL_FLOW_CALLBACK)]]))
    return True


def handle_bot_store_submit(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    # state یک‌بار مصرف می‌شود تا کلیک تکراری روی «تایید» درخواست دوم نسازد.
    data = pop_state_if(user_id, "bot_store_confirm")
    if data is None or not data.get("bot_id"):
        answer_callback(query["id"], "وضعیت نامعتبر!", True)
        return
    bot_id = data["bot_id"]
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        bot = conn.execute("SELECT * FROM deployed_bots WHERE id=? AND user_id=?", (bot_id, user_id)).fetchone()
        if not bot:
            answer_callback(query["id"], "ربات یافت نشد!", True)
            return
        pending = conn.execute(
            "SELECT id FROM bot_store_submissions WHERE user_id=? AND bot_id=? AND status='pending'",
            (user_id, bot_id)
        ).fetchone()
        if pending:
            answer_callback(query["id"], "برای این ربات یک درخواست در انتظار بررسی دارید.", True)
            return
        cur = conn.execute(
            "INSERT INTO bot_store_submissions (user_id, bot_id, bot_name, display_name, promo_text, description, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (user_id, bot_id, bot["bot_name"], data.get("display_name"), data.get("promo_text"), data.get("description"), "pending", datetime.now().isoformat())
        )
        req_id = cur.lastrowid

    req_text = (
        f"🪄 *درخواست بازو استور*\n\n"
        f"کاربر: `{user_id}`\n"
        f"ربات: `{_md_code(bot['bot_name'])}`\n"
        f"اسم نمایشی: `{_md_code(data.get('display_name'))}`\n"
        f"متن تبلیغاتی: {md_escape(data.get('promo_text'))}\n"
        f"توضیح: {md_escape(data.get('description'))}"
    )
    for aid in get_admin_ids():
        send_message(
            aid,
            req_text,
            reply_markup=inline_keyboard([
                [("✅ تایید", f"botstore_approve:{req_id}"), ("❌ رد", f"botstore_reject:{req_id}")]
            ])
        )

    send_message(chat_id, "✅ درخواست بازو استور ثبت شد و برای مدیران ارسال شد.", reply_markup=inline_keyboard([[("🔙 بازو استور", "bot_store")]]))


def handle_bot_store_featured(query: dict, fid: int):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    with get_db() as conn:
        row = conn.execute("SELECT * FROM featured_bots WHERE id=?", (fid,)).fetchone()
    if not row:
        answer_callback(query["id"], "یافت نشد!", True)
        return
    text = (
        f"⭐ *{md_escape(row['display_name'])}*\n\n"
        f"ربات: `{_md_code(row['bot_name'])}`\n"
        f"توضیحات: {md_escape(row['description'])}\n\n"
        f"متن تبلیغاتی:\n{md_escape(row['promo_text'])}"
    )
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([[("🔙 بازو استور", "bot_store")]]))
