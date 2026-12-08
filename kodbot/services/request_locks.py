"""
تصاحب اتمی درخواست‌های در انتظار مدیر تا هر درخواست فقط یک بار رسیدگی شود
(دو مدیر هم‌زمان، یا تأیید و رد پشت سر هم روی یک درخواست).
"""

from datetime import datetime
from typing import Optional

from kodbot.db.connection import get_db

_LOCK_SQL = (
    "INSERT INTO admin_request_locks (scope, ref_id, decision, handled_by, handled_at) VALUES (?,?,?,?,?) "
    "ON CONFLICT(scope, ref_id) DO UPDATE SET decision=excluded.decision, handled_by=excluded.handled_by, "
    "handled_at=excluded.handled_at WHERE admin_request_locks.decision IS NULL"
)


def _mark_locked(scope: str, ref_id: int, decision: str, handled_by: int, conn=None) -> bool:
    """ثبت تصمیم مدیر برای (scope, ref_id) در یک دستور اتمی؛ فقط اولین فراخوان True می‌گیرد و تصمیم
    ثبت‌شده هرگز بازنویسی نمی‌شود. با conn در تراکنش فراخوان اجرا می‌شود تا با شکست بقیه‌ی
    نوشتن‌ها rollback شود (قفل بی‌صاحب نماند)."""
    params = (scope, ref_id, decision, handled_by, datetime.now().isoformat())
    if conn is not None:
        return conn.execute(_LOCK_SQL, params).rowcount == 1
    with get_db() as c:
        return c.execute(_LOCK_SQL, params).rowcount == 1


def claim_pending_request(req_id: int, req_type: str, new_status: str, conn=None) -> Optional[dict]:
    """تغییر اتمی وضعیت یک pending_requests از 'pending' به new_status، فقط اگر از نوع req_type باشد.
    خروجی: ردیف درخواست (dict) برای برنده‌ی رقابت؛ None اگر ناموجود، از نوع دیگر یا قبلاً رسیدگی‌شده باشد.
    با conn، تغییرات بعدی فراخوان (مثلاً ارتقای پلن) در همان تراکنش commit/rollback می‌شوند."""
    def _claim(c):
        cur = c.execute(
            "UPDATE pending_requests SET status=? WHERE id=? AND type=? AND status='pending'",
            (new_status, req_id, req_type),
        )
        if cur.rowcount != 1:
            return None
        row = c.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone()
        return dict(row) if row else None

    if conn is not None:
        return _claim(conn)
    with get_db() as c:
        return _claim(c)
