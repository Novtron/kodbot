"""
Watchdog پس‌زمینه برای راه‌اندازی مجدد ربات‌های کرش‌کرده.
"""

import time
import threading
from typing import Optional, Tuple

from kodbot.bale.client import send_message
from kodbot.bale.messaging import md_escape
from kodbot.core.logger import log
from kodbot.core.runtime import bot_processes, bot_restart_count
from kodbot.db.connection import get_db
from kodbot.services.hosting.locks import _get_bot_op_lock, is_bot_in_maintenance
from kodbot.services.hosting.logs import enforce_bot_log_size
from kodbot.services.hosting.process import _restart_allowed, _terminate_bot_process, start_bot_process


WATCHDOG_INTERVAL = 30


def _recover_crashed_bot(bot) -> Optional[Tuple[int, str]]:
    """ری‌استارت ربات کرش‌کرده زیر قفل عملیات همان ربات. اگر کرش‌ها پیاپی‌اند (قاعده‌ی _restart_allowed)
    ربات error می‌شود و (user_id, متن اعلان) برمی‌گردد تا پس از آزاد شدن قفل ارسال شود."""
    bot_id = bot["id"]
    # اگر عملیاتی همین الان روی این ربات شروع شده، دست نگه دار
    op_lock = _get_bot_op_lock(bot_id)
    if not op_lock.acquire(blocking=False):
        return None
    try:
        if is_bot_in_maintenance(bot_id):
            return None
        # وضعیت و پروسه بعد از گرفتن قفل دوباره بررسی می‌شود
        with get_db() as conn:
            fresh = conn.execute(
                "SELECT status, file_path FROM deployed_bots WHERE id=?", (bot_id,)
            ).fetchone()
        if not fresh or fresh["status"] != "running":
            return None
        proc = bot_processes.get(bot_id)
        if proc is not None and proc.poll() is None:
            return None

        log.warning(f"ربات {bot_id} کرش کرد. تلاش برای راه‌اندازی مجدد...")
        if _restart_allowed(bot_id):
            attempt = bot_restart_count.get(bot_id, 0) + 1
            if start_bot_process(bot_id, fresh["file_path"], bot["bot_name"], bot["user_id"], is_auto_restart=True):
                log.info(f"ربات {bot_id} با موفقیت راه‌اندازی شد مجدد. (تلاش #{attempt})")
            else:
                log.error(f"ناموفق در راه‌اندازی مجدد ربات {bot_id}")
            return None

        log.error(f"ربات {bot_id} به حداکثر تلاش‌های راه‌اندازی مجدد رسید. متوقف می‌شود.")
        _terminate_bot_process(bot_id)  # فرزندان باقی‌مانده + pid=NULL
        with get_db() as conn:
            conn.execute("UPDATE deployed_bots SET status='error', pid=NULL WHERE id=?", (bot_id,))
        return (bot["user_id"],
                f"❌ ربات *{md_escape(bot['bot_name'])}* به‌طور مکرر کرش می‌کند و نتوانست راه‌اندازی شود.\n"
                f"لطفاً کد خود را بررسی کنید و از «🔁 استقرار دوباره» یا «🚀 استقرار جدید» استفاده کنید.")
    finally:
        op_lock.release()


def _watchdog_cycle() -> None:
    with get_db() as conn:
        active_bots = conn.execute(
            "SELECT id, file_path, bot_name, user_id FROM deployed_bots WHERE status='running'"
        ).fetchall()

    for bot in active_bots:
        bot_id = bot["id"]
        try:
            enforce_bot_log_size(bot_id)
            if is_bot_in_maintenance(bot_id):
                continue
            proc = bot_processes.get(bot_id)
            if proc is not None and proc.poll() is None:
                continue
            notice = _recover_crashed_bot(bot)
            if notice:
                send_message(*notice)
        except Exception as e:  # خطای یک ربات پایش بقیه را متوقف نکند
            log.error(f"watchdog: خطا برای ربات {bot_id}: {type(e).__name__}: {e}")


def watchdog_monitor():
    """نظارت بر ربات‌ها و راه‌اندازی مجدد خودکار ربات‌های کرش‌کرده.
    رباتی که در حالت «نگهداری» است (آپدیت، دیتابیس، استقرار دوباره، ری‌استارت، حذف)
    از دید watchdog پنهان است و هیچ‌وقت وسط عملیات بالا آورده نمی‌شود."""
    while True:
        try:
            time.sleep(WATCHDOG_INTERVAL)
            _watchdog_cycle()
        except Exception as e:
            log.error(f"خطا در watchdog_monitor: {type(e).__name__}: {e}")
            time.sleep(10)


def start_watchdog():
    """شروع watchdog thread"""
    watchdog_thread = threading.Thread(target=watchdog_monitor, daemon=True)
    watchdog_thread.start()
    log.info("✅ سیستم watchdog شروع شد")
