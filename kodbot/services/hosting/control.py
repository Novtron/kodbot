"""
عملیات پایه‌ی کنترل ربات: به‌روزرسانی فیلدها، توقف برای نگه‌داری، ازسرگیری و نگهبان وضعیت.
"""

import time
from typing import Optional

from kodbot.config.constants import MANAGEABLE_STATUSES
from kodbot.core.runtime import bot_last_restart, bot_processes, bot_restart_count
from kodbot.db.connection import get_db
from kodbot.services.hosting.process import _terminate_bot_process, start_bot_process
from kodbot.services.hosting.project import get_bot_row


# نام ستون‌ها در SQL درج می‌شوند؛ فقط این‌ها مجازند.
_BOT_FIELD_COLUMNS = frozenset({
    "status", "pid", "approved_by", "deployed_at", "file_path", "extra_files", "deployed_manifest",
    "deploy_version", "log_file", "last_started", "bot_name",
})


def _set_bot_fields(bot_id: int, **fields):
    if not fields:
        return
    unknown = set(fields) - _BOT_FIELD_COLUMNS
    if unknown:
        raise ValueError(f"ستون نامعتبر برای deployed_bots: {sorted(unknown)}")
    cols = ", ".join(f"{k}=?" for k in fields)
    with get_db() as conn:
        conn.execute(f"UPDATE deployed_bots SET {cols} WHERE id=?", (*fields.values(), bot_id))


def _reset_restart_counters(bot_id: int):
    bot_restart_count[bot_id] = 0
    bot_last_restart[bot_id] = 0.0


def _stop_for_maintenance(bot):
    """توقف پروسه‌ی ربات برای عملیات نگهداری (وضعیت در دیتابیس تغییر نمی‌کند؛
    watchdog به‌خاطر maintenance ربات را بالا نمی‌آورد)."""
    _terminate_bot_process(bot["id"], bot)
    _set_bot_fields(bot["id"], pid=None)


def _resume_bot(bot_id: int) -> Optional[str]:
    bot = get_bot_row(bot_id)
    if not bot:
        return None
    _reset_restart_counters(bot_id)
    return start_bot_process(bot_id, bot["file_path"], bot["bot_name"], bot["user_id"])


def _wait_process_alive(bot_id: int, seconds: float = 10) -> bool:
    """True اگر پروسه تا پایان مهلت زنده بماند"""
    end = time.time() + seconds
    while time.time() < end:
        proc = bot_processes.get(bot_id)
        if proc is None or proc.poll() is not None:
            return False
        time.sleep(0.5)
    proc = bot_processes.get(bot_id)
    return proc is not None and proc.poll() is None


def _guard_bot(bot, owner_id: Optional[int], need_manageable: bool = True) -> Optional[str]:
    """پیام خطا یا None. owner_id اگر داده شود باید صاحب ربات باشد."""
    if not bot:
        return "ربات یافت نشد."
    if owner_id is not None and bot["user_id"] != owner_id:
        return "ربات یافت نشد."
    if need_manageable and bot["status"] not in MANAGEABLE_STATUSES:
        return "این عملیات در وضعیت فعلی ربات ممکن نیست (ربات باید تأیید شده باشد)."
    return None
