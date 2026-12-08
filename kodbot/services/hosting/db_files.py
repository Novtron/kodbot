"""
ابزارهای پایه‌ی فایل‌های SQLite ربات: تشخیص نام، جست‌وجو، snapshot و اعتبارسنجی.
"""

import os
import shutil
import sqlite3
import time
from pathlib import Path
from typing import List, Optional

from kodbot.config.constants import (
    DB_EXTENSIONS,
    DB_SCAN_MAX_DEPTH,
    DB_SIDE_SUFFIXES,
    MB,
    ZIP_JUNK_DIRS,
)
from kodbot.config.paths import DB_PATH
from kodbot.config.settings import MAX_DB_UPLOAD_MB
from kodbot.core.logger import log
from kodbot.utils.files import fmt_size


def is_db_file_name(name: str) -> bool:
    return name.lower().endswith(DB_EXTENSIONS)


def is_db_side_file_name(name: str) -> bool:
    low = name.lower()
    return any(low.endswith(ext + suf) for ext in DB_EXTENSIONS for suf in DB_SIDE_SUFFIXES)


def is_db_related_name(name: str) -> bool:
    return is_db_file_name(name) or is_db_side_file_name(name)


def remove_db_side_files(db_path: Path):
    """حذف -wal / -shm / -journal یک فایل دیتابیس"""
    for suf in DB_SIDE_SUFFIXES:
        side = db_path.with_name(db_path.name + suf)
        try:
            if side.exists():
                side.unlink()
        except Exception as e:
            log.warning(f"حذف فایل جانبی {side} ناموفق: {e}")


def _same_file_as_main_db(st) -> bool:
    try:
        main = os.stat(DB_PATH)
    except OSError:
        return False
    return (st.st_dev, st.st_ino) == (main.st_dev, main.st_ino)


def find_db_files(bot_dir: Path, max_depth: int = DB_SCAN_MAX_DEPTH) -> List[Path]:
    """فایل‌های *.db / *.sqlite / *.sqlite3 داخل پوشه‌ی ربات (تا عمق max_depth پوشه)"""
    res: List[Path] = []
    bot_dir = Path(bot_dir)
    if not bot_dir.is_dir():
        return res
    base_depth = len(bot_dir.parts)
    for root, dirs, files in os.walk(bot_dir):
        depth = len(Path(root).parts) - base_depth
        dirs[:] = [d for d in dirs if d not in ZIP_JUNK_DIRS] if depth < max_depth else []
        for fn in files:
            if is_db_file_name(fn):
                p = Path(root) / fn
                if p.is_symlink():
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                # hard link (مثلاً به دیتابیس اصلی کدبات) هدف عملیات میزبان نمی‌شود.
                if st.st_nlink > 1 or _same_file_as_main_db(st):
                    log.warning(f"فایل دیتابیس با hard link نادیده گرفته شد: {p.name}")
                    continue
                res.append(p)
    return sorted(res)


SQLITE_HEADER = b"SQLite format 3\x00"


def is_sqlite_header(path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(16) == SQLITE_HEADER
    except OSError:
        return False


def harden_untrusted_connection(conn: sqlite3.Connection, budget_seconds: float = 0) -> sqlite3.Connection:
    """دیتابیس کاربر نامطمئن است: trusted_schema=OFF، حالت DEFENSIVE (در صورت پشتیبانی) و
    قطع کوئری‌های طولانی‌تر از budget_seconds با progress handler (schema مخرب نتواند ترد را نگه دارد)."""
    try:
        conn.execute("PRAGMA trusted_schema=OFF")
    except sqlite3.Error:
        pass
    defensive = getattr(sqlite3, "SQLITE_DBCONFIG_DEFENSIVE", None)
    if defensive is not None and hasattr(conn, "setconfig"):
        try:
            conn.setconfig(defensive, True)
        except sqlite3.Error:
            pass
    if budget_seconds and budget_seconds > 0:
        deadline = time.monotonic() + budget_seconds
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10000)
    return conn


def _count_db_tables(path: Path) -> Optional[int]:
    try:
        conn = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, timeout=5)
        try:
            harden_untrusted_connection(conn, 5)
            row = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchone()
            return int(row[0])
        finally:
            conn.close()
    except Exception:
        return None


def _sqlite_snapshot(src: Path, dst: Path):
    """نسخه‌ی سازگار از یک دیتابیس SQLite با Connection.backup()
    (کپی خام برای دیتابیس WAL-mode ناسازگار است)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_conn = None
    dst_conn = None
    try:
        try:
            src_conn = sqlite3.connect(f"{Path(src).resolve().as_uri()}?mode=ro", uri=True, timeout=10)
            harden_untrusted_connection(src_conn, SNAPSHOT_BUDGET_SECONDS)
            src_conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
        except sqlite3.OperationalError as e:
            if _is_lock_error(e):
                raise
            if src_conn is not None:
                try:
                    src_conn.close()
                except Exception:
                    pass
            # mode=ro برای WAL بدون فایل -shm قابل‌نوشتن ممکن نیست؛ اتصال عادی (backup فقط می‌خواند)
            src_conn = sqlite3.connect(str(src), timeout=10)
            harden_untrusted_connection(src_conn, SNAPSHOT_BUDGET_SECONDS)
        dst_conn = sqlite3.connect(str(dst))
        src_conn.backup(dst_conn)
    finally:
        for c in (dst_conn, src_conn):
            if c is not None:
                try:
                    c.close()
                except Exception:
                    pass


SNAPSHOT_BUDGET_SECONDS = 120
SNAPSHOT_LOCK_RETRIES = 3


def _is_lock_error(e: Exception) -> bool:
    msg = str(e).lower()
    return isinstance(e, sqlite3.OperationalError) and ("locked" in msg or "busy" in msg)


def _snapshot_or_copy(src: Path, dst: Path):
    """snapshot سازگار؛ کپی ساده فقط برای فایلی که SQLite نیست (هدر) یا خراب/غیرقابل‌خواندن است.
    قفل بودن دیتابیس (ربات در حال نوشتن) چند بار تکرار و در نهایت sqlite3.OperationalError می‌دهد —
    کپی خامِ فایلِ در حال نوشتن ممکن است ناسازگار باشد."""
    if not is_sqlite_header(src):
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return
    for attempt in range(SNAPSHOT_LOCK_RETRIES):
        try:
            _sqlite_snapshot(src, dst)
            return
        except sqlite3.Error as e:
            try:
                Path(dst).unlink(missing_ok=True)
            except OSError:
                pass
            if _is_lock_error(e):
                if attempt + 1 < SNAPSHOT_LOCK_RETRIES:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                log.warning(f"snapshot {Path(src).name}: دیتابیس قفل است؛ کپی خام انجام نشد.")
                raise
            log.warning(f"snapshot برای {Path(src).name} ممکن نشد ({type(e).__name__}); کپی ساده انجام شد.")
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            return


INTEGRITY_CHECK_BUDGET_SECONDS = 60


def validate_sqlite_file(path: Path, max_bytes: Optional[int] = None) -> Optional[str]:
    """None یعنی معتبر؛ در غیر این صورت پیام خطای فارسی.
    سقف حجم، هدر «SQLite format 3\\0» و PRAGMA integrity_check روی همین نسخه‌ی staging."""
    path = Path(path)
    try:
        size = path.stat().st_size
    except OSError:
        return "فایل پیدا نشد."
    limit = max_bytes if max_bytes is not None else MAX_DB_UPLOAD_MB * MB
    if size > limit:
        return f"حجم فایل ({fmt_size(size)}) بیشتر از سقف مجاز ({fmt_size(limit)}) است."
    if size < 100:
        return "فایل خالی یا ناقص است؛ دیتابیس SQLite معتبر نیست."
    if not is_sqlite_header(path):
        return "این فایل یک دیتابیس SQLite معتبر نیست (هدر نادرست)."
    try:
        conn = sqlite3.connect(str(path), timeout=10)
        try:
            harden_untrusted_connection(conn, INTEGRITY_CHECK_BUDGET_SECONDS)
            res = conn.execute("PRAGMA integrity_check").fetchall()
        finally:
            conn.close()
    except sqlite3.Error as e:
        log.warning(f"اعتبارسنجی دیتابیس آپلودی ناموفق: {type(e).__name__}: {e}")
        return "باز کردن دیتابیس ناموفق بود (فایل خراب است یا بررسی آن بیش از حد طول کشید)."
    if not res or res[0][0] != "ok":
        return "بررسی سلامت دیتابیس (integrity_check) ناموفق بود؛ فایل خراب است."
    return None
