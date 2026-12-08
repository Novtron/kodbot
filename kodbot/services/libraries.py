"""
نصب کتابخانه‌ی کاربران (pip) و اعمال mapping کتابخانه‌ی اختصاصی روی کد پروژه.
"""

import re
import subprocess
import sys
from datetime import datetime

from kodbot.bale.client import edit_message, send_message
from kodbot.config.paths import DATA_DIR
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.services.hosting.requirements import (
    PIP_LOCK,
    is_allowed_index_url,
    pip_host_constraint_args,
    pip_subprocess_env,
    validate_requirement_spec,
)
from kodbot.utils.files import _md_code

PIP_INSTALL_TIMEOUT = 120

# pip آرگومانی با این پسوندها را (اگر فایلی با همین نام در cwd باشد) فایل محلی تفسیر می‌کند، نه نام پکیج.
_ARCHIVE_SUFFIXES = (".whl", ".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz",
                     ".tar.xz", ".txz", ".tlz", ".tar.lz", ".tar.lzma")

MAX_CUSTOM_LIB_NAME_LEN = 64
MAX_MAPPINGS = 200
MIN_MAPPING_KEY_LEN = 2
MAX_MAPPING_KEY_LEN = 64
MAX_MAPPING_VALUE_LEN = 128
# سقف رشد کد پس از اعمال mapping (ضریب + ثابت)؛ بیشتر از آن یعنی mapping مخرب است.
MAX_OUTPUT_GROWTH = 4
MAX_OUTPUT_EXTRA_CHARS = 64 * 1024

# نام سفارشی می‌تواند فارسی باشد (حروف یونیکد و نیم‌فاصله)؛ نام اصلی یک نام پایتون (با نقطه) است.
_KEY_PART = r"[^\W\d][\w\u200c]*"
_KEY_RE = re.compile(rf"{_KEY_PART}(?:\.{_KEY_PART})*")
_VALUE_PART = r"[^\W\d]\w*"
_VALUE_RE = re.compile(rf"{_VALUE_PART}(?:\.{_VALUE_PART})*")


# ─── نصب کتابخانه ───
def validate_library_spec(text):
    """اعتبارسنجی نام/مشخصه‌ی کتابخانه‌ای که کاربر وارد کرده.
    خروجی: (spec نرمال‌شده، None) یا (None، پیام خطای فارسی)."""
    spec, err = validate_requirement_spec(text)
    if err:
        return None, err
    if not spec:
        return None, "نام کتابخانه خالی است."
    name = re.split(r"[\[<>=!~]", spec, maxsplit=1)[0].lower()
    if name.endswith(_ARCHIVE_SUFFIXES):
        return None, "نام فایل (whl/zip/tar) مجاز نیست؛ فقط نام پکیج PyPI."
    return spec, None


def is_mirror_allowed(mirror) -> bool:
    """میرور خالی (= ایندکس پیش‌فرض) یا یکی از ایندکس‌های مجاز (IRAN_MIRRORS / PyPI، فقط https)."""
    return not mirror or is_allowed_index_url(mirror)


def _run_pip_install(spec: str, mirror) -> tuple:
    """اجرای pip install برای یک spec اعتبارسنجی‌شده. خروجی: (موفق؟، خروجی کوتاه‌شده‌ی pip)."""
    cache_dir = DATA_DIR / "pip_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "pip", "install", "--cache-dir", str(cache_dir), "--break-system-packages"]
    if mirror:
        cmd.extend(["-i", mirror])
    # constraint نسخههای فعلی وابستگیهای کدبات را قفل میکند؛ «--» تا spec هرگز گزینهی pip تفسیر نشود.
    cmd.extend(pip_host_constraint_args() + ["--", spec])
    # site-packages بین همه مشترک است؛ pipهای هم‌زمان پشت یک قفل اجرا می‌شوند و env بدون اسرار کدبات است.
    with PIP_LOCK:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True,
                                    timeout=PIP_INSTALL_TIMEOUT, env=pip_subprocess_env())
        except subprocess.TimeoutExpired:
            return False, "نصب بیش از حد طول کشید."
    output = ((result.stdout or "") + (result.stderr or ""))[-1500:]
    return result.returncode == 0, output


def _record_install_result(install_id, req_id, status: str, admin_id, approved_name):
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute(
            "UPDATE library_installs SET status=?, approved_by=?, installed_at=? WHERE id=?",
            (status, admin_id, now, install_id)
        )
        if req_id:
            conn.execute("UPDATE pending_requests SET status=? WHERE id=?", (status, req_id))
        # فقط تایید یک مدیر واقعی نام را برای نصب خودکار بعدی مجاز می‌کند (نصب خودکار admin_id=None دارد).
        if status == "installed" and admin_id:
            conn.execute(
                "INSERT OR IGNORE INTO approved_libraries (name, approved_by, approved_at, is_active) VALUES (?,?,?,1)",
                (approved_name, admin_id, now)
            )


def _do_lib_install(lib_name: str, mirror, install_id: int, req_id: int,
                    admin_id, chat_id: int, msg_id: int, user_id: int):
    """نصب کتابخانه و اطلاع‌رسانی؛ مشترک بین تایید مدیر (admin_id = مدیر) و نصب خودکار (admin_id = None).
    spec و میرور اینجا دوباره اعتبارسنجی می‌شوند (دفاع در عمق)؛ هر خطا به status='failed' و پیام ختم می‌شود."""
    spec = None
    try:
        spec, err = validate_library_spec(lib_name)
        if err:
            success, output = False, err
        elif not is_mirror_allowed(mirror):
            success, output = False, "میرور مجاز نیست."
        else:
            success, output = _run_pip_install(spec, mirror)
    except Exception as e:
        log.exception(f"خطا در نصب کتابخانه (install_id={install_id}): {type(e).__name__}")
        success, output = False, "خطای داخلی در اجرای نصب."
    status = "installed" if success else "failed"
    if not success:
        log.warning(f"نصب کتابخانه ناموفق (install_id={install_id}, user={user_id})")
    try:
        _record_install_result(install_id, req_id, status, admin_id, spec or lib_name)
    except Exception as e:
        log.exception(f"ثبت نتیجه‌ی نصب کتابخانه (install_id={install_id}) ناموفق: {type(e).__name__}")

    shown = _md_code(spec or lib_name)
    if success:
        if msg_id:
            edit_message(chat_id, msg_id,
                         f"✅ کتابخانه `{shown}` نصب شد!\n\n```\n{_md_code(output[:500])}\n```")
        send_message(user_id, f"✅ *کتابخانه نصب شد!*\n\n`{shown}` با موفقیت نصب شد.\n⚡ دفعه بعد خودکار نصب می‌شود.")
    else:
        if msg_id:
            edit_message(chat_id, msg_id,
                         f"❌ خطا در نصب `{shown}`:\n\n```\n{_md_code(output[:500])}\n```")
        # خروجی خام pip به کاربر نشان داده نمی‌شود (مسیرهای سرور و جزئیات داخلی).
        send_message(user_id, f"❌ نصب `{shown}` با خطا مواجه شد.\nدر صورت نیاز با پشتیبانی تماس بگیرید.")


# ─── کتابخانه‌ی اختصاصی (mapping) ───
def validate_lib_mapping(key, value):
    """None اگر mapping «نام_سفارشی=نام_اصلی» معتبر باشد، وگرنه پیام خطای فارسی."""
    key = "" if key is None else str(key)
    value = "" if value is None else str(value)
    if not MIN_MAPPING_KEY_LEN <= len(key) <= MAX_MAPPING_KEY_LEN:
        return f"طول نام سفارشی باید {MIN_MAPPING_KEY_LEN} تا {MAX_MAPPING_KEY_LEN} کاراکتر باشد."
    if not value or len(value) > MAX_MAPPING_VALUE_LEN:
        return f"نام اصلی باید ۱ تا {MAX_MAPPING_VALUE_LEN} کاراکتر باشد."
    if not _KEY_RE.fullmatch(key):
        return "نام سفارشی باید یک شناسه باشد (حروف، عدد و _؛ بدون فاصله و علامت)."
    if not _VALUE_RE.fullmatch(value):
        return "نام اصلی باید یک نام پایتون باشد (مثل requests یا requests.get)."
    return None


def add_mappings_from_text(text: str, mappings: dict) -> tuple:
    """خطوط «نام_سفارشی=نام_اصلی» را به یک کپی از mappings اضافه می‌کند (حداکثر MAX_MAPPINGS).
    خروجی: (mappings جدید، تعداد افزوده‌شده، فهرست خطاها)."""
    result = dict(mappings or {})
    added, errors = 0, []
    for line in str(text or "").splitlines():
        if "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        err = validate_lib_mapping(key, value)
        if err:
            errors.append((key[:20], err))
            continue
        if key not in result and len(result) >= MAX_MAPPINGS:
            errors.append((key[:20], f"سقف {MAX_MAPPINGS} mapping پر شده است."))
            break
        result[key] = value
        added += 1
    return result, added, errors


def process_custom_lib_code(code: str, lib_mappings: dict) -> str:
    """جایگزینی نام‌های سفارشی با نام اصلی در کد کاربر.
    فقط روی مرز شناسه و در یک گذر (بدون جایگزینی زنجیره‌ای)؛ mapping نامعتبر نادیده گرفته می‌شود.
    اگر خروجی بیش از حد بزرگ شود ValueError (فراخواننده کد اصلی را نگه می‌دارد)."""
    if not code or not lib_mappings:
        return code
    valid = {}
    for key, value in lib_mappings.items():
        if validate_lib_mapping(key, value) is None:
            valid[str(key)] = str(value)
            if len(valid) >= MAX_MAPPINGS:
                break
    if not valid:
        return code
    alternation = "|".join(re.escape(k) for k in sorted(valid, key=len, reverse=True))
    pattern = re.compile(rf"(?<![\w\u200c])(?:{alternation})(?![\w\u200c])")
    limit = len(code) * MAX_OUTPUT_GROWTH + MAX_OUTPUT_EXTRA_CHARS
    pieces, size, pos = [], 0, 0
    for m in pattern.finditer(code):
        replacement = valid[m.group(0)]
        size += (m.start() - pos) + len(replacement)
        if size > limit:
            raise ValueError("خروجی mapping کتابخانه‌ی اختصاصی بیش از حد بزرگ است")
        pieces.append(code[pos:m.start()])
        pieces.append(replacement)
        pos = m.end()
    if not pieces:
        return code
    pieces.append(code[pos:])
    return "".join(pieces)
