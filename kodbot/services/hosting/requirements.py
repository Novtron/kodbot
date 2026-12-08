"""
تشخیص و نصب وابستگی‌های پروژه‌ی ربات.
"""

import ast
import os
import random
import re
import string
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import urlsplit

from kodbot.access.plans import check_plan_limit, plan_resource_lock
from kodbot.bale.client import send_message
from kodbot.bale.messaging import md_escape
from kodbot.config.constants import (
    IMPORT_TO_DISTRIBUTION,
    IRAN_MIRRORS,
    KODBOT_SECRET_KEYS,
    KODBOT_SECRET_PREFIXES,
    KODBOT_SECRET_WORDS,
    PYPI_INDEX_URL,
    STDLIB_MODULES,
    ZIP_JUNK_DIRS,
)
from kodbot.config.paths import DATA_DIR
from kodbot.core.background import _run_async
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.services.hosting.project import get_bot_manifest, get_bot_row
from kodbot.utils.files import _md_code


_MAX_REQUIREMENTS_FILE_BYTES = 64 * 1024
_MAX_REQUIREMENT_SPECS = 50
# وابستگی‌های خود کدبات در همان site-packages مشترک هستند: هرگز برای ربات کاربر دوباره نصب/تغییر نسخه
# نمی‌شوند و به نام کاربر ثبت نمی‌شوند (حذف آن‌ها از پنل مدیر، pip uninstall روی خود میزبان اجرا می‌کرد).
HOST_PROTECTED_DISTRIBUTIONS = frozenset({
    "pip", "setuptools", "wheel", "requests", "urllib3", "idna", "certifi", "charset-normalizer",
    "beautifulsoup4", "soupsieve",
})


def _spec_name(spec: str) -> str:
    """نام توزیع یک مشخصه‌ی اعتبارسنجی‌شده (بدون extras و نسخه)."""
    return re.split(r"[\[<>=!~]", spec, maxsplit=1)[0]


def _local_module_names(bot_dir: Path) -> set:
    """نام ماژول‌ها و پکیج‌های محلی خود پروژه (فایل‌ها و پوشه‌ها) — نباید به pip بروند"""
    names = set()
    bot_dir = Path(bot_dir)
    if not bot_dir.is_dir():
        return names
    for root, dirs, files in os.walk(bot_dir):
        dirs[:] = [d for d in dirs if d not in ZIP_JUNK_DIRS]
        for d in dirs:
            names.add(d)
        for fn in files:
            if fn.lower().endswith(".py"):
                names.add(fn[:-3])
    return names


def _bot_py_files(bot_id: Optional[int], file_path: str) -> List[str]:
    """فایل‌های .py ربات: از manifest (اگر باشد) وگرنه فقط file_path — رفتار قبلی تک‌فایلی حفظ می‌شود."""
    files: List[str] = []
    bot_dir = Path(file_path).parent
    if bot_id is not None:
        try:
            bot = get_bot_row(bot_id)
            if bot is not None:
                manifest = get_bot_manifest(bot)
                files = [str(bot_dir / e["path"]) for e in manifest if e["path"].lower().endswith(".py")]
        except Exception as e:
            log.warning(f"خواندن manifest برای نصب کتابخانه ناموفق: {e}")
    if file_path and file_path.endswith(".py") and file_path not in files:
        files.append(file_path)
    return [f for f in files if os.path.exists(f)]


def collect_bot_requirements_detailed(bot_id: Optional[int], file_path: str) -> Tuple[List[str], List[Tuple[str, str]]]:
    """کتابخانه‌های لازم ربات: (مشخصه‌های معتبرِ نرمال‌شده و یکتا، [(خط ردشده، دلیل)]).
    requirements.txt ریشه اولویت دارد و هر خط با validate_requirement_spec سنجیده می‌شود (URL، VCS، مسیر و گزینه‌ی pip رد)؛
    اگر فایل نبود یا خالی بود، import همه‌ی .pyها (به‌جز stdlib و ماژول‌های محلی) با نگاشت IMPORT_TO_DISTRIBUTION."""
    bot_dir = Path(file_path).parent
    specs: List[str] = []
    rejected: List[Tuple[str, str]] = []
    seen = set()

    def add(spec: str):
        key = canonicalize_name(_spec_name(spec))
        if key in seen:
            return
        if len(specs) >= _MAX_REQUIREMENT_SPECS:
            rejected.append((spec, f"بیش از {_MAX_REQUIREMENT_SPECS} کتابخانه پذیرفته نمی‌شود."))
            return
        seen.add(key)
        specs.append(spec)

    req_file = bot_dir / "requirements.txt"
    if req_file.is_file():
        try:
            if req_file.stat().st_size > _MAX_REQUIREMENTS_FILE_BYTES:
                rejected.append(("requirements.txt", "حجم فایل requirements.txt بیش از حد است."))
            else:
                with open(req_file, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        spec, err = validate_requirement_spec(line)
                        if err:
                            rejected.append((line.strip()[:120], err))
                        elif spec:
                            add(spec)
            log.info(f"requirements.txt: {len(specs)} مشخصه‌ی معتبر، {len(rejected)} مورد ردشده")
        except OSError as e:
            log.error(f"خطا در خواندن requirements.txt: {type(e).__name__}")
    if not specs and not rejected and file_path.endswith(".py"):
        local = _local_module_names(bot_dir)
        for pf in _bot_py_files(bot_id, file_path):
            for mod in sorted(extract_imports_from_file(pf)):
                if not mod or mod in STDLIB_MODULES or mod in local:
                    continue
                spec, _err = validate_requirement_spec(IMPORT_TO_DISTRIBUTION.get(mod, mod))
                if spec:
                    add(spec)
    return specs, rejected


def collect_bot_requirements(bot_id: Optional[int], file_path: str) -> List[str]:
    """فقط مشخصه‌های معتبر (برای سازگاری با فراخوان‌های قبلی)؛ جزئیات ردشده‌ها در collect_bot_requirements_detailed."""
    return collect_bot_requirements_detailed(bot_id, file_path)[0]


_host_constraints_path: Optional[Path] = None
_host_constraints_guard = threading.Lock()


def pip_host_constraint_args() -> List[str]:
    """[«-c», فایل] با نسخه‌ی فعلی وابستگی‌های میزبان (HOST_PROTECTED_DISTRIBUTIONS) تا نصب کتابخانه‌ی
    کاربر آن‌ها را به‌عنوان وابستگی تبعی ارتقا/تنزل ندهد؛ اگر نسخه‌ها خوانده نشوند [] (بدون constraint)."""
    global _host_constraints_path
    with _host_constraints_guard:
        if _host_constraints_path is None:
            try:
                from importlib import metadata
                lines = []
                for dist in sorted(HOST_PROTECTED_DISTRIBUTIONS):
                    try:
                        lines.append(f"{dist}=={metadata.version(dist)}")
                    except Exception:
                        continue
                path = DATA_DIR / "pip_cache" / "host_constraints.txt"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                _host_constraints_path = path
            except Exception as e:
                log.warning(f"ساخت constraints وابستگی‌های میزبان ممکن نشد: {type(e).__name__}")
                return []
        return ["-c", str(_host_constraints_path)]


def _pip_install_cmd(spec: str) -> List[str]:
    # «--»: حتی اگر اعتبارسنجی دور زده شود، مشخصه هرگز به‌عنوان گزینه‌ی pip خوانده نمی‌شود.
    return ([sys.executable, "-m", "pip", "install",
             "--cache-dir", str(DATA_DIR / "pip_cache"),
             "--break-system-packages", "-q", "--disable-pip-version-check", "--no-input"]
            + pip_host_constraint_args() + ["--", spec])


def _pip_install(spec: str, deadline: float) -> str:
    """pip install با env حداقلی و زیر PIP_LOCK. خروجی: 'ok' | 'failed' | 'timeout'."""
    if not PIP_LOCK.acquire(timeout=max(0.0, deadline - time.time())):
        return "timeout"
    try:
        remaining = deadline - time.time()
        if remaining < 3:
            return "timeout"
        proc = subprocess.run(_pip_install_cmd(spec), capture_output=True, text=True,
                              timeout=max(5, int(remaining)), env=pip_subprocess_env())
    except subprocess.TimeoutExpired:
        return "timeout"
    except Exception as e:
        log.error(f"خطا در نصب {spec}: {type(e).__name__}")
        return "failed"
    finally:
        PIP_LOCK.release()
    if proc.returncode == 0:
        return "ok"
    log.warning(f"نصب {spec} ناموفق: {(proc.stderr or '')[-300:]}")
    return "failed"


def _installed_library_names(user_id: int) -> set:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT library_name FROM library_installs WHERE user_id=? AND status='installed'", (user_id,)
        ).fetchall()
    return {canonicalize_name(r["library_name"]) for r in rows if r["library_name"]}


def _record_auto_install(user_id: int, name: str):
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO library_installs (user_id, library_name, mirror_url, status, tracking_code) VALUES (?,?,?,?,?)",
                (user_id, name, None, "installed",
                 "AUTO-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=8)))
            )
    except Exception as e:
        log.error(f"خطا در ثبت نصب {name} در دیتابیس: {type(e).__name__}")


def install_bot_requirements_sync(bot_id: int, file_path: str, user_id: int, deadline_seconds: int = 120) -> dict:
    """نصب همگام کتابخانه‌ها (تا deadline_seconds ثانیه در مجموع)، پیش از اجرای ربات؛ تنها مسیر نصب وابستگی ربات‌ها.
    سقف پلن فقط برای کتابخانه‌ی جدید چک می‌شود و ثبت تکراری در library_installs ساخته نمی‌شود.
    خروجی: {installed, failed, skipped_over_limit, timed_out, rejected:[(خط, دلیل)], host_provided}"""
    result = {"installed": [], "failed": [], "skipped_over_limit": [], "timed_out": [],
              "rejected": [], "host_provided": []}
    try:
        specs, rejected = collect_bot_requirements_detailed(bot_id, file_path)
    except Exception as e:
        log.error(f"جمع‌آوری کتابخانه‌ها ناموفق: {type(e).__name__}")
        return result
    result["rejected"] = rejected
    deadline = time.time() + deadline_seconds
    installed_names = _installed_library_names(user_id)
    for spec in specs:
        name = _spec_name(spec)
        key = canonicalize_name(name)
        if key in HOST_PROTECTED_DISTRIBUTIONS:
            result["host_provided"].append(name)
            continue
        if deadline - time.time() < 3:
            result["timed_out"].append(spec)
            continue
        already = key in installed_names
        if not already:
            # قفل‌ها تودرتو نمی‌شوند (plan → pip → plan) تا با مسیر کتابخانه‌ها بن‌بست نشود.
            with plan_resource_lock(user_id):
                ok, _info = check_plan_limit(user_id, "libraries", include_pending=True)
            if not ok:
                result["skipped_over_limit"].append(spec)
                continue
        outcome = _pip_install(spec, deadline)
        if outcome == "ok":
            result["installed"].append(spec)
            if not already:
                with plan_resource_lock(user_id):
                    _record_auto_install(user_id, name)
                installed_names.add(key)
        elif outcome == "timeout":
            result["timed_out"].append(spec)
        else:
            result["failed"].append(spec)
    return result


def format_install_report(inst: Optional[dict]) -> str:
    """متن Markdown امن از نتیجه‌ی install_bot_requirements_sync (برای استقرار، استقرار دوباره و آپدیت)؛ بدون نتیجه → ""."""
    if not inst:
        return ""

    def codes(items, limit=10):
        shown = "، ".join(f"`{_md_code(x)}`" for x in items[:limit])
        return shown + (f" و {len(items) - limit} مورد دیگر" if len(items) > limit else "")

    lines = []
    if inst.get("installed"):
        lines.append("📦 نصب شد: " + codes(inst["installed"]))
    bad = list(inst.get("failed", [])) + list(inst.get("timed_out", []))
    if bad:
        lines.append("❌ نصب نشد: " + codes(bad))
    if inst.get("skipped_over_limit"):
        lines.append("⛔ سقف کتابخانه‌های پلن پر است؛ نصب نشد: " + codes(inst["skipped_over_limit"]))
    rejected = inst.get("rejected") or []
    if rejected:
        rows = "\n".join(f"• `{_md_code(line)[:60]}` — {md_escape(err)}" for line, err in rejected[:10])
        more = f"\n… و {len(rejected) - 10} مورد دیگر" if len(rejected) > 10 else ""
        lines.append("🚫 این خطوط requirements.txt رد شدند (فقط نام بسته‌ی PyPI با نسخه‌ی اختیاری مجاز است):\n" + rows + more)
    if inst.get("host_provided"):
        lines.append("ℹ️ این بسته‌ها روی سرور موجودند و نسخه‌ی آن‌ها تغییر داده نمی‌شود: " + codes(inst["host_provided"]))
    return "\n".join(lines)


def extract_imports_from_file(file_path: str) -> List[str]:
    """استخراج نام ماژول‌های import شده از یک فایل پایتون با ast"""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()
        tree = ast.parse(source)
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    modules.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                # import نسبی (from . import x / from .utils import y) مربوط به خود پروژه است
                if node.module and not node.level:
                    modules.add(node.module.split(".")[0])
        return list(modules)
    except Exception as e:
        log.error(f"خطا در parse فایل برای استخراج import: {e}")
        return []


def auto_install_bot_requirements(bot_id: int, file_path: str, user_id: int):
    """نصب پس‌زمینه‌ی وابستگی‌های ربات و گزارش به صاحب آن (همان install_bot_requirements_sync)."""
    def job():
        report = format_install_report(install_bot_requirements_sync(bot_id, file_path, user_id))
        if report:
            send_message(user_id, f"📦 *نصب خودکار کتابخانه‌ها (ربات #{bot_id})*\n\n{report}")

    _run_async(job)


# همه‌ی اجراهای pip روی site-packages مشترک میزبان کار می‌کنند؛ با این قفل پشت سر هم اجرا شوند.
PIP_LOCK = threading.Lock()

MAX_REQUIREMENT_SPEC_LEN = 200
# pip آرگومانی با این پسوندها را (اگر فایلی هم‌نام در cwd باشد) فایل محلی تفسیر می‌کند، نه نام پکیج.
_ARCHIVE_SUFFIXES = (".whl", ".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz",
                     ".tar.xz", ".txz", ".tlz", ".tar.lz", ".tar.lzma")
# PEP 508: نام (حرف/عدد در دو سر، . _ - در میان)، extras اختیاری، و مشخصه‌های نسخه با کاما.
_REQ_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?"
_REQ_VERSION_CLAUSE = r"(?:===|~=|==|!=|<=|>=|<|>)\s*[A-Za-z0-9][A-Za-z0-9.*+!_-]*"
_REQ_SPEC_RE = re.compile(
    rf"(?P<name>{_REQ_NAME})"
    rf"\s*(?:\[\s*(?P<extras>{_REQ_NAME}(?:\s*,\s*{_REQ_NAME})*)\s*\])?"
    rf"\s*(?P<versions>{_REQ_VERSION_CLAUSE}(?:\s*,\s*{_REQ_VERSION_CLAUSE})*)?"
)


def canonicalize_name(name: str) -> str:
    """نرمال‌سازی نام توزیع طبق PEP 503 (برای مقایسه/یکتاسازی، نه برای نمایش)."""
    return re.sub(r"[-_.]+", "-", str(name)).lower()


def validate_requirement_spec(line: str) -> Tuple[Optional[str], Optional[str]]:
    """اعتبارسنجی یک خط/مشخصه‌ی requirement پیش از دادن به pip.
    فقط «نام[extras]مشخصه‌ی‌نسخه» PEP 508 پذیرفته می‌شود؛ URL، «@»، git+/VCS، مسیر فایل، گزینه‌های
    pip (- یا --)، environment marker (;) و hash رد می‌شوند. کامنت انتهای خط (« #...») حذف می‌شود.
    خروجی: (spec نرمال‌شده بدون فاصله، None) | (None, None) برای خط خالی/کامنت | (None, پیام خطای فارسی)."""
    if line is None:
        return None, None
    text = str(line).replace("\r", "").strip()
    if not text or text.startswith("#"):
        return None, None
    hash_pos = text.find(" #")
    if hash_pos != -1:
        text = text[:hash_pos].rstrip()
    if len(text) > MAX_REQUIREMENT_SPEC_LEN:
        return None, "مشخصه‌ی کتابخانه بیش از حد طولانی است."
    if text.startswith("-"):
        return None, "گزینه‌های pip (مثل -r، -e، --index-url) مجاز نیستند."
    lowered = text.lower()
    if "://" in text or "@" in text or lowered.startswith(("git+", "hg+", "svn+", "bzr+", "file:")):
        return None, "نصب از URL یا مخزن (git+/@) مجاز نیست؛ فقط نام پکیج PyPI."
    if "/" in text or "\\" in text or text.startswith((".", "~")):
        return None, "نصب از مسیر فایل مجاز نیست؛ فقط نام پکیج PyPI."
    if re.split(r"[\[<>=!~\s]", lowered, maxsplit=1)[0].endswith(_ARCHIVE_SUFFIXES):
        return None, "نام فایل (whl/zip/tar) مجاز نیست؛ فقط نام پکیج PyPI."
    if ";" in text:
        return None, "environment marker (;) پشتیبانی نمی‌شود."
    if "--hash" in lowered:
        return None, "گزینه‌ی hash پشتیبانی نمی‌شود."
    m = _REQ_SPEC_RE.fullmatch(text)
    if not m:
        return None, "فرمت نام کتابخانه نامعتبر است (مثال: requests یا numpy==1.26.0)."
    spec = m.group("name")
    if m.group("extras"):
        spec += "[" + ",".join(e.strip() for e in m.group("extras").split(",")) + "]"
    if m.group("versions"):
        spec += re.sub(r"\s+", "", m.group("versions"))
    return spec, None


# فقط این متغیرها به پروسه‌ی pip می‌رسند؛ کد build پکیج‌ها (setup.py) همه‌ی env را می‌بیند.
_PIP_ENV_KEYS = (
    "PATH", "HOME", "LANG", "LANGUAGE", "LC_ALL", "LC_CTYPE", "TMPDIR", "TZ",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "PIP_CERT",
    "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy",
)


def _is_secret_env_key(key: str) -> bool:
    k = key.upper()
    return (k in KODBOT_SECRET_KEYS or k.startswith(KODBOT_SECRET_PREFIXES) or k.startswith("KODBOT_")
            or any(w in k for w in KODBOT_SECRET_WORDS))


def _has_url_credentials(value: str) -> bool:
    try:
        parts = urlsplit(value)
        return bool(parts.username or parts.password)
    except ValueError:
        return True


def pip_subprocess_env(extra: Optional[dict] = None) -> dict:
    """env حداقلی برای subprocess pip: فقط allowlist بالا از محیط میزبان (بدون BOT_TOKEN، PAYMENT_TOKEN،
    ADMIN_IDS، DATA_DIR، RAILWAY_* یا هر کلید شبیه راز). مقدارهای URL دارای user:pass حذف می‌شوند.
    extra (اختیاری) پس از فیلتر اضافه می‌شود؛ کلیدهای شبیه راز در آن هم پذیرفته نمی‌شوند."""
    env = {}
    for key in _PIP_ENV_KEYS:
        val = os.environ.get(key)
        if val is None or _is_secret_env_key(key):
            continue
        if "://" in val and _has_url_credentials(val):
            log.warning(f"متغیر {key} به‌خاطر داشتن اطلاعات ورود در URL به pip داده نشد.")
            continue
        env[key] = val
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env["PIP_NO_INPUT"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for key, val in (extra or {}).items():
        if not _is_secret_env_key(str(key)):
            env[str(key)] = str(val)
    return env


def _normalize_index_url(url: str) -> Optional[str]:
    try:
        parts = urlsplit(str(url).strip())
    except ValueError:
        return None
    if parts.scheme.lower() != "https" or not parts.hostname or parts.username or parts.password:
        return None
    if parts.query or parts.fragment:
        return None
    host = parts.hostname.lower()
    netloc = host if parts.port in (None, 443) else f"{host}:{parts.port}"
    path = parts.path if parts.path.endswith("/") else parts.path + "/"
    return f"https://{netloc}{path}"


_ALLOWED_INDEX_URLS = frozenset(
    u for u in (_normalize_index_url(m["url"]) for m in IRAN_MIRRORS + [{"url": PYPI_INDEX_URL}]) if u
)


def is_allowed_index_url(url: str) -> bool:
    """آیا url یکی از ایندکس‌های مجاز pip است (IRAN_MIRRORS یا PyPI رسمی)؛ فقط https، بدون
    userinfo/query، با تطبیق دقیق host و مسیر (اسلش پایانی اختیاری)."""
    norm = _normalize_index_url(url) if url else None
    return norm is not None and norm in _ALLOWED_INDEX_URLS
