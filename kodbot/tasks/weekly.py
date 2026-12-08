"""
زمان‌بند هفتگی (آمار و برندگان): شنبه‌ها ساعت ۹ به وقت ساعت سرور.

هر هفته فقط یک بار اجرا می‌شود (کلید weekly_last_run در admin_settings که پیش از اجرا به‌صورت
اتمی تصاحب می‌شود) تا ری‌استارت در همان ساعت جوایز را دوباره ندهد؛ خطای هر کار لاگ می‌شود و
نه کار دیگر را متوقف می‌کند نه thread زمان‌بند را.
"""

import time
from datetime import datetime

from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.services.reports import announce_weekly_winners, handle_weekly_stats_send

RUN_WEEKDAY = 5          # شنبه (datetime.weekday)
RUN_HOUR = 9
LAST_RUN_KEY = "weekly_last_run"
POLL_SECONDS = 30


def _claim_run(run_key: str) -> bool:
    """True فقط برای اولین فراخوان با این run_key (تاریخ روز اجرا)."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value FROM admin_settings WHERE key=?", (LAST_RUN_KEY,)).fetchone()
        if row and row["value"] == run_key:
            return False
        conn.execute(
            "INSERT INTO admin_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (LAST_RUN_KEY, run_key),
        )
    return True


def run_weekly_jobs_if_due(now: datetime = None) -> bool:
    """یک دور زمان‌بند؛ True اگر کارهای هفتگی در این دور اجرا شدند."""
    now = now or datetime.now()
    if now.weekday() != RUN_WEEKDAY or now.hour != RUN_HOUR:
        return False
    if not _claim_run(now.date().isoformat()):
        return False
    for name, job in (("weekly_stats", handle_weekly_stats_send), ("weekly_winners", announce_weekly_winners)):
        try:
            job()
        except Exception:
            log.exception(f"کار هفتگی {name} ناموفق بود")
    return True


def weekly_scheduler():
    """حلقه‌ی بی‌پایان thread زمان‌بند (از app.main)."""
    while True:
        try:
            run_weekly_jobs_if_due()
        except Exception:
            log.exception("خطا در زمان‌بند هفتگی")
        time.sleep(POLL_SECONDS)
