"""
اعتبارسنجی، رزرو/مصرف اتمی و ساخت کد تخفیف.

مصرف کد فقط هنگام فعال‌سازی اشتراک و داخل همان تراکنش (consume_discount_in_tx) انجام می‌شود.
فاکتورهای pending و منقضی‌نشده‌ی کاربران دیگر هر کدام یک استفاده از max_uses را رزرو می‌کنند تا
یک کد محدود (مثلاً یک‌بارمصرف) هم‌زمان در چند فاکتور تخفیف‌دار صادر نشود (C-07).
"""

import secrets
import string
from datetime import datetime
from typing import Optional

from kodbot.access.plans import get_effective_plan
from kodbot.db.connection import get_db

_CODE_ALPHABET = string.ascii_uppercase + string.digits


def _now_iso() -> str:
    return datetime.now().isoformat()


def _reserved_by_others(conn, code_id: int, user_id: int, now_iso: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS c FROM invoices WHERE discount_code_id=? AND user_id!=? AND status='pending'"
        " AND (expires_at IS NULL OR expires_at > ?)",
        (code_id, user_id, now_iso),
    ).fetchone()["c"]


def discount_problem(conn, dc, user_id: int, plan_key: str, now_iso: str = None) -> Optional[str]:
    """دلیل غیرقابل‌استفاده بودن ردیف کد تخفیف dc برای این کاربر و پلن (فارسی)، یا None اگر قابل استفاده است.
    conn: اتصال باز (برای اجرای داخل تراکنش فراخوان)."""
    now_iso = now_iso or _now_iso()
    if not dc:
        return "کد تخفیف معتبر نیست"
    if not dc["is_active"]:
        return "این کد تخفیف غیرفعال است"
    if dc["used_count"] + _reserved_by_others(conn, dc["id"], user_id, now_iso) >= dc["max_uses"]:
        return "این کد تخفیف تمام شده"
    if dc["expires_at"] and now_iso > dc["expires_at"]:
        return "این کد تخفیف منقضی شده"
    if dc["plan_target"] and dc["plan_target"] != plan_key:
        return "این کد برای پلن شما قابل استفاده نیست"
    used = conn.execute(
        "SELECT id FROM discount_uses WHERE code_id=? AND user_id=?", (dc["id"], user_id)
    ).fetchone()
    if used:
        return "شما قبلاً از این کد استفاده کرده‌اید"
    # پلن‌هایی با max_discount_codes=0 (رایگان یا پلن منقضی‌شده) اصلاً کد تخفیف نمی‌پذیرند.
    if get_effective_plan(user_id)["max_discount_codes"] == 0:
        return "پلن شما امکان استفاده از کد تخفیف ندارد"
    return None


def discount_amount_off(dc, price: int) -> int:
    """مبلغ تخفیف (تومان) برای قیمت price، محدود به بازه‌ی [0, price]."""
    value = int(dc["value"] or 0)
    off = int(price * value / 100) if dc["is_percent"] else value
    return max(0, min(int(price), off))


def validate_discount_code(code: str, user_id: int, plan_key: str) -> tuple:
    """بررسی کد تخفیف، برگرداندن (valid, amount_off, dc_obj_or_reason)"""
    with get_db() as conn:
        dc = conn.execute("SELECT * FROM discount_codes WHERE code=?", (code,)).fetchone()
        problem = discount_problem(conn, dc, user_id, plan_key)
        dc = dict(dc) if dc else None
    if problem:
        return False, 0, problem
    return True, dc["value"], dc


def consume_discount_in_tx(conn, code_id: int, user_id: int, now_iso: str = None) -> bool:
    """مصرف اتمی یک استفاده از کد داخل تراکنش باز فراخوان: فقط اگر کد فعال، منقضی‌نشده، زیر سقف max_uses
    و برای این کاربر استفاده‌نشده باشد. خروجی True یعنی مصرف شد."""
    now_iso = now_iso or _now_iso()
    cur = conn.execute(
        "UPDATE discount_codes SET used_count=used_count+1"
        " WHERE id=? AND is_active=1 AND used_count < max_uses"
        " AND (expires_at IS NULL OR expires_at='' OR expires_at >= ?)"
        " AND NOT EXISTS (SELECT 1 FROM discount_uses WHERE code_id=? AND user_id=?)",
        (code_id, now_iso, code_id, user_id),
    )
    if cur.rowcount != 1:
        return False
    conn.execute(
        "INSERT OR IGNORE INTO discount_uses (code_id, user_id, used_at) VALUES (?,?,?)",
        (code_id, user_id, now_iso),
    )
    return True


def apply_discount_code(code_id: int, user_id: int) -> bool:
    """مصرف مستقل یک کد (تراکنش جدا)؛ مسیر پرداخت از consume_discount_in_tx داخل تراکنش فعال‌سازی استفاده می‌کند."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        return consume_discount_in_tx(conn, code_id, user_id)


def create_discount_code(
    type_: str,
    value: int,
    is_percent: bool,
    created_by: int,
    max_uses: int = 1,
    expires_at: str = None,
    plan_target: str = None
) -> str:
    code = "PORO-" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
    with get_db() as conn:
        conn.execute(
            "INSERT INTO discount_codes (code, type, value, is_percent, max_uses, expires_at, created_by, plan_target) VALUES (?,?,?,?,?,?,?,?)",
            (code, type_, value, 1 if is_percent else 0, max_uses, expires_at, created_by, plan_target)
        )
    return code
