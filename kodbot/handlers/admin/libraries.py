"""
مدیریت کتابخانه‌های نصب‌شده از پنل مدیر.
"""

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.handlers.admin.users import handle_admin_user_detail
from kodbot.utils.files import _md_code


def handle_admin_libraries_menu(query: dict):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        libs = conn.execute("SELECT * FROM library_installs WHERE status='installed' ORDER BY installed_at DESC LIMIT 30").fetchall()
    if not libs:
        edit_message(chat_id, msg_id, "📦 *مدیریت کتابخانه‌ها*\n\nهنوز کتابخانه‌ای نصب نشده است.", reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_manage_menu")]]))
        return
    buttons = []
    for l in libs:
        buttons.append([(f"{l['library_name']} - {l['user_id']}", f"admin_library_detail:{l['id']}")])
    buttons.append([("🔙 پنل مدیریت", "admin_manage_menu")])
    edit_message(chat_id, msg_id, "📦 *مدیریت کتابخانه‌ها*\n\nیکی را انتخاب کنید:", reply_markup=inline_keyboard(buttons))


def handle_admin_library_detail(query: dict, lib_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        row = conn.execute("SELECT li.*, u.full_name, u.username FROM library_installs li LEFT JOIN users u ON li.user_id=u.user_id WHERE li.id=?", (lib_id,)).fetchone()
    if not row:
        answer_callback(query["id"], "یافت نشد!", True)
        return
    mirror_text = f"`{_md_code(row['mirror_url'])}`" if row["mirror_url"] else "پیش‌فرض"
    text = (
        f"📦 *{md_escape(row['library_name'])}*\n\n"
        f"کاربر: {md_escape(row['full_name'] or row['user_id'])} (`{row['user_id']}`)\n"
        f"یوزرنیم: @{md_escape(row['username'] or 'ندارد')}\n"
        f"وضعیت: {md_escape(row['status'])}\n"
        f"میرور: {mirror_text}"
    )
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([
        [("🗑 حذف کتابخانه", f"admin_delete_library:{lib_id}"), ("👤 صاحب کتابخانه", f"admin_library_owner:{row['user_id']}")],
        [("🔙 کتابخانه", "admin_libraries_menu")]
    ]))


def handle_admin_delete_library(query: dict, lib_id: int):
    """فقط رکورد library_installs حذف می‌شود (سهمیه‌ی کاربر آزاد می‌شود)؛ بسته روی مفسر مشترک است
    و عمداً uninstall نمی‌شود، چون ربات‌های دیگر و خود کدبات ممکن است به آن وابسته باشند."""
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        deleted = conn.execute("DELETE FROM library_installs WHERE id=?", (lib_id,)).rowcount
    if not deleted:
        answer_callback(query["id"], "یافت نشد!", True)
    else:
        answer_callback(query["id"], "✅ رکورد کتابخانه حذف شد (بسته‌ی نصب‌شده روی سرور حذف نمی‌شود).", True)
    handle_admin_libraries_menu(query)


def handle_admin_library_owner(query: dict, user_id_target: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    handle_admin_user_detail(query, user_id_target)
