"""
بررسی و تأیید/رد فروشگاه ربات.
"""

from datetime import datetime

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.handlers.admin import audit_admin_action
from kodbot.services.broadcast import start_broadcast
from kodbot.services.notifications import _notify_admins
from kodbot.services.request_locks import _mark_locked
from kodbot.utils.files import _md_code


def _bot_store_pending_rows(limit=30):
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM bot_store_submissions WHERE status='pending' ORDER BY created_at ASC LIMIT ?",
            (limit,)
        ).fetchall()


def handle_admin_bot_store(query: dict):
    """لیست درخواست‌های pending بازو استور با دکمه‌ی بررسی."""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    pending = _bot_store_pending_rows()
    with get_db() as conn:
        approved_count = conn.execute("SELECT COUNT(*) as c FROM featured_bots").fetchone()["c"]

    text = f"🪄 *مدیریت بازو استور*\n\n📝 در انتظار بررسی: *{len(pending)}*\n⭐ بازوی تایید‌شده: *{approved_count}*"
    buttons = []
    for row in pending[:10]:
        label = f"📝 {row['display_name'] or row['bot_name']} (#{row['id']})"
        buttons.append([(label, f"admin_botstore_review:{row['id']}")])
    buttons.append([("⭐ بازوهای منتخب", "bot_store_selected")])
    buttons.append([("🔙 بازگشت", "admin_manage_menu")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_admin_botstore_review(query: dict, req_id: int):
    """نمایش جزئیات یک درخواست بازو استور در انتظار، با دکمه تایید/رد."""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        row = conn.execute("SELECT * FROM bot_store_submissions WHERE id=?", (req_id,)).fetchone()
    if not row:
        answer_callback(query["id"], "درخواست یافت نشد!", True)
        return
    text = (
        f"🪄 *بررسی درخواست بازو استور #{req_id}*\n\n"
        f"کاربر: `{row['user_id']}`\n"
        f"ربات: `{_md_code(row['bot_name'])}`\n"
        f"اسم نمایشی: `{_md_code(row['display_name'])}`\n"
        f"متن تبلیغاتی: {md_escape(row['promo_text'])}\n"
        f"توضیح: {md_escape(row['description'])}\n"
        f"وضعیت: {row['status']}"
    )
    buttons = []
    if row["status"] == "pending":
        buttons.append([("✅ تایید", f"botstore_approve:{req_id}"), ("❌ رد", f"botstore_reject:{req_id}")])
    buttons.append([("🔙 بازگشت", "admin_bot_store")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def _decide_submission(req_id: int, decision: str, admin_id: int):
    """تصمیم اتمی روی یک درخواست: UPDATE شرطی (فقط pending) + قفل + featured_bots در یک تراکنش.
    خروجی: ردیف درخواست برای برنده‌ی رقابت، None اگر قبلاً رسیدگی شده یا ناموجود است."""
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE bot_store_submissions SET status=?, reviewed_by=?, reviewed_at=? WHERE id=? AND status='pending'",
            (decision, admin_id, now, req_id),
        )
        if cur.rowcount != 1:
            return None
        # مرجع تصاحب همان UPDATE شرطی است؛ قفل فقط سابقه‌ی «چه کسی» است. قفلِ جامانده از نسخه‌ی قبلی
        # (نوشتن ناموفق پس از قفل) نباید درخواست pending را برای همیشه غیرقابل‌رسیدگی کند.
        _mark_locked("botstore", req_id, decision, admin_id, conn=conn)
        row = dict(conn.execute("SELECT * FROM bot_store_submissions WHERE id=?", (req_id,)).fetchone())
        if decision == "approved":
            conn.execute(
                "INSERT INTO featured_bots (submission_id, user_id, bot_id, bot_name, display_name, promo_text, description, approved_by, approved_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (req_id, row["user_id"], row["bot_id"], row["bot_name"], row["display_name"], row["promo_text"], row["description"], admin_id, now, now)
            )
    return row


def handle_botstore_approve(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    row = _decide_submission(req_id, "approved", admin_id)
    if not row:
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده یا وجود ندارد.", True)
        return
    audit_admin_action(admin_id, "botstore_approve", req_id)
    bot_link = f"@{(row['bot_name'] or '').lstrip('@')}"
    start_broadcast(f"⭐ *بازوی منتخب جدید*\n\n{md_escape(row['promo_text'])}\n\nربات: `{_md_code(bot_link)}`",
                    retries=2, notify_chat_id=chat_id, label="معرفی بازوی منتخب")
    _notify_admins(f"✅ درخواست بازو استور #{req_id} توسط مدیر `{admin_id}` تایید شد.", exclude=admin_id)
    send_message(row["user_id"], f"🎉 *بازوی شما تایید شد!*\n\n{md_escape(row['display_name'])} اکنون در بازو استور قرار گرفت.")
    edit_message(chat_id, msg_id, f"✅ بازو استور #{req_id} تایید شد.\n⏳ ارسال همگانی در پس‌زمینه شروع شد؛ نتیجه جداگانه اعلام می‌شود.",
                 reply_markup=inline_keyboard([[("🔙 مدیریت بازو استور", "admin_bot_store")]]))


def handle_botstore_reject(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    row = _decide_submission(req_id, "rejected", admin_id)
    if not row:
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده یا وجود ندارد.", True)
        return
    audit_admin_action(admin_id, "botstore_reject", req_id)
    _notify_admins(f"❌ درخواست بازو استور #{req_id} توسط مدیر `{admin_id}` رد شد.", exclude=admin_id)
    send_message(row["user_id"], "❌ درخواست بازوی شما رد شد.")
    edit_message(chat_id, msg_id, f"❌ بازو استور #{req_id} رد شد.",
                 reply_markup=inline_keyboard([[("🔙 مدیریت بازو استور", "admin_bot_store")]]))
