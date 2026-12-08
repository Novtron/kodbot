"""
جدول مسیر امکانات کاربر: منوی اصلی، امتیاز، چالش، قرعه‌کشی، تیکت، پروفایل، فعال‌سازی،
فروشگاه ربات، درخواست سازمانی و منوهای اطلاعاتی.
"""

import json
import secrets
import time
from datetime import datetime

from kodbot.access.admins import get_admin_ids
from kodbot.access.membership import check_activation
from kodbot.bale.client import BaleDownloadError, answer_callback, download_bale_file, edit_message, send_document, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.config.constants import MB
from kodbot.config.paths import DATA_DIR
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, set_state
from kodbot.handlers.commerce.subscription import handle_upgrade_plan_menu
from kodbot.handlers.community.bot_store import (
    handle_bot_store_candidate,
    handle_bot_store_description,
    handle_bot_store_display_name,
    handle_bot_store_featured,
    handle_bot_store_menu,
    handle_bot_store_pick,
    handle_bot_store_promo_text,
    handle_bot_store_selected,
    handle_bot_store_submit,
)
from kodbot.handlers.community.challenges import (
    handle_challenge_lottery_menu,
    handle_challenges,
    handle_join_lottery,
    handle_join_lottery_points,
    handle_lottery_menu,
    handle_spend_lottery,
)
from kodbot.handlers.community.enterprise import handle_enterprise_request
from kodbot.handlers.community.info import (
    handle_about_main,
    handle_assistant_code_menu,
    handle_contact_team_menu,
    handle_help_guide,
    handle_news_main,
)
from kodbot.handlers.community.profile import (
    handle_about_me_menu,
    handle_my_profile,
    handle_points_menu,
    handle_top_users,
)
from kodbot.handlers.community.tickets import (
    TICKET_MESSAGE_MAX,
    TICKET_SUBJECT_MAX,
    count_open_tickets,
    handle_new_ticket,
    handle_ticket_menu,
    open_ticket_limit,
)
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow
from kodbot.handlers.routes.base import NOT_HANDLED, cb_int
from kodbot.services.invites import activate_user, get_invite_link
from kodbot.services.notifications import _notify_admins
from kodbot.ui.menus import main_menu
from kodbot.utils.files import _md_code

# هم‌متن router.INVALID_CALLBACK_TEXT؛ import از router حلقه‌ی import می‌سازد.
INVALID_CALLBACK_TEXT = "⚠️ درخواست نامعتبر است یا منقضی شده. از منوی اصلی دوباره تلاش کنید."

# فایل‌های ارسالی چالش در پوشه‌ی اختصاصی با نام تولیدی ذخیره می‌شوند (نام کاربر فقط نمایش داده می‌شود).
CHALLENGE_SUBMISSIONS_DIR = DATA_DIR / "challenge_submissions"
CHALLENGE_MAX_BYTES = 1 * MB
CHALLENGE_DOWNLOAD_TIMEOUT = 60.0

COMPANY_NAME_MAX = 100
ENTERPRISE_DESC_MAX = 1000
ENTERPRISE_MAX_USERS = 1_000_000

_CANCEL_KB = [[("❌ انصراف", CANCEL_FLOW_CALLBACK)]]


def _reject_bad_callback(user_id, data, chat_id):
    log.warning(f"callback نامعتبر از کاربر {user_id}: {str(data)[:64]!r}")
    send_message(chat_id, INVALID_CALLBACK_TEXT)


def _challenge_is_open(ch) -> bool:
    """چالش فعال و مهلت نگذشته (مهلت تا پایان همان روز معتبر است)."""
    if not ch or ch["status"] != "active":
        return False
    deadline = ch["deadline"]
    if not deadline:
        return True
    try:
        last_day = datetime.fromisoformat(str(deadline).strip()[:10]).date()
    except ValueError:
        # مهلت با قالب ناشناخته فقط نمایشی است؛ ارسال را به‌خاطر قالب مسدود نمی‌کنیم.
        log.warning(f"deadline نامعتبر برای چالش {ch['id']}: {str(deadline)[:32]!r}")
        return True
    return datetime.now().date() <= last_day


def _load_challenge(challenge_id):
    with get_db() as conn:
        return conn.execute("SELECT * FROM code_challenges WHERE id=?", (challenge_id,)).fetchone()


def _handle_challenge_submission(message, user_id, chat_id, u, state):
    challenge_id = (state.get("data") or {}).get("challenge_id")
    doc = message.get("document")
    if not doc:
        send_message(chat_id, "لطفاً فایل .py ارسال کنید.", reply_markup=inline_keyboard(_CANCEL_KB))
        return
    file_name = doc.get("file_name") or "code.py"
    if not file_name.lower().endswith(".py"):
        send_message(chat_id, "❌ فقط فایل .py پذیرفته می‌شود.", reply_markup=inline_keyboard(_CANCEL_KB))
        return
    size_hint = doc.get("file_size")
    if isinstance(size_hint, int) and size_hint > CHALLENGE_MAX_BYTES:
        send_message(chat_id, f"❌ حجم فایل بیشتر از {CHALLENGE_MAX_BYTES // 1024} KB است.", reply_markup=inline_keyboard(_CANCEL_KB))
        return

    ch = _load_challenge(challenge_id) if isinstance(challenge_id, int) else None
    if not _challenge_is_open(ch):
        clear_state(user_id)
        send_message(chat_id, "❌ این چالش دیگر فعال نیست یا مهلت آن تمام شده است.")
        return

    save_path = CHALLENGE_SUBMISSIONS_DIR / f"challenge_{challenge_id}_{user_id}_{int(time.time())}_{secrets.token_hex(4)}.py"
    try:
        download_bale_file(doc.get("file_id"), save_path, max_bytes=CHALLENGE_MAX_BYTES,
                           timeout=CHALLENGE_DOWNLOAD_TIMEOUT)
    except BaleDownloadError as e:
        log.warning(f"دانلود کد چالش {challenge_id} از کاربر {user_id} ناموفق: {e.reason}")
        clear_state(user_id)
        send_message(chat_id, f"❌ {e}")
        return

    with get_db() as conn:
        conn.execute(
            "INSERT INTO challenge_submissions (challenge_id, user_id, code_file, submitted_at) VALUES (?,?,?,?)",
            (challenge_id, user_id, str(save_path), datetime.now().isoformat())
        )
    clear_state(user_id)

    raw_name = (u["full_name"] if u and u["full_name"] else str(user_id))[:64]
    for admin_id in get_admin_ids():
        send_message(
            admin_id,
            f"📤 *ارسال کد چالش #{challenge_id}*\n\n👤 {md_escape(raw_name)}\n📁 `{_md_code(file_name[:100])}`"
        )
        send_document(admin_id, save_path, f"کد از {raw_name}")
    send_message(chat_id, "✅ کد شما به مدیر ارسال شد!")


def _handle_ticket_message(user_id, chat_id, text, u, state):
    subject = (state.get("data") or {}).get("subject") or ""
    limit = open_ticket_limit(user_id)
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if limit is not None and count_open_tickets(conn, user_id) >= limit:
            ticket_id = None
        else:
            cur = conn.execute(
                "INSERT INTO tickets (user_id, subject, message, created_at) VALUES (?,?,?,?)",
                (user_id, subject, text, datetime.now().isoformat())
            )
            ticket_id = cur.lastrowid
    clear_state(user_id)
    if ticket_id is None:
        send_message(chat_id, f"❌ حداکثر {limit} تیکت باز در پلن شما مجاز است.",
                     reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]]))
        return

    user_name = md_escape(u["full_name"] if u and u["full_name"] else str(user_id))
    for admin_id in get_admin_ids():
        send_message(
            admin_id,
            f"🎫 *تیکت جدید #{ticket_id}*\n\n"
            f"👤 {user_name}\n📌 {md_escape(subject)}\n\n{md_escape(text[:300])}",
            reply_markup=inline_keyboard([[("👁 مشاهده تیکت", f"admin_view_ticket:{ticket_id}")]])
        )
    send_message(chat_id, f"✅ تیکت #{ticket_id} ثبت شد. به زودی پاسخ می‌دهیم.", reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]]))


def _activation_reason_text(reason: str) -> str:
    if reason.startswith("need_invites:"):
        return f"هنوز شرایط کامل نشده: {reason.split(':', 1)[1]} دعوت دیگر لازم است."
    if reason == "need_channel":
        return "هنوز شرایط کامل نشده: ابتدا عضو کانال(های) اجباری شوید."
    return "هنوز شرایط فعال‌سازی کامل نشده است."


def route_callback(query, user_id, data, chat_id, msg_id, u):
    """مسیریابی callbackهای کاربر: منوی اصلی، امتیاز، چالش، قرعه‌کشی، تیکت، پروفایل، فعال‌سازی، فروشگاه ربات و منوهای اطلاعاتی.

    اگر callback به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if data == "main_menu":
        # router پیش از این‌جا هر جریان نیمه‌کاره را لغو کرده است (abort_any_flow).
        edit_message(chat_id, msg_id, "🏠 *منوی اصلی*\n\nانتخاب کنید:", reply_markup=main_menu(user_id))
    elif data == "points_menu":
        handle_points_menu(query)
    elif data == "top_users":
        handle_top_users(query)
    elif data == "challenges":
        handle_challenges(query)
    elif data == "lottery_menu":
        handle_lottery_menu(query)
    elif data.startswith("join_lottery:"):
        lottery_id = cb_int(data)
        if lottery_id is None:
            return _reject_bad_callback(user_id, data, chat_id)
        handle_join_lottery(query, lottery_id)
    elif data == "ticket_menu":
        handle_ticket_menu(query)
    elif data == "new_ticket":
        handle_new_ticket(query)
    elif data == "my_invite":
        invite_count = u["invite_count"] if u else 0
        link = get_invite_link(user_id)
        edit_message(
            chat_id, msg_id,
            f"🔗 *لینک دعوت شما*\n\n`{link}`\n\n"
            f"دعوت‌های موفق: *{invite_count}*\n"
            f"امتیاز هر دعوت: *۵ امتیاز*"
        )
    elif data == "my_profile":
        handle_my_profile(query)
    elif data == "my_stats":
        handle_my_profile(query)
    elif data in ("check_activation", "joined_channel"):
        # channel_joined را فقط check_activation پس از getChatMember موفق می‌نویسد (نه ادعای کاربر).
        ok, reason = check_activation(user_id)
        if ok and reason == "ready":
            activate_user(user_id)
        elif ok:
            answer_callback(query["id"], "✅ حساب شما فعال است.", True)
        else:
            answer_callback(query["id"], _activation_reason_text(reason), True)
    elif data.startswith("view_challenge:"):
        challenge_id = cb_int(data)
        if challenge_id is None:
            return _reject_bad_callback(user_id, data, chat_id)
        ch = _load_challenge(challenge_id)
        if ch:
            buttons = []
            if _challenge_is_open(ch):
                buttons.append([("📤 ارسال کد", f"submit_challenge:{challenge_id}")])
            buttons.append([("🔙 چالش‌ها", "challenges")])
            edit_message(
                chat_id, msg_id,
                f"🏆 *{md_escape(ch['title'])}*\n\n{ch['description']}\n\n⏰ مهلت: {ch['deadline'][:10] if ch['deadline'] else 'نامحدود'}",
                reply_markup=inline_keyboard(buttons)
            )
    elif data.startswith("submit_challenge:"):
        challenge_id = cb_int(data)
        if challenge_id is None:
            return _reject_bad_callback(user_id, data, chat_id)
        if not _challenge_is_open(_load_challenge(challenge_id)):
            answer_callback(query["id"], "این چالش فعال نیست یا مهلت آن تمام شده است.", True)
            return
        start_managed_flow(user_id, "submit_challenge", {"challenge_id": challenge_id})
        edit_message(
            chat_id, msg_id,
            f"📤 فایل کد پایتون خود (.py، حداکثر {CHALLENGE_MAX_BYTES // 1024} KB) را ارسال کنید:",
            reply_markup=inline_keyboard(_CANCEL_KB)
        )
    elif data == "enterprise_request":
        handle_enterprise_request(query)
    elif data == "assistant_code_menu":
        handle_assistant_code_menu(query)
    elif data == "upgrade_plan_menu":
        handle_upgrade_plan_menu(query)
    elif data == "challenge_lottery_menu":
        handle_challenge_lottery_menu(query)
    elif data == "contact_team_menu":
        handle_contact_team_menu(query)
    elif data == "about_me_menu":
        handle_about_me_menu(query)
    elif data == "help_guide":
        handle_help_guide(query)
    elif data.startswith("join_lottery_points:"):
        lottery_id = cb_int(data)
        if lottery_id is None:
            return _reject_bad_callback(user_id, data, chat_id)
        handle_join_lottery_points(query, lottery_id)
    elif data.startswith("spend_lottery:"):
        # مقدار امتیاز از callback_data است؛ مثبت بودن این‌جا و عضویت در گزینه‌های مجاز در handler بررسی می‌شود.
        lottery_id = cb_int(data, 1)
        amount = cb_int(data, 2)
        if lottery_id is None or amount is None:
            return _reject_bad_callback(user_id, data, chat_id)
        handle_spend_lottery(query, lottery_id, amount)
    elif data == "news_main":
        handle_news_main(query)
    elif data == "about_main":
        handle_about_main(query)
    elif data == "bot_store":
        handle_bot_store_menu(query)
    elif data == "bot_store_candidate":
        handle_bot_store_candidate(query)
    elif data == "bot_store_selected":
        handle_bot_store_selected(query)
    elif data == "bot_store_submit":
        handle_bot_store_submit(query)
    elif data.startswith("bot_store_pick:"):
        bot_id = cb_int(data)
        if bot_id is None:
            return _reject_bad_callback(user_id, data, chat_id)
        handle_bot_store_pick(query, bot_id)
    elif data.startswith("bot_store_featured:"):
        fid = cb_int(data)
        if fid is None:
            return _reject_bad_callback(user_id, data, chat_id)
        handle_bot_store_featured(query, fid)
    else:
        return NOT_HANDLED


def route_state(message, user, user_id, chat_id, text, username, full_name, u, state, st):
    """مسیریابی stateهای کاربر: تیکت، ارسال چالش، فروشگاه ربات و درخواست سازمانی.

    اگر state به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if st == "ticket_subject":
        subject = (text or "").strip()
        if not subject or len(subject) > TICKET_SUBJECT_MAX:
            send_message(chat_id, f"❌ موضوع باید متنی بین ۱ تا {TICKET_SUBJECT_MAX} کاراکتر باشد. دوباره وارد کنید:",
                         reply_markup=inline_keyboard(_CANCEL_KB))
            return
        set_state(user_id, "ticket_message", {"subject": subject})
        send_message(chat_id, f"📌 موضوع: *{md_escape(subject)}*\n\nحالا متن تیکت را وارد کنید:",
                     reply_markup=inline_keyboard(_CANCEL_KB))
    elif st == "ticket_message":
        body = (text or "").strip()
        if not body or len(body) > TICKET_MESSAGE_MAX:
            send_message(chat_id, f"❌ متن تیکت باید بین ۱ تا {TICKET_MESSAGE_MAX} کاراکتر باشد. دوباره وارد کنید:",
                         reply_markup=inline_keyboard(_CANCEL_KB))
            return
        _handle_ticket_message(user_id, chat_id, body, u, state)
    elif st == "submit_challenge":
        _handle_challenge_submission(message, user_id, chat_id, u, state)
    elif st == "bot_store_display_name":
        handle_bot_store_display_name(message)
    elif st == "bot_store_promo_text":
        handle_bot_store_promo_text(message)
    elif st == "bot_store_description":
        handle_bot_store_description(message)
    elif st == "bot_store_confirm":
        send_message(chat_id, "برای تأیید، دکمه «تأیید» را بزنید یا «انصراف» را بزنید.")
    elif st == "enterprise_company_name":
        company = (text or "").strip()
        if not company or len(company) > COMPANY_NAME_MAX:
            send_message(chat_id, f"❌ نام شرکت باید بین ۱ تا {COMPANY_NAME_MAX} کاراکتر باشد. دوباره وارد کنید:",
                         reply_markup=inline_keyboard(_CANCEL_KB))
            return
        set_state(user_id, "enterprise_description", {"company_name": company})
        send_message(chat_id, f"🏢 شرکت: *{md_escape(company)}*\n\nتوضیح مختصری درباره نیاز خود بنویسید:",
                     reply_markup=inline_keyboard(_CANCEL_KB))
    elif st == "enterprise_description":
        desc = (text or "").strip()
        if not desc or len(desc) > ENTERPRISE_DESC_MAX:
            send_message(chat_id, f"❌ توضیح باید بین ۱ تا {ENTERPRISE_DESC_MAX} کاراکتر باشد. دوباره وارد کنید:",
                         reply_markup=inline_keyboard(_CANCEL_KB))
            return
        company = state["data"].get("company_name", "")
        set_state(user_id, "enterprise_user_count", {"company_name": company, "description": desc})
        send_message(chat_id, "👥 تعداد کاربران تقریبی شما چقدر است؟ (فقط عدد)", reply_markup=inline_keyboard(_CANCEL_KB))
    elif st == "enterprise_user_count":
        # Enterprise عمداً با تأیید دستی مدیر از طریق pending_requests انجام می‌شود (فروش B2B نیاز به
        # مذاکره دارد)؛ مبلغ تخمینی فقط مبنای مذاکره/صدور فاکتور دستی است.
        try:
            user_count = int((text or "").strip())
        except ValueError:
            send_message(chat_id, "❌ لطفاً فقط عدد وارد کنید:")
            return
        if user_count < 1 or user_count > ENTERPRISE_MAX_USERS:
            send_message(chat_id, f"❌ تعداد باید بین ۱ تا {ENTERPRISE_MAX_USERS:,} باشد! دوباره وارد کنید:")
            return

        company = state["data"].get("company_name", "")
        desc = state["data"].get("description", "")

        base_price = 5000000
        price_per_user = 100000
        estimated_price = base_price + (user_count * price_per_user)

        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO pending_requests (type, user_id, data, created_at) VALUES (?,?,?,?)",
                ("enterprise", user_id, json.dumps({
                    "company_name": company,
                    "description": desc,
                    "user_count": user_count,
                    "estimated_price_toman": estimated_price
                }), datetime.now().isoformat())
            )
            req_id = cur.lastrowid

        _notify_admins(
            f"🏢 *درخواست سازمانی جدید #{req_id}*\n\n"
            f"شرکت: {md_escape(company)}\n"
            f"کاربران تقریبی: {user_count}\n"
            f"مبلغ تخمینی: {estimated_price:,} تومان\n\n"
            f"برای مشاهده و تصمیم‌گیری، از «پنل مدیریت ▸ درخواست‌های در انتظار» اقدام کنید."
        )
        send_message(chat_id,
            f"✅ درخواست Enterprise شما ثبت شد (شماره پیگیری: #{req_id}).\n\n"
            f"مبلغ تخمینی بر اساس اطلاعات شما: *{estimated_price:,} تومان*\n"
            f"این مبلغ نهایی نیست و پس از بررسی توسط تیم ما ممکن است تعدیل شود.\n\n"
            f"کارشناسان ما به زودی با شما تماس می‌گیرند.",
            reply_markup=inline_keyboard([[("🔙 منوی اصلی", "main_menu")]])
        )
        clear_state(user_id)
    else:
        return NOT_HANDLED
