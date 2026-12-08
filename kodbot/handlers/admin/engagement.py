"""
مدیریت چالش‌ها و قرعه‌کشی.
"""

from datetime import datetime

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.db.user_state import pop_state_if, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup, parse_int_input
from kodbot.services.broadcast import start_broadcast
from kodbot.services.lottery import draw_lottery

MAX_TITLE_LEN = 200
MAX_DESC_LEN = 3000
MAX_MIN_POINTS = 10 ** 9
UNLIMITED_DEADLINE = "نامحدود"


def _text_input(message: dict, max_len: int):
    text = (message.get("text") or "").strip()
    return text if 0 < len(text) <= max_len else None


def handle_challenge_admin(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    edit_message(
        chat_id, msg_id,
        "🏆 *مدیریت چالش‌های کد*",
        reply_markup=inline_keyboard([
            [("➕ چالش جدید", "new_challenge"), ("📋 لیست چالش‌ها", "list_challenges_admin")],
            [("🔙 پنل مدیریت", "admin_panel")]
        ])
    )


def handle_list_challenges_admin(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    with get_db() as conn:
        challenges = conn.execute(
            "SELECT * FROM code_challenges ORDER BY created_at DESC LIMIT 20"
        ).fetchall()

    if not challenges:
        edit_message(chat_id, msg_id, "هیچ چالشی وجود ندارد.", reply_markup=inline_keyboard([[("🔙 بازگشت", "challenge_admin")]]))
        return

    text = "📋 *لیست چالش‌ها*\n\n"
    for c in challenges:
        status_icon = {"active": "🟢", "closed": "🔴", "finished": "⚫"}.get(c["status"], "❓")
        text += f"{status_icon} #{c['id']} - {md_escape(c['title'])}\n"

    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([[("🔙 بازگشت", "challenge_admin")]]))


def handle_lottery_admin(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    edit_message(
        chat_id, msg_id,
        "🎪 *مدیریت قرعه‌کشی*",
        reply_markup=inline_keyboard([
            [("➕ قرعه‌کشی جدید", "new_lottery"), ("🎲 انجام قرعه‌کشی", "draw_lottery")],
            [("🔙 پنل مدیریت", "admin_panel")]
        ])
    )


# ─── قرعه‌کشی ───
def handle_new_lottery_prompt(query: dict):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "new_lottery_title")
    send_message(query["message"]["chat"]["id"], "🎪 *قرعه‌کشی جدید*\n\nعنوان قرعه‌کشی را وارد کنید:",
                 reply_markup=cancel_markup())


def handle_new_lottery_title(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    title = _text_input(message, MAX_TITLE_LEN)
    if title is None:
        send_message(chat_id, f"❌ عنوان متنی (حداکثر {MAX_TITLE_LEN} کاراکتر) بفرستید.", reply_markup=cancel_markup())
        return
    set_state(admin_id, "new_lottery_prize", {"title": title})
    send_message(chat_id, f"🎪 عنوان: *{md_escape(title)}*\n\nجایزه قرعه‌کشی را وارد کنید:", reply_markup=cancel_markup())


def handle_new_lottery_prize(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    prize = _text_input(message, MAX_TITLE_LEN)
    if prize is None:
        send_message(chat_id, f"❌ جایزه را به‌صورت متن (حداکثر {MAX_TITLE_LEN} کاراکتر) بفرستید.", reply_markup=cancel_markup())
        return
    data = dict(state.get("data") or {})
    data["prize"] = prize
    set_state(admin_id, "new_lottery_min_points", data)
    send_message(chat_id, f"🎁 جایزه: *{md_escape(prize)}*\n\nحداقل امتیاز لازم برای شرکت: (۰ برای همه)",
                 reply_markup=cancel_markup())


def handle_new_lottery_min_points(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    min_points = parse_int_input(message.get("text"), 0, MAX_MIN_POINTS)
    if min_points is None:
        send_message(chat_id, "❌ عدد معتبر (۰ یا بیشتر) وارد کنید.", reply_markup=cancel_markup())
        return
    data = pop_state_if(admin_id, "new_lottery_min_points")
    if not data or not data.get("title") or not data.get("prize"):
        send_message(chat_id, "❌ اطلاعات جریان ناقص است؛ دوباره از «قرعه‌کشی جدید» شروع کنید.")
        return
    with get_db() as conn:
        conn.execute(
            "INSERT INTO lotteries (title, prize, min_points, created_by, created_at) VALUES (?,?,?,?,?)",
            (data["title"], data["prize"], min_points, admin_id, datetime.now().isoformat())
        )
    audit_admin_action(admin_id, "create_lottery", data["title"])
    send_message(chat_id, f"✅ قرعه‌کشی *{md_escape(data['title'])}* ایجاد شد!",
                 reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_panel")]]))


def handle_draw_lottery_menu(query: dict):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        lotteries = conn.execute("SELECT * FROM lotteries WHERE status='active'").fetchall()
    if not lotteries:
        answer_callback(query["id"], "قرعه‌کشی فعالی وجود ندارد!", True)
        return
    buttons = [[(f"🎪 {lot['title']}", f"do_draw:{lot['id']}")] for lot in lotteries]
    buttons.append([("🔙 بازگشت", "lottery_admin")])
    edit_message(query["message"]["chat"]["id"], query["message"]["message_id"],
                 "کدام قرعه‌کشی را انجام دهم؟", reply_markup=inline_keyboard(buttons))


def handle_do_draw(query: dict, lottery_id: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    status = draw_lottery(lottery_id, admin_id)
    audit_admin_action(admin_id, "draw_lottery", lottery_id, f"status={status}")
    answer_callback(query["id"], "✅ قرعه‌کشی انجام شد." if status == "drawn" else "⚠️ قرعه‌کشی انجام نشد.")


# ─── چالش ───
def handle_new_challenge_prompt(query: dict):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "new_challenge_title")
    send_message(query["message"]["chat"]["id"], "🏆 *چالش جدید*\n\nعنوان چالش را وارد کنید:",
                 reply_markup=cancel_markup())


def handle_new_challenge_title(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    title = _text_input(message, MAX_TITLE_LEN)
    if title is None:
        send_message(chat_id, f"❌ عنوان متنی (حداکثر {MAX_TITLE_LEN} کاراکتر) بفرستید.", reply_markup=cancel_markup())
        return
    set_state(admin_id, "new_challenge_desc", {"title": title})
    send_message(chat_id, f"🏆 عنوان: *{md_escape(title)}*\n\nتوضیحات چالش را وارد کنید:", reply_markup=cancel_markup())


def handle_new_challenge_desc(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    desc = _text_input(message, MAX_DESC_LEN)
    if desc is None:
        send_message(chat_id, f"❌ توضیحات متنی (حداکثر {MAX_DESC_LEN} کاراکتر) بفرستید.", reply_markup=cancel_markup())
        return
    data = dict(state.get("data") or {})
    data["desc"] = desc
    set_state(admin_id, "new_challenge_deadline", data)
    send_message(chat_id, f"📝 توضیح: {md_escape(desc[:50])}...\n\n⏰ مهلت (تاریخ، مثال: 2025-04-01) یا «{UNLIMITED_DEADLINE}»:",
                 reply_markup=cancel_markup())


def handle_new_challenge_deadline(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    raw = (message.get("text") or "").strip()
    if raw == UNLIMITED_DEADLINE:
        deadline = None
    else:
        try:
            deadline = datetime.strptime(raw, "%Y-%m-%d").strftime("%Y-%m-%d")
        except ValueError:
            send_message(chat_id, f"❌ تاریخ را به شکل 2025-04-01 یا «{UNLIMITED_DEADLINE}» بفرستید.",
                         reply_markup=cancel_markup())
            return
    # تصاحب اتمی: دو پیام هم‌زمان دو چالش و دو اعلان همگانی نسازند.
    data = pop_state_if(admin_id, "new_challenge_deadline")
    if not data or not data.get("title") or not data.get("desc"):
        send_message(chat_id, "❌ اطلاعات جریان ناقص است؛ دوباره از «چالش جدید» شروع کنید.")
        return
    with get_db() as conn:
        conn.execute(
            "INSERT INTO code_challenges (title, description, deadline, created_by, created_at) VALUES (?,?,?,?,?)",
            (data["title"], data["desc"], deadline, admin_id, datetime.now().isoformat())
        )
    audit_admin_action(admin_id, "create_challenge", data["title"])
    send_message(chat_id, f"✅ چالش *{md_escape(data['title'])}* ایجاد شد!\n⏳ اعلان همگانی در پس‌زمینه ارسال می‌شود.")
    start_broadcast(f"🏆 *چالش جدید!*\n\n{data['title']}\n\n{data['desc'][:200]}\n\nبرای شرکت: /start",
                    retries=2, notify_chat_id=chat_id, label="اعلان چالش جدید")
