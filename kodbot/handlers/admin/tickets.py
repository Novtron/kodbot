"""
مدیریت تیکت‌ها.
"""

from datetime import datetime

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import _send_md_safe, md_escape
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup

TICKETS_PAGE_SIZE = 15


def handle_tickets_admin(query: dict, page: int = 0):
    """تیکت‌های باز، قدیمی‌ترین اول، با صفحه‌بندی و شمارش واقعی."""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    page = max(0, int(page or 0))
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM tickets WHERE status='open'").fetchone()["c"]
        tickets = conn.execute(
            "SELECT t.*, u.full_name FROM tickets t LEFT JOIN users u ON t.user_id=u.user_id "
            "WHERE t.status='open' ORDER BY t.created_at ASC, t.id ASC LIMIT ? OFFSET ?",
            (TICKETS_PAGE_SIZE, page * TICKETS_PAGE_SIZE)
        ).fetchall()

    if not tickets:
        edit_message(chat_id, msg_id, "✅ تیکت باز وجود ندارد.", reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_panel")]]))
        return

    buttons = [[(f"#{t['id']} - {t['full_name'] or t['user_id']} - {(t['subject'] or '')[:20]}", f"admin_view_ticket:{t['id']}")]
               for t in tickets]
    nav = []
    if page > 0:
        nav.append(("◀️ قبلی", f"tickets_admin:{page - 1}"))
    if (page + 1) * TICKETS_PAGE_SIZE < total:
        nav.append(("بعدی ▶️", f"tickets_admin:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([("🔙 پنل مدیریت", "admin_panel")])
    pages = (total + TICKETS_PAGE_SIZE - 1) // TICKETS_PAGE_SIZE
    edit_message(chat_id, msg_id, f"🎫 *تیکت‌های باز* ({total} تیکت) — صفحه {page + 1}/{pages}:",
                 reply_markup=inline_keyboard(buttons))


def handle_admin_view_ticket(query: dict, ticket_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    with get_db() as conn:
        t = conn.execute(
            "SELECT t.*, u.full_name, u.username FROM tickets t LEFT JOIN users u ON t.user_id=u.user_id WHERE t.id=?",
            (ticket_id,)
        ).fetchone()

    if not t:
        answer_callback(query["id"], "تیکت یافت نشد!", True)
        return

    text = (
        f"🎫 *تیکت #{t['id']}*\n\n"
        f"👤 کاربر: {md_escape(t['full_name'])} (@{md_escape(t['username'] or 'ندارد')})\n"
        f"📌 موضوع: {md_escape(t['subject'])}\n"
        f"📝 پیام:\n{md_escape(t['message'])}\n\n"
        f"🕐 ارسال: {t['created_at'][:16] if t['created_at'] else 'نامشخص'}"
    )

    # state پاسخ فقط با دکمه‌ی «پاسخ دادن» تنظیم می‌شود تا پیام‌های بعدیِ مدیر ناخواسته پاسخ تیکت نشوند.
    edit_message(
        chat_id, msg_id,
        text,
        reply_markup=inline_keyboard([
            [("💬 پاسخ دادن", f"admin_reply_ticket:{ticket_id}")],
            [("✅ بستن تیکت", f"admin_close_ticket:{ticket_id}")],
            [("🔙 تیکت‌ها", "tickets_admin")]
        ])
    )


def handle_admin_reply_ticket_prompt(query: dict, ticket_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        t = conn.execute("SELECT user_id, status FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not t:
        answer_callback(query["id"], "تیکت یافت نشد!", True)
        return
    if t["status"] == "closed":
        answer_callback(query["id"], "این تیکت بسته شده است.", True)
        return
    set_state(admin_id, "admin_reply_ticket", {"ticket_id": ticket_id, "user_id": t["user_id"]})
    send_message(chat_id, f"💬 پاسخ تیکت #{ticket_id} را وارد کنید:", reply_markup=cancel_markup())


def handle_admin_reply_ticket_input(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    text = (message.get("text") or "").strip()
    if not text:
        send_message(chat_id, "❌ پاسخ باید متن باشد.", reply_markup=cancel_markup())
        return
    ticket_id = state["data"].get("ticket_id")
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE tickets SET reply=?, replied_by=?, replied_at=?, status='answered' WHERE id=? AND status!='closed'",
            (text, admin_id, datetime.now().isoformat(), ticket_id)
        )
        updated = cur.rowcount == 1
        row = conn.execute("SELECT user_id FROM tickets WHERE id=?", (ticket_id,)).fetchone() if updated else None
    clear_state(admin_id)
    if not updated or not row:
        send_message(chat_id, "❌ تیکت یافت نشد یا بسته شده است؛ پاسخی ثبت نشد.")
        return
    audit_admin_action(admin_id, "ticket_reply", ticket_id)
    res = _send_md_safe(row["user_id"], f"💬 *پاسخ تیکت #{ticket_id}:*\n\n{text}")
    if res.get("ok"):
        send_message(chat_id, "✅ پاسخ ثبت و ارسال شد.")
    else:
        send_message(chat_id, "⚠️ پاسخ ثبت شد ولی ارسال پیام به کاربر ناموفق بود (ممکن است ربات را بسته باشد).")


def handle_admin_close_ticket(query: dict, ticket_id: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        cur = conn.execute("UPDATE tickets SET status='closed' WHERE id=? AND status!='closed'", (ticket_id,))
    if cur.rowcount != 1:
        answer_callback(query["id"], "تیکت یافت نشد یا قبلاً بسته شده است.", True)
        return
    audit_admin_action(admin_id, "ticket_close", ticket_id)
    answer_callback(query["id"], "✅ تیکت بسته شد.", True)
