"""
مدیریت فهرست مدیران و بررسی دسترسی مدیر.

مدیران مؤثر = settings.BASE_ADMIN_IDS (env، تغییرناپذیر) ∪ extra_admin_ids (دیتابیس).
settings.ADMIN_IDS فقط خروجیِ مشتق برای سازگاری است و هرگز به‌عنوان ورودی خوانده نمی‌شود؛
به همین دلیل حذف یک مدیر اضافه بلافاصله در is_admin اثر می‌کند و با افزودن مدیر بعدی برنمی‌گردد.
"""

import json
from datetime import datetime
from typing import List

from kodbot.config import settings
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.settings_store import _json_get_setting

_EXTRA_KEY = "extra_admin_ids"


def _clean_ids(values) -> List[int]:
    out = set()
    if not isinstance(values, (list, tuple, set)):
        return []
    for x in values:
        if isinstance(x, bool):
            continue
        try:
            v = int(x)
        except (TypeError, ValueError):
            continue
        if v > 0:
            out.add(v)
    return sorted(out)


def get_extra_admin_ids() -> List[int]:
    """مدیران اضافه‌شده از پنل (فقط دیتابیس)."""
    return _clean_ids(_json_get_setting(_EXTRA_KEY, []))


def get_admin_ids() -> List[int]:
    return sorted(set(settings.BASE_ADMIN_IDS) | set(get_extra_admin_ids()))


def sync_admin_globals() -> List[int]:
    """بازسازی settings.ADMIN_IDS از پایه ∪ اضافه‌ها؛ در استارت و بعد از هر تغییر مدیران صدا زده شود."""
    settings.ADMIN_IDS = get_admin_ids()
    return settings.ADMIN_IDS


def is_admin(user_id: int) -> bool:
    if user_id in settings.BASE_ADMIN_IDS:
        return True
    return user_id in get_extra_admin_ids()


def _update_extras(change) -> List[int]:
    """read-modify-write اتمی extra_admin_ids (قفل نوشتن SQLite) تا دو تغییر هم‌زمان هم را بازنویسی نکنند."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value FROM admin_settings WHERE key=?", (_EXTRA_KEY,)).fetchone()
        try:
            current = set(_clean_ids(json.loads(row["value"]))) if row and row["value"] else set()
        except (TypeError, ValueError):
            current = set()
        new = sorted(change(current))
        conn.execute(
            "INSERT INTO admin_settings (key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (_EXTRA_KEY, json.dumps(new))
        )
    return new


def add_extra_admin(user_id: int, actor_id: int = None) -> str:
    """افزودن مدیر اضافه. خروجی: 'added' | 'already_admin' | 'invalid'."""
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        return "invalid"
    if user_id <= 0:
        return "invalid"
    if is_admin(user_id):
        return "already_admin"
    _update_extras(lambda cur: cur | {user_id})
    sync_admin_globals()
    log.info(f"مدیر {user_id} توسط {actor_id} افزوده شد ({datetime.now().isoformat()}).")
    return "added"


def remove_extra_admin(user_id: int, actor_id: int = None) -> str:
    """حذف مدیر اضافه. خروجی: 'removed' | 'base_admin' (از env؛ از پنل قابل حذف نیست) | 'not_admin' | 'invalid'."""
    try:
        user_id = int(user_id)
    except (TypeError, ValueError):
        return "invalid"
    if user_id in settings.BASE_ADMIN_IDS:
        return "base_admin"
    if user_id not in get_extra_admin_ids():
        return "not_admin"
    _update_extras(lambda cur: cur - {user_id})
    sync_admin_globals()
    log.info(f"مدیر {user_id} توسط {actor_id} حذف شد ({datetime.now().isoformat()}).")
    return "removed"
