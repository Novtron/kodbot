"""
کانال‌های اجباری، بررسی عضویت و شرایط فعال‌سازی کاربر.

check_activation(user_id) -> (ok, reason):
    (True, "active")            کاربر فعال است و عضو همه‌ی کانال‌هاست.
    (True, "ready")             شرایط همین الان کامل شد و کاربر در همین تابع فعال (is_active=1) شد.
    (False, "need_invites:N")   N دعوت دیگر لازم است.
    (False, "need_channel")     عضویت کانال تأیید نشد (عضو نیست یا API بله خطا داد).
    (False, "blocked")          کاربر مسدود است.
    (False, "not_found")        کاربر در دیتابیس نیست.

کلید required_channels در admin_settings: نبودِ کلید = نصب قدیمی (fallback به channel_username)؛
لیست خالیِ ذخیره‌شده = عمداً هیچ کانال اجباری‌ای وجود ندارد.
"""

import re
import threading
import time
from typing import List, Optional, Tuple

from kodbot.bale.client import api
from kodbot.config import settings
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.settings_store import _json_get_setting, _json_set_setting, get_setting
from kodbot.db.users import get_user

_MEMBER_STATUSES = ("member", "administrator", "creator")
_CHANNEL_RE = re.compile(r"^@[A-Za-z0-9_]{3,64}$")

# فقط نتیجه‌ی مثبت و فقط در مسیر پرتکرار is_active_user کش می‌شود؛ خروج از کانال حداکثر با این تأخیر دیده می‌شود.
MEMBERSHIP_CACHE_TTL = 60.0
_CACHE_MAX_ENTRIES = 10000
_cache_lock = threading.Lock()
_member_cache = {}  # user_id -> (expires_monotonic, channels_tuple)

_channels_lock = threading.Lock()
_API_ERROR_LOG_INTERVAL = 300.0
_last_api_error_log = {}  # channel -> monotonic


def _normalize(ch) -> str:
    ch = str(ch).strip()
    if not ch:
        return ""
    return ch if ch.startswith("@") else f"@{ch.lstrip('@')}"


def normalize_channel(raw) -> Optional[str]:
    """یوزرنیم کانال را به شکل @name برمی‌گرداند؛ ورودی خالی/نامعتبر → None."""
    ch = _normalize(raw or "")
    return ch if _CHANNEL_RE.match(ch) else None


def get_required_channels() -> List[str]:
    channels = _json_get_setting("required_channels", None)
    if isinstance(channels, list):
        cleaned = []
        for ch in channels:
            ch = _normalize(ch)
            if ch and ch not in cleaned:
                cleaned.append(ch)
        return cleaned
    single = get_setting("channel_username", settings.CHANNEL_USERNAME) or settings.CHANNEL_USERNAME
    single = _normalize(single)
    return [single] if single else []


def set_required_channels(channels: List[str]):
    cleaned = []
    for ch in channels:
        ch = _normalize(ch)
        if ch and ch not in cleaned:
            cleaned.append(ch)
    _json_set_setting("required_channels", cleaned)


def add_required_channel(raw) -> Tuple[str, Optional[str]]:
    """('added' | 'exists' | 'invalid', channel) — برای 'exists' نام ثبت‌شده‌ی فعلی برمی‌گردد."""
    ch = normalize_channel(raw)
    if ch is None:
        return "invalid", None
    with _channels_lock:
        chans = get_required_channels()
        existing = next((c for c in chans if c.lower() == ch.lower()), None)
        if existing:
            return "exists", existing
        set_required_channels(chans + [ch])
    return "added", ch


def remove_required_channel(raw) -> Tuple[str, Optional[str]]:
    """('removed' | 'not_found' | 'invalid', channel) — حذف آخرین کانال مجاز است (لیست خالی ذخیره می‌شود)."""
    ch = normalize_channel(raw)
    if ch is None:
        return "invalid", None
    with _channels_lock:
        chans = get_required_channels()
        kept = [c for c in chans if c.lower() != ch.lower()]
        if len(kept) == len(chans):
            return "not_found", ch
        set_required_channels(kept)
    return "removed", ch


def set_primary_channel(raw) -> Optional[List[str]]:
    """کانال اصلی (اولین کانال لیست) را عوض می‌کند و لیست جدید را برمی‌گرداند؛ ورودی نامعتبر → None."""
    ch = normalize_channel(raw)
    if ch is None:
        return None
    with _channels_lock:
        chans = get_required_channels()
        new = [ch] + [c for c in chans[1:] if c.lower() != ch.lower()]
        set_required_channels(new)
    return new


def _membership_cache_clear():
    with _cache_lock:
        _member_cache.clear()


def _cache_get(user_id: int, channels: tuple) -> bool:
    with _cache_lock:
        hit = _member_cache.get(user_id)
        if not hit:
            return False
        if hit[0] < time.monotonic() or hit[1] != channels:
            _member_cache.pop(user_id, None)
            return False
        return True


def _cache_put(user_id: int, channels: tuple):
    now = time.monotonic()
    with _cache_lock:
        if len(_member_cache) >= _CACHE_MAX_ENTRIES:
            for uid in [u for u, (exp, _c) in _member_cache.items() if exp < now]:
                _member_cache.pop(uid, None)
            if len(_member_cache) >= _CACHE_MAX_ENTRIES:
                _member_cache.clear()
        _member_cache[user_id] = (now + MEMBERSHIP_CACHE_TTL, channels)


def _log_api_error(ch: str, res: dict):
    now = time.monotonic()
    if now - _last_api_error_log.get(ch, float("-inf")) < _API_ERROR_LOG_INTERVAL:
        return
    _last_api_error_log[ch] = now
    detail = res.get("description") or res.get("error") or "unknown"
    log.warning(f"⚠️ getChatMember برای {ch} ناموفق بود (error_code={res.get('error_code')}): {str(detail)[:120]} "
                f"— عضویت تأیید نشد؛ دسترسی ربات به کانال را بررسی کنید.")


def _verify(user_id: int, already_joined: bool, use_cache: bool) -> bool:
    channels = tuple(get_required_channels())
    if not channels:
        return True
    if use_cache and _cache_get(user_id, channels):
        return True
    for ch in channels:
        try:
            res = api("getChatMember", {"chat_id": ch, "user_id": user_id})
        except Exception as e:
            log.warning(f"⚠️ getChatMember برای {ch}: {type(e).__name__}")
            return False
        if not isinstance(res, dict) or not res.get("ok"):
            # خطای API از «عضو نیست» جدا لاگ می‌شود ولی fail-closed می‌ماند.
            _log_api_error(ch, res if isinstance(res, dict) else {})
            return False
        status = (res.get("result") or {}).get("status")
        if status not in _MEMBER_STATUSES:
            return False
    _cache_put(user_id, channels)
    if not already_joined:
        with get_db() as conn:
            conn.execute("UPDATE users SET channel_joined=1 WHERE user_id=? AND channel_joined=0", (user_id,))
    return True


def verify_required_channels(user_id: int) -> bool:
    u = get_user(user_id)
    return _verify(user_id, bool(u and u.get("channel_joined")), use_cache=False)


def check_activation(user_id: int) -> tuple:
    u = get_user(user_id)
    if not u:
        return False, "not_found"
    if u["is_blocked"]:
        return False, "blocked"
    if u["is_active"]:
        if _verify(user_id, bool(u.get("channel_joined")), use_cache=False):
            return True, "active"
        return False, "need_channel"
    invite_needed = max(0, settings.REQUIRED_INVITES - int(u["invite_count"] or 0))
    if invite_needed > 0:
        return False, f"need_invites:{invite_needed}"
    # channel_joined همراه با فعال‌سازی پایین نوشته می‌شود.
    if not _verify(user_id, True, use_cache=False):
        return False, "need_channel"
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE users SET is_active=1, channel_joined=1 WHERE user_id=? AND is_blocked=0", (user_id,))
        activated = cur.rowcount == 1
    if not activated:
        return False, "blocked"
    return True, "ready"


def is_active_user(user_id: int) -> bool:
    u = get_user(user_id)
    if not u:
        return False
    if u["is_blocked"]:
        return False
    if not u["is_active"]:
        return False
    return _verify(user_id, bool(u.get("channel_joined")), use_cache=True)
