"""
دسترسی به جدول users.
"""

from datetime import datetime
from typing import Dict, Optional

from kodbot.db.connection import get_db


def get_user(user_id: int) -> Optional[Dict]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
        return dict(row) if row else None


def upsert_user(user_id: int, username: str = None, full_name: str = None) -> bool:
    """ثبت کاربر یا به‌روزرسانی نام/آخرین فعالیت. True فقط وقتی همین فراخوانی ردیف را ساخته باشد."""
    now = datetime.now().isoformat()
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO users (user_id, username, full_name, joined_at, last_active) VALUES (?,?,?,?,?)"
            " ON CONFLICT(user_id) DO NOTHING",
            (user_id, username, full_name, now, now)
        )
        if cur.rowcount == 1:
            return True
        conn.execute(
            "UPDATE users SET username=?, full_name=?, last_active=? WHERE user_id=?",
            (username, full_name, now, user_id)
        )
        return False
