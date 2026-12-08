"""
منطق ترکیب ایموجی (Emoji Kitchen) و تبدیل ایموجی به GIF.

درخواست‌های شبکه در نخ پردازش آپدیت اجرا می‌شوند، پس محدودند: جست‌وجوی Emoji Kitchen مهلت کل
دارد و نتیجه‌ی قطعی (پیدا شد / همه 404) کش می‌شود؛ دریافت تصویر stream با سقف حجم است.
"""

import threading
import time
from collections import OrderedDict

import requests

from kodbot.core.logger import log

_HEADERS = {"User-Agent": "Mozilla/5.0 (Linux; Android 12)"}
_KITCHEN_BASE = "https://www.gstatic.com/android/keyboard/emojikitchen"
_KITCHEN_DATES = (
    "20230803", "20230301", "20221101", "20220815",
    "20220406", "20211115", "20210521", "20210218", "20201001",
)
KITCHEN_LOOKUP_DEADLINE = 8.0
_HEAD_TIMEOUT = 3.0
MAX_IMAGE_BYTES = 2 * 1024 * 1024
_MIN_IMAGE_BYTES = 100
_CACHE_MAX = 512

_kitchen_cache = OrderedDict()
_cache_lock = threading.Lock()

_MODIFIERS = {0xFE0F, 0x200D, 0x20E3}
_KEYCAP_BASES = set("0123456789#*")


def _is_modifier(cp: int) -> bool:
    return cp in _MODIFIERS or 0x1F3FB <= cp <= 0x1F3FF


def _emoji_codepoint(emoji: str) -> str:
    """کدپوینت پایه‌ی ایموجی (بدون variation selector، ZWJ، keycap و رنگ پوست)."""
    for c in emoji:
        cp = ord(c)
        if _is_modifier(cp):
            continue
        if cp > 0x2000 or c in _KEYCAP_BASES:
            return f"{cp:x}"
    return ""


def _cache_get(key):
    with _cache_lock:
        if key in _kitchen_cache:
            _kitchen_cache.move_to_end(key)
            return _kitchen_cache[key]
    return None


def _cache_put(key, value: str):
    with _cache_lock:
        _kitchen_cache[key] = value
        _kitchen_cache.move_to_end(key)
        while len(_kitchen_cache) > _CACHE_MAX:
            _kitchen_cache.popitem(last=False)


def _find_kitchen_url(e1: str, e2: str, deadline: float = KITCHEN_LOOKUP_DEADLINE) -> str:
    """URL ترکیب دو ایموجی در Emoji Kitchen گوگل، یا '' اگر پیدا نشد / مهلت تمام شد."""
    c1 = _emoji_codepoint(e1)
    c2 = _emoji_codepoint(e2)
    if not c1 or not c2:
        return ""
    key = tuple(sorted((c1, c2)))
    cached = _cache_get(key)
    if cached is not None:
        return cached

    candidates = [
        f"{_KITCHEN_BASE}/{date}/u{first}/u{first}_u{second}.png"
        for date in _KITCHEN_DATES
        for first, second in ((c1, c2), (c2, c1))
    ]
    end = time.monotonic() + deadline
    definitive = True
    for url in candidates:
        remaining = end - time.monotonic()
        if remaining <= 0.2:
            definitive = False
            break
        try:
            r = requests.head(url, timeout=min(_HEAD_TIMEOUT, remaining), headers=_HEADERS)
        except requests.RequestException:
            definitive = False
            continue
        if r.status_code == 200:
            _cache_put(key, url)
            return url
        if r.status_code != 404:
            definitive = False
    if definitive:
        _cache_put(key, "")
    return ""


def _fetch_image(url: str, max_bytes: int = MAX_IMAGE_BYTES, timeout: float = 10.0):
    """بایت‌های تصویر یا None (وضعیت غیر 200، بزرگ‌تر از سقف، خیلی کوچک، مهلت یا خطای شبکه)."""
    end = time.monotonic() + timeout
    try:
        with requests.get(url, stream=True, timeout=(5, timeout), headers=_HEADERS) as r:
            if r.status_code != 200:
                return None
            cl = r.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                return None
            buf = bytearray()
            for chunk in r.iter_content(chunk_size=65536):
                buf += chunk
                if len(buf) > max_bytes or time.monotonic() > end:
                    return None
    except requests.RequestException as e:
        log.warning(f"دریافت تصویر ایموجی ناموفق: {type(e).__name__}")
        return None
    return bytes(buf) if len(buf) >= _MIN_IMAGE_BYTES else None


def _is_emoji(text: str) -> bool:
    """بررسی اینکه آیا کاراکتر ایموجی است"""
    for c in text:
        cp = ord(c)
        if (0x1F300 <= cp <= 0x1FAFF or   # ایموجی‌های اصلی
                0x2600 <= cp <= 0x27BF or  # نمادهای متفرقه
                0x2300 <= cp <= 0x23FF or  # نمادهای فنی
                0xFE00 <= cp <= 0xFE0F or  # variation selectors
                0x1F000 <= cp <= 0x1F02F): # mahjong/domino
            return True
    return False


def _extract_emojis(text: str) -> list:
    """استخراج ایموجی‌ها از متن؛ دنباله‌ی ZWJ (👨‍👩‍👧)، keycap (1️⃣)، رنگ پوست و FE0F یک ایموجی‌اند."""
    result = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        keycap = c in _KEYCAP_BASES and i + 1 < n and ord(text[i + 1]) in (0xFE0F, 0x20E3)
        if ord(c) > 0x2000 or keycap:
            j = i + 1
            while j < n:
                cp = ord(text[j])
                if cp == 0x200D and j + 1 < n:
                    j += 2  # ZWJ کاراکتر بعدی را به همین ایموجی می‌چسباند
                elif cp in (0xFE0F, 0x20E3) or 0x1F3FB <= cp <= 0x1F3FF:
                    j += 1
                else:
                    break
            result.append(text[i:j])
            i = j
        else:
            i += 1
    return [e for e in result if _is_emoji(e)]


def _emoji_to_gif_url(emoji: str) -> str:
    """ساخت URL گیف Noto Emoji گوگل"""
    code = "-".join(f"{ord(c):x}" for c in emoji if ord(c) != 0xfe0f)
    return f"https://fonts.gstatic.com/s/e/notoemoji/latest/{code}/512.gif"
