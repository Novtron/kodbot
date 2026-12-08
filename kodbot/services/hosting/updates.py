"""
اعمال آپدیت کد ربات با بکاپ و بازگردانی خودکار.
"""

import json
import os
import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import List

from kodbot.access.plans import check_plan_limit, plan_resource_lock
from kodbot.config.paths import BOTS_DIR, PENDING_UPDATES_DIR
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.services.hosting.backups import create_bot_backup, restore_code_backup
from kodbot.services.hosting.control import (
    _guard_bot,
    _reset_restart_counters,
    _resume_bot,
    _set_bot_fields,
    _stop_for_maintenance,
    _wait_process_alive,
)
from kodbot.services.hosting.db_files import find_db_files, is_db_file_name, is_db_related_name
from kodbot.services.hosting.errors import BUSY_MESSAGE, BotBusyError, _UpdateFailed
from kodbot.services.hosting.locks import bot_operation
from kodbot.services.hosting.logs import read_bot_log_tail
from kodbot.services.hosting.process import _terminate_bot_process, start_bot_process
from kodbot.services.hosting.project import (
    _prune_empty_dirs,
    allocate_bot_dir,
    build_manifest,
    get_bot_manifest,
    get_bot_row,
    list_project_files,
)
from kodbot.services.hosting.requirements import install_bot_requirements_sync
from kodbot.utils.files import _is_within


def apply_bot_update(bot_id: int, new_project_dir, entry_rel: str) -> dict:
    """اعمال نسخه‌ی تأییدشده‌ی جدید روی یک ربات موجود (استقرار جدید).
    ترتیب: بکاپ کد و دیتابیس ← توقف ← حذف فقط فایل‌های manifest قدیمی ← کپی فایل‌های جدید
    (فایل دیتابیس موجود هرگز بازنویسی نمی‌شود) ← به‌روزرسانی ردیف ← نصب همگام کتابخانه‌ها
    ← اجرا ← اگر ظرف ۱۰ ثانیه پروسه مرد: بازگردانی خودکار کد قبلی از بکاپ.
    خروجی: {ok, error, busy, rolled_back, log_tail, skipped, skipped_db, install, version, started}"""
    res = {"ok": False, "error": "", "busy": False, "rolled_back": False, "log_tail": "",
           "skipped": [], "skipped_db": [], "install": {}, "version": None, "started": False}
    new_project_dir = Path(new_project_dir)
    try:
        with bot_operation(bot_id):
            return _apply_bot_update_locked(bot_id, new_project_dir, entry_rel, res)
    except BotBusyError:
        res.update(busy=True, error=BUSY_MESSAGE)
        return res


def _apply_bot_update_locked(bot_id: int, new_dir: Path, entry_rel: str, res: dict) -> dict:
    bot = get_bot_row(bot_id)
    err = _guard_bot(bot, None)
    if err:
        res["error"] = err
        return res
    if not (new_dir / entry_rel).is_file():
        res["error"] = "فایل‌های نسخه‌ی جدید پیدا نشد (ممکن است منقضی شده باشد)."
        return res
    user_id = bot["user_id"]
    if bot["file_path"]:
        bot_dir = Path(bot["file_path"]).parent
    else:
        bot_dir = allocate_bot_dir(user_id, bot["bot_name"])
    if not _is_within(bot_dir, BOTS_DIR) or bot_dir.resolve() == BOTS_DIR.resolve():
        res["error"] = "مسیر پوشه‌ی ربات نامعتبر است."
        return res
    bot_dir.mkdir(parents=True, exist_ok=True)

    original_status = bot["status"]
    was_running = original_status == "running"
    old_manifest = get_bot_manifest(bot)
    all_new = list_project_files(new_dir)
    new_code = [r for r in all_new if not is_db_related_name(r)]
    new_db = [r for r in all_new if is_db_file_name(r)]

    # ۱) بکاپ کد و دیتابیس؛ اگر شکست خورد هیچ چیز تغییر نکرده است
    try:
        backup = create_bot_backup(bot_id, "update", code=True, db=True)
    except Exception as e:
        log.error(f"بکاپ پیش از آپدیت ربات {bot_id} ناموفق: {e}")
        res["error"] = "گرفتن بکاپ پیش از آپدیت ناموفق بود؛ ربات بدون تغییر ماند."
        return res

    # ۲) توقف
    _stop_for_maintenance(bot)
    written: List[str] = []
    written_db: List[str] = []
    try:
        # ۳) حذف فقط فایل‌های manifest قدیمی
        removed = []
        for e in old_manifest:
            rel = e["path"]
            if is_db_related_name(rel):
                continue
            p = bot_dir / rel
            if _is_within(p, bot_dir) and p.is_file():
                p.unlink()
                removed.append(rel)
        _prune_empty_dirs(bot_dir, removed)

        # ۴) کپی فایل‌های جدید؛ فایلی که از قبل هست (ساخته‌ی خود ربات) دست‌نخورده می‌ماند
        for rel in new_code:
            dst = bot_dir / rel
            if not _is_within(dst, bot_dir):
                continue
            if dst.exists():
                res["skipped"].append(rel)
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + ".kodbot_tmp")
            shutil.copy2(new_dir / rel, tmp)
            os.replace(tmp, dst)
            written.append(rel)
        if entry_rel in res["skipped"]:
            raise _UpdateFailed("فایل ورودی جدید با یک فایل موجود (ساخته‌ی ربات) هم‌نام است.")
        existing_db = {p.relative_to(bot_dir).as_posix().lower() for p in find_db_files(bot_dir)}
        for rel in new_db:
            dst = bot_dir / rel
            if rel.lower() in existing_db or dst.exists() or not _is_within(dst, bot_dir):
                res["skipped_db"].append(rel)      # دیتابیس موجود هرگز بازنویسی نمی‌شود
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(new_dir / rel, dst)        # داده‌ی اولیه‌ی تازه
            written_db.append(rel)

        # ۵) به‌روزرسانی ردیف
        new_manifest = build_manifest(bot_dir, written)
        new_file_path = str(bot_dir / entry_rel)
        extra = [str(bot_dir / r) for r in written if r != entry_rel]
        with get_db() as conn:
            conn.execute(
                "UPDATE deployed_bots SET file_path=?, extra_files=?, deployed_manifest=?, deployed_at=?, "
                "deploy_version=COALESCE(deploy_version,1)+1 WHERE id=?",
                (new_file_path, json.dumps(extra), json.dumps(new_manifest), datetime.now().isoformat(), bot_id)
            )
            res["version"] = conn.execute("SELECT deploy_version FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()[0]
            conn.commit()

        # ۶) نصب همگام کتابخانه‌ها پیش از اجرا
        res["install"] = install_bot_requirements_sync(bot_id, new_file_path, user_id, 120)

        # ۷) اجرا و بررسی ۱۰ ثانیه‌ای
        with plan_resource_lock(user_id):
            start_allowed = was_running
            if not was_running:
                ok, _reason = check_plan_limit(user_id, "bots")
                start_allowed = bool(ok)
            if start_allowed:
                _reset_restart_counters(bot_id)
                log_file = start_bot_process(bot_id, new_file_path, bot["bot_name"], user_id)
                if log_file is None:
                    raise _UpdateFailed("اجرای نسخه‌ی جدید ناموفق بود.")
                if not _wait_process_alive(bot_id, 10):
                    raise _UpdateFailed("پروسه‌ی نسخه‌ی جدید ظرف ۱۰ ثانیه متوقف شد.")
                _set_bot_fields(bot_id, status="running")
                res["started"] = True
        res["ok"] = True
        return res

    except Exception as exc:
        # بازگردانی خودکار کد قبلی
        res["error"] = str(exc) if isinstance(exc, _UpdateFailed) else f"خطای غیرمنتظره: {type(exc).__name__}"
        log.error(f"آپدیت ربات {bot_id} ناموفق، بازگردانی از بکاپ: {type(exc).__name__}: {exc}")
        res["log_tail"] = read_bot_log_tail(bot_id)
        try:
            _terminate_bot_process(bot_id)
            _set_bot_fields(bot_id, pid=None)
            for rel in written_db:
                p = bot_dir / rel
                if _is_within(p, bot_dir) and p.is_file():
                    p.unlink()
            meta = restore_code_backup(bot_id, backup["path"], written)
            old_fp = None
            if meta.get("file_path_rel"):
                old_fp = str(bot_dir / meta["file_path_rel"])
            with get_db() as conn:
                conn.execute(
                    "UPDATE deployed_bots SET file_path=?, extra_files=?, deployed_manifest=?, deployed_at=?, "
                    "deploy_version=COALESCE(?, deploy_version), status=? WHERE id=?",
                    (old_fp or bot["file_path"],
                     json.dumps([str(bot_dir / r) for r in meta.get("extra_files_rel", [])]),
                     json.dumps(meta.get("manifest", [])),
                     meta.get("deployed_at"), meta.get("deploy_version"), original_status, bot_id)
                )
                conn.commit()
            res["rolled_back"] = True
            if was_running:
                _resume_bot(bot_id)
        except Exception as e2:
            log.error(f"بازگردانی ربات {bot_id} از بکاپ ناموفق: {type(e2).__name__}: {e2}")
            res["error"] += " | بازگردانی خودکار هم ناموفق بود؛ بکاپ در سرور موجود است."
            _set_bot_fields(bot_id, status="error")
        return res


def cancel_pending_updates_for_bot(bot_id: int, new_status: str = "cancelled") -> int:
    """درخواست‌های باز (pending/processing) آپدیت و استقرار یک ربات را لغو و پوشه‌ی نسخه‌ی جدیدشان را پاک می‌کند
    (هنگام حذف ربات؛ تأیید بعدی آن درخواست‌ها دیگر کاری نمی‌کند)."""
    count = 0
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, data FROM pending_requests WHERE type IN ('deploy_update','deploy') "
            "AND status IN ('pending','processing')"
        ).fetchall()
        for r in rows:
            try:
                d = json.loads(r["data"])
            except (json.JSONDecodeError, TypeError):
                continue
            if d.get("bot_id") != bot_id:
                continue
            pdir = d.get("pending_dir")
            if pdir and _is_within(pdir, PENDING_UPDATES_DIR) and Path(pdir).resolve() != PENDING_UPDATES_DIR.resolve():
                shutil.rmtree(pdir, ignore_errors=True)
            conn.execute("UPDATE pending_requests SET status=? WHERE id=? AND status IN ('pending','processing')",
                         (new_status, r["id"]))
            count += 1
    return count


# claim درخواست‌های استقرار/آپدیت: فقط یک مدیر/کلیک برنده است؛ processing بدون کار فعال = باقیمانده‌ی ری‌استارت.
_CLAIMABLE_TYPES = ("deploy", "deploy_update")
_active_requests: set = set()
_active_guard = threading.Lock()


def recover_stale_processing_requests() -> int:
    """درخواست‌های deploy/deploy_update در وضعیت processing که کار فعالی در این پروسه ندارند
    (کرش یا ری‌استارت وسط کار) به pending برمی‌گردند تا مدیر دوباره تصمیم بگیرد. خروجی: تعداد.
    در شروع برنامه و پیش از هر claim صدا زده می‌شود."""
    marks = ",".join("?" * len(_CLAIMABLE_TYPES))
    with _active_guard:
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT id FROM pending_requests WHERE status='processing' AND type IN ({marks})", _CLAIMABLE_TYPES
            ).fetchall()
            stale = [r["id"] for r in rows if r["id"] not in _active_requests]
            for rid in stale:
                conn.execute("UPDATE pending_requests SET status='pending' WHERE id=? AND status='processing'", (rid,))
    if stale:
        log.warning(f"{len(stale)} درخواست نیمه‌کاره (processing) به صف انتظار برگشت: {stale}")
    return len(stale)


def claim_pending_request(req_id: int, req_type: str) -> bool:
    """claim اتمیک pending → processing فقط برای همین نوع؛ از چند فراخوان هم‌زمان فقط یکی True می‌گیرد.
    برنده تا finish_request مالک درخواست است."""
    if req_type not in _CLAIMABLE_TYPES:
        return False
    recover_stale_processing_requests()
    with _active_guard:
        with get_db() as conn:
            cur = conn.execute(
                "UPDATE pending_requests SET status='processing' WHERE id=? AND type=? AND status='pending'",
                (req_id, req_type))
            claimed = cur.rowcount == 1
        if claimed:
            _active_requests.add(req_id)
    return claimed


def finish_request(req_id: int, status: str) -> bool:
    """پایان درخواست claim‌شده: processing → status ('approved'/'failed'/'cancelled' یا 'pending' برای
    برگشت به صف). اگر در این فاصله لغو شده باشد (حذف ربات) تغییری نمی‌دهد و False برمی‌گرداند."""
    with _active_guard:
        _active_requests.discard(req_id)
        with get_db() as conn:
            cur = conn.execute("UPDATE pending_requests SET status=? WHERE id=? AND status='processing'",
                               (status, req_id))
            return cur.rowcount == 1
