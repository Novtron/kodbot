"""
دستیار سایت و ابزار «دریافت سایت» (استخراج صفحه + بازبینی مدیر برای دامنه‌های جدید).

استخراج در executor اختصاصی و کوچک (SCRAPE_WORKERS) اجرا می‌شود، نه در workerهای پردازش آپدیت؛
هر کاربر در هر لحظه حداکثر یک استخراج فعال دارد و سهمیه پیش از هر دسترسی شبکه رزرو می‌شود.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from kodbot.access.admins import get_admin_ids, is_admin
from kodbot.bale.client import answer_callback, api, delete_message, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.config.paths import LOGS_DIR
from kodbot.core.logger import log
from kodbot.db.user_state import clear_state, pop_state_if, set_state
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK
from kodbot.services.web_scrape import (
    ScrapeBlocked,
    ScrapeError,
    _extract_site_zip,
    _get_domain,
    _get_scrape_limit,
    _today_scrape_count,
    approve_scrape_request,
    check_destination,
    claim_scrape_review,
    expire_stale_scrape_requests,
    finish_scrape_request,
    get_scrape_request,
    normalize_scrape_url,
    reject_scrape_request,
    remove_review_file,
    reserve_scrape_request,
    update_scrape_status,
)
from kodbot.utils.files import _md_code


SCRAPE_WORKERS = 2          # استخراج‌های هم‌زمان کل ربات
SCRAPE_QUEUE_LIMIT = 10     # در صف + در حال اجرا؛ بیشتر از این «سرور مشغول»
MAX_PENDING_REVIEWS = 2     # درخواست‌های بازبینی‌نشده‌ی هم‌زمان هر کاربر (دامنه‌های جدید)
MAX_REJECT_REASON = 500

_scrape_executor = ThreadPoolExecutor(max_workers=SCRAPE_WORKERS, thread_name_prefix="kodbot-scrape")
_scrape_lock = threading.Lock()
_active_scrape_users = set()

_BACK_TO_TOOLS = [[("🔙 بازگشت", "web_tools_menu")]]


def _try_acquire_slot(user_id: int):
    """None اگر کاربر می‌تواند استخراج جدید شروع کند؛ وگرنه 'user' یا 'global'."""
    with _scrape_lock:
        if user_id in _active_scrape_users:
            return "user"
        if len(_active_scrape_users) >= SCRAPE_QUEUE_LIMIT:
            return "global"
        _active_scrape_users.add(user_id)
        return None


def _release_slot(user_id: int) -> None:
    with _scrape_lock:
        _active_scrape_users.discard(user_id)


def _submit_scrape(fn, *args) -> None:
    def runner():
        try:
            fn(*args)
        except Exception as e:
            log.error(f"scrape job crashed: {type(e).__name__}", exc_info=True)
    _scrape_executor.submit(runner)


def handle_web_site_assistant(query: dict):
    """منوی دستیار سایت"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    edit_message(
        chat_id, msg_id,
        "🌐 *دستیار سایت*\n\n"
        "ابزارهای کامل برای ساخت و تحلیل وب‌سایت:",
        reply_markup=inline_keyboard([
            [("🎨 ساخت صفحه وب", "web_assistant_menu")],
            [("🔧 ابزارهای وب", "web_tools_menu")],
            [("🔙 دستیار کد", "assistant_code_menu")]
        ])
    )


def handle_web_tools_menu(query: dict):
    """منوی ابزارهای وب"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    limit = _get_scrape_limit(user_id)
    used = _today_scrape_count(user_id)
    edit_message(
        chat_id, msg_id,
        f"🔧 *ابزارهای وب*\n\n"
        f"📊 پلن: *{limit['plan']}*\n"
        f"📥 استخراج امروز: *{used}* از *{limit['daily']}*\n"
        f"📦 حداکثر حجم: *{limit['max_kb']} KB*",
        reply_markup=inline_keyboard([
            [("📥 استخراج صفحه", "web_scrape_menu")],
            [("🔙 دستیار سایت", "web_site_assistant")]
        ])
    )


def handle_web_scrape_menu(query: dict):
    """منوی استخراج صفحه"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    limit = _get_scrape_limit(user_id)
    used = _today_scrape_count(user_id)

    if used >= limit["daily"]:
        edit_message(
            chat_id, msg_id,
            f"❌ *محدودیت روزانه*\n\n"
            f"پلن *{limit['plan']}* فقط *{limit['daily']}* استخراج در روز دارد.\n"
            f"برای افزایش محدودیت پلن خود را ارتقا دهید.",
            reply_markup=inline_keyboard([
                [("🚀 ارتقای پلن", "upgrade_plan_menu")],
                [("🔙 بازگشت", "web_tools_menu")]
            ])
        )
        return

    set_state(user_id, "web_scrape_url")
    edit_message(
        chat_id, msg_id,
        "📥 *استخراج صفحه وب*\n\n"
        "آدرس سایت را ارسال کنید:\n\n"
        "💡 اگر دامنه قبلاً تایید شده باشد خودکار تحویل داده می‌شود.\n"
        "در غیر این صورت، کد استخراج‌شده برای بررسی ادمین ارسال می‌شود.",
        reply_markup=inline_keyboard([
            [("❌ انصراف", CANCEL_FLOW_CALLBACK)]
        ])
    )


def handle_web_scrape_request_prompt(query: dict):
    """سازگاری با دکمه‌ی قدیمی web_scrape_request → همان منوی استخراج"""
    handle_web_scrape_menu(query)


def handle_web_scrape_url_input(message: dict):
    """دریافت URL: اعتبارسنجی، رزرو سهمیه و صف‌کردن استخراج. دامنه‌ی تأییدشده خودکار تحویل می‌شود،
    وگرنه نتیجه برای بازبینی به مدیران می‌رود."""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    url = normalize_scrape_url(message.get("text"))

    try:
        # بررسی قالب بدون DNS (سریع)؛ IPها در زمان اتصال، داخل worker استخراج بررسی می‌شوند.
        check_destination(url, resolve=False)
    except ScrapeBlocked as e:
        send_message(chat_id, f"❌ {e}")
        clear_state(user_id)
        return

    domain = _get_domain(url)
    if not domain:
        send_message(chat_id, "❌ آدرس نامعتبر است.")
        clear_state(user_id)
        return
    clear_state(user_id)

    busy = _try_acquire_slot(user_id)
    if busy == "user":
        send_message(chat_id, "⏳ یک استخراج دیگر از شما در حال انجام است؛ پس از پایان آن دوباره تلاش کنید.")
        return
    if busy == "global":
        send_message(chat_id, "⏳ سرور در حال حاضر مشغول است؛ چند دقیقه‌ی دیگر دوباره تلاش کنید.")
        return

    submitted = False
    req_id = None
    try:
        expire_stale_scrape_requests()
        limit = _get_scrape_limit(user_id)
        req_id, verified, err = reserve_scrape_request(user_id, url, domain, limit["daily"], MAX_PENDING_REVIEWS)
        if err == "daily_limit":
            send_message(chat_id, f"❌ محدودیت روزانه ({limit['daily']}) تمام شد.")
            return
        if err == "pending_limit":
            send_message(chat_id, "⏳ درخواست‌های قبلی شما هنوز در انتظار بررسی مدیر است؛ پس از بررسی آن‌ها دوباره تلاش کنید.")
            return

        waiting = send_message(chat_id, f"⏳ در حال استخراج `{_md_code(url)}` ...")
        waiting_id = waiting["result"]["message_id"] if waiting.get("ok") and waiting.get("result") else None
        sender = message.get("from") or {}
        name = f"{sender.get('first_name', '')} {sender.get('last_name', '')}".strip()
        _submit_scrape(_run_scrape_job, user_id, chat_id, req_id, url, domain, verified,
                       limit["max_kb"] * 1024, name, waiting_id)
        submitted = True
    finally:
        if not submitted:
            _release_slot(user_id)
            if req_id is not None:
                finish_scrape_request(req_id, "error")


def _run_scrape_job(user_id, chat_id, req_id, url, domain, verified, max_bytes, user_name, waiting_msg_id):
    """اجرای استخراج در worker اختصاصی و تحویل یا ارسال برای بازبینی."""
    try:
        try:
            zip_data, file_count, truncated = _extract_site_zip(url, max_bytes)
        except ScrapeBlocked as e:
            finish_scrape_request(req_id, "blocked")
            send_message(chat_id, f"❌ {e}", reply_markup=inline_keyboard(_BACK_TO_TOOLS))
            return
        except (ScrapeError, requests.RequestException) as e:
            finish_scrape_request(req_id, "failed")
            reason = str(e) if isinstance(e, ScrapeError) else "ممکن است سایت در دسترس نباشد."
            log.info(f"scrape failed (user {user_id}, req {req_id}): {type(e).__name__}")
            send_message(chat_id, f"❌ خطا در دریافت `{_md_code(url)}`.\n{reason}",
                         reply_markup=inline_keyboard(_BACK_TO_TOOLS))
            return
        except Exception as e:
            finish_scrape_request(req_id, "error")
            log.error(f"scrape internal error (req {req_id}): {type(e).__name__}", exc_info=True)
            send_message(chat_id, "❌ خطای داخلی در استخراج؛ بعداً دوباره تلاش کنید.")
            return

        if verified:
            _deliver_scrape(user_id, chat_id, req_id, url, zip_data, file_count, truncated)
        else:
            _submit_scrape_review(user_id, chat_id, req_id, url, domain, zip_data, file_count, user_name)
    finally:
        _release_slot(user_id)
        if waiting_msg_id:
            delete_message(chat_id, waiting_msg_id)


def _deliver_scrape(user_id, chat_id, req_id, url, zip_data, file_count, truncated):
    size_kb = len(zip_data) // 1024
    res = api("sendDocument", {
        "chat_id": user_id,
        "caption": (
            f"📥 *استخراج موفق*\n\n🌐 آدرس: `{url}`\n📦 حجم: {size_kb} KB | {file_count} فایل\n"
            f"{'⚠️ محدودیت حجم پلن رعایت شد.' if truncated else '✅ صفحه کامل دریافت شد.'}"
        ),
    }, files={"document": (f"scrape_{user_id}_{int(time.time())}.zip", zip_data)})
    if not res.get("ok"):
        # تحویل نشده → در سهمیه شمرده نمی‌شود.
        finish_scrape_request(req_id, "error")
        send_message(chat_id, "❌ ارسال فایل نتیجه ناموفق بود؛ دوباره تلاش کنید.",
                     reply_markup=inline_keyboard(_BACK_TO_TOOLS))
        return
    finish_scrape_request(req_id, "done", len(zip_data))
    send_message(chat_id, "✅ نتیجه ارسال شد.", reply_markup=inline_keyboard(_BACK_TO_TOOLS))


def _submit_scrape_review(user_id, chat_id, req_id, url, domain, zip_data, file_count, user_name):
    """اولین درخواست یک دامنه: zip روی دیسک (برای تأیید بعدی) و ارسال به همه‌ی مدیران."""
    size_kb = len(zip_data) // 1024
    review_path = LOGS_DIR / f"scrape_review_{user_id}_{req_id}.zip"
    with open(review_path, "wb") as f:
        f.write(zip_data)
    if not finish_scrape_request(req_id, "pending", len(zip_data), str(review_path)):
        remove_review_file(review_path)
        return

    admins = get_admin_ids()
    if not admins:
        log.warning(f"scrape review {req_id}: هیچ مدیری برای بازبینی تعریف نشده است.")
    for admin_id in admins:
        api("sendDocument", {
            "chat_id": admin_id,
            "caption": (
                f"📥 *استخراج جدید - نیاز به بررسی*\n\n"
                f"👤 کاربر: {user_name} (`{user_id}`)\n"
                f"🌐 آدرس: `{url}`\n"
                f"🏠 دامنه: `{domain}` (اولین درخواست این دامنه)\n"
                f"📦 حجم: {size_kb} KB | {file_count} فایل\n\n"
                f"با تایید، این فایل برای کاربر ارسال و دامنه برای همیشه تایید می‌شود."
            ),
        }, files={"document": (review_path.name, zip_data)})
        send_message(
            admin_id,
            "بررسی کردید؟",
            reply_markup=inline_keyboard([
                [("✅ تأیید و ارسال به کاربر", f"scrape_approve:{req_id}"), ("❌ رد", f"scrape_reject:{req_id}")]
            ])
        )

    send_message(
        chat_id,
        f"✅ *درخواست ارسال شد*\n\nاین اولین درخواست برای `{_md_code(domain)}` است.\n"
        f"پس از بررسی مدیر نتیجه دریافت می‌شود. دفعات بعد خودکار انجام می‌شود.",
        reply_markup=inline_keyboard(_BACK_TO_TOOLS)
    )


def handle_scrape_approve(query: dict, req_id: int):
    """تأیید نهایی: فایل استخراج‌شده را برای کاربر می‌فرستد و دامنه را برای همیشه تایید می‌کند"""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        return

    req = claim_scrape_review(req_id)
    if not req:
        answer_callback(query["id"], "❌ درخواست یافت نشد یا قبلاً پردازش شده.", True)
        return

    zip_path = req["zip_path"]
    if not zip_path or not Path(zip_path).exists():
        update_scrape_status(req_id, "approving", "expired")
        answer_callback(query["id"], "❌ فایل استخراج‌شده دیگر موجود نیست.", True)
        return

    with open(zip_path, "rb") as f:
        res = api("sendDocument", {
            "chat_id": req["user_id"],
            "caption": f"📥 *درخواست شما تایید شد!*\n\n🌐 آدرس: `{req['url']}`",
        }, files={"document": f})
    if res.get("network_error"):
        # معلوم نیست رسیده یا نه؛ درخواست به صف بازبینی برمی‌گردد تا مدیر دوباره تلاش کند.
        update_scrape_status(req_id, "approving", "pending")
        answer_callback(query["id"], "⚠️ ارسال به کاربر ناموفق بود؛ دوباره تلاش کنید.", True)
        return

    approve_scrape_request(req_id, admin_id)
    remove_review_file(zip_path)
    note = "" if res.get("ok") else "\n⚠️ ارسال فایل به کاربر ناموفق بود (ممکن است ربات را مسدود کرده باشد)."
    edit_message(chat_id, msg_id,
                 f"✅ تایید شد و برای کاربر ارسال شد.\n🏠 دامنه `{_md_code(req['domain'])}` "
                 f"از این پس خودکار تحویل داده می‌شود.{note}")


def handle_scrape_reject(query: dict, req_id: int):
    """رد درخواست - ادمین دلیل می‌دهد"""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    req = get_scrape_request(req_id)
    if not req or req["status"] != "pending":
        answer_callback(query["id"], "❌ درخواست یافت نشد یا قبلاً پردازش شده.", True)
        return
    set_state(admin_id, "scrape_reject_reason", {"req_id": req_id, "msg_id": msg_id})
    edit_message(chat_id, msg_id,
        "❌ *رد درخواست*\n\n"
        f"🌐 آدرس: `{_md_code(req['url'])}`\n\n"
        "دلیل رد را بنویسید:",
        reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]]))


def handle_scrape_reject_reason(message: dict):
    """state scrape_reject_reason: رد اتمی (فقط اگر هنوز pending باشد)، حذف zip و اطلاع به کاربر."""
    admin_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(admin_id):
        return
    reason = (message.get("text") or "").strip()
    if not reason:
        send_message(chat_id, "❌ دلیل رد را به‌صورت متن بنویسید.")
        return
    data = pop_state_if(admin_id, "scrape_reject_reason")
    if data is None:
        return
    req = reject_scrape_request(data.get("req_id"))
    if not req:
        send_message(chat_id, "ℹ️ این درخواست قبلاً پردازش شده است.")
        return
    remove_review_file(req["zip_path"])
    send_message(req["user_id"],
        "❌ *درخواست استخراج رد شد*\n\n"
        f"🌐 آدرس: `{_md_code(req['url'])}`\n"
        f"📝 دلیل: {md_escape(reason[:MAX_REJECT_REASON])}")
    send_message(chat_id, "✅ درخواست رد شد و دلیل به کاربر ارسال شد.")
