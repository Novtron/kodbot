"""
پلن مؤثر کاربر (با اعمال انقضا) و بررسی محدودیت‌های پلن.

قاعده‌ی واحد انقضا (resolve_plan_key): پلن غیررایگان با plan_expires_at گذشته → 'free'؛
plan_expires_at خالی (NULL) یعنی بدون انقضا (پلن داده‌شده توسط مدیر یا سازمانی)؛ کلید ناشناخته → 'free'.
همه‌ی بخش‌ها باید به‌جای `PLANS.get(u["plan"])` از get_effective_plan / get_effective_plan_key استفاده کنند.
"""

import threading
from contextlib import contextmanager
from datetime import datetime
from typing import Mapping, Optional, Union

from kodbot.config.plans import PLANS
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.users import get_user

UserRef = Union[int, Mapping, None]


def _parse_expiry(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _col(row, name, default=None):
    """مقدار ستون از dict یا sqlite3.Row (اگر ستون نباشد default)."""
    if row is None:
        return default
    try:
        return row[name] if name in row.keys() else default
    except (KeyError, IndexError):
        return default


def resolve_plan_key(user: Optional[Mapping], now: datetime = None) -> str:
    """کلید پلن مؤثر برای یک ردیف users (dict یا sqlite3.Row)؛ None → 'free'."""
    if not user:
        return "free"
    plan = _col(user, "plan") or "free"
    if plan not in PLANS:
        return "free"
    if plan == "free":
        return plan
    raw = _col(user, "plan_expires_at")
    if raw:
        expires = _parse_expiry(raw)
        if expires is None:
            # تاریخ خراب را منقضی فرض نمی‌کنیم تا پلن پولی به‌خاطر فرمت از دست نرود؛ ولی ثبت می‌شود.
            log.warning(f"plan_expires_at نامعتبر برای کاربر {_col(user, 'user_id', '?')}: {str(raw)[:32]!r}")
        elif expires <= (now or datetime.now()):
            return "free"
    return plan


def _user_row(user_or_id: UserRef):
    if user_or_id is None:
        return None
    if isinstance(user_or_id, Mapping) or hasattr(user_or_id, "keys"):
        return user_or_id
    return get_user(int(user_or_id))


def get_effective_plan_key(user_or_id: UserRef) -> str:
    """کلید پلن مؤثر؛ ورودی: user_id یا ردیف users."""
    return resolve_plan_key(_user_row(user_or_id))


def get_effective_plan(user_or_id: UserRef) -> dict:
    """dict پلن مؤثر از PLANS (همان شیء، تغییر ندهید)؛ ورودی: user_id یا ردیف users."""
    return PLANS[get_effective_plan_key(user_or_id)]


def _with_extra(base, extra) -> int:
    if base == -1:
        return -1
    return int(base) + int(extra or 0)


def get_effective_limits(user_or_id: UserRef) -> dict:
    """سقف‌های مؤثر = پلن مؤثر + آیتم‌های خریداری‌شده (extra_*). -1 یعنی نامحدود."""
    u = _user_row(user_or_id)
    key = resolve_plan_key(u)
    plan = PLANS[key]

    def extra(col):
        return _col(u, col, 0) or 0

    return {
        "plan_key": key,
        "plan": plan,
        "max_bots": _with_extra(plan["max_bots"], extra("extra_bots")),
        "max_libraries": _with_extra(plan["max_libraries"], extra("extra_libraries")),
        "max_memory_mb": _with_extra(plan["max_memory_mb"], extra("extra_memory_mb")),
        "log_retention_days": _with_extra(plan["log_retention_days"], extra("extra_log_days")),
    }


_resource_locks = {}
_resource_locks_guard = threading.Lock()


@contextmanager
def plan_resource_lock(user_id: int):
    """قفل per-user (درون‌پروسه‌ای، reentrant) برای اتمی کردن «بررسی سقف + تغییر وضعیت به running/installed/pending»:

        with plan_resource_lock(uid):
            ok, info = check_plan_limit(uid, "bots")
            if ok: ...start/insert...
    """
    with _resource_locks_guard:
        lock = _resource_locks.setdefault(int(user_id), threading.RLock())
    with lock:
        yield


_COUNTED_STATUSES = {
    "bots": (("running",), ("running", "pending")),
    "libraries": (("installed",), ("installed", "pending")),
}


def _count_resources(user_id: int, resource: str, statuses: tuple) -> int:
    marks = ",".join("?" * len(statuses))
    if resource == "bots":
        sql = f"SELECT COUNT(*) AS c FROM deployed_bots WHERE user_id=? AND status IN ({marks})"
    else:
        # نام‌های یکتا (بدون حساسیت به حروف): ردیف‌های تکراری نصب خودکار سهمیه را پر نکنند.
        sql = ("SELECT COUNT(DISTINCT LOWER(library_name)) AS c FROM library_installs "
               f"WHERE user_id=? AND status IN ({marks})")
    with get_db() as conn:
        return conn.execute(sql, (user_id, *statuses)).fetchone()["c"]


def check_plan_limit(user_id: int, resource: str, include_pending: bool = False) -> tuple:
    """بررسی آیا کاربر به محدودیت رسیده. خروجی: (True, تعداد فعلی) یا (False, پیام خطا).
    resource: 'bots' (ربات‌های running) یا 'libraries' (کتابخانه‌های installed، نام‌های یکتا).
    include_pending=True درخواست‌های pending را هم در سقف می‌شمارد (برای ثبت درخواست جدید).
    برای جلوگیری از عبور هم‌زمان از سقف، بررسی و ثبت را داخل plan_resource_lock(user_id) انجام دهید."""
    u = get_user(user_id)
    if not u:
        return False, "کاربر یافت نشد"
    if resource not in _COUNTED_STATUSES:
        return True, None
    limits = get_effective_limits(u)
    statuses = _COUNTED_STATUSES[resource][1 if include_pending else 0]
    count = _count_resources(user_id, resource, statuses)
    if resource == "bots":
        max_val = limits["max_bots"]
        if max_val != -1 and count >= max_val:
            return False, f"به حداکثر تعداد ربات ({max_val}) رسیده‌اید"
    else:
        max_val = limits["max_libraries"]
        if max_val != -1 and count >= max_val:
            return False, f"به حداکثر تعداد کتابخانه ({max_val}) رسیده‌اید"
    return True, count
