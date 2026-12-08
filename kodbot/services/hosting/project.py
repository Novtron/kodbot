"""
فایل‌های پروژه‌ی ربات، manifest و پوشه‌ی ربات.
"""

import os
import errno
import json
import random
import shutil
import string
import tempfile
from pathlib import Path
from typing import List, Optional

from kodbot.config.constants import ZIP_JUNK_DIRS, ZIP_JUNK_FILES, ZIP_JUNK_SUFFIXES
from kodbot.config.paths import BOTS_DIR
from kodbot.db.connection import get_db
from kodbot.services.hosting.db_files import is_db_related_name
from kodbot.utils.files import _is_within, sha256_file


try:
    O_NOFOLLOW = os.O_NOFOLLOW
except Exception:  # پلتفرم (یا محیط محدود) بدون O_NOFOLLOW
    O_NOFOLLOW = 0


def open_nofollow(path, mode: str = "rb"):
    """open() که اگر جزء آخر مسیر symlink باشد OSError می‌دهد (فایل‌های پوشه‌ی ربات/لاگ را کد کاربر
    می‌تواند با symlink جایگزین کند). فایل تازه با مجوز 0600 ساخته می‌شود."""
    if Path(path).is_symlink():
        raise OSError(errno.ELOOP, "symlink is not followed", str(path))
    if not O_NOFOLLOW:
        return open(path, mode)
    return open(path, mode, opener=lambda p, flags: os.open(p, flags | O_NOFOLLOW, 0o600))


def write_file_atomic(target, src) -> None:
    """target را با محتوای src (bytes یا فایل باینری) جایگزین می‌کند: فایل موقت تصادفی (O_EXCL) در همان
    پوشه + os.replace؛ symlink موجود در مقصد جایگزین می‌شود، هرگز دنبال نمی‌شود."""
    target = Path(target)
    fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".kodbot_tmp_")
    try:
        with open(fd, "wb") as dst:
            if isinstance(src, (bytes, bytearray)):
                dst.write(src)
            else:
                shutil.copyfileobj(src, dst)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def list_project_files(project_dir: Path) -> List[str]:
    """مسیر نسبی (با /) همه‌ی فایل‌های یک پوشه‌ی پروژه، بدون موارد دورریختنی."""
    out: List[str] = []
    project_dir = Path(project_dir)
    if not project_dir.is_dir():
        return out
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in dirs if d not in ZIP_JUNK_DIRS]
        for fn in files:
            if fn in ZIP_JUNK_FILES or fn.lower().endswith(ZIP_JUNK_SUFFIXES):
                continue
            p = Path(root) / fn
            if p.is_symlink():
                continue
            out.append(p.relative_to(project_dir).as_posix())
    return sorted(out)


def get_bot_row(bot_id: int):
    with get_db() as conn:
        return conn.execute("SELECT * FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()


def bot_project_dir(bot) -> Optional[Path]:
    """پوشه‌ی پروژه‌ی ربات = پوشه‌ی file_path (همان cwd پروسه)"""
    fp = bot["file_path"] if bot is not None else None
    if not fp:
        return None
    return Path(fp).parent


# ─── Manifest: فهرست فایل‌های کدی که خودِ استقرار نوشته (مسیر نسبی + sha256) ───
def build_manifest(project_dir: Path, rel_paths) -> List[dict]:
    """manifest فقط فایل‌های کد/پیکربندی را شامل می‌شود؛ فایل‌های دیتابیس هرگز در آن نیستند
    (تا آپدیت هیچ‌وقت داده‌ی ربات را حذف یا جایگزین نکند)."""
    out = []
    for rel in sorted(set(rel_paths)):
        if is_db_related_name(rel):
            continue
        p = Path(project_dir) / rel
        if p.is_file():
            out.append({"path": rel, "sha256": sha256_file(p)})
    return out


def get_bot_manifest(bot) -> List[dict]:
    """manifest ذخیره‌شده‌ی ربات. برای رباتهای قدیمی (بدون manifest) از file_path و
    extra_files ساخته می‌شود؛ هیچ فایل ناشناخته‌ای وارد آن نمی‌شود."""
    raw = None
    try:
        raw = bot["deployed_manifest"]
    except (KeyError, IndexError):
        raw = None
    try:
        data = json.loads(raw or "[]")
    except (json.JSONDecodeError, TypeError):
        data = []
    cleaned = [e for e in data if isinstance(e, dict) and isinstance(e.get("path"), str)]
    if cleaned:
        return cleaned

    # رباتهای قدیمی
    bot_dir = bot_project_dir(bot)
    if bot_dir is None:
        return []
    paths = [bot["file_path"]]
    try:
        paths += [p for p in json.loads(bot["extra_files"] or "[]") if isinstance(p, str)]
    except (json.JSONDecodeError, TypeError):
        pass
    rels = []
    for p in paths:
        try:
            pp = Path(p)
            if pp.is_file() and _is_within(pp, bot_dir):
                rels.append(pp.resolve().relative_to(bot_dir.resolve()).as_posix())
        except Exception:
            continue
    return build_manifest(bot_dir, rels)


def diff_manifests(old: List[dict], new: List[dict]) -> dict:
    """مقایسه‌ی sha256: فایل‌های اضافه / حذف / تغییرکرده"""
    o = {e["path"]: e.get("sha256") for e in old}
    n = {e["path"]: e.get("sha256") for e in new}
    return {
        "added": sorted(p for p in n if p not in o),
        "removed": sorted(p for p in o if p not in n),
        "changed": sorted(p for p in n if p in o and n[p] != o[p]),
    }


def allocate_bot_dir(user_id: int, bot_name: str) -> Path:
    """مسیر پوشه‌ی نهایی ربات. اگر پوشه از قبل وجود داشت (حتی یتیم) پاک نمی‌شود؛
    پسوند تصادفی به نام پوشه اضافه می‌شود تا دیتابیس هیچ ربات دیگری دست نخورد."""
    base = BOTS_DIR / f"{user_id}_{bot_name}"
    if not base.exists():
        return base
    while True:
        cand = BOTS_DIR / f"{user_id}_{bot_name}_{''.join(random.choices(string.ascii_lowercase + string.digits, k=6))}"
        if not cand.exists():
            return cand


def bot_name_exists(user_id: int, bot_name: str, exclude_id: Optional[int] = None) -> bool:
    """نام تکراری برای همان کاربر (غیرحساس به حروف؛ رباتهای rejected حساب نمی‌شوند)"""
    target = bot_name.strip().casefold()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, bot_name FROM deployed_bots WHERE user_id=? AND status != 'rejected'", (user_id,)
        ).fetchall()
    return any((r["bot_name"] or "").strip().casefold() == target and r["id"] != exclude_id for r in rows)


def _prune_empty_dirs(bot_dir: Path, rel_paths: List[str]):
    """پوشه‌های خالی‌شده‌ی والد فایل‌های حذف‌شده را (فقط اگر کاملاً خالی باشند) برمی‌دارد"""
    dirs = set()
    for rel in rel_paths:
        parent = (bot_dir / rel).parent
        while parent != bot_dir and _is_within(parent, bot_dir):
            dirs.add(parent)
            parent = parent.parent
    for d in sorted(dirs, key=lambda x: len(x.parts), reverse=True):
        try:
            d.rmdir()
        except OSError:
            pass
