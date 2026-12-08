"""
کلاینت HTTP برای Bot API بله (ارسال/ویرایش پیام، فایل، دریافت آپدیت، دانلود فایل).

امنیت: URLها توکن ربات را در مسیر دارند؛ متن استثنای requests (که URL را شامل می‌شود) هرگز
لاگ یا به فراخوان برگردانده نمی‌شود — فقط نام نوع استثنا.
"""

import time
from pathlib import Path

import requests

from kodbot.config.settings import BASE_URL, FILE_BASE_URL
from kodbot.core.logger import log
from kodbot.utils.files import fmt_size


API_TIMEOUT = 30
# سقف انتظار برای retry_after پاسخ 429؛ بیشتر از این، بدون تکرار شکست برگردانده می‌شود.
MAX_RETRY_AFTER = 10


def api(method: str, data: dict = None, files=None) -> dict:
    """فراخوانی یک متد Bot API. خروجی همیشه dict است.
    در خطای شبکه/پاسخ غیر JSON: {"ok": False, "error": <نام استثنا>, "network_error": True}
    (ممکن است درخواست انجام شده باشد؛ فراخوان نباید کورکورانه تکرار کند).
    برای 429 با retry_after کوچک یک بار صبر و تکرار می‌شود (جز ارسال فایل)."""
    url = f"{BASE_URL}/{method}"
    for attempt in (1, 2):
        try:
            if files:
                r = requests.post(url, data=data, files=files, timeout=API_TIMEOUT)
            else:
                r = requests.post(url, json=data, timeout=API_TIMEOUT)
            res = r.json()
        except Exception as e:
            log.error(f"API Error [{method}]: {type(e).__name__}")
            return {"ok": False, "error": type(e).__name__, "network_error": True}
        if (attempt == 1 and not files and isinstance(res, dict) and not res.get("ok")
                and res.get("error_code") == 429):
            retry_after = (res.get("parameters") or {}).get("retry_after")
            if isinstance(retry_after, (int, float)) and 0 <= retry_after <= MAX_RETRY_AFTER:
                log.warning(f"API 429 [{method}]: retry after {retry_after}s")
                time.sleep(retry_after)
                continue
        return res
    return res


def send_message(chat_id, text, reply_markup=None, parse_mode="Markdown",
                 reply_to_message_id=None, disable_web_page_preview=True):
    d = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": disable_web_page_preview
    }
    if reply_markup:
        d["reply_markup"] = reply_markup
    if reply_to_message_id:
        d["reply_to_message_id"] = reply_to_message_id
    return api("sendMessage", d)


def edit_message(chat_id, message_id, text, reply_markup=None, parse_mode="Markdown"):
    d = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": parse_mode
    }
    if reply_markup:
        d["reply_markup"] = reply_markup
    return api("editMessageText", d)


def answer_callback(callback_id, text="", alert=False):
    return api("answerCallbackQuery", {
        "callback_query_id": callback_id,
        "text": text,
        "show_alert": alert
    })


def send_document(chat_id, file_path, caption="", reply_to=None):
    with open(file_path, "rb") as f:
        d = {"chat_id": chat_id, "caption": caption}
        if reply_to:
            d["reply_to_message_id"] = reply_to
        return api("sendDocument", d, files={"document": f})


def send_photo(chat_id, file_path, caption=""):
    with open(file_path, "rb") as f:
        return api("sendPhoto", {"chat_id": chat_id, "caption": caption}, files={"photo": f})


def get_updates(offset=0, timeout=30):
    """long polling؛ استثناهای requests (از جمله Timeout) به فراخوان می‌رسند — فقط نوع آن‌ها را لاگ کنید."""
    r = requests.get(
        f"{BASE_URL}/getUpdates",
        params={"offset": offset, "timeout": timeout},
        timeout=timeout + 5
    )
    return r.json()


def delete_message(chat_id, message_id):
    return api("deleteMessage", {"chat_id": chat_id, "message_id": message_id})


class BaleDownloadError(Exception):
    """شکست دانلود فایل از بله. str(e) پیام فارسیِ امن برای کاربر است (بدون URL/توکن)؛
    reason یکی از: 'api' | 'too_big' | 'http' | 'network' | 'timeout' | 'io'."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def download_bale_file(file_id: str, dest, max_bytes: int, timeout: float = 120.0, *,
                       file_path: str = None) -> int:
    """دانلود یک فایل بله به مسیر dest با stream، سقف حجم max_bytes و مهلت کل timeout ثانیه.
    file_id: شناسه‌ی فایل پیام (getFile صدا زده می‌شود)؛ یا file_path (مسیر برگشتی getFile) را مستقیم بدهید.
    خروجی: تعداد بایت نوشته‌شده. در هر شکست BaleDownloadError؛ فایل ناقص پاک می‌شود."""
    too_big = BaleDownloadError("too_big", f"حجم فایل بیشتر از سقف مجاز ({fmt_size(max_bytes)}) است.")
    if not file_path:
        info = api("getFile", {"file_id": file_id})
        if not info.get("ok"):
            raise BaleDownloadError("api", "خطا در دریافت فایل از بله.")
        result = info.get("result") or {}
        hint = result.get("file_size")
        if isinstance(hint, int) and hint > max_bytes:
            raise too_big
        file_path = result.get("file_path")
        if not file_path:
            raise BaleDownloadError("api", "خطا در دریافت مسیر فایل.")
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    total = 0
    try:
        with requests.get(f"{FILE_BASE_URL}/{file_path}", stream=True,
                          timeout=(10, min(60.0, max(1.0, timeout)))) as r:
            if r.status_code != 200:
                raise BaleDownloadError("http", "خطا در دانلود فایل از سرور. دوباره تلاش کنید.")
            cl = r.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                raise too_big
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    if time.monotonic() > deadline:
                        raise BaleDownloadError("timeout", "دانلود فایل بیش از حد طول کشید. دوباره تلاش کنید.")
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        raise too_big
                    f.write(chunk)
    except BaleDownloadError:
        dest.unlink(missing_ok=True)
        raise
    except requests.Timeout:
        dest.unlink(missing_ok=True)
        log.warning("دانلود فایل از بله ناموفق: Timeout")
        raise BaleDownloadError("timeout", "دانلود فایل بیش از حد طول کشید. دوباره تلاش کنید.") from None
    except requests.RequestException as e:
        dest.unlink(missing_ok=True)
        log.warning(f"دانلود فایل از بله ناموفق: {type(e).__name__}")
        raise BaleDownloadError("network", "خطا در دانلود فایل از سرور. دوباره تلاش کنید.") from None
    except OSError as e:
        dest.unlink(missing_ok=True)
        log.error(f"ذخیره‌ی فایل دانلودی ناموفق: {type(e).__name__}")
        raise BaleDownloadError("io", "ذخیره‌ی فایل روی سرور ناموفق بود.") from None
    return total
