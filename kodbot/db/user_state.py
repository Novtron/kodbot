"""
ذخیره‌ی وضعیت FSM هر کاربر در دیتابیس.

stateهای رهاشده منقضی می‌شوند (updated_at): stateهای حساس مدیریتی پس از
SENSITIVE_STATE_TTL و بقیه پس از STATE_TTL؛ get_state برای state منقضی وضعیت خالی
برمی‌گرداند و ردیف را پاک می‌کند تا پیام متنی بی‌ربطِ بعدی به عملیات قدیمی اعمال نشود.
"""

import json
from datetime import datetime, timedelta
from typing import Dict, Optional

from kodbot.core.logger import log
from kodbot.db.connection import get_db


STATE_TTL = timedelta(hours=24)
SENSITIVE_STATE_TTL = timedelta(hours=2)
_SENSITIVE_PREFIXES = ("admin_", "create_discount_", "new_challenge_", "new_lottery_", "reject_")
_SENSITIVE_STATES = {"change_payment_token", "broadcast_waiting_msg", "scrape_reject_reason"}


def _ttl_for(state: Optional[str]) -> timedelta:
    if state and (state in _SENSITIVE_STATES or state.startswith(_SENSITIVE_PREFIXES)):
        return SENSITIVE_STATE_TTL
    return STATE_TTL


def _is_expired(state: Optional[str], updated_at: Optional[str], now: datetime = None) -> bool:
    if not updated_at:
        return False
    try:
        ts = datetime.fromisoformat(updated_at)
    except (TypeError, ValueError):
        return False
    return (now or datetime.now()) - ts > _ttl_for(state)


def _load_data(raw) -> dict:
    try:
        data = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def set_state(user_id: int, state: str, data: dict = None):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO user_states (user_id, state, data, updated_at) VALUES (?,?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET state=excluded.state, data=excluded.data, updated_at=excluded.updated_at",
            (user_id, state, json.dumps(data or {}, ensure_ascii=False), datetime.now().isoformat())
        )


def get_state(user_id: int) -> Dict:
    with get_db() as conn:
        row = conn.execute("SELECT state, data, updated_at FROM user_states WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            return {"state": None, "data": {}}
        if _is_expired(row["state"], row["updated_at"]):
            # شرط updated_at: اگر هم‌زمان state تازه‌ای ثبت شده باشد پاک نمی‌شود.
            conn.execute("DELETE FROM user_states WHERE user_id=? AND updated_at=?", (user_id, row["updated_at"]))
            log.info(f"state منقضی کاربر {user_id} ({row['state']}) پاک شد.")
            return {"state": None, "data": {}}
        return {"state": row["state"], "data": _load_data(row["data"])}


def clear_state(user_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM user_states WHERE user_id=?", (user_id,))


def pop_state_if(user_id: int, expected_state: str) -> Optional[dict]:
    """تصاحب اتمی state: اگر state فعلی کاربر expected_state (و منقضی‌نشده) باشد آن را حذف و data را
    برمی‌گرداند؛ در غیر این صورت None. از بین چند پیام هم‌زمان فقط یکی data می‌گیرد."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT data, updated_at FROM user_states WHERE user_id=? AND state=?", (user_id, expected_state)
        ).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM user_states WHERE user_id=?", (user_id,))
        if _is_expired(expected_state, row["updated_at"]):
            return None
        return _load_data(row["data"])
