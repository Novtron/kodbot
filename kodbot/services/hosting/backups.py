"""
بکاپ و بازگردانی کد/دیتابیس ربات‌ها.
"""

import os
import json
import random
import stat
import zipfile
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from kodbot.config.constants import BOT_BACKUPS_KEEP
from kodbot.config.paths import BACKUPS_DIR
from kodbot.db.connection import get_db
from kodbot.services.hosting.db_files import (
    _snapshot_or_copy,
    find_db_files,
    is_db_related_name,
    remove_db_side_files,
)
from kodbot.services.hosting.errors import DeployError
from kodbot.services.hosting.project import (
    bot_project_dir,
    get_bot_manifest,
    get_bot_row,
    open_nofollow,
    write_file_atomic,
)
from kodbot.utils.files import _dir_size, _is_within


def _open_regular_nofollow(path: Path):
    """فایل معمولی برای خواندن بدون دنبال کردن symlink (کد ربات می‌تواند فایل manifest را با symlink
    یا FIFO جایگزین کند)؛ در غیر این صورت None."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        return open_nofollow(path, "rb")
    except OSError:
        return None


def _target_inside(target: Path, root: Path) -> bool:
    """مقصد نوشتن داخل root است؛ جزء آخر دنبال نمی‌شود (symlink در مقصد با write_file_atomic جایگزین
    می‌شود، نه نوشته از رویش) ولی پوشه‌ی والد بعد از resolve باید داخل root باشد."""
    target = Path(target)
    if target.name in ("", ".", ".."):
        return False
    try:
        rel = target.relative_to(root)
    except ValueError:
        return False
    return ".." not in rel.parts and _is_within(target.parent, root)


def _write_file_atomic(src, target: Path, root: Path) -> bool:
    """نوشتن src در target داخل root بدون دنبال کردن symlink؛ False اگر مقصد خارج از root باشد."""
    if not _target_inside(target, root):
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    if not _is_within(target.parent, root):
        return False
    write_file_atomic(target, src)
    return True


def _new_backup_dir(bot_id: int) -> Path:
    """پوشه‌ی یکتای بکاپ؛ چند بکاپ در یک ثانیه (مثلاً چند عملیات DB پشت سر هم) نباید با برخورد نام شکست بخورند."""
    parent = BACKUPS_DIR / str(bot_id)
    parent.mkdir(parents=True, exist_ok=True)
    for _ in range(20):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S") + f"_{random.randint(100, 999)}"
        try:
            (parent / stamp).mkdir()
            return parent / stamp
        except FileExistsError:
            continue
    raise DeployError("ساخت پوشه‌ی بکاپ ممکن نشد؛ دوباره تلاش کنید.")


def create_bot_backup(bot_id: int, reason: str, code: bool = False, db: bool = False) -> dict:
    """بکاپ پیش از هر عملیات مخرب در BACKUPS_DIR/{bot_id}/{timestamp}/
    db  : snapshot سازگار (backup()) همه‌ی فایل‌های دیتابیس در زیرپوشه‌ی db/
    code: zip از فایل‌های manifest (code.zip) همراه meta.json
    فقط BOT_BACKUPS_KEEP بکاپ آخر هر ربات نگه‌داری می‌شود."""
    bot = get_bot_row(bot_id)
    if not bot:
        raise DeployError("ربات یافت نشد.")
    bot_dir = bot_project_dir(bot)
    set_dir = _new_backup_dir(bot_id)
    kinds = []
    try:
        if db and bot_dir is not None:
            for p in find_db_files(bot_dir):
                if _is_within(p, bot_dir):
                    _snapshot_or_copy(p, set_dir / "db" / p.relative_to(bot_dir))
            kinds.append("db")
        if code and bot_dir is not None:
            manifest = get_bot_manifest(bot)
            meta = {
                "file_path_rel": None,
                "extra_files_rel": [],
                "manifest": manifest,
                "deploy_version": None,
                "deployed_at": bot["deployed_at"],
                "created_at": datetime.now().isoformat(),
            }
            try:
                meta["deploy_version"] = bot["deploy_version"]
            except (KeyError, IndexError):
                pass
            try:
                if bot["file_path"] and _is_within(bot["file_path"], bot_dir):
                    meta["file_path_rel"] = Path(bot["file_path"]).resolve().relative_to(bot_dir.resolve()).as_posix()
            except Exception:
                pass
            meta["extra_files_rel"] = [e["path"] for e in manifest if e["path"] != meta["file_path_rel"]]
            with zipfile.ZipFile(set_dir / "code.zip", "w", zipfile.ZIP_DEFLATED) as zf:
                for e in manifest:
                    p = bot_dir / e["path"]
                    if not _is_within(p, bot_dir):
                        continue
                    src = _open_regular_nofollow(p)
                    if src is None:
                        continue
                    with src, zf.open("files/" + e["path"], "w") as dst:
                        shutil.copyfileobj(src, dst)
                zf.writestr("meta.json", json.dumps(meta, ensure_ascii=False))
            kinds.append("code")
    except Exception:
        shutil.rmtree(set_dir, ignore_errors=True)
        raise
    size = _dir_size(set_dir)
    kind = "+".join(kinds) if kinds else "none"
    with get_db() as conn:
        conn.execute(
            "INSERT INTO bot_backups (bot_id, kind, path, size, reason, created_at) VALUES (?,?,?,?,?,?)",
            (bot_id, kind, str(set_dir), size, reason, datetime.now().isoformat())
        )
        backup_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    prune_bot_backups(bot_id)
    return {"id": backup_id, "path": str(set_dir), "kind": kind, "size": size}


def prune_bot_backups(bot_id: int, keep: int = BOT_BACKUPS_KEEP):
    """keep بکاپ آخر نگه داشته می‌شود و همیشه جدیدترین بکاپ حاوی کد هم (منبع بازیابی فایل‌های
    گم‌شده در «استقرار دوباره»)، حتی اگر بکاپ‌های دیتابیس بعدی از آن جلو زده باشند."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, path, kind FROM bot_backups WHERE bot_id=? ORDER BY id DESC", (bot_id,)
        ).fetchall()
        keep_ids = {r["id"] for r in rows[:keep]}
        newest_code = next((r["id"] for r in rows if "code" in (r["kind"] or "")), None)
        if newest_code is not None:
            keep_ids.add(newest_code)
        doomed = [r for r in rows if r["id"] not in keep_ids]
        for r in doomed:
            conn.execute("DELETE FROM bot_backups WHERE id=?", (r["id"],))
    for r in doomed:
        if r["path"] and _is_within(r["path"], BACKUPS_DIR) and Path(r["path"]).resolve() != BACKUPS_DIR.resolve():
            shutil.rmtree(r["path"], ignore_errors=True)


def restore_db_backup(bot_id: int, backup_path) -> int:
    """بازگردانی فایل‌های دیتابیس از یک بکاپ؛ تعداد فایل‌های بازگردانی‌شده را برمی‌گرداند."""
    bot = get_bot_row(bot_id)
    bot_dir = bot_project_dir(bot) if bot else None
    db_root = Path(backup_path) / "db"
    if bot_dir is None or not db_root.is_dir():
        return 0
    count = 0
    for f in sorted(db_root.rglob("*")):
        if not f.is_file():
            continue
        target = bot_dir / f.relative_to(db_root)
        if not _target_inside(target, bot_dir):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        remove_db_side_files(target)
        with open(f, "rb") as src:
            if _write_file_atomic(src, target, bot_dir):
                count += 1
    return count


def restore_code_backup(bot_id: int, backup_path, written_rel: List[str]) -> dict:
    """بازگردانی فایل‌های کد از code.zip: ابتدا فایل‌هایی که نسخه‌ی جدید نوشته (written_rel)
    پاک می‌شوند، سپس فایل‌های قبلی برمی‌گردند. فقط فایل‌های کد را لمس می‌کند؛
    فایل دیتابیس و فایل‌های ساخته‌شده توسط ربات دست‌نخورده می‌مانند. meta بکاپ را برمی‌گرداند."""
    bot = get_bot_row(bot_id)
    bot_dir = bot_project_dir(bot) if bot else None
    zpath = Path(backup_path) / "code.zip"
    if bot_dir is None or not zpath.is_file():
        raise DeployError("بکاپ کد پیدا نشد.")
    for rel in written_rel:
        if is_db_related_name(rel):
            continue
        p = bot_dir / rel
        if _is_within(p, bot_dir) and p.is_file():
            try:
                p.unlink()
            except OSError:
                pass
    with zipfile.ZipFile(zpath) as zf:
        meta = json.loads(zf.read("meta.json").decode("utf-8"))
        for name in zf.namelist():
            if not name.startswith("files/") or name.endswith("/"):
                continue
            rel = name[len("files/"):]
            target = bot_dir / rel
            if is_db_related_name(rel) or not _target_inside(target, bot_dir):
                continue
            with zf.open(name) as src:
                _write_file_atomic(src, target, bot_dir)
    return meta


def _latest_code_backup(bot_id: int) -> Optional[str]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT path, kind FROM bot_backups WHERE bot_id=? ORDER BY id DESC", (bot_id,)
        ).fetchall()
    for r in rows:
        if "code" in (r["kind"] or "") and (Path(r["path"]) / "code.zip").is_file():
            return r["path"]
    return None
