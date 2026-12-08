"""
اجرا/توقف پروسه‌ی ربات و منابع مصرفی.

محدودیت‌های RLIMIT، جلسه‌ی پروسه‌ی جدا و umask «محدودسازی منابع» هستند نه sandbox امنیتی:
تا وقتی ربات با همان کاربر سیستم‌عامل کدبات اجرا شود به فایل‌ها و پروسه‌های کدبات دسترسی دارد.
ایزوله‌سازی فایل/پروسه فقط با uid اختصاصی (KODBOT_BOT_UID_BASE یا KODBOT_BOT_UID/GID، وقتی کدبات
root است) و ایزوله‌سازی شبکه فقط در سطح زیرساخت (کانتینر/VM جدا) ممکن است.
"""

import os
import signal
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import resource  # فقط یونیکس/لینوکس
except ImportError:
    resource = None

from kodbot.access.plans import get_effective_limits
from kodbot.bale.client import send_message
from kodbot.bale.messaging import md_escape
from kodbot.config import paths
from kodbot.config.constants import MAX_RESTART_ATTEMPTS, RESTART_COOLDOWN
from kodbot.core.background import _run_async
from kodbot.core.logger import log
from kodbot.core.runtime import bot_last_restart, bot_log_offsets, bot_processes, bot_restart_count
from kodbot.db.connection import get_db
from kodbot.services.hosting.env_vars import build_bot_env
from kodbot.services.hosting.logs import prepare_bot_log_file
from kodbot.services.hosting.project import open_nofollow
from kodbot.utils.files import _is_within


MB = 1024 * 1024
# نشانگر هویت در env هر پروسه‌ی ربات (و فرزندانش): فقط پروسه‌ای kill می‌شود که این نشانگر را داشته باشد.
BOT_ID_ENV = "KODBOT_BOT_ID"
TERMINATE_GRACE_SECONDS = 3
BOT_UMASK = 0o077
BOT_CPU_SECONDS = 3600
BOT_MAX_PROCS = 64
BOT_MAX_FILE_BYTES = 200 * MB
SANDBOX_MIN_UID = 1000

_spawn_locks: Dict[int, threading.RLock] = {}
_spawn_locks_guard = threading.Lock()
_storage_hardened = set()
_storage_guard = threading.Lock()


class _SandboxConfigError(Exception):
    """تنظیم KODBOT_BOT_UID* نامعتبر یا غیرقابل‌اجرا؛ ربات اجرا نمی‌شود (fail-closed)."""


def _row_get(row, key):
    if row is None:
        return None
    try:
        return row[key]
    except (KeyError, IndexError):
        return None


# ─── هویت پروسه از روی /proc ───
def _read_proc_file(pid: int, name: str) -> Optional[bytes]:
    try:
        with open(f"/proc/{int(pid)}/{name}", "rb") as f:
            return f.read(1024 * 1024)
    except (OSError, ValueError):
        return None


def _bot_marker(pid: int) -> Optional[int]:
    """مقدار KODBOT_BOT_ID در env اولیه‌ی پروسه، یا None (بدون نشانگر/غیرقابل‌خواندن)."""
    environ = _read_proc_file(pid, "environ")
    if not environ:
        return None
    prefix = f"{BOT_ID_ENV}=".encode()
    for item in environ.split(b"\0"):
        if item.startswith(prefix):
            try:
                return int(item[len(prefix):])
            except ValueError:
                return None
    return None


def _pid_alive(pid: int) -> bool:
    """زنده و غیر zombie."""
    data = _read_proc_file(pid, "stat")
    if data is None:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True
        return True
    try:
        return data.rsplit(b")", 1)[1].split()[0] not in (b"Z", b"X")
    except IndexError:
        return False


def _is_legacy_bot_process(pid: int, file_path) -> bool:
    """پروسه‌ی ربات قدیمی (اجراشده پیش از وجود نشانگر): بدون نشانگر و argv دقیقاً [python, file_path]."""
    if not file_path or _bot_marker(pid) is not None:
        return False
    cmdline = _read_proc_file(pid, "cmdline")
    if not cmdline:
        return False
    argv = [a.decode("utf-8", "surrogateescape") for a in cmdline.split(b"\0") if a]
    return len(argv) == 2 and argv[1] == str(file_path)


def _find_bot_pids(bot_id: int) -> List[int]:
    """همه‌ی پروسه‌های زنده با نشانگر همین ربات (پروسه‌ی اصلی و فرزندان/یتیم‌ها)."""
    try:
        names = os.listdir("/proc")
    except OSError:
        return []
    me = _own_pid()
    out = []
    for name in names:
        if name.isdigit():
            pid = int(name)
            if pid != me and _bot_marker(pid) == bot_id and _pid_alive(pid):
                out.append(pid)
    return out


def _pid_belongs_to_bot(pid, bot_id: int, file_path=None) -> bool:
    if not pid or int(pid) <= 1 or int(pid) == _own_pid():
        return False
    proc = bot_processes.get(bot_id)
    if proc is not None and proc.pid == pid and proc.poll() is None:
        return True
    if not _pid_alive(pid):
        return False
    return _bot_marker(pid) == bot_id or _is_legacy_bot_process(pid, file_path)


# ─── ارسال سیگنال ───
def _send_signal(pid: int, sig: int, group: bool = False) -> bool:
    """False اگر پروسه دیگر وجود ندارد یا سیگنال ارسال نشد."""
    try:
        if group:
            os.killpg(pid, sig)
        else:
            os.kill(pid, sig)
        return True
    except ProcessLookupError:
        return False
    except (AttributeError, OSError) as e:
        log.warning(f"ارسال سیگنال {sig} به pid={pid} ناموفق: {type(e).__name__}")
        return False


def _own_pid() -> int:
    try:  # محیط‌های محدود (sandbox) ممکن است getpid را مسدود کنند
        return os.getpid()
    except OSError:
        return -1


def _is_own_group_leader(pid: int) -> bool:
    """ربات با start_new_session رهبر گروه خودش است؛ هرگز گروه خود کدبات signal نمی‌شود."""
    try:
        return os.getpgid(pid) == pid and pid != os.getpgid(0)
    except (AttributeError, OSError):
        return False


def _stop_popen(proc) -> None:
    """SIGTERM به کل گروه پروسه‌ی ربات، سپس SIGKILL. گروه فقط تا وقتی رهبرش reap نشده signal می‌شود
    (شماره‌ی گروه تا آن زمان قابل استفاده‌ی مجدد نیست)."""
    if proc.poll() is not None:
        return
    group = _is_own_group_leader(proc.pid)
    if not _send_signal(proc.pid, signal.SIGTERM, group):
        proc.terminate()
    try:
        proc.wait(timeout=TERMINATE_GRACE_SECONDS)
        return
    except subprocess.TimeoutExpired:
        pass
    if not _send_signal(proc.pid, signal.SIGKILL, group):
        proc.kill()
    try:
        proc.wait(timeout=TERMINATE_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        log.error(f"پروسه‌ی pid={proc.pid} پس از SIGKILL هم متوقف نشد.")


def _kill_verified_pids(pids) -> None:
    pids = [p for p in pids if _send_signal(p, signal.SIGTERM)]
    end = time.monotonic() + TERMINATE_GRACE_SECONDS
    while pids and time.monotonic() < end:
        time.sleep(0.1)
        pids = [p for p in pids if _pid_alive(p)]
    for p in pids:
        _send_signal(p, signal.SIGKILL)


def _clear_pid(bot_id: int) -> None:
    try:
        with get_db() as conn:
            conn.execute("UPDATE deployed_bots SET pid=NULL WHERE id=?", (bot_id,))
    except Exception as e:
        log.warning(f"پاک کردن pid ربات {bot_id} ناموفق: {type(e).__name__}")


def _terminate_bot_process(bot_id: int, bot_row: Optional[Dict] = None) -> bool:
    """توقف همه‌ی پروسه‌های یک ربات، چه در همین اجرای کدبات استارت شده باشند (Popen درون‌حافظه‌ای)
    چه یتیم از اجرای قبلی. pid ستون deployed_bots هرگز کورکورانه kill نمی‌شود: فقط پروسه‌هایی که
    نشانگر KODBOT_BOT_ID همین ربات را دارند (یا پروسه‌ی قدیمی با argv دقیقاً همین file_path) متوقف
    می‌شوند. در پایان pid در دیتابیس NULL می‌شود. bot_row (اختیاری) ستون‌های pid/file_path را می‌دهد."""
    proc = bot_processes.pop(bot_id, None)
    if proc is not None:
        try:
            _stop_popen(proc)
        except Exception as e:
            log.warning(f"توقف پروسه‌ی ربات {bot_id} ناموفق: {type(e).__name__}: {e}")

    if bot_row is None:
        try:
            with get_db() as conn:
                bot_row = conn.execute("SELECT pid, file_path FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()
        except Exception as e:
            log.warning(f"خواندن pid ربات {bot_id} ناموفق: {type(e).__name__}")
    db_pid = _row_get(bot_row, "pid")

    victims = set(_find_bot_pids(bot_id))
    if (db_pid and db_pid not in victims and (proc is None or db_pid != proc.pid)
            and db_pid > 1 and db_pid != _own_pid() and _pid_alive(db_pid)
            and _is_legacy_bot_process(db_pid, _row_get(bot_row, "file_path"))):
        victims.add(db_pid)
    victims.discard(_own_pid())
    if victims:
        _kill_verified_pids(sorted(victims))
    if db_pid:
        _clear_pid(bot_id)
    return True


# ─── شمارنده‌ی ری‌استارت ───
def _restart_allowed(bot_id: int, now: Optional[float] = None) -> bool:
    """قاعده‌ی مشترک watchdog و start_bot_process: اگر اجرای قبلی دست‌کم RESTART_COOLDOWN زنده مانده
    (یا آخرین تلاش آن‌قدر قدیمی است) شمارنده صفر می‌شود؛ فقط کرش‌های پیاپی در این بازه شمرده می‌شوند."""
    now = time.time() if now is None else now
    last = bot_last_restart.get(bot_id, 0)
    if last and now - last >= RESTART_COOLDOWN:
        bot_restart_count[bot_id] = 0
    return bot_restart_count.get(bot_id, 0) < MAX_RESTART_ATTEMPTS


# ─── ایزوله‌سازی اختیاری با uid اختصاصی ───
def _parse_id(name: str) -> Optional[int]:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return None
    if not raw.isdigit():
        raise _SandboxConfigError(f"{name} عدد صحیح نیست")
    return int(raw)


def _sandbox_identity(bot_id: int) -> Optional[Tuple[int, int, bool]]:
    """(uid, gid, per_bot) برای اجرای ربات، یا None وقتی پیکربندی نشده (رفتار قبلی: همان کاربر کدبات).
    KODBOT_BOT_UID_BASE: هر ربات uid/gid = BASE + bot_id (ایزوله از کدبات و از ربات‌های دیگر).
    KODBOT_BOT_UID[/KODBOT_BOT_GID]: یک uid مشترک برای همه‌ی ربات‌ها (فقط ایزوله از کدبات)."""
    base = _parse_id("KODBOT_BOT_UID_BASE")
    uid = _parse_id("KODBOT_BOT_UID")
    gid = _parse_id("KODBOT_BOT_GID")
    if base is None and uid is None:
        return None
    try:
        is_root = os.geteuid() == 0
    except AttributeError:  # ویندوز
        is_root = False
    if not is_root:
        raise _SandboxConfigError("برای اجرای ربات با uid اختصاصی، کدبات باید root باشد")
    if base is not None:
        if base < SANDBOX_MIN_UID or base + bot_id >= 2 ** 31:
            raise _SandboxConfigError("KODBOT_BOT_UID_BASE خارج از بازه‌ی مجاز است")
        return base + bot_id, base + bot_id, True
    gid = uid if gid is None else gid
    if uid < SANDBOX_MIN_UID or gid < SANDBOX_MIN_UID:
        raise _SandboxConfigError("KODBOT_BOT_UID/GID باید غیرسیستمی (>= 1000) باشد")
    return uid, gid, False


def _harden_storage(sandboxed: bool) -> None:
    """مجوزهای محدود روی دیتابیس و پوشه‌های داخلی کدبات (یک بار در هر پروسه). با uid اختصاصی ربات،
    DATA_DIR فقط قابل عبور (0711) است، kodbot.db و بکاپ/لاگ/staging برای ربات‌ها غیرقابل‌خواندن‌اند
    و MEDIA_DIR فقط قابل نوشتن (sticky، 1733) می‌ماند تا قرارداد register_media_file کار کند."""
    with _storage_guard:
        if sandboxed in _storage_hardened:
            return
        _storage_hardened.add(sandboxed)
    targets = [(paths.DATA_DIR, 0o711, True), (paths.BOTS_DIR, 0o711, True)]
    targets += [(d, 0o700, True) for d in (paths.LOGS_DIR, paths.BACKUPS_DIR, paths.STAGING_DIR,
                                            paths.PENDING_UPDATES_DIR, paths.TMP_EXPORT_DIR)]
    targets += [(Path(paths.DB_PATH + sfx), 0o600, False) for sfx in ("", "-wal", "-shm", "-journal")]
    if sandboxed:
        targets.append((paths.MEDIA_DIR, 0o1733, True))
    for p, mode, is_dir in targets:
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if (stat.S_ISDIR(st.st_mode) if is_dir else stat.S_ISREG(st.st_mode)) and stat.S_IMODE(st.st_mode) != mode:
            try:
                os.chmod(p, mode)
            except OSError as e:
                log.warning(f"تنظیم مجوز {oct(mode)} روی {p} ناموفق: {type(e).__name__}")


def _prepare_sandbox_dir(bot_dir: Path, uid: int, gid: int) -> None:
    """مالکیت پوشه‌ی ربات به uid ربات (تا دیتابیس خودش را بنویسد). symlink دنبال/تغییر نمی‌شود و فایل
    دارای hardlink (ممکن است به فایل کدبات اشاره کند) واگذار نمی‌شود."""
    bot_dir = Path(bot_dir)
    if not _is_within(bot_dir, paths.BOTS_DIR) or bot_dir.resolve() == paths.BOTS_DIR.resolve():
        raise _SandboxConfigError("پوشه‌ی ربات خارج از BOTS_DIR است")
    if stat.S_ISLNK(os.lstat(bot_dir).st_mode):
        raise _SandboxConfigError("پوشه‌ی ربات symlink است")
    for root, dirs, files in os.walk(bot_dir, followlinks=False):
        for name in dirs + files:
            p = os.path.join(root, name)
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                continue
            if not stat.S_ISDIR(st.st_mode) and st.st_nlink > 1:
                log.warning(f"فایل دارای hardlink در پوشه‌ی ربات واگذار نشد: {name}")
                continue
            if st.st_uid != uid or st.st_gid != gid:
                os.chown(p, uid, gid, follow_symlinks=False)
    os.chown(bot_dir, uid, gid, follow_symlinks=False)
    os.chmod(bot_dir, 0o700)


def _make_limits_preexec(max_mem_mb, limit_nproc: bool = True):
    """تابع preexec فقط setrlimit با مقادیر از پیش محاسبه‌شده (بدون لاگ/قفل پس از fork)."""
    if resource is None:
        return None, None
    limits = []
    mem_bytes = None
    if max_mem_mb and max_mem_mb > 0:
        mem_bytes = int(max_mem_mb * 1.5) * MB  # RLIMIT_AS حافظه‌ی مجازی است؛ حاشیه برای کتابخانه‌ها
        limits.append((resource.RLIMIT_AS, (mem_bytes, mem_bytes)))
    limits.append((resource.RLIMIT_CPU, (BOT_CPU_SECONDS, BOT_CPU_SECONDS)))
    if limit_nproc:
        limits.append((resource.RLIMIT_NPROC, (BOT_MAX_PROCS, BOT_MAX_PROCS)))
    limits.append((resource.RLIMIT_FSIZE, (BOT_MAX_FILE_BYTES, BOT_MAX_FILE_BYTES)))
    setrlimit = resource.setrlimit

    def _apply_resource_limits():
        for which, value in limits:
            try:
                setrlimit(which, value)
            except (ValueError, OSError):
                pass  # در والد با prlimit گزارش می‌شود
    return _apply_resource_limits, mem_bytes


def _report_limits(bot_id: int, pid: int, mem_bytes) -> None:
    if resource is None or not mem_bytes or not hasattr(resource, "prlimit"):
        return
    try:
        soft, _hard = resource.prlimit(pid, resource.RLIMIT_AS)
    except (OSError, ValueError):
        return
    if soft != mem_bytes:
        log.warning(f"محدودیت حافظه‌ی ربات {bot_id} اعمال نشد (RLIMIT_AS={soft}).")


def _spawn_lock(bot_id: int) -> threading.RLock:
    with _spawn_locks_guard:
        return _spawn_locks.setdefault(bot_id, threading.RLock())


def _notify(user_id: int, text: str, background: bool) -> None:
    # اعلان watchdog در پس‌زمینه تا قطعی بله قفل ربات را نگه ندارد
    if background:
        _run_async(send_message, user_id, text)
    else:
        send_message(user_id, text)


def start_bot_process(bot_id: int, file_path: str, bot_name: str, user_id: int, is_auto_restart: bool = False) -> Optional[str]:
    """اجرای پروسه‌ی ربات؛ هر نمونه‌ی قبلی همان ربات اول متوقف می‌شود (هرگز دو پروسه برای یک ربات).
    خروجی: مسیر فایل لاگ، یا None در صورت شکست (در این حالت هیچ پروسه‌ای از این فراخوانی زنده نمی‌ماند).
    is_auto_restart=True یعنی فراخوانی watchdog (شمارنده‌ی کرش افزایش می‌یابد)."""
    with _spawn_lock(bot_id):
        return _start_bot_process_locked(bot_id, file_path, bot_name, user_id, is_auto_restart)


def _start_bot_process_locked(bot_id, file_path, bot_name, user_id, is_auto_restart) -> Optional[str]:
    now = time.time()
    safe_name = md_escape(bot_name)
    if not _restart_allowed(bot_id, now):
        log.warning(f"ربات {bot_id} به حداکثر تلاش‌های راه‌اندازی مجدد رسید. در انتظار {RESTART_COOLDOWN}ث...")
        return None

    # فایل ناموجود با تلاش مجدد درست نمی‌شود؛ وضعیت error تا watchdog دائماً تکرار نکند.
    if not file_path or not os.path.exists(file_path):
        log.error(f"فایل ربات {bot_id} یافت نشد — راه‌اندازی متوقف شد.")
        _terminate_bot_process(bot_id)
        with get_db() as conn:
            conn.execute("UPDATE deployed_bots SET status='error', pid=NULL WHERE id=?", (bot_id,))
        _notify(user_id, f"❌ فایل ربات *{safe_name}* پیدا نشد.\n"
                         f"مسیر ذخیره‌شده معتبر نیست؛ لطفاً ربات را دوباره استقرار دهید.", is_auto_restart)
        return None

    proc = None
    try:
        _terminate_bot_process(bot_id)
        identity = _sandbox_identity(bot_id)
        _harden_storage(identity is not None)
        bot_dir = Path(file_path).parent
        env = build_bot_env(bot_id)
        env[BOT_ID_ENV] = str(bot_id)
        popen_kw = {}
        per_bot_uid = True
        if identity is not None:
            uid, gid, per_bot_uid = identity
            _prepare_sandbox_dir(bot_dir, uid, gid)
            env["HOME"] = str(bot_dir)
            popen_kw.update(user=uid, group=gid, extra_groups=[])
        # سقف حافظه = پلن مؤثر (با انقضا) + حافظه‌ی خریداری‌شده (extra_memory_mb).
        # RLIMIT_NPROC به ازای uid است؛ با uid مشترک بین همه‌ی ربات‌ها اعمال نمی‌شود.
        preexec, mem_bytes = _make_limits_preexec(
            get_effective_limits(user_id)["max_memory_mb"], limit_nproc=per_bot_uid)

        log_file = prepare_bot_log_file(bot_id)
        # append (O_APPEND): خروجی اجرای قبلی حفظ می‌شود و copy-truncate در watchdog امن است.
        with open_nofollow(log_file, "ab") as lf:  # نسخه‌ی والد پس از Popen بسته می‌شود؛ فرزند fd خودش را دارد
            lf.write(f"\n===== KodBot: شروع اجرا {datetime.now().isoformat(timespec='seconds')} =====\n".encode("utf-8"))
            lf.flush()
            offset = lf.tell()
            proc = subprocess.Popen(
                [sys.executable, file_path],
                stdin=subprocess.DEVNULL,
                stdout=lf,
                stderr=lf,
                cwd=str(bot_dir),
                env=env,
                start_new_session=True,
                umask=BOT_UMASK,
                preexec_fn=preexec,
                **popen_kw,
            )
        bot_processes[bot_id] = proc
        bot_log_offsets[bot_id] = offset
        bot_restart_count[bot_id] = bot_restart_count.get(bot_id, 0) + 1 if is_auto_restart else 0
        bot_last_restart[bot_id] = now
        with get_db() as conn:
            conn.execute(
                "UPDATE deployed_bots SET pid=?, log_file=?, last_started=? WHERE id=?",
                (proc.pid, str(log_file), datetime.now().isoformat(), bot_id)
            )
    except Exception as e:
        # شمارنده حتی برای خطای غیرمنتظره بالا می‌رود تا خطای دائمی حلقه‌ی بی‌پایان watchdog نسازد.
        bot_restart_count[bot_id] = bot_restart_count.get(bot_id, 0) + 1
        bot_last_restart[bot_id] = time.time()
        log.error(f"خطا در راه‌اندازی ربات {bot_id}: {type(e).__name__}: {e}")
        if proc is not None:
            if bot_processes.get(bot_id) is proc:
                bot_processes.pop(bot_id, None)
            try:
                _stop_popen(proc)
            except Exception:
                pass
            _clear_pid(bot_id)
        reason = "پیکربندی ایزوله‌سازی سرور" if isinstance(e, _SandboxConfigError) else type(e).__name__
        _notify(user_id, f"❌ خطا در راه‌اندازی ربات *{safe_name}* ({reason}).", is_auto_restart)
        return None

    _report_limits(bot_id, proc.pid, mem_bytes)
    if is_auto_restart:
        _notify(user_id, f"🔄 ربات *{safe_name}* به‌طور خودکار راه‌اندازی شد مجدد.\n"
                         f"تلاش #{bot_restart_count[bot_id]} از {MAX_RESTART_ATTEMPTS}\nPID: `{proc.pid}`", True)
    else:
        _notify(user_id, f"✅ ربات *{safe_name}* راه‌اندازی شد.\nPID: `{proc.pid}`", False)
    return str(log_file)


def _cpu_percent(pid: int) -> float:
    """میانگین مصرف CPU از شروع پروسه (utime+stime / عمر پروسه)."""
    data = _read_proc_file(pid, "stat")
    try:
        with open("/proc/uptime", "rb") as f:
            uptime = float(f.read().split()[0])
        fields = data.rsplit(b")", 1)[1].split()
        hz = os.sysconf("SC_CLK_TCK")
        cpu_seconds = (int(fields[11]) + int(fields[12])) / hz
        elapsed = uptime - int(fields[19]) / hz
        return round(100.0 * cpu_seconds / elapsed, 1) if elapsed > 0 else 0.0
    except (OSError, ValueError, IndexError, AttributeError, TypeError):
        return 0.0


def get_bot_resources(bot_id: int) -> dict:
    """منابع پروسه‌ی ربات: {cpu (میانگین % از شروع), memory (MB, RSS), status}.
    pid دیتابیس فقط وقتی معتبر است که هویتش تأیید شود (pid کهنه پروسه‌ی دیگری را «فعال» نشان ندهد)."""
    try:
        with get_db() as conn:
            bot = conn.execute("SELECT pid, file_path FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()
        if not bot or not bot["pid"] or not _pid_belongs_to_bot(bot["pid"], bot_id, bot["file_path"]):
            return {"cpu": 0, "memory": 0, "status": "متوقف"}
        pid = bot["pid"]
        status = _read_proc_file(pid, "status")
        if status:
            for line in status.decode("utf-8", "ignore").splitlines():
                if line.startswith("VmRSS"):
                    memory_mb = int(line.split()[1]) / 1024
                    return {"cpu": _cpu_percent(pid), "memory": memory_mb, "status": "فعال"}
        return {"cpu": 0, "memory": 0, "status": "خطا"}
    except Exception as e:
        log.error(f"خطا در دریافت منابع ربات: {type(e).__name__}: {e}")
        return {"cpu": 0, "memory": 0, "status": "خطا"}
