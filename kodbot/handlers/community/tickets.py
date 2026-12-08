"""
تیکت پشتیبانی سمت کاربر.
"""

from kodbot.access.plans import get_effective_plan
from kodbot.bale.client import answer_callback, edit_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow

TICKET_SUBJECT_MAX = 100
TICKET_MESSAGE_MAX = 2000


def open_ticket_limit(user_id: int):
    """سقف تیکت‌های باز هم‌زمان از پلن مؤثر؛ None یعنی نامحدود."""
    limit = get_effective_plan(user_id).get("max_support_tickets")
    if limit is None or limit < 0:
        return None
    return int(limit)


def count_open_tickets(conn, user_id: int) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS c FROM tickets WHERE user_id=? AND status='open'", (user_id,)
    ).fetchone()["c"]


def handle_ticket_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        tickets = conn.execute(
            "SELECT * FROM tickets WHERE user_id=? ORDER BY created_at DESC LIMIT 10",
            (user_id,)
        ).fetchall()

    text = "🎫 *سیستم پشتیبانی*\n\n"
    if tickets:
        text += "تیکت‌های شما:\n"
        for t in tickets:
            status_icon = {"open": "🟡", "answered": "🟢", "closed": "⚫"}.get(t["status"], "❓")
            text += f"{status_icon} #{t['id']} - {md_escape((t['subject'] or '')[:30])}\n"
    else:
        text += "هنوز تیکتی ندارید."

    edit_message(
        chat_id, msg_id,
        text,
        reply_markup=inline_keyboard([
            [("✏️ تیکت", "new_ticket")],
            [("🔙 بازگشت", "main_menu")]
        ])
    )


def handle_new_ticket(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    limit = open_ticket_limit(user_id)
    if limit is not None:
        with get_db() as conn:
            if count_open_tickets(conn, user_id) >= limit:
                answer_callback(
                    query["id"],
                    f"حداکثر {limit} تیکت باز در پلن شما مجاز است؛ پس از پاسخ به تیکت‌های قبلی دوباره تلاش کنید.",
                    True
                )
                return

    start_managed_flow(user_id, "ticket_subject")
    edit_message(
        chat_id, msg_id,
        "🎫 *تیکت جدید*\n\nموضوع تیکت را وارد کنید:",
        reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]])
    )
