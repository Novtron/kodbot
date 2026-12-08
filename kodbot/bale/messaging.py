"""
ارسال امن پیام (fallback بدون Markdown)، escape متن کاربر و ارسال فایل‌های بزرگ.
"""

import re

import requests

from kodbot.bale.client import api, edit_message, send_message
from kodbot.config.settings import BASE_URL
from kodbot.core.logger import log


_MD_SPECIAL_RE = re.compile(r"([_*`\[])")
_MD_STRIP_RE = re.compile(r"\\([_*`\[])|[*`]")


def md_escape(text) -> str:
    """خنثی‌کردن کاراکترهای ویژه‌ی Markdown بله (_ * ` [) در متن کنترل‌شده توسط کاربر
    (نام، توضیح، پیام تیکت، ...) پیش از درج در پیام parse_mode=Markdown.
    داخل بک‌تیک (`...`) از utils.files._md_code استفاده کنید، نه این تابع."""
    return _MD_SPECIAL_RE.sub(r"\\\1", "" if text is None else str(text))


def _strip_md(text: str) -> str:
    """متن ساده برای fallback: نشانه‌های * و ` حذف و escapeهای md_escape باز می‌شوند."""
    return _MD_STRIP_RE.sub(lambda m: m.group(1) or "", text or "")


def _is_markdown_error(res: dict) -> bool:
    """فقط ردِ درخواست توسط خود بله (4xx مثل can't parse entities) ارزش ارسال دوباره بدون
    Markdown را دارد؛ خطای شبکه/timeout (ممکن است پیام رسیده باشد)، 429 و 5xx نه."""
    if not isinstance(res, dict) or res.get("ok") or res.get("network_error"):
        return False
    code = res.get("error_code")
    return code is None or (isinstance(code, int) and 400 <= code < 500 and code != 429)


def _send_plain(chat_id, text, reply_markup=None):
    """ارسال پیام بدون parse_mode (برای متن‌هایی که ممکن است کاراکتر Markdown داشته باشند)"""
    d = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if reply_markup:
        d["reply_markup"] = reply_markup
    return api("sendMessage", d)


def _send_md_safe(chat_id, text, reply_markup=None):
    """اول با Markdown؛ فقط اگر بله خود درخواست را رد کرد (4xx غیر از 429)، متن ساده.
    خروجی: نتیجه‌ی آخرین تلاش."""
    res = send_message(chat_id, text, reply_markup=reply_markup)
    if _is_markdown_error(res):
        res = _send_plain(chat_id, _strip_md(text), reply_markup)
    return res


def _edit_md_safe(chat_id, msg_id, text, reply_markup=None):
    """مثل _send_md_safe برای ویرایش پیام؛ نتیجه‌ی آخرین تلاش را برمی‌گرداند."""
    res = edit_message(chat_id, msg_id, text, reply_markup=reply_markup)
    if _is_markdown_error(res):
        d = {"chat_id": chat_id, "message_id": msg_id, "text": _strip_md(text)}
        if reply_markup:
            d["reply_markup"] = reply_markup
        res = api("editMessageText", d)
    return res


def _send_document_big(chat_id, file_path, caption: str = "", timeout: int = 180) -> dict:
    """ارسال فایل بزرگ با timeout بلندتر (send_document پیش‌فرض ۳۰ ثانیه است)"""
    try:
        with open(file_path, "rb") as f:
            r = requests.post(f"{BASE_URL}/sendDocument", data={"chat_id": chat_id, "caption": caption},
                              files={"document": f}, timeout=timeout)
        return r.json()
    except Exception as e:
        log.error(f"ارسال فایل ناموفق: {type(e).__name__}")
        return {"ok": False, "error": type(e).__name__, "network_error": True}
