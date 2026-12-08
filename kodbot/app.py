"""
Composition root: حلقه‌ی اصلی دریافت آپدیت و راه‌اندازی سرویس‌های پس‌زمینه.
"""

import requests
import time
import threading
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from kodbot.access.admins import sync_admin_globals
from kodbot.bale.client import get_updates
from kodbot.config import settings
from kodbot.config.paths import DB_IS_FRESH, DB_PATH
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.schema import init_db
from kodbot.db.settings_store import (
    SettingsReadError,
    get_payment_token,
    is_test_payment_token,
    load_runtime_settings,
)
from kodbot.handlers.commerce.subscription import handle_pre_checkout, handle_successful_payment
from kodbot.handlers.router import handle_callback_query, handle_message
from kodbot.media.server import start_media_server
from kodbot.services.hosting.staging import cleanup_old_staging
from kodbot.services.hosting.updates import recover_stale_processing_requests
from kodbot.services.notifications import _notify_admins
from kodbot.services.pricing import load_saved_prices_into_plans
from kodbot.tasks.watchdog import start_watchdog
from kodbot.tasks.weekly import weekly_scheduler

WORKER_THREADS = 16
# سقف آپدیت‌های در صف هر کاربر (ضد flood)؛ successful_payment هرگز دور ریخته نمی‌شود.
MAX_QUEUED_PER_USER = 50
STARTUP_DRAIN_MAX_BATCHES = 100


def process_update(update: dict):
    try:
        if "message" in update:
            if "successful_payment" in update["message"]:
                handle_successful_payment(update["message"])
            else:
                handle_message(update)
        elif "callback_query" in update:
            handle_callback_query(update)
        elif "pre_checkout_query" in update:
            handle_pre_checkout(update)
    except Exception as e:
        log.error(f"خطا در پردازش آپدیت: {e}\n{traceback.format_exc()}")


def _is_payment_update(update: dict) -> bool:
    return isinstance(update.get("message"), dict) and "successful_payment" in update["message"]


def _update_user_id(update: dict):
    """کاربر فرستنده برای ترتیب‌دهی؛ pre_checkout عمداً None است (باید ظرف چند ثانیه پاسخ بگیرد)."""
    for key in ("message", "callback_query"):
        part = update.get(key)
        if isinstance(part, dict):
            uid = (part.get("from") or {}).get("id")
            if isinstance(uid, int):
                return uid
    return None


class _PerUserDispatcher:
    """آپدیت‌های هر کاربر به ترتیب و یکی‌یکی، کاربران مختلف موازی (H-01): جلوی race در FSM و
    دوبار کلیک را در یک جا می‌گیرد. هیچ worker منتظر قفل نمی‌ماند؛ آپدیت‌های بعدی در صف همان کاربر می‌مانند."""

    def __init__(self, executor, handler):
        self._executor = executor
        self._handler = handler
        self._lock = threading.Lock()
        self._queues = {}

    def submit(self, update: dict):
        uid = _update_user_id(update)
        if uid is None:
            self._executor.submit(self._handler, update)
            return
        with self._lock:
            queue = self._queues.get(uid)
            if queue is not None:
                if len(queue) >= MAX_QUEUED_PER_USER and not _is_payment_update(update):
                    log.warning(f"صف آپدیت‌های کاربر {uid} پر است؛ آپدیت {update.get('update_id')} دور ریخته شد.")
                    return
                queue.append(update)
                return
            self._queues[uid] = deque([update])
        self._executor.submit(self._drain, uid)

    def _drain(self, uid: int):
        while True:
            with self._lock:
                queue = self._queues[uid]
                if not queue:
                    del self._queues[uid]
                    return
                update = queue.popleft()
            try:
                self._handler(update)
            except Exception as e:
                log.error(f"خطای پیش‌بینی‌نشده در پردازش آپدیت کاربر {uid}: {type(e).__name__}")


def _drain_pending_updates() -> int:
    """C-15: صف آپدیت‌های زمان خاموشی را با offset صعودی تا انتها می‌خواند؛ successful_payment پردازش
    می‌شود (پول گرفته شده) و بقیه (دکمه/پیام کهنه، pre_checkout قدیمی) مثل قبل دور ریخته می‌شوند.
    خروجی: offset شروع حلقه‌ی اصلی (در خطا، از همان‌جا حلقه‌ی اصلی بقیه را عادی پردازش می‌کند)."""
    offset, payments, dropped = 0, 0, 0
    for _ in range(STARTUP_DRAIN_MAX_BATCHES):
        try:
            result = get_updates(offset=offset, timeout=0)
        except Exception as e:
            log.error(f"خطا در خواندن آپدیت‌های انباشته: {type(e).__name__}")
            break
        if not isinstance(result, dict) or not result.get("ok"):
            _log_get_updates_failure(result, 1)
            break
        batch = result.get("result") or []
        start = offset
        for update in batch:
            update_id = update.get("update_id") if isinstance(update, dict) else None
            if not isinstance(update_id, int) or update_id < offset:
                continue
            offset = update_id + 1
            if _is_payment_update(update):
                process_update(update)
                payments += 1
            else:
                dropped += 1
        if not batch or offset == start:
            break
    if payments or dropped:
        log.info(f"⏭ آپدیت‌های انباشته: {payments} پرداخت موفق پردازش و {dropped} آپدیت قدیمی دور ریخته شد.")
    return offset


def _warn_if_test_payment_token():
    """توکن پرداخت مؤثر اگر توکن تستی داخلی باشد، پرداخت‌ها واقعی نیستند: هشدار بلند + اعلان به مدیران
    (خود توکن هرگز چاپ نمی‌شود)."""
    try:
        token = get_payment_token()
    except SettingsReadError:
        log.error("⛔ خواندن توکن پرداخت از دیتابیس ممکن نشد؛ وضعیت درگاه پرداخت نامعلوم است.")
        return
    if is_test_payment_token(token):
        log.warning("⚠️ توکن پرداخت مؤثر، توکن تستی داخلی است — پرداخت‌ها واقعی نیستند. "
                    "PAYMENT_TOKEN را در env یا از پنل مدیریت تنظیم کنید.")
        _notify_admins("⚠️ *هشدار درگاه پرداخت*\n\nتوکن پرداخت فعلی، توکن *تستی* است و پرداخت‌ها واقعی نیستند.\n"
                       "از «پنل مدیریت ← توکن پرداخت» یا متغیر محیطی PAYMENT_TOKEN توکن واقعی را تنظیم کنید.")


def _log_get_updates_failure(result, failures: int):
    """پاسخ ok:false از getUpdates (مثلاً 401 توکن نامعتبر، 409 polling هم‌زمان) — بدون URL/توکن."""
    if not isinstance(result, dict):
        log.error("getUpdates: پاسخ نامعتبر از بله.")
        return
    code = result.get("error_code")
    desc = str(result.get("description") or result.get("error") or "")[:200]
    level = log.critical if code == 401 else log.error
    level(f"getUpdates ناموفق (تلاش {failures}): error_code={code} {desc}")


def main():
    if not settings.TOKEN:
        log.critical("⛔ متغیر محیطی BOT_TOKEN تنظیم نشده است؛ کدبات بدون توکن ربات اجرا نمی‌شود.")
        raise SystemExit(1)
    init_db()
    # مدیران اضافه‌ی دیتابیس و تنظیمات ذخیره‌شده‌ی پنل باید پیش از هر آپدیتی اعمال شوند.
    sync_admin_globals()
    load_runtime_settings()
    cleanup_old_staging()
    # درخواستهایی که هنگام ریاستارت در وضعیت processing مانده بودند به صف برمیگردند.
    recover_stale_processing_requests()
    log.info("🚀 Poro Bot در حال راه‌اندازی...")

    # قیمت‌های ذخیره‌شده باید پیش از هر استفاده از PLANS (مثلاً پرداخت‌های در صف) اعمال شوند.
    if load_saved_prices_into_plans():
        _notify_admins("⚠️ *هشدار قیمت‌ها*\n\nبخشی از قیمت‌های ذخیره‌شده در استارت خوانده نشد و قیمت پیش‌فرض کد "
                       "برای آن‌ها فعال است. پنل قیمت‌ها را بررسی کنید یا سرویس را دوباره راه‌اندازی کنید.")
    _warn_if_test_payment_token()

    if DB_IS_FRESH:
        try:
            with get_db() as conn:
                user_count = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
        except Exception:
            user_count = 0
        warning_text = (
            f"⚠️ *هشدار: دیتابیس جدید و خالی*\n\n"
            f"در مسیر زیر هیچ فایل دیتابیس قبلی پیدا نشد و یک دیتابیس تازه ساخته شد:\n"
            f"`{DB_PATH}`\n\n"
            f"تعداد کاربران فعلی: *{user_count}*\n\n"
            f"اگر انتظار داشتید داده‌های قبلی (کاربران، ربات‌ها، پرداخت‌ها) بارگذاری شود، "
            f"این یعنی مسیر DATA_DIR روی این سرور به همان Volume/دیسک پایداری که فایل‌های "
            f"دیتابیس قبلی در آن قرار داشتند اشاره نمی‌کند. لطفاً env var `DATA_DIR` و "
            f"mount شدن Volume را بررسی کنید — پیش از هر اقدام دیگری، این سرویس را متوقف کنید "
            f"تا داده‌های قبلی (در صورت وجود در مسیر دیگر) با نوشتن روی این دیتابیس خالی جایگزین نشوند."
        )
        log.warning("⚠️ اجرا با دیتابیس کاملاً تازه — به ادمین‌ها اطلاع داده شد.")
        _notify_admins(warning_text)

    start_watchdog()

    # media server مستقل است؛ خطای آن نباید کدبات را متوقف کند.
    try:
        start_media_server()
    except Exception as e:
        log.error(f"⛔ خطا در شروع Media Server (نادیده گرفته شد، ادامه اجرای کدبات): {e}")

    threading.Thread(target=weekly_scheduler, daemon=True).start()

    offset = _drain_pending_updates()

    executor = ThreadPoolExecutor(max_workers=WORKER_THREADS)
    dispatcher = _PerUserDispatcher(executor, process_update)

    failures = 0
    while True:
        try:
            result = get_updates(offset=offset, timeout=30)
            if not isinstance(result, dict) or not result.get("ok"):
                failures += 1
                _log_get_updates_failure(result, failures)
                time.sleep(min(60, 5 * failures))
                continue
            failures = 0

            for update in result.get("result", []):
                offset = update["update_id"] + 1
                dispatcher.submit(update)

        except requests.exceptions.Timeout:
            pass
        except Exception as e:
            # فقط نوع استثنا: متن استثنای requests شامل URL توکن‌دار است.
            log.error(f"خطای اصلی: {type(e).__name__}")
            time.sleep(5)
