"""
ارسال همگانی پیام/رسانه به کاربران غیرمسدود.

- فقط خطاهای گذرا (شبکه، 429، 5xx) دوباره تلاش می‌شوند و retry_after رعایت می‌شود؛ ردِ دائمی
  (403 بلاک‌کردن ربات، 400) بی‌تکرار شکست حساب می‌شود.
- اگر بله Markdown متن را رد کند (4xx غیر از 403/429)، همان پیام یک بار بدون parse_mode فرستاده می‌شود.
- start_broadcast ارسال را در thread پس‌زمینه اجرا می‌کند (هر لحظه فقط یک همگانی؛ بقیه در صف قفل)
  تا worker پردازش آپدیت چند دقیقه اشغال نشود.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from kodbot.bale.client import api, send_message
from kodbot.bale.messaging import _send_plain, _strip_md
from kodbot.core.logger import log
from kodbot.db.connection import get_db

BROADCAST_WORKERS = 8
SEND_INTERVAL = 0.05          # فاصله‌ی هر worker بین دو ارسال (کنترل نرخ)
RETRY_BACKOFF = 0.5           # ثانیه؛ دوبرابر در هر تلاش
MAX_RETRY_AFTER = 30          # سقف انتظار برای retry_after یک کاربر

_MEDIA_METHODS = {
    "photo": ("sendPhoto", "photo"),
    "document": ("sendDocument", "document"),
    "video": ("sendVideo", "video"),
    "audio": ("sendAudio", "audio"),
    "voice": ("sendVoice", "voice"),
    "animation": ("sendAnimation", "animation"),
    "sticker": ("sendSticker", "sticker"),
}

_BROADCAST_LOCK = threading.Lock()


def _is_transient(res: dict) -> bool:
    if res.get("network_error"):
        return True
    code = res.get("error_code")
    return code == 429 or (isinstance(code, int) and code >= 500)


def _is_markup_rejection(res: dict) -> bool:
    code = res.get("error_code")
    return isinstance(code, int) and 400 <= code < 500 and code not in (403, 429)


def _send_one(uid: int, text: str, parse_mode: Optional[str], media: Optional[dict]) -> dict:
    spec = _MEDIA_METHODS.get((media or {}).get("kind"))
    if spec:
        method, field = spec
        payload = {"chat_id": uid, field: media.get("file_id")}
        if text and field != "sticker":
            payload["caption"] = text
            if parse_mode:
                payload["parse_mode"] = parse_mode
        return api(method, payload)
    if parse_mode:
        return send_message(uid, text, parse_mode=parse_mode)
    return _send_plain(uid, text)


def _deliver(uid: int, text: str, parse_mode: Optional[str], media: Optional[dict], retries: int) -> bool:
    attempt = 0
    while True:
        try:
            res = _send_one(uid, text, parse_mode, media)
        except Exception as e:
            log.warning(f"broadcast به {uid}: {type(e).__name__}")
            res = {"ok": False, "network_error": True}
        if res.get("ok"):
            return True
        if parse_mode and _is_markup_rejection(res):
            # یک بار و بدون مصرف سهم retry: همان پیام بدون Markdown.
            parse_mode, text = None, _strip_md(text)
            continue
        if not _is_transient(res) or attempt >= retries:
            return False
        retry_after = (res.get("parameters") or {}).get("retry_after")
        if isinstance(retry_after, (int, float)) and retry_after >= 0:
            time.sleep(min(retry_after, MAX_RETRY_AFTER))
        else:
            time.sleep(RETRY_BACKOFF * (2 ** attempt))
        attempt += 1


def _broadcast_to_all_users(text: str, parse_mode: str = "Markdown", media: dict = None, retries: int = 3):
    """ارسال هم‌زمان (sync) به همه‌ی کاربران غیرمسدود؛ خروجی (موفق، ناموفق).
    retries = حداکثر تکرار برای خطای گذرا. برای اجرا خارج از thread آپدیت از start_broadcast استفاده کنید."""
    text = text or ""
    if not text.strip() and not media:
        log.warning("ارسال همگانی بدون متن و رسانه نادیده گرفته شد.")
        return 0, 0
    with get_db() as conn:
        users = [r["user_id"] for r in conn.execute("SELECT user_id FROM users WHERE is_blocked=0").fetchall()]
    if not users:
        return 0, 0

    ok = fail = 0
    lock = threading.Lock()

    def worker(uid):
        nonlocal ok, fail
        success = _deliver(uid, text, parse_mode, media, retries)
        with lock:
            if success:
                ok += 1
            else:
                fail += 1
        time.sleep(SEND_INTERVAL)

    # pool با تعداد ثابت thread (نه یک thread برای هر کاربر).
    with ThreadPoolExecutor(max_workers=BROADCAST_WORKERS) as executor:
        list(executor.map(worker, users))
    log.info(f"ارسال همگانی پایان یافت: موفق {ok} / ناموفق {fail}")
    return ok, fail


def send_broadcast(text, parse_mode="Markdown"):
    """سازگاری: همان _broadcast_to_all_users (کاربران مسدود پیام نمی‌گیرند)."""
    return _broadcast_to_all_users(text, parse_mode=parse_mode, retries=2)


def start_broadcast(text: str, parse_mode: str = "Markdown", media: dict = None, retries: int = 3,
                    notify_chat_id: int = None, label: str = "پیام همگانی",
                    on_done: Callable[[int, int], None] = None) -> threading.Thread:
    """ارسال همگانی در thread پس‌زمینه. پس از پایان on_done(ok, fail) صدا زده می‌شود و اگر
    notify_chat_id داده شده باشد نتیجه برای مدیر ارسال می‌شود. thread برگردانده می‌شود (برای تست/join)."""
    def job():
        with _BROADCAST_LOCK:
            try:
                ok, fail = _broadcast_to_all_users(text, parse_mode=parse_mode, media=media, retries=retries)
            except Exception:
                log.exception(f"ارسال همگانی «{label}» با خطا متوقف شد")
                if notify_chat_id:
                    send_message(notify_chat_id, f"❌ ارسال {label} با خطا متوقف شد. لاگ را بررسی کنید.")
                return
        if on_done:
            try:
                on_done(ok, fail)
            except Exception:
                log.exception(f"on_done ارسال همگانی «{label}» خطا داد")
        if notify_chat_id:
            send_message(notify_chat_id, f"✅ {label} ارسال شد.\nموفق: {ok}\nناموفق: {fail}")

    t = threading.Thread(target=job, name="kodbot-broadcast", daemon=True)
    t.start()
    return t
