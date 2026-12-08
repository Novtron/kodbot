"""
پوشه‌ی staging، دانلود فایل از بله، استخراج امن zip و نهایی‌سازی پروژه.
"""

import os
import random
import re
import shutil
import time
import zipfile
import zlib
from pathlib import Path
from typing import List, Optional

from kodbot.bale.client import BaleDownloadError
from kodbot.bale.client import download_bale_file as _bale_download
from kodbot.config.constants import (
    MB,
    STAGING_MAX_AGE_HOURS,
    ZIP_JUNK_DIRS,
    ZIP_JUNK_FILES,
    ZIP_JUNK_SUFFIXES,
)
from kodbot.config.paths import STAGING_DIR
from kodbot.config.settings import MAX_UNZIPPED_MB, MAX_ZIP_FILES, MAX_ZIP_MB, MAX_ZIP_RATIO
from kodbot.core.logger import log
from kodbot.services.hosting.errors import DeployError
from kodbot.services.hosting.project import allocate_bot_dir
from kodbot.utils.files import _is_within, _md_code


def cleanup_old_staging(max_age_hours: int = STAGING_MAX_AGE_HOURS):
    """پاک‌سازی staging قدیمی‌تر از max_age_hours (در شروع برنامه و هر استقرار جدید).
    فقط زیرپوشه‌های خود STAGING_DIR حذف می‌شوند."""
    try:
        now = time.time()
        for child in STAGING_DIR.iterdir():
            if not child.is_dir():
                continue
            created = None
            m = re.fullmatch(r"\d+_(\d{9,11})_\d+", child.name)
            if m:
                created = int(m.group(1))
            if created is None:
                try:
                    created = child.stat().st_mtime
                except OSError:
                    continue
            if now - created > max_age_hours * 3600:
                shutil.rmtree(child, ignore_errors=True)
    except Exception as e:
        log.warning(f"پاک‌سازی staging ناموفق: {e}")


# سقف staging هم‌زمان هر کاربر؛ قدیمی‌ترها پاک می‌شوند (هر جریان فقط یک staging لازم دارد).
MAX_STAGING_PER_USER = 3


def _prune_user_staging(user_id: int, keep: int):
    try:
        mine = [c for c in STAGING_DIR.iterdir() if c.is_dir() and c.name.startswith(f"{user_id}_")]
        mine.sort(key=lambda c: c.stat().st_mtime)
        for old in mine[:max(0, len(mine) - keep)]:
            shutil.rmtree(old, ignore_errors=True)
    except OSError as e:
        log.warning(f"پاک‌سازی staging کاربر {user_id} ناموفق: {type(e).__name__}")


def new_staging_dir(user_id: int) -> tuple:
    """یک staging تازه می‌سازد: (staging_id, root, project_dir)"""
    cleanup_old_staging()
    _prune_user_staging(user_id, MAX_STAGING_PER_USER - 1)
    sid = f"{user_id}_{int(time.time())}_{random.randint(1000, 9999)}"
    root = STAGING_DIR / sid
    project = root / "project"
    project.mkdir(parents=True, exist_ok=True)
    return sid, root, project


def staging_root(sid: Optional[str]) -> Optional[Path]:
    """مسیر staging از روی شناسه (با اعتبارسنجی که بیرون STAGING_DIR نرود)"""
    if not sid or not re.fullmatch(r"[\w\-]+", str(sid)):
        return None
    p = STAGING_DIR / str(sid)
    if p.resolve() == STAGING_DIR.resolve() or not _is_within(p, STAGING_DIR):
        return None
    return p


def remove_staging(sid: Optional[str]):
    root = staging_root(sid)
    if root is not None and root.exists():
        shutil.rmtree(root, ignore_errors=True)


def download_bale_file(file_id: str, dest: Path, max_bytes: int, timeout: float = 120.0) -> dict:
    """دانلود فایل از بله با سقف حجم و مهلت کل (روی bale.client.download_bale_file).
    خروجی: {ok, size, error}؛ متن error برای کاربر امن است (بدون توکن یا URL)."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        size = _bale_download(file_id, dest, max_bytes, timeout)
    except BaleDownloadError as e:
        return {"ok": False, "size": 0, "error": str(e)}
    return {"ok": True, "size": size, "error": ""}


def _safe_member_path(name: str) -> Optional[str]:
    """مسیر نرمال‌شده‌ی عضو zip یا None اگر ناامن باشد (مسیر مطلق، .. ، درایو، بایت null)"""
    n = (name or "").replace("\\", "/")
    if not n or "\x00" in n or n.startswith("/") or re.match(r"^[A-Za-z]:", n):
        return None
    parts = [p for p in n.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None
    return "/".join(parts)


_ZIP_READ_ERRORS = (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError, OSError, ValueError)


def open_zip_safely(zip_path) -> zipfile.ZipFile:
    """ZipFile بازشده؛ zip خراب یا نامعتبر → DeployError."""
    try:
        if zipfile.is_zipfile(zip_path):
            return zipfile.ZipFile(zip_path)
    except _ZIP_READ_ERRORS:
        pass
    raise DeployError("فایل zip خراب یا نامعتبر است.")


def check_zip_member(info: zipfile.ZipInfo) -> Optional[str]:
    """مسیر نرمال‌شده‌ی یک عضو zip؛ None برای پوشه.
    عضو ناامن (مسیر مطلق/..، رمز، symlink، نوع فایل خاص) → DeployError."""
    norm = _safe_member_path(info.filename)
    if norm is None:
        raise DeployError(f"مسیر ناامن در zip رد شد: `{_md_code(info.filename)[:80]}`")
    if info.flag_bits & 0x1:
        raise DeployError("zip رمزدار است؛ لطفاً بدون رمز بسازید و دوباره ارسال کنید.")
    ftype = (info.external_attr >> 16) & 0o170000
    if ftype == 0o120000:
        raise DeployError(f"لینک نمادین (symlink) در zip مجاز نیست: `{_md_code(norm)[:80]}`")
    if info.is_dir():
        return None
    if ftype not in (0, 0o100000):
        raise DeployError(f"نوع فایل ناپشتیبانی‌شده در zip: `{_md_code(norm)[:80]}`")
    return norm


def copy_zip_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo, dest: Path, budget: dict, limit_error: str) -> int:
    """کپی جریانی یک عضو zip به dest. ضد zip bomb سقف حجم با شمارنده‌ی بایت واقعی اعمال می‌شود
    (نه فقط هدر)، به‌علاوه‌ی تطابق هدر و نسبت فشرده‌سازی. budget = {"used", "limit"} بین اعضا مشترک است.
    هر خطای خواندن zip → DeployError (فایل نیمه‌کاره را فراخواننده همراه staging پاک می‌کند)."""
    written = 0
    try:
        with zf.open(info) as src, open(dest, "wb") as dst:
            while True:
                chunk = src.read(65536)
                if not chunk:
                    break
                written += len(chunk)
                budget["used"] += len(chunk)
                if budget["used"] > budget["limit"]:
                    raise DeployError(limit_error)
                if written > info.file_size + 1024:
                    raise DeployError("هدر zip با محتوای واقعی مطابقت ندارد (فایل مشکوک).")
                if written > MB and info.compress_size > 0 and written / info.compress_size > MAX_ZIP_RATIO:
                    raise DeployError("نسبت فشرده‌سازی zip مشکوک است (احتمال zip bomb).")
                dst.write(chunk)
    except DeployError:
        raise
    except _ZIP_READ_ERRORS as e:
        raise DeployError(f"خواندن فایل `{_md_code(info.filename)[:60]}` از zip ناموفق بود ({type(e).__name__}).")
    return written


def extract_zip_safely(zip_path: Path, dest_dir: Path) -> List[str]:
    """استخراج امن zip در dest_dir. فهرست مسیرهای نسبی نوشته‌شده را برمی‌گرداند.
    در صورت هر مشکل DeployError می‌دهد (پیش از آن ممکن است بخشی نوشته شده باشد؛
    فراخواننده باید staging را پاک کند)."""
    zip_path = Path(zip_path)
    dest_dir = Path(dest_dir)
    if zip_path.stat().st_size > MAX_ZIP_MB * MB:
        raise DeployError(f"حجم فایل zip بیشتر از {MAX_ZIP_MB} مگابایت است.")
    with open_zip_safely(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_FILES * 20:
            raise DeployError("تعداد ورودی‌های zip بیش از حد است.")
        planned: List[tuple] = []
        for info in infos:
            norm = check_zip_member(info)
            if norm is None:
                continue
            parts = norm.split("/")
            if any(p in ZIP_JUNK_DIRS for p in parts[:-1]):
                continue
            if parts[-1] in ZIP_JUNK_FILES or parts[-1].lower().endswith(ZIP_JUNK_SUFFIXES):
                continue
            planned.append((info, norm))

        if not planned:
            raise DeployError("zip خالی است یا فایل قابل‌استفاده‌ای ندارد.")
        # اگر همه‌چیز داخل یک پوشه‌ی ریشه است، آن را flatten کن
        if all("/" in n for _, n in planned):
            roots = {n.split("/", 1)[0] for _, n in planned}
            if len(roots) == 1:
                planned = [(i, n.split("/", 1)[1]) for i, n in planned]
        if len(planned) > MAX_ZIP_FILES:
            raise DeployError(f"تعداد فایل‌های پروژه ({len(planned)}) بیشتر از سقف {MAX_ZIP_FILES} است.")
        limit = MAX_UNZIPPED_MB * MB
        too_big = f"حجم باز‌شده‌ی پروژه بیشتر از {MAX_UNZIPPED_MB} مگابایت است."
        if sum(i.file_size for i, _ in planned) > limit:
            raise DeployError(too_big)

        budget = {"used": 0, "limit": limit}
        written: List[str] = []
        for info, rel in planned:
            dest = dest_dir / rel
            if not _is_within(dest.parent, dest_dir):
                raise DeployError(f"مسیر ناامن در zip رد شد: `{_md_code(rel)[:80]}`")
            if dest.is_dir():
                raise DeployError(f"تداخل نام فایل و پوشه در zip: `{_md_code(rel)[:80]}`")
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
            except (FileExistsError, NotADirectoryError):
                raise DeployError(f"تداخل نام فایل و پوشه در zip: `{_md_code(rel)[:80]}`")
            copy_zip_member(zf, info, dest, budget, too_big)
            written.append(rel)
        return written


def finalize_staged_project(project_dir: Path, user_id: int, bot_name: str) -> Path:
    """انتقال پروژه‌ی staging به پوشه‌ی نهایی ربات؛ هیچ پوشه‌ی موجودی بازنویسی یا پاک نمی‌شود
    (allocate_bot_dir برای نام اشغال‌شده پسوند تصادفی می‌گذارد)."""
    project_dir = Path(project_dir)
    for _ in range(5):
        final_dir = allocate_bot_dir(user_id, bot_name)
        try:
            os.rename(project_dir, final_dir)
            return final_dir
        except OSError:
            if final_dir.exists():
                continue   # همزمان کسی این نام را گرفت؛ نام تازه
            # احتمالاً staging و مقصد روی دو فایل‌سیستم متفاوت‌اند: کپی + حذف
            try:
                shutil.copytree(project_dir, final_dir)
                shutil.rmtree(project_dir, ignore_errors=True)
                return final_dir
            except FileExistsError:
                continue
            except Exception as e:
                shutil.rmtree(final_dir, ignore_errors=True)
                raise DeployError(f"انتقال پروژه به پوشه‌ی نهایی ناموفق بود ({type(e).__name__}).")
    raise DeployError("انتقال پروژه به پوشه‌ی نهایی ناموفق بود.")
