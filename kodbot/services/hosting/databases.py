"""
عملیات دیتابیس ربات‌ها: فهرست، خروجی، ریست، حذف و جایگزینی (با بکاپ و بازگردانی).
"""

import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from kodbot.config.constants import MB, ZIP_JUNK_DIRS
from kodbot.config.paths import TMP_EXPORT_DIR
from kodbot.config.settings import BALE_UPLOAD_LIMIT_MB, MAX_DB_UPLOAD_MB, MAX_ZIP_FILES
from kodbot.core.logger import log
from kodbot.services.hosting.backups import create_bot_backup, restore_db_backup
from kodbot.services.hosting.control import _guard_bot, _resume_bot, _stop_for_maintenance
from kodbot.services.hosting.db_files import (
    _count_db_tables,
    _snapshot_or_copy,
    find_db_files,
    harden_untrusted_connection,
    is_db_file_name,
    remove_db_side_files,
)
from kodbot.services.hosting.errors import BUSY_MESSAGE, BotBusyError, DeployError
from kodbot.services.hosting.locks import bot_op_lock, bot_operation
from kodbot.services.hosting.project import bot_project_dir, get_bot_row
from kodbot.services.hosting.staging import check_zip_member, copy_zip_member, open_zip_safely
from kodbot.utils.files import _is_within, _md_code, fmt_size, sanitize_filename


# شمارش جدول (یک اتصال SQLite برای هر فایل) فقط برای همین تعداد فایل اول؛ بقیه tables=None.
DB_TABLE_COUNT_LIMIT = 50


def list_bot_db_files(bot_id: int, table_count_limit: int = DB_TABLE_COUNT_LIMIT) -> List[dict]:
    """فهرست فایل‌های دیتابیس ربات برای نمایش (نام، حجم، تاریخ تغییر، تعداد جدول)"""
    bot = get_bot_row(bot_id)
    bot_dir = bot_project_dir(bot) if bot else None
    if bot_dir is None:
        return []
    out = []
    for p in find_db_files(bot_dir):
        try:
            st = p.stat()
        except OSError:
            continue
        out.append({
            "rel": p.relative_to(bot_dir).as_posix(),
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            "tables": _count_db_tables(p) if len(out) < table_count_limit else None,
        })
    return out


def _resolve_db_targets(bot_dir: Path, targets: Optional[List[str]]) -> List[Path]:
    all_dbs = find_db_files(bot_dir)
    if targets is None:
        return all_dbs
    wanted = set(targets)
    return [p for p in all_dbs if p.relative_to(bot_dir).as_posix() in wanted]


# جدول‌های سایه‌ی ماژول‌های مجازی رایج (fallback برای SQLite < 3.37 که PRAGMA table_list ندارد).
_SHADOW_SUFFIXES = {
    "fts3": ("_content", "_segments", "_segdir", "_docsize", "_stat"),
    "fts4": ("_content", "_segments", "_segdir", "_docsize", "_stat"),
    "fts5": ("_data", "_idx", "_content", "_docsize", "_config"),
    "rtree": ("_node", "_rowid", "_parent"),
    "rtree_i32": ("_node", "_rowid", "_parent"),
    "geopoly": ("_node", "_rowid", "_parent"),
}
RESET_BUDGET_SECONDS = 120


def _qident(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _shadow_tables(conn, tables) -> set:
    try:
        rows = conn.execute("PRAGMA main.table_list").fetchall()
        return {r[1] for r in rows if r[2] == "shadow"}
    except sqlite3.Error:
        pass
    shadow = set()
    for name, sql in tables:
        m = re.match(r"\s*CREATE\s+VIRTUAL\s+TABLE\s+.*?\bUSING\s+(\w+)", sql or "", re.I | re.S)
        if m:
            shadow.update(name + suf for suf in _SHADOW_SUFFIXES.get(m.group(1).lower(), ()))
    return shadow


def _reset_sqlite_file(path: Path):
    """همه‌ی ردیف‌های همه‌ی جدول‌ها را خالی می‌کند ولی ساختار می‌ماند:
    حذف موقت تریگرها ← DELETE FROM هر جدول (به‌جز sqlite_* و جدول‌های سایه) ← ساخت دوباره‌ی تریگرها
    ← ریست sqlite_sequence (همه در یک تراکنش) ← VACUUM"""
    conn = sqlite3.connect(str(path), timeout=15, isolation_level=None)
    try:
        harden_untrusted_connection(conn, RESET_BUDGET_SECONDS)
        conn.execute("PRAGMA foreign_keys=OFF")
        tables = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        vts = {n for n, s in tables if s and s.strip().upper().startswith("CREATE VIRTUAL TABLE")}
        shadow = _shadow_tables(conn, tables)
        conn.execute("BEGIN IMMEDIATE")
        try:
            # تریگرهای AFTER DELETE نباید جدول‌هایی را که همین حلقه خالی کرده دوباره پر کنند.
            triggers = conn.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='trigger' AND sql IS NOT NULL").fetchall()
            for tname, _tsql in triggers:
                conn.execute(f"DROP TRIGGER IF EXISTS {_qident(tname)}")
            for name, _sql in tables:
                if name in shadow:
                    continue        # جدول سایه همراه جدول مجازی خودش پاک می‌شود
                try:
                    conn.execute(f"DELETE FROM {_qident(name)}")
                except sqlite3.Error:
                    if name in vts:
                        log.warning(f"پاک‌سازی جدول مجازی {name} ممکن نشد؛ نادیده گرفته شد.")
                        continue
                    raise
            for _tname, tsql in triggers:
                conn.execute(tsql)
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'").fetchone():
                conn.execute("DELETE FROM sqlite_sequence")
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        conn.execute("VACUUM")
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
    finally:
        conn.close()


EXPORT_MAX_RAW_FACTOR = 4


def db_export_service(bot_id: int, targets: Optional[List[str]] = None, owner_id: Optional[int] = None) -> dict:
    """نسخه‌ی قابل‌ارسال از دیتابیس (snapshot سازگار با backup()، نه کپی خام).
    یک فایل → خودش؛ چند فایل یا بزرگ‌تر از سقف آپلود بله → zip.
    خروجی: {ok, error, path, name, size, is_zip, tmpdir} — فراخواننده tmpdir را پاک کند."""
    res = {"ok": False, "error": "", "busy": False, "path": None, "name": "", "size": 0, "is_zip": False, "tmpdir": None}
    try:
        with bot_op_lock(bot_id):      # ربات در حال اجرا می‌ماند؛ backup() آنلاین سازگار است
            bot = get_bot_row(bot_id)
            err = _guard_bot(bot, owner_id, need_manageable=False)
            if err:
                res["error"] = err
                return res
            bot_dir = bot_project_dir(bot)
            files = _resolve_db_targets(bot_dir, targets) if bot_dir else []
            if not files:
                res["error"] = "هیچ فایل دیتابیسی پیدا نشد."
                return res
            limit = BALE_UPLOAD_LIMIT_MB * MB
            raw_total = sum(p.stat().st_size for p in files)
            if raw_total > EXPORT_MAX_RAW_FACTOR * limit:
                # پیش از snapshot (که Volume را پر می‌کند) رد می‌شود؛ فشرده‌سازی معمولاً کمتر از این ضریب است.
                res["error"] = (f"حجم دیتابیس ({fmt_size(raw_total)}) برای ارسال در بله بیش از حد است "
                                f"(سقف آپلود {fmt_size(limit)}).")
                return res
            tmp = Path(tempfile.mkdtemp(dir=str(TMP_EXPORT_DIR)))
            res["tmpdir"] = str(tmp)
            snaps = []
            for p in files:
                dst = tmp / "snap" / p.relative_to(bot_dir)
                _snapshot_or_copy(p, dst)
                snaps.append((p.relative_to(bot_dir).as_posix(), dst))
            safe_name = sanitize_filename(bot["bot_name"], "bot")
            if len(snaps) == 1 and snaps[0][1].stat().st_size <= limit:
                res.update(path=str(snaps[0][1]), name=Path(snaps[0][0]).name, size=snaps[0][1].stat().st_size)
            else:
                zip_name = (Path(snaps[0][0]).name + ".zip") if len(snaps) == 1 else f"{safe_name}_db.zip"
                zpath = tmp / zip_name
                with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
                    for rel, sp in snaps:
                        zf.write(sp, rel)
                if zpath.stat().st_size > limit:
                    res["error"] = (f"حجم دیتابیس حتی بعد از فشرده‌سازی ({fmt_size(zpath.stat().st_size)}) "
                                    f"از سقف آپلود بله ({fmt_size(limit)}) بیشتر است.")
                    return res
                res.update(path=str(zpath), name=zip_name, size=zpath.stat().st_size, is_zip=True)
            res["ok"] = True
            return res
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res
    except Exception as e:
        log.error(f"db_export_service ربات {bot_id}: {type(e).__name__}: {e}")
        res["error"] = f"آماده‌سازی دیتابیس ناموفق بود ({type(e).__name__})."
        return res


def _db_destructive(bot_id: int, targets: Optional[List[str]], owner_id: Optional[int], reason: str, action) -> dict:
    """هسته‌ی مشترک ریست/حذف دیتابیس: توقف ← بکاپ ← action(files) ← (خطا: بازگردانی از بکاپ) ← اجرای دوباره"""
    res = {"ok": False, "error": "", "busy": False, "files": [], "backup_id": None, "restart_failed": False}
    try:
        with bot_operation(bot_id):
            bot = get_bot_row(bot_id)
            err = _guard_bot(bot, owner_id, need_manageable=False)
            if err:
                res["error"] = err
                return res
            bot_dir = bot_project_dir(bot)
            files = _resolve_db_targets(bot_dir, targets) if bot_dir else []
            if not files:
                res["error"] = "هیچ فایل دیتابیسی پیدا نشد."
                return res
            was_running = bot["status"] == "running"
            _stop_for_maintenance(bot)
            try:
                backup = create_bot_backup(bot_id, reason, db=True)
            except Exception as e:
                log.error(f"بکاپ دیتابیس ربات {bot_id} ناموفق: {e}")
                res["error"] = "گرفتن بکاپ ناموفق بود؛ هیچ تغییری اعمال نشد."
                if was_running and _resume_bot(bot_id) is None:
                    res["restart_failed"] = True
                return res
            res["backup_id"] = backup["id"]
            try:
                action(files, bot_dir)
            except Exception as e:
                log.error(f"{reason} دیتابیس ربات {bot_id} ناموفق: {type(e).__name__}: {e}")
                try:
                    restore_db_backup(bot_id, backup["path"])
                    res["error"] = "عملیات ناموفق بود و دیتابیس از بکاپ بازگردانده شد."
                except Exception as e2:
                    log.error(f"بازگردانی بکاپ دیتابیس ربات {bot_id} ناموفق: {e2}")
                    res["error"] = "عملیات ناموفق بود و بازگردانی خودکار هم ممکن نشد؛ بکاپ در سرور موجود است."
                if was_running and _resume_bot(bot_id) is None:
                    res["restart_failed"] = True
                return res
            res["files"] = [p.relative_to(bot_dir).as_posix() for p in files]
            if was_running and _resume_bot(bot_id) is None:
                res["restart_failed"] = True
            res["ok"] = True
            return res
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res


def db_reset_service(bot_id: int, targets: Optional[List[str]] = None, owner_id: Optional[int] = None) -> dict:
    """ریست: ردیف‌ها پاک، ساختار جدول‌ها حفظ (با بکاپ خودکار)"""
    def action(files, _bot_dir):
        for p in files:
            _reset_sqlite_file(p)
    return _db_destructive(bot_id, targets, owner_id, "db_reset", action)


def db_delete_service(bot_id: int, targets: Optional[List[str]] = None, owner_id: Optional[int] = None) -> dict:
    """حذف خودِ فایل‌های دیتابیس (و -wal/-shm/-journal)؛ ربات هنگام اجرا دیتابیس تازه می‌سازد"""
    def action(files, _bot_dir):
        for p in files:
            p.unlink()
            remove_db_side_files(p)
    return _db_destructive(bot_id, targets, owner_id, "db_delete", action)


def db_apply_files_service(bot_id: int, items: List[dict], owner_id: Optional[int] = None) -> dict:
    """جایگزینی/افزودن فایل‌های دیتابیس. هر آیتم: {"src": مسیر فایل اعتبارسنجی‌شده در staging, "target_rel": مسیر نسبی مقصد}.
    مقصد موجود → جایگزینی (توقف + بکاپ + حذف -wal/-shm قدیمی + os.replace)؛ مقصد جدید → افزودن."""
    res = {"ok": False, "error": "", "busy": False, "replaced": [], "added": [], "backup_id": None, "restart_failed": False}
    try:
        with bot_operation(bot_id):
            bot = get_bot_row(bot_id)
            err = _guard_bot(bot, owner_id, need_manageable=False)
            if err:
                res["error"] = err
                return res
            bot_dir = bot_project_dir(bot)
            if bot_dir is None:
                res["error"] = "پوشه‌ی ربات پیدا نشد."
                return res
            for it in items:
                tgt = bot_dir / it["target_rel"]
                if not _is_within(tgt, bot_dir) or not is_db_file_name(tgt.name):
                    res["error"] = "مسیر یا نام فایل دیتابیس نامعتبر است."
                    return res
            replace_items = [it for it in items if (bot_dir / it["target_rel"]).exists()]
            new_items = [it for it in items if not (bot_dir / it["target_rel"]).exists()]
            was_running = bot["status"] == "running"
            backup = None
            if replace_items:
                _stop_for_maintenance(bot)
                try:
                    backup = create_bot_backup(bot_id, "db_replace", db=True)
                except Exception as e:
                    log.error(f"بکاپ دیتابیس ربات {bot_id} ناموفق: {e}")
                    res["error"] = "گرفتن بکاپ ناموفق بود؛ هیچ تغییری اعمال نشد."
                    if was_running and _resume_bot(bot_id) is None:
                        res["restart_failed"] = True
                    return res
                res["backup_id"] = backup["id"]
            try:
                for it in replace_items:
                    tgt = bot_dir / it["target_rel"]
                    remove_db_side_files(tgt)
                    tmp = tgt.with_name(tgt.name + ".kodbot_new")
                    shutil.copy2(it["src"], tmp)
                    os.replace(tmp, tgt)
                    res["replaced"].append(it["target_rel"])
                for it in new_items:
                    tgt = bot_dir / it["target_rel"]
                    tgt.parent.mkdir(parents=True, exist_ok=True)
                    tmp = tgt.with_name(tgt.name + ".kodbot_new")
                    shutil.copy2(it["src"], tmp)
                    os.replace(tmp, tgt)
                    res["added"].append(it["target_rel"])
            except Exception as e:
                log.error(f"جایگزینی دیتابیس ربات {bot_id} ناموفق: {type(e).__name__}: {e}")
                for rel in res["added"]:
                    try:
                        (bot_dir / rel).unlink()
                    except OSError:
                        pass
                if backup:
                    try:
                        restore_db_backup(bot_id, backup["path"])
                        res["error"] = "عملیات ناموفق بود و دیتابیس از بکاپ بازگردانده شد."
                    except Exception as e2:
                        log.error(f"بازگردانی بکاپ دیتابیس ربات {bot_id} ناموفق: {e2}")
                        res["error"] = "عملیات ناموفق بود و بازگردانی خودکار هم ممکن نشد؛ بکاپ در سرور موجود است."
                else:
                    res["error"] = "افزودن فایل دیتابیس ناموفق بود."
                res["replaced"], res["added"] = [], []
                if replace_items and was_running and _resume_bot(bot_id) is None:
                    res["restart_failed"] = True
                return res
            if replace_items and was_running and _resume_bot(bot_id) is None:
                res["restart_failed"] = True
            res["ok"] = True
            return res
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res


def extract_db_files_from_zip(zip_path: Path, out_dir: Path) -> List[tuple]:
    """از یک zip فقط فایل‌های دیتابیس را (با نام پایه‌ی sanitize‌شده) بیرون می‌کشد؛ پیمایش امن اعضا،
    شمارنده‌ی بایت و چک نسبت فشرده‌سازی همان helperهای extract_zip_safely است.
    خروجی: [(name, path)] ؛ هر خطا (از جمله zip خراب) → DeployError"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items: List[tuple] = []
    seen = set()
    budget = {"used": 0, "limit": MAX_DB_UPLOAD_MB * MB}
    too_big = f"حجم فایل‌های دیتابیس بیشتر از {MAX_DB_UPLOAD_MB} مگابایت است."
    with open_zip_safely(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_FILES * 20:
            raise DeployError("تعداد ورودی‌های zip بیش از حد است.")
        for info in infos:
            norm = check_zip_member(info)
            if norm is None:
                continue
            parts = norm.split("/")
            if any(p in ZIP_JUNK_DIRS for p in parts[:-1]) or not is_db_file_name(parts[-1]):
                continue
            name = sanitize_filename(parts[-1])
            if name.lower() in seen:
                raise DeployError(f"در zip دو فایل دیتابیس هم‌نام `{_md_code(name)}` وجود دارد.")
            seen.add(name.lower())
            dest = out_dir / name
            copy_zip_member(zf, info, dest, budget, too_big)
            items.append((name, dest))
    if not items:
        raise DeployError("در zip هیچ فایل دیتابیس (`.db` / `.sqlite` / `.sqlite3`) پیدا نشد.")
    return items
