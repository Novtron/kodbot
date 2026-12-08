"""
مدیریت کاربران.
"""

from kodbot.access.admins import is_admin
from kodbot.access.plans import resolve_plan_key
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import _send_md_safe, md_escape
from kodbot.config import settings
from kodbot.config.plans import PLANS
from kodbot.core.background import _run_async
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup, parse_int_input
from kodbot.services.hosting.lifecycle import stop_bot_service
from kodbot.services.points import add_points

MAX_POINTS_INPUT = 10 ** 9
MAX_USER_ID = 10 ** 15

BLOCK_REASONS = {
    "malicious_code": "تلاش برای اجرای کد مخرب",
    "temp_block": "مسدودی موقت",
    "rules_violation": "نقض قوانین",
}
# با این دلیل ربات‌های در حال اجرای کاربر هم متوقف می‌شوند (کد مخرب نباید روی سرور ادامه دهد).
STOP_BOTS_REASONS = {"malicious_code"}


def _plan_label(u) -> str:
    """نام پلن مؤثر؛ اگر پلن ذخیره‌شده منقضی شده باشد، آن هم ذکر می‌شود."""
    effective = resolve_plan_key(u)
    raw = u["plan"] or "free"
    label = PLANS.get(effective, {}).get("name", effective)
    if raw != effective:
        label += f" (منقضی‌شده: {md_escape(PLANS.get(raw, {}).get('name', raw))})"
    elif effective != "free" and u["plan_expires_at"]:
        label += f" (تا {str(u['plan_expires_at'])[:10]})"
    return label


def _user_card(admin_id: int, u: dict):
    """متن و دکمه‌های کارت مدیریتی یک کاربر (مشترک بین جستجو و جزئیات)."""
    uid = u["user_id"]
    with get_db() as conn:
        bot_count = conn.execute("SELECT COUNT(*) as c FROM deployed_bots WHERE user_id=?", (uid,)).fetchone()["c"]
        lib_count = conn.execute("SELECT COUNT(*) as c FROM library_installs WHERE user_id=? AND status='installed'", (uid,)).fetchone()["c"]
    item_count = (u.get("extra_bots") or 0) + (u.get("extra_libraries") or 0) + (u.get("extra_memory_mb") or 0) // 100
    status = "✅ فعال" if u["is_active"] and not u["is_blocked"] else ("🔴 مسدود" if u["is_blocked"] else "⏳ غیرفعال")
    text = (
        f"👤 *{md_escape(u['full_name'])}*\n"
        f"آیدی عددی: `{uid}`\n"
        f"یوزرنیم: @{md_escape(u['username'] or 'ندارد')}\n"
        f"وضعیت: {status}\n"
        f"پلن: {_plan_label(u)}\n"
        f"امتیاز: *{u['points']}*\n"
        f"ربات‌ها: {bot_count} | کتابخانه‌ها: {lib_count}\n"
        f"دعوت‌ها: {u['invite_count']}\n"
        f"آیتم‌های خریداری: {item_count}\n"
        f"کل خرید: {(u['total_spent'] or 0):,} تومان\n"
        f"عضویت: {u['joined_at'][:10] if u['joined_at'] else 'نامشخص'}"
    )
    buttons = [
        [("📩 ارسال پیام", f"admin_send_user:{uid}"), ("🎁 هدیه امتیاز", f"admin_gift_points:{uid}")],
        [("➖ کسر امتیاز", f"admin_deduct_points:{uid}"), ("♻️ تغییر پلن", f"admin_change_plan:{uid}")],
        [("🔴 مسدود کردن", f"admin_block_user:{uid}"), ("✅ رفع مسدودی", f"admin_unblock_user:{uid}")],
    ]
    if admin_id in settings.BASE_ADMIN_IDS and not is_admin(uid):
        buttons.append([("➕ افزودن به عنوان مدیر", f"admin_make_manager:{uid}")])
    buttons.append([("🔙 لیست کاربران", "view_users_list:0"), ("🔙 مدیریت کاربران", "user_management")])
    return text, buttons


def _get_user_row(target_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id=?", (target_id,)).fetchone()
    return dict(row) if row else None


def handle_user_management(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(user_id):
        return
    edit_message(chat_id, msg_id, "👥 *مدیریت کاربران*\n\nیک گزینه را انتخاب کنید:", reply_markup=inline_keyboard([
        [("🔍 جستجوی کاربر", "search_user_prompt"), ("📋 مشاهده کاربران", "view_users_list:0")],
        [("🔙 پنل مدیریت", "admin_panel")]
    ]))


def handle_search_user_prompt(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(user_id):
        return

    set_state(user_id, "admin_search_user")
    edit_message(
        chat_id, msg_id,
        "🔍 *جستجوی کاربر*\n\nآیدی عددی یا یوزرنیم کاربر مورد نظر را ارسال کنید:",
        reply_markup=cancel_markup()
    )


def handle_view_users_list(query: dict, page: int = 0):
    """نمایش لیست ۳۰ تایی کاربران با صفحه‌بندی"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(user_id):
        return

    page_size = 30
    offset = page * page_size

    with get_db() as conn:
        total_count = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
        users_page = conn.execute(
            "SELECT user_id, username, plan, plan_expires_at, is_active, is_blocked FROM users ORDER BY user_id DESC LIMIT ? OFFSET ?",
            (page_size, offset)
        ).fetchall()

    if not users_page:
        edit_message(chat_id, msg_id, "❌ کاربری یافت نشد.",
                     reply_markup=inline_keyboard([[("🔙 مدیریت کاربران", "user_management")]]))
        return

    buttons = []
    for u_row in users_page:
        plan_key = resolve_plan_key(u_row)
        status_icon = "🔴" if u_row["is_blocked"] else ("✅" if u_row["is_active"] else "⏳")
        plan_icon = {"free": "🟢", "basic": "🟡", "professional": "🔴", "enterprise": "⚫"}.get(plan_key, "❓")
        uname = f"@{u_row['username']}" if u_row["username"] else "بدون یوزرنیم"
        btn_label = f"{status_icon} {u_row['user_id']} | {uname} | {plan_icon}{plan_key}"
        buttons.append([(btn_label, f"admin_user_detail:{u_row['user_id']}")])

    nav_buttons = []
    if page > 0:
        nav_buttons.append(("◀️ صفحه قبل", f"view_users_list:{page - 1}"))
    total_pages = (total_count + page_size - 1) // page_size
    if (page + 1) < total_pages:
        nav_buttons.append(("صفحه بعد ▶️", f"view_users_list:{page + 1}"))
    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append([("🔙 مدیریت کاربران", "user_management")])

    edit_message(
        chat_id, msg_id,
        f"📋 *لیست کاربران*\n\n"
        f"صفحه {page + 1} از {total_pages} | کل: {total_count} کاربر\n"
        f"(روی آیدی هر کاربر بزنید برای مدیریت)",
        reply_markup=inline_keyboard(buttons)
    )


def handle_admin_search_user(message: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]

    if not is_admin(admin_id):
        return

    query_text = (message.get("text") or "").strip()
    target_id = parse_int_input(query_text, 1, MAX_USER_ID)
    uname = query_text.lstrip("@").strip()
    if target_id is None and not uname:
        # پیام بدون متن (عکس/استیکر) نباید با username='' کاربر تصادفی بدون یوزرنیم را نشان دهد.
        send_message(chat_id, "❌ آیدی عددی یا یوزرنیم را به‌صورت متن بفرستید.", reply_markup=cancel_markup())
        return

    with get_db() as conn:
        if target_id is not None:
            row = conn.execute("SELECT * FROM users WHERE user_id=?", (target_id,)).fetchone()
        else:
            row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()

    if not row:
        send_message(chat_id, "❌ کاربر یافت نشد. آیدی/یوزرنیم دیگری بفرستید یا انصراف دهید.",
                     reply_markup=cancel_markup())
        return

    clear_state(admin_id)
    text, buttons = _user_card(admin_id, dict(row))
    send_message(chat_id, text, reply_markup=inline_keyboard(buttons))


def handle_admin_user_detail(query: dict, target_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    u = _get_user_row(target_id)
    if not u:
        answer_callback(query["id"], "کاربر یافت نشد!", True)
        return
    text, buttons = _user_card(admin_id, u)
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_admin_block_user(query: dict, target_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    edit_message(
        chat_id, msg_id,
        f"🔴 *مسدود کردن کاربر `{target_id}`*\n\nدلیل مسدودی را انتخاب کنید:",
        reply_markup=inline_keyboard([
            [("🦠 کد مخرب (ربات‌ها هم متوقف می‌شوند)", f"block_confirm:{target_id}:malicious_code")],
            [("⏰ مسدودی موقت", f"block_confirm:{target_id}:temp_block")],
            [("🚫 تخلف قوانین", f"block_confirm:{target_id}:rules_violation")],
            [("🔙 بازگشت", "admin_panel")]
        ])
    )


def _stop_user_bots(user_id: int) -> int:
    """توقف ربات‌های running کاربر در پس‌زمینه (status=stopped تا watchdog دوباره اجرا نکند)."""
    with get_db() as conn:
        bot_ids = [r["id"] for r in conn.execute(
            "SELECT id FROM deployed_bots WHERE user_id=? AND status='running'", (user_id,)).fetchall()]

    def stop_all():
        for bot_id in bot_ids:
            res = stop_bot_service(bot_id)
            if not res.get("ok"):
                log.warning(f"توقف ربات {bot_id} کاربر مسدود {user_id} ناموفق: {res.get('error')}")

    if bot_ids:
        _run_async(stop_all)
    return len(bot_ids)


def handle_block_confirm(query: dict, target_id: int, reason: str):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return
    reason_text = BLOCK_REASONS.get(reason)
    if not reason_text:
        answer_callback(query["id"], "دلیل نامعتبر!", True)
        return
    if is_admin(target_id):
        answer_callback(query["id"], "مدیران را نمی‌توان مسدود کرد.", True)
        return

    with get_db() as conn:
        cur = conn.execute(
            "UPDATE users SET is_blocked=1, block_reason=? WHERE user_id=?",
            (reason_text, target_id)
        )
    if cur.rowcount != 1:
        answer_callback(query["id"], "کاربر یافت نشد!", True)
        return

    stopped = _stop_user_bots(target_id) if reason in STOP_BOTS_REASONS else 0
    audit_admin_action(admin_id, "block_user", target_id, f"reason={reason} bots_stopped={stopped}")
    extra = f"\n⏹ {stopped} ربات در حال اجرا متوقف می‌شود." if stopped else ""
    edit_message(
        chat_id, msg_id,
        f"✅ کاربر `{target_id}` مسدود شد.\nدلیل: {reason_text}{extra}",
        reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_panel")]])
    )
    send_message(
        target_id,
        f"❌ *حساب شما مسدود شده.*\n\nدلیل: {reason_text}\n\nبرای رفع مسدودی با پشتیبانی تماس بگیرید."
    )


def handle_admin_unblock_user(query: dict, target_id: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE users SET is_blocked=0, block_reason=NULL WHERE user_id=? AND is_blocked=1", (target_id,))
    if cur.rowcount != 1:
        answer_callback(query["id"], "کاربر یافت نشد یا مسدود نیست.", True)
        return
    audit_admin_action(admin_id, "unblock_user", target_id)
    answer_callback(query["id"], "✅ رفع مسدودی انجام شد.", True)
    send_message(target_id, "✅ حساب شما رفع مسدودی شد. می‌توانید از ربات استفاده کنید.")


def _target_prompt(query: dict, target_id: int, state: str, prompt: str):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    if not _get_user_row(target_id):
        answer_callback(query["id"], "کاربر یافت نشد!", True)
        return
    set_state(admin_id, state, {"target_id": target_id})
    send_message(query["message"]["chat"]["id"], prompt, reply_markup=cancel_markup())


def handle_admin_gift_points_prompt(query: dict, target_id: int):
    _target_prompt(query, target_id, "admin_gift_points",
                   f"🎁 تعداد امتیاز هدیه به کاربر `{target_id}` را وارد کنید:")


def handle_admin_deduct_points_prompt(query: dict, target_id: int):
    _target_prompt(query, target_id, "admin_deduct_points",
                   f"➖ تعداد امتیاز کسر از کاربر `{target_id}` را وارد کنید:")


def handle_admin_send_user_prompt(query: dict, target_id: int):
    _target_prompt(query, target_id, "admin_send_user_msg",
                   f"💬 پیام برای کاربر `{target_id}` را وارد کنید:")


def handle_admin_gift_points_input(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    amount = parse_int_input(message.get("text"), 1, MAX_POINTS_INPUT)
    if amount is None:
        send_message(chat_id, f"❌ عدد معتبر (۱ تا {MAX_POINTS_INPUT:,}) وارد کنید.", reply_markup=cancel_markup())
        return
    target_id = state["data"].get("target_id")
    clear_state(admin_id)
    if not _get_user_row(target_id):
        send_message(chat_id, "❌ کاربر یافت نشد.")
        return
    add_points(target_id, amount, "هدیه از مدیر")
    audit_admin_action(admin_id, "gift_points", target_id, f"amount={amount}")
    send_message(target_id, f"🎁 {amount} امتیاز از طرف مدیر به شما هدیه داده شد!")
    send_message(chat_id, f"✅ {amount} امتیاز به کاربر `{target_id}` داده شد.")


def handle_admin_deduct_points_input(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    amount = parse_int_input(message.get("text"), 1, MAX_POINTS_INPUT)
    if amount is None:
        send_message(chat_id, f"❌ عدد معتبر (۱ تا {MAX_POINTS_INPUT:,}) وارد کنید.", reply_markup=cancel_markup())
        return
    target_id = state["data"].get("target_id")
    clear_state(admin_id)
    with get_db() as conn:
        cur = conn.execute("UPDATE users SET points = MAX(0, points - ?) WHERE user_id=?", (amount, target_id))
    if cur.rowcount != 1:
        send_message(chat_id, "❌ کاربر یافت نشد.")
        return
    audit_admin_action(admin_id, "deduct_points", target_id, f"amount={amount}")
    send_message(target_id, f"➖ *{amount}* امتیاز از حساب شما توسط مدیر کسر شد.")
    send_message(chat_id, f"✅ {amount} امتیاز از کاربر `{target_id}` کسر شد.")


def handle_admin_send_user_input(message: dict, state: dict):
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    text = (message.get("text") or "").strip()
    if not text:
        send_message(chat_id, "❌ پیام باید متن باشد.", reply_markup=cancel_markup())
        return
    target_id = state["data"].get("target_id")
    clear_state(admin_id)
    res = _send_md_safe(target_id, f"📩 *پیام از مدیر:*\n\n{text}")
    audit_admin_action(admin_id, "message_user", target_id, f"delivered={bool(res.get('ok'))}")
    if res.get("ok"):
        send_message(chat_id, "✅ پیام ارسال شد.")
    else:
        send_message(chat_id, "⚠️ ارسال پیام ناموفق بود (ممکن است کاربر ربات را بسته باشد).")


def handle_admin_change_plan(query: dict, target_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    buttons = []
    for plan_key, plan_data in PLANS.items():
        buttons.append([(f"{plan_data['name']}", f"set_user_plan:{target_id}:{plan_key}")])
    buttons.append([("🔙 بازگشت", "user_management")])

    edit_message(
        chat_id, msg_id,
        f"♻️ *تغییر پلن کاربر `{target_id}`*\n\nپلن جدید را انتخاب کنید:",
        reply_markup=inline_keyboard(buttons)
    )


def handle_set_user_plan(query: dict, target_id: int, plan_key: str):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    if plan_key not in PLANS:
        answer_callback(query["id"], "پلن نامعتبر!", True)
        return

    # پلن دستی مدیر بدون انقضاست (NULL)؛ تاریخ انقضای پلن قبلی نباید آن را فوراً free کند.
    with get_db() as conn:
        cur = conn.execute("UPDATE users SET plan=?, plan_expires_at=NULL WHERE user_id=?", (plan_key, target_id))
    if cur.rowcount != 1:
        answer_callback(query["id"], "کاربر یافت نشد!", True)
        return

    audit_admin_action(admin_id, "set_plan", target_id, f"plan={plan_key}")
    plan_name = PLANS[plan_key]["name"]
    edit_message(
        chat_id, msg_id,
        f"✅ پلن کاربر `{target_id}` به *{plan_name}* (بدون تاریخ انقضا) تغییر یافت.",
        reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_panel")]])
    )
    send_message(target_id, f"♻️ پلن شما توسط مدیر به *{plan_name}* تغییر یافت.")
