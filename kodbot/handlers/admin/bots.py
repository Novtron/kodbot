"""
مدیریت ربات‌ها از پنل مدیر.
"""

from datetime import datetime
from pathlib import Path

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, pop_state_if, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup
from kodbot.handlers.admin.users import handle_admin_user_detail
from kodbot.handlers.hosting.common import BOT_STATUS_MAP, _status_dot
from kodbot.services.broadcast import start_broadcast
from kodbot.services.hosting.logs import _send_bot_log_html
from kodbot.utils.files import _md_code


def handle_admin_bots_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    edit_message(chat_id, msg_id, "🤖 *مدیریت ربات‌ها*\n\nیکی از گزینه‌ها را انتخاب کنید:", reply_markup=inline_keyboard([
        [("🔍 جستجوی ربات", "admin_search_bot_prompt"), ("📋 لیست ربات‌ها", "admin_bots_list:0")],
        [("🪄 بازو استور", "admin_bot_store"), ("🔙 پنل مدیریت", "admin_manage_menu")]
    ]))


def handle_admin_bots_list(query: dict, page: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    limit = 30
    offset = page * limit
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM deployed_bots ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
        total = conn.execute("SELECT COUNT(*) as c FROM deployed_bots").fetchone()["c"]
    if not rows:
        edit_message(chat_id, msg_id, "ربات یافت نشد.", reply_markup=inline_keyboard([[("🔙 مدیریت ربات‌ها", "admin_bots_menu")]]))
        return
    buttons = [[(f"{_status_dot(r['status'])} {r['bot_name']}", f"admin_bot_detail:{r['id']}")] for r in rows]
    nav = []
    if page > 0:
        nav.append(("⬅️ قبلی", f"admin_bots_list:{page-1}"))
    if offset + limit < total:
        nav.append(("بعدی ➡️", f"admin_bots_list:{page+1}"))
    if nav:
        buttons.append(nav)
    buttons.append([("🔙 مدیریت ربات‌ها", "admin_bots_menu")])
    edit_message(chat_id, msg_id, f"🤖 *لیست ربات‌ها*\n\nصفحه {page+1}", reply_markup=inline_keyboard(buttons))


def handle_admin_search_bot_prompt(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "admin_search_bot")
    edit_message(chat_id, msg_id, "🔍 *جستجوی ربات*\n\nاسم ربات یا بخشی از آن را ارسال کنید:", reply_markup=cancel_markup())


def handle_admin_search_bot_input(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    q = (message.get("text") or "").strip()
    with get_db() as conn:
        bots = conn.execute(
            "SELECT * FROM deployed_bots WHERE bot_name LIKE ? ORDER BY id DESC LIMIT 20",
            (f"%{q}%",)
        ).fetchall()
    clear_state(admin_id)
    if not bots:
        send_message(chat_id, "❌ ربات یافت نشد.")
        return
    buttons = [[(f"🤖 {b['bot_name']}", f"admin_bot_detail:{b['id']}")] for b in bots]
    buttons.append([("🔙 بازگشت", "admin_bots_menu")])
    send_message(chat_id, f"🔍 *نتایج جستجو برای «{md_escape(q)}»:*", reply_markup=inline_keyboard(buttons))


def handle_admin_bot_detail(query: dict, bot_id: int):
    """پنل مدیر برای یک ربات — Feature Parity کامل با پنل صاحب ربات (handle_bot_info)"""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        bot = conn.execute("SELECT * FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()
        if bot:
            owner = conn.execute("SELECT * FROM users WHERE user_id=?", (bot["user_id"],)).fetchone()
    if not bot:
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return
    status = BOT_STATUS_MAP.get(bot["status"], bot["status"])
    try:
        version = bot["deploy_version"] or 1
    except (KeyError, IndexError):
        version = 1
    text = (
        f"🤖 *{md_escape(bot['bot_name'])}*\n\n"
        f"وضعیت: {status}\n"
        f"صاحب: {md_escape(owner['full_name']) if owner else bot['user_id']} (`{bot['user_id']}`)\n"
        f"فایل: `{_md_code(Path(bot['file_path']).name) if bot['file_path'] else 'ندارد'}`\n"
        f"مستقر شده: {bot['deployed_at'] or 'نامشخص'}\n"
        f"نسخه‌ی استقرار: {version}"
    )
    buttons = [
        [("📋 مشاهده لاگ", f"view_log:{bot_id}"), ("⏹ توقف", f"admin_stop_bot:{bot_id}")],
        [("♻️ ری‌استارت", f"admin_restart_bot:{bot_id}"), ("🔁 استقرار دوباره", f"admin_redeploy_bot:{bot_id}")],
        [("🚀 استقرار جدید", f"bot_update:{bot_id}"), ("🗄 دیتابیس", f"admin_bot_db:{bot_id}")],
        [("🔐 متغیرهای محیطی", f"bot_env:{bot_id}"), ("📦 خروجی کامل (ZIP)", f"bot_full_export:{bot_id}")],
        [("🗑 حذف ربات", f"admin_delete_bot:{bot_id}")],
        [("🌐 دیدن لاگ HTML", f"admin_view_bot_log:{bot_id}"), ("🪄 افزودن به بازو استور", f"admin_promote_bot:{bot_id}")],
        [("👤 صاحب ربات", f"admin_bot_owner:{bot['user_id']}")],
        [("🔙 لیست ربات‌ها", "admin_bots_list:0")]
    ]
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_admin_bot_owner(query: dict, user_id: int):
    if not is_admin(query["from"]["id"]):
        return
    handle_admin_user_detail(query, user_id)


def handle_admin_promote_bot_prompt(query: dict, bot_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    set_state(admin_id, "admin_promote_bot", {"bot_id": bot_id})
    edit_message(chat_id, msg_id, "متن تبلیغاتی برای بازو استور را ارسال کنید:", reply_markup=cancel_markup())


def handle_admin_promote_bot(message: dict):
    admin_id = message["from"]["id"]
    if not is_admin(admin_id):
        return False
    chat_id = message["chat"]["id"]
    promo = (message.get("text") or "").strip()
    if not promo:
        send_message(chat_id, "❌ متن تبلیغاتی معتبر نیست.", reply_markup=cancel_markup())
        return True
    # تصاحب اتمی: پیام‌های هم‌زمان رکورد featured و همگانی تکراری نمی‌سازند.
    data = pop_state_if(admin_id, "admin_promote_bot")
    if data is None:
        return False
    bot_id = data.get("bot_id")
    now = datetime.now().isoformat()
    with get_db() as conn:
        bot = conn.execute("SELECT * FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()
        if bot:
            conn.execute("INSERT INTO featured_bots (submission_id, user_id, bot_id, bot_name, display_name, promo_text, description, approved_by, approved_at, created_at) VALUES (NULL,?,?,?,?,?,?,?,?,?)",
                         (bot["user_id"], bot_id, bot["bot_name"], bot["bot_name"], promo, "توسط مدیر به بازو استور اضافه شد.", admin_id, now, now))
    if not bot:
        send_message(chat_id, "❌ ربات یافت نشد.")
        return True
    audit_admin_action(admin_id, "promote_bot", bot_id)
    send_message(chat_id, "✅ بازو به استور افزوده شد.\n⏳ ارسال همگانی در پس‌زمینه شروع شد.")
    start_broadcast(f"⭐ *بازوی منتخب جدید*\n\n{promo}", retries=2, notify_chat_id=chat_id, label="معرفی بازوی منتخب")
    return True


def handle_admin_view_bot_log(query: dict, bot_id: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        bot = conn.execute("SELECT * FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()
    if not bot:
        answer_callback(query["id"], "لاگ یافت نشد!", True)
        return
    _send_bot_log_html(query["message"]["chat"]["id"], bot["bot_name"], bot["log_file"], f"📋 لاگ HTML ربات *{md_escape(bot['bot_name'])}*")
