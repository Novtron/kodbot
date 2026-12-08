"""
ابزارهای عمومی فایل و متن: بررسی مسیر امن، هش، نام امن، اندازه و escape مارک‌داون.
"""

import hashlib
import os
import re
from pathlib import Path


def _is_within(path, root) -> bool:
    """آیا path داخل root (یا خود root) است؟ (بعد از resolve)"""
    try:
        p = Path(path).resolve()
        r = Path(root).resolve()
        return p == r or r in p.parents
    except Exception:
        return False


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


MAX_FILENAME_LEN = 100


def sanitize_filename(name: str, default: str = "file") -> str:
    """فقط جزء نهایی نام، با کاراکترهای امن (حروف/عدد/نقطه/خط‌تیره/آندرلاین)، حداکثر ۱۰۰ کاراکتر.
    هنگام کوتاه‌کردن، پسوند (تا ۱۶ کاراکتر، مثل .sqlite3) حفظ و فقط بخش اصلی نام بریده می‌شود."""
    base = os.path.basename((name or "").replace("\\", "/"))
    base = re.sub(r"[^\w.\-]", "_", base, flags=re.UNICODE).strip()
    if base in ("", ".", ".."):
        base = default
    if len(base) <= MAX_FILENAME_LEN:
        return base
    stem, dot, ext = base.rpartition(".")
    if dot and stem and 0 < len(ext) <= 16:
        return stem[:MAX_FILENAME_LEN - len(ext) - 1] + "." + ext
    return base[:MAX_FILENAME_LEN]


def _md_code(s: str) -> str:
    """متن امن برای قرارگرفتن داخل بک‌تیک مارک‌داون"""
    return str(s).replace("`", "'")


def _dir_size(path: Path) -> int:
    total = 0
    try:
        if path.is_file():
            return path.stat().st_size
        for root, _dirs, files in os.walk(path):
            for fn in files:
                try:
                    total += (Path(root) / fn).stat().st_size
                except OSError:
                    pass
    except Exception:
        pass
    return total


def fmt_size(n: int) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
