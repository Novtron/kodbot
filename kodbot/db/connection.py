"""
ساخت اتصال SQLite به دیتابیس اصلی کدبات.

قرارداد: همیشه `with get_db() as conn:` — در خروج موفق commit، در استثنا rollback و
در هر دو حالت اتصال بسته می‌شود. پس conn و cursorهای آن نباید بیرون از بلوک with
استفاده شوند (خواندن rowcount/lastrowid یک cursor بعد از بسته شدن هنوز مجاز است).
"""

import sqlite3

from kodbot.config.paths import DB_PATH


# انتظار برای قفل نوشتن (ثانیه). sqlite3.connect همین مقدار را به‌عنوان busy_timeout تنظیم می‌کند.
DB_TIMEOUT_SECONDS = 10


class _ClosingConnection(sqlite3.Connection):
    """اتصالی که در پایان with پس از commit/rollback بسته می‌شود."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False,
                           factory=_ClosingConnection)
    conn.row_factory = sqlite3.Row
    return conn
