"""
درخواست‌های در انتظار و تأیید/رد درخواست سازمانی.
"""

import json

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.handlers.admin import audit_admin_action
from kodbot.services.request_locks import claim_pending_request
from kodbot.ui.menus import main_menu
from kodbot.utils.files import _md_code

REQUESTS_PAGE_SIZE = 20
TYPE_FA = {"deploy": "🚀 استقرار", "deploy_update": "🔄 آپدیت", "install_lib": "📦 نصب", "enterprise": "⚫ سازمانی"}


def handle_pending_requests(query: dict, page: int = 0):
    """درخواست‌های pending، قدیمی‌ترین اول (منتظرترین‌ها پنهان نمانند)، با صفحه‌بندی و شمارش واقعی."""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    page = max(0, int(page or 0))
    with get_db() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM pending_requests WHERE status='pending'").fetchone()["c"]
        reqs = conn.execute(
            "SELECT pr.*, u.full_name FROM pending_requests pr LEFT JOIN users u ON pr.user_id=u.user_id "
            "WHERE pr.status='pending' ORDER BY pr.created_at ASC, pr.id ASC LIMIT ? OFFSET ?",
            (REQUESTS_PAGE_SIZE, page * REQUESTS_PAGE_SIZE)
        ).fetchall()

    if not reqs:
        edit_message(
            chat_id, msg_id,
            "✅ هیچ درخواست در انتظاری وجود ندارد.",
            reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_panel")]])
        )
        return

    buttons = [[(f"{TYPE_FA.get(r['type'], r['type'])} - {r['full_name'] or r['user_id']}", f"view_request:{r['id']}")]
               for r in reqs]
    nav = []
    if page > 0:
        nav.append(("◀️ قبلی", f"pending_requests:{page - 1}"))
    if (page + 1) * REQUESTS_PAGE_SIZE < total:
        nav.append(("بعدی ▶️", f"pending_requests:{page + 1}"))
    if nav:
        buttons.append(nav)
    buttons.append([("🔙 پنل مدیریت", "admin_panel")])
    pages = (total + REQUESTS_PAGE_SIZE - 1) // REQUESTS_PAGE_SIZE

    edit_message(
        chat_id, msg_id,
        f"⏳ *درخواست‌های در انتظار* ({total} درخواست) — صفحه {page + 1}/{pages}:",
        reply_markup=inline_keyboard(buttons)
    )


def handle_view_request(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    with get_db() as conn:
        req = conn.execute(
            "SELECT pr.*, u.full_name FROM pending_requests pr LEFT JOIN users u ON pr.user_id=u.user_id WHERE pr.id=?",
            (req_id,)
        ).fetchone()

    if not req:
        answer_callback(query["id"], "درخواست یافت نشد!", True)
        return

    try:
        req_data = json.loads(req["data"] or "{}")
    except (TypeError, ValueError):
        req_data = {}
    if not isinstance(req_data, dict):
        req_data = {"data": req_data}
    text = (f"📋 *درخواست #{req_id}*\n\nنوع: {md_escape(req['type'])}\n"
            f"کاربر: {md_escape(req['full_name'])} (`{req['user_id']}`)\nوضعیت: {md_escape(req['status'])}\n\n")
    for k, v in req_data.items():
        text += f"• {md_escape(k)}: `{_md_code(v)}`\n"

    type_approve_map = {
        "deploy": f"admin_approve_deploy:{req_id}",
        "deploy_update": f"admin_approve_update:{req_id}",
        "install_lib": f"admin_approve_lib:{req_id}",
        "enterprise": f"admin_approve_enterprise:{req_id}"
    }
    type_reject_map = {
        "deploy": f"admin_reject_deploy:{req_id}",
        "deploy_update": f"admin_reject_update:{req_id}",
        "install_lib": f"admin_reject_lib:{req_id}",
        "enterprise": f"admin_reject_enterprise:{req_id}"
    }

    edit_message(
        chat_id, msg_id,
        text,
        reply_markup=inline_keyboard([
            [("✅ تایید", type_approve_map.get(req["type"], "noop")), ("❌ رد", type_reject_map.get(req["type"], "noop"))],
            [("🔙 درخواست‌ها", "pending_requests")]
        ])
    )


def handle_admin_approve_enterprise(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return

    # تصاحب + ارتقای پلن در یک تراکنش؛ فقط درخواست pending از نوع enterprise.
    # plan_expires_at=NULL: پلن اعطایی مدیر منقضی نمی‌شود (تاریخ کهنه‌ی پلن قبلی آن را فوراً free نکند).
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        req = claim_pending_request(req_id, "enterprise", "approved", conn=conn)
        if req:
            conn.execute(
                "UPDATE users SET plan='enterprise', plan_expires_at=NULL, is_active=1 WHERE user_id=?",
                (req["user_id"],)
            )

    if not req:
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده یا سازمانی نیست!", True)
        return

    user_id = req["user_id"]
    audit_admin_action(admin_id, "enterprise_approve", req_id, f"user={user_id}")
    edit_message(chat_id, msg_id,
                 f"✅ درخواست سازمانی کاربر `{user_id}` تایید و پلن ارتقا یافت.",
                 reply_markup=inline_keyboard([[("✅ تایید شد", "noop")]]))

    send_message(
        user_id,
        "🎉 *درخواست پنل سازمانی شما تایید شد!*\n\n"
        "✅ حساب شما به پلن *سازمانی* ارتقا یافت.\n"
        "به زودی تیم پشتیبانی با شما تماس می‌گیرد.",
        reply_markup=main_menu(user_id)
    )


def handle_admin_reject_enterprise(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return

    req = claim_pending_request(req_id, "enterprise", "rejected")
    if not req:
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده یا سازمانی نیست!", True)
        return

    user_id = req["user_id"]
    audit_admin_action(admin_id, "enterprise_reject", req_id, f"user={user_id}")
    edit_message(chat_id, msg_id,
                 f"❌ درخواست سازمانی کاربر `{user_id}` رد شد.",
                 reply_markup=inline_keyboard([[("❌ رد شد", "noop")]]))

    send_message(user_id,
                 "❌ *متأسفانه درخواست پنل سازمانی شما در این مرحله تایید نشد.*\n\n"
                 "برای اطلاعات بیشتر یا ارسال مجدد درخواست، با پشتیبانی تماس بگیرید.")
