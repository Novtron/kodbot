"""
اعتبارسنجی کد پروژه، یافتن فایل ورودی و خلاصه‌ی پروژه.
"""

import json
import ast
from pathlib import Path
from typing import List, Optional

from kodbot.access.plans import get_effective_plan
from kodbot.config.constants import ENTRY_PRIORITY
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.services.hosting.db_files import is_db_file_name
from kodbot.services.hosting.errors import DeployError
from kodbot.services.hosting.project import list_project_files
from kodbot.services.hosting.staging import extract_zip_safely
from kodbot.services.libraries import process_custom_lib_code
from kodbot.utils.files import _md_code


def _load_user_lib_mappings(user_id: int) -> dict:
    combined: dict = {}
    try:
        with get_db() as conn:
            rows = conn.execute("SELECT mappings FROM custom_libraries WHERE user_id=?", (user_id,)).fetchall()
        for row in rows:
            try:
                combined.update(json.loads(row["mappings"]))
            except (json.JSONDecodeError, TypeError):
                continue
    except Exception as e:
        log.error(f"خطا در خواندن mapping کتابخانه اختصاصی برای کاربر {user_id}: {e}")
    return combined


def _project_py_files(project_dir: Path) -> List[str]:
    return [r for r in list_project_files(project_dir) if r.lower().endswith(".py")]


def validate_project_code(project_dir: Path, user_id: int, only: Optional[List[str]] = None) -> dict:
    """اعتبارسنجی همه‌ی .pyهای پروژه (نه فقط فایل اصلی):
    اعمال کتابخانه‌ی اختصاصی کاربر، ast.parse،
    و مقایسه‌ی «مجموع خطوط همه‌ی .py» با max_code_lines پلن.
    only: اگر داده شود، بررسی/اعمال mapping فقط روی همین فایل‌های تازه انجام می‌شود (تا mapping
    روی فایل‌های قبلاً پردازش‌شده دوباره اعمال نشود)؛ مجموع خطوط همیشه از همه‌ی .pyها حساب می‌شود.
    خروجی: {py_files, total_lines}؛ خطا → DeployError با پیام فارسی."""
    project_dir = Path(project_dir)
    py_files = _project_py_files(project_dir)
    mappings = _load_user_lib_mappings(user_id)
    multi = len(py_files) > 1
    total_lines = 0
    for rel in py_files:
        p = project_dir / rel
        raw = p.read_bytes()
        text = raw.decode("utf-8", errors="ignore")
        if only is not None and rel not in only:
            total_lines += len(text.splitlines())
            continue
        # محتوای کد (مثلاً مسیر "/app/data") اینجا بررسی امنیتی نمی‌شود؛ امنیت مسیرها جای ساخت مسیر
        # (_safe_member_path / sanitize_filename / _is_within) اعمال می‌شود. mapping کتابخانه‌های اختصاصی کاربر:
        if mappings:
            try:
                new_text = process_custom_lib_code(text, mappings)
                if new_text != text:
                    p.write_text(new_text, encoding="utf-8")
                    raw = new_text.encode("utf-8")
                    text = new_text
            except Exception as e:
                log.error(f"خطا در اعمال mapping کتابخانه اختصاصی برای کاربر {user_id}: {e}")
        # خطای نحوی: اجرا نمی‌شود
        try:
            ast.parse(raw)
        except SyntaxError as e:
            raise DeployError(
                f"❌ *خطای نحوی در کد*\n\n📄 فایل: `{_md_code(rel)}`\n📍 خط: *{e.lineno or '؟'}*\n"
                f"`{_md_code(str(e.msg))[:150]}`\n\nآن را اصلاح کنید و دوباره ارسال کنید."
            )
        except (ValueError, RecursionError, MemoryError) as e:
            raise DeployError(f"❌ تحلیل فایل `{_md_code(rel)}` ممکن نشد ({type(e).__name__}).")
        total_lines += len(text.splitlines())

    max_lines = get_effective_plan(user_id)["max_code_lines"]
    if max_lines != -1 and total_lines > max_lines:
        subject = f"پروژه‌ی شما مجموعاً *{total_lines} خط*" if multi else f"فایل شما *{total_lines} خط*"
        raise DeployError(
            f"❌ {subject} دارد.\n"
            f"محدودیت پلن شما: *{max_lines} خط*\n\n"
            f"برای پلن بالاتر یا خط کد اضافی اقدام کنید."
        )
    return {"py_files": py_files, "total_lines": total_lines}


def find_entry_candidates(project_dir: Path) -> tuple:
    """(candidates, chosen): .pyهای ریشه (اولویت‌دارها اول). chosen فقط وقتی تعیین می‌شود که
    یکی از main/bot/app/run/__main__ باشد یا تنها .py ریشه باشد؛ وگرنه None (باید پرسید)."""
    project_dir = Path(project_dir)
    roots = sorted(p.name for p in project_dir.iterdir()
                   if p.is_file() and p.name.lower().endswith(".py")) if project_dir.is_dir() else []
    prioritized = [n for n in ENTRY_PRIORITY if n in roots]
    candidates = prioritized + [n for n in roots if n not in prioritized]
    if prioritized:
        return candidates, prioritized[0]
    if len(roots) == 1:
        return candidates, roots[0]
    return candidates, None


def summarize_project(project_dir: Path, entry: Optional[str]) -> dict:
    """خلاصه‌ی پروژه: فایل‌ها، خطوط، requirements و فایل‌های دیتابیس"""
    files = list_project_files(project_dir)
    total_lines = 0
    for rel in files:
        if rel.lower().endswith(".py"):
            try:
                total_lines += len((Path(project_dir) / rel).read_text(encoding="utf-8", errors="ignore").splitlines())
            except OSError:
                pass
    return {
        "entry": entry,
        "files": files,
        "file_count": len(files),
        "total_lines": total_lines,
        "has_requirements": "requirements.txt" in files,
        "db_files": [r for r in files if is_db_file_name(r)],
    }


def prepare_project_from_zip(zip_path, staging_dir, user_id: int) -> dict:
    """zip پروژه را در staging_dir استخراج و اعتبارسنجی می‌کند.
    خروجی: {ok, error, entry, candidates, files, file_count, total_lines, has_requirements, db_files}
    (entry=None یعنی چند گزینه هست و باید از کاربر پرسید)."""
    staging_dir = Path(staging_dir)
    try:
        extract_zip_safely(Path(zip_path), staging_dir)
        candidates, entry = find_entry_candidates(staging_dir)
        if not candidates:
            nested = [r for r in _project_py_files(staging_dir)]
            if nested:
                raise DeployError("فایل اجرایی `.py` باید در ریشه‌ی پروژه باشد؛ در ریشه هیچ فایل `.py` پیدا نشد.")
            raise DeployError("هیچ فایل `.py` در پروژه پیدا نشد.")
        code = validate_project_code(staging_dir, user_id)
        info = summarize_project(staging_dir, entry)
        info["total_lines"] = code["total_lines"]
        info.update({"ok": True, "error": "", "candidates": candidates})
        return info
    except DeployError as e:
        return {"ok": False, "error": str(e)}
    except Exception as e:
        log.error(f"prepare_project_from_zip: {type(e).__name__}: {e}")
        return {"ok": False, "error": f"پردازش zip ناموفق بود ({type(e).__name__})."}
