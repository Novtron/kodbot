"""
چرخه‌ی عمر ربات: توقف، ری‌استارت، استقرار دوباره و حذف.
"""

import os
import json
import zipfile
import shutil
from pathlib import Path
from typing import List, Optional

from kodbot.access.plans import check_plan_limit, plan_resource_lock
from kodbot.config.paths import BACKUPS_DIR, BOTS_DIR, LOGS_DIR
from kodbot.core.logger import log
from kodbot.core.runtime import bot_last_restart, bot_log_offsets, bot_restart_count
from kodbot.db.connection import get_db
from kodbot.services.hosting.backups import _latest_code_backup, _write_file_atomic
from kodbot.services.hosting.control import (
    _guard_bot,
    _reset_restart_counters,
    _set_bot_fields,
    _stop_for_maintenance,
)
from kodbot.services.hosting.db_files import is_db_related_name
from kodbot.services.hosting.errors import BUSY_MESSAGE, BotBusyError
from kodbot.services.hosting.locks import bot_operation
from kodbot.services.hosting.logs import bot_log_path, previous_bot_log_path, read_bot_log_tail
from kodbot.services.hosting.process import _terminate_bot_process, start_bot_process
from kodbot.services.hosting.project import bot_project_dir, get_bot_manifest, get_bot_row
from kodbot.services.hosting.requirements import install_bot_requirements_sync
from kodbot.services.hosting.updates import cancel_pending_updates_for_bot
from kodbot.utils.files import _is_within


def stop_bot_service(bot_id: int, owner_id: Optional[int] = None) -> dict:
    res = {"ok": False, "error": "", "busy": False}
    try:
        with bot_operation(bot_id):
            bot = get_bot_row(bot_id)
            err = _guard_bot(bot, owner_id)
            if err:
                res["error"] = err
                return res
            _terminate_bot_process(bot_id, bot)
            _set_bot_fields(bot_id, status="stopped", pid=None)
            res["ok"] = True
            return res
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res


def _plan_limit_error(bot, enforce_plan_limit: bool) -> Optional[str]:
    """پیام خطا اگر اجرای این ربات متوقف سقف ربات‌های پلن را رد کند؛ داخل plan_resource_lock صدا بزنید."""
    if not enforce_plan_limit or bot["status"] == "running":
        return None
    ok, reason = check_plan_limit(bot["user_id"], "bots")
    return None if ok else str(reason)


def _start_and_mark_running(bot, enforce_plan_limit: bool) -> tuple:
    """بررسی سقف پلن + اجرا + status=running به‌صورت اتمی برای همان کاربر (L-05).
    خروجی: (log_file یا None, پیام خطای سقف یا None)."""
    with plan_resource_lock(bot["user_id"]):
        err = _plan_limit_error(bot, enforce_plan_limit)
        if err:
            return None, err
        log_file = start_bot_process(bot["id"], bot["file_path"], bot["bot_name"], bot["user_id"])
        if log_file is None:
            _set_bot_fields(bot["id"], status="error", pid=None)
        else:
            _set_bot_fields(bot["id"], status="running")
        return log_file, None


def restart_bot_service(bot_id: int, owner_id: Optional[int] = None, enforce_plan_limit: bool = True) -> dict:
    """توقف + اجرا داخل قفل/نگهداری. اگر ربات running نبود، سقف ربات‌های پلن چک می‌شود."""
    res = {"ok": False, "error": "", "busy": False}
    try:
        with bot_operation(bot_id):
            bot = get_bot_row(bot_id)
            err = _guard_bot(bot, owner_id)
            if err:
                res["error"] = err
                return res
            # start_bot_process خودش پروسه‌ی قبلی ربات را متوقف می‌کند
            log_file, err = _start_and_mark_running(bot, enforce_plan_limit)
            if err:
                res["error"] = err
                return res
            if log_file is None:
                res["error"] = "راه‌اندازی ناموفق بود. برای بازیابی از «🔁 استقرار دوباره» استفاده کنید."
                return res
            res["ok"] = True
            return res
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res


def _restore_missing_manifest_files(bot_id: int, bot_dir: Path, manifest: List[dict]) -> int:
    """فایل‌های manifest که از دیسک گم شده‌اند را از آخرین بکاپ کد برمی‌گرداند (فقط فایل‌های گم‌شده)."""
    missing = [e["path"] for e in manifest if not (bot_dir / e["path"]).is_file()]
    if not missing:
        return 0
    bpath = _latest_code_backup(bot_id)
    if not bpath:
        return 0
    restored = 0
    with zipfile.ZipFile(Path(bpath) / "code.zip") as zf:
        names = set(zf.namelist())
        for rel in missing:
            key = "files/" + rel
            target = bot_dir / rel
            if key in names and not is_db_related_name(rel) and _is_within(target, bot_dir):
                with zf.open(key) as src:
                    if _write_file_atomic(src, target, bot_dir):
                        restored += 1
    return restored


def redeploy_bot_service(bot_id: int, owner_id: Optional[int] = None, enforce_plan_limit: bool = True) -> dict:
    """استقرار دوباره‌ی همان کد تأییدشده (بدون فایل جدید و بدون تأیید ادمین):
    توقف ← نصب همگام کتابخانه‌ها ← ریست شمارنده‌های restart ← اجرا.
    هیچ دیتابیس یا فایل غیر‌manifest دست نمی‌خورد."""
    res = {"ok": False, "error": "", "busy": False, "no_file": False, "install": {}, "log_tail": ""}
    try:
        with bot_operation(bot_id):
            bot = get_bot_row(bot_id)
            err = _guard_bot(bot, owner_id)
            if err:
                res["error"] = err
                return res
            bot_dir = bot_project_dir(bot)
            if bot_dir is None or not bot["file_path"]:
                res.update(no_file=True, error="فایل ربات ثبت نشده است.")
                return res
            manifest = get_bot_manifest(bot)
            if manifest:
                try:
                    _restore_missing_manifest_files(bot_id, bot_dir, manifest)
                except Exception as e:
                    log.warning(f"بازیابی فایل‌های گم‌شده‌ی ربات {bot_id} ناموفق: {e}")
            if not os.path.exists(bot["file_path"]) or not manifest:
                res.update(no_file=True, error="فایل ربات روی سرور پیدا نشد.")
                return res
            # بررسی سریع پیش از نصب کتابخانه‌ها؛ بررسی قطعی هم‌زمان با اجرا زیر قفل کاربر تکرار می‌شود
            with plan_resource_lock(bot["user_id"]):
                err = _plan_limit_error(bot, enforce_plan_limit)
            if err:
                res["error"] = err
                return res
            _stop_for_maintenance(bot)
            res["install"] = install_bot_requirements_sync(bot_id, bot["file_path"], bot["user_id"], 120)
            _reset_restart_counters(bot_id)
            log_file, err = _start_and_mark_running(bot, enforce_plan_limit)
            if err:
                res["error"] = err
                return res
            if log_file is None:
                res["error"] = "اجرای ربات ناموفق بود."
                res["log_tail"] = read_bot_log_tail(bot_id)
                return res
            res["ok"] = True
            return res
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res


def _cancel_pending_deploy_requests(bot_id: int) -> int:
    """درخواست استقرار در انتظار ربات حذف‌شده لغو می‌شود تا تأیید بعدی ادمین روی ربات ناموجود اجرا نشود."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, data FROM pending_requests WHERE type='deploy' AND status='pending'"
        ).fetchall()
        ids = []
        for r in rows:
            try:
                d = json.loads(r["data"] or "{}")
            except (json.JSONDecodeError, TypeError):
                continue
            if isinstance(d, dict) and d.get("bot_id") == bot_id:
                ids.append(r["id"])
        for rid in ids:
            conn.execute("UPDATE pending_requests SET status='cancelled' WHERE id=? AND status='pending'", (rid,))
    return len(ids)


def delete_bot_service(bot_id: int, owner_id: Optional[int] = None) -> dict:
    """حذف کامل ربات: پروسه، پوشه‌ی کامل (کد + دیتابیس)، متغیرهای محیطی، بکاپ‌ها، لاگ‌ها و ردیف.
    rmtree فقط روی پوشه‌ی داخل BOTS_DIR و فقط اگر با ربات دیگری مشترک نباشد زده می‌شود."""
    res = {"ok": False, "error": "", "busy": False, "folder_removed": False, "folder_shared": False, "bot": None}
    try:
        with bot_operation(bot_id):
            bot = get_bot_row(bot_id)
            err = _guard_bot(bot, owner_id, need_manageable=False)
            if err:
                res["error"] = err
                return res
            res["bot"] = dict(bot)
            _terminate_bot_process(bot_id, bot)
            bot_dir = bot_project_dir(bot)
            if bot_dir is not None:
                with get_db() as conn:
                    others = conn.execute(
                        "SELECT file_path FROM deployed_bots WHERE id != ? AND file_path IS NOT NULL", (bot_id,)
                    ).fetchall()
                shared = False
                for o in others:
                    try:
                        if Path(o["file_path"]).parent.resolve() == bot_dir.resolve():
                            shared = True
                            break
                    except Exception:
                        continue
                safe = (_is_within(bot_dir, BOTS_DIR) and bot_dir.resolve() != BOTS_DIR.resolve())
                if shared:
                    res["folder_shared"] = True     # پوشه با ربات دیگری مشترک است؛ دست نمی‌خورد
                elif safe and bot_dir.exists():
                    shutil.rmtree(bot_dir, ignore_errors=True)
                    res["folder_removed"] = True
            cancel_pending_updates_for_bot(bot_id)
            _cancel_pending_deploy_requests(bot_id)
            shutil.rmtree(BACKUPS_DIR / str(bot_id), ignore_errors=True)
            for lf in (bot_log_path(bot_id), previous_bot_log_path(bot_id), LOGS_DIR / f"bot_{bot_id}_log.html"):
                try:
                    lf.unlink(missing_ok=True)
                except OSError:
                    pass
            with get_db() as conn:
                conn.execute("DELETE FROM bot_env_vars WHERE bot_id=?", (bot_id,))
                conn.execute("DELETE FROM bot_backups WHERE bot_id=?", (bot_id,))
                conn.execute("DELETE FROM deployed_bots WHERE id=?", (bot_id,))
            bot_restart_count.pop(bot_id, None)
            bot_last_restart.pop(bot_id, None)
            bot_log_offsets.pop(bot_id, None)
            res["ok"] = True
            return res
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res
