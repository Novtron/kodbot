"""
Public Media Server داخلی (HTTP) برای در دسترس قرار دادن فایل‌های رسانه و health check.

محدودیت‌های حفاظتی: timeout سوکت برای هر اتصال، سقف اتصال‌های هم‌زمان (اضافه‌ها 503 می‌گیرند)
و ارسال فایل به‌صورت قطعه‌قطعه (بدون خواندن کل فایل در حافظه). پاک‌سازی دوره‌ای MEDIA_DIR فقط با
MEDIA_RETENTION_HOURS > 0 فعال می‌شود (پیش‌فرض خاموش؛ فایل‌های رسانه متعلق به ربات‌های کاربران‌اند).
"""

import mimetypes
import os
import random
import re
import shutil
import string
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

from kodbot.config.paths import MEDIA_DIR, MEDIA_RETENTION_HOURS
from kodbot.config.settings import MEDIA_SERVER_PORT, PUBLIC_BASE_URL
from kodbot.core.logger import log
from kodbot.utils.files import _is_within

MEDIA_SOCKET_TIMEOUT = 30          # ثانیه؛ برای هر عملیات خواندن/نوشتن سوکت (ضد slowloris)
MEDIA_MAX_CONNECTIONS = 32         # سقف thread/اتصال هم‌زمان
MEDIA_CHUNK_SIZE = 64 * 1024
MEDIA_CLEANUP_INTERVAL = 3600      # ثانیه بین دو دور پاک‌سازی (فقط وقتی retention فعال است)


def register_media_file(source_path: str, suffix: Optional[str] = None) -> Optional[str]:
    """
    قرارداد عمومی برای ربات‌های زیرمجموعه: فایل source_path را با نام تصادفی غیرقابل‌حدس در
    MEDIA_DIR کپی می‌کند و URL عمومی آن را برمی‌گرداند (پسوند از suffix یا خود فایل).
    در هر خطا None برمی‌گرداند و هرگز Exception پرتاب نمی‌کند.
    """
    try:
        src = Path(source_path)
        if not src.is_file():
            return None
        ext = suffix if suffix else src.suffix
        # امنیت: پسوند ورودی نباید جداکننده‌ی مسیر یا ".." داشته باشد
        ext = re.sub(r"[^A-Za-z0-9.]", "", ext or "")[:16].replace("..", "")
        if ext and not ext.startswith("."):
            ext = "." + ext
        random_name = f"{secrets_token()}{ext or ''}"
        dest = MEDIA_DIR / random_name
        if not _is_within(dest, MEDIA_DIR) or dest.resolve() == MEDIA_DIR.resolve():
            return None
        shutil.copyfile(str(src), str(dest))
        return build_media_public_url(random_name)
    except Exception as e:
        log.error(f"خطا در register_media_file: {type(e).__name__}: {e}")
        return None


def secrets_token(length: int = 24) -> str:
    """ساخت یک رشته‌ی تصادفی و غیرقابل حدس برای نام‌گذاری فایل رسانه."""
    alphabet = string.ascii_lowercase + string.digits
    return "".join(random.SystemRandom().choice(alphabet) for _ in range(length))


def build_media_public_url(filename: str) -> str:
    """
    URL عمومی فایل رسانه بر اساس PUBLIC_BASE_URL (مثلاً https://example.up.railway.app/media/abc.jpg)؛
    اگر PUBLIC_BASE_URL تنظیم نشده باشد مسیر نسبی /media/... برمی‌گردد.
    """
    safe_name = urllib.parse.quote(filename)
    if PUBLIC_BASE_URL:
        return f"{PUBLIC_BASE_URL}/media/{safe_name}"
    return f"/media/{safe_name}"


class _MediaRequestHandler(BaseHTTPRequestHandler):
    """
    Handler سبک HTTP برای:
      - GET /health  → 200 OK با متن ok (برای Health Check ریلوای)
      - GET /media/<filename> → سرو فایل رسانه‌ای از MEDIA_DIR

    نکات امنیتی:
      - فقط فایل‌هایی که مستقیماً داخل MEDIA_DIR هستند (بدون هیچ زیرپوشه‌ای
        یا مسیر خارج از آن) قابل دسترسی‌اند؛ هرگونه تلاش برای Path Traversal
        (مثل ../ یا مسیرهای مطلق) رد می‌شود.
      - این کلاس هیچ متد دیگری (POST/PUT/DELETE و ...) را پیاده‌سازی نمی‌کند.
    """

    server_version = "KodbotMedia/1.0"
    timeout = MEDIA_SOCKET_TIMEOUT

    def log_message(self, fmt, *args):
        # جلوگیری از شلوغ شدن لاگ اصلی کدبات با لاگ‌های هر درخواست HTTP
        pass

    def _send_plain(self, status: int, text: str, head_only: bool = False):
        try:
            body = text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if not head_only:
                self.wfile.write(body)
        except Exception:
            pass

    def _resolve_media_path(self, url_path: str) -> Optional[Path]:
        """
        نام فایل را از /media/<filename> استخراج و اعتبارسنجی می‌کند.
        هر مسیری که شامل جداکننده مسیر (/ یا \\)، ".."، بایت NUL، نام پنهان (.x) یا نام خالی باشد
        رد می‌شود تا از Path Traversal جلوگیری شود.
        """
        if not url_path.startswith("/media/"):
            return None
        raw_name = urllib.parse.unquote(url_path[len("/media/"):])
        if (not raw_name or "/" in raw_name or "\\" in raw_name or ".." in raw_name
                or "\x00" in raw_name or raw_name.startswith(".")):
            return None
        try:
            media_root = MEDIA_DIR.resolve()
            candidate = (MEDIA_DIR / raw_name).resolve()
        except (OSError, ValueError, RuntimeError):
            return None
        # اطمینان نهایی (پس از دنبال کردن symlink) که فایل مستقیماً داخل MEDIA_DIR است
        if candidate.parent != media_root:
            return None
        if not candidate.is_file():
            return None
        return candidate

    def _serve(self, head_only: bool):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/health":
            self._send_plain(200, "ok", head_only)
            return
        if not path.startswith("/media/"):
            self._send_plain(404, "not found", head_only)
            return
        file_path = self._resolve_media_path(path)
        if file_path is None:
            self._send_plain(404, "not found", head_only)
            return
        content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        try:
            f = open(file_path, "rb")
        except OSError:
            self._send_plain(404, "not found", head_only)
            return
        with f:
            size = os.fstat(f.fileno()).st_size
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(size))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if head_only:
                return
            remaining = size
            while remaining > 0:
                chunk = f.read(min(MEDIA_CHUNK_SIZE, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self):
        try:
            self._serve(head_only=False)
        except OSError:
            # قطع اتصال یا timeout سمت کلاینت؛ پاسخ دیگری ممکن نیست.
            pass
        except Exception as e:
            # هیچ خطایی در سرو یک فایل رسانه نباید کدبات اصلی را متاثر کند
            log.error(f"خطا در Media Server (do_GET): {type(e).__name__}")
            self._send_plain(500, "internal error")

    def do_HEAD(self):
        try:
            self._serve(head_only=True)
        except Exception:
            pass


class _BoundedThreadingHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer با سقف اتصال هم‌زمان؛ اتصال اضافه فوراً 503 می‌گیرد و بسته می‌شود."""

    daemon_threads = True
    block_on_close = False
    request_queue_size = 64

    def __init__(self, server_address, handler_cls, max_connections: int = MEDIA_MAX_CONNECTIONS,
                 bind_and_activate: bool = True):
        super().__init__(server_address, handler_cls, bind_and_activate)
        self._slots = threading.BoundedSemaphore(max_connections)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            try:
                request.settimeout(2)
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def cleanup_media_dir(max_age_hours: float, now: Optional[float] = None) -> int:
    """فایل‌های معمولی (نه symlink/پوشه) مستقیماً داخل MEDIA_DIR که قدیمی‌تر از max_age_hours باشند را حذف می‌کند."""
    if not max_age_hours or max_age_hours <= 0:
        return 0
    cutoff = (now if now is not None else time.time()) - max_age_hours * 3600
    removed = 0
    try:
        entries = list(os.scandir(MEDIA_DIR))
    except OSError as e:
        log.warning(f"پاک‌سازی MEDIA_DIR ممکن نشد: {type(e).__name__}")
        return 0
    for entry in entries:
        try:
            if not entry.is_file(follow_symlinks=False):
                continue
            if entry.stat(follow_symlinks=False).st_mtime < cutoff:
                os.unlink(entry.path)
                removed += 1
        except OSError:
            continue
    if removed:
        log.info(f"🧹 {removed} فایل رسانه‌ی قدیمی‌تر از {max_age_hours} ساعت از MEDIA_DIR حذف شد.")
    return removed


def _media_cleanup_loop(max_age_hours: float):
    while True:
        try:
            cleanup_media_dir(max_age_hours)
        except Exception as e:
            log.error(f"خطا در پاک‌سازی MEDIA_DIR: {type(e).__name__}")
        time.sleep(MEDIA_CLEANUP_INTERVAL)


def _run_media_server():
    """اجرای واقعی سرور؛ فقط باید داخل یک Thread جدا فراخوانی شود."""
    try:
        server = _BoundedThreadingHTTPServer(("0.0.0.0", MEDIA_SERVER_PORT), _MediaRequestHandler)
        log.info(f"🖼 Media Server روی 0.0.0.0:{MEDIA_SERVER_PORT} (مسیر: {MEDIA_DIR}) شروع شد")
        server.serve_forever()
    except Exception as e:
        # خطای Media Server هرگز نباید کدبات اصلی (get_updates، ربات‌های
        # کاربر، watchdog، scheduler) را از کار بیندازد.
        log.error(f"⛔ خطا در اجرای Media Server: {e}")


def start_media_server():
    """شروع Media Server در یک Thread پس‌زمینه (daemon) — بدون مسدود کردن اجرای اصلی."""
    try:
        threading.Thread(target=_run_media_server, daemon=True, name="media-server").start()
        if MEDIA_RETENTION_HOURS > 0:
            threading.Thread(target=_media_cleanup_loop, args=(MEDIA_RETENTION_HOURS,),
                             daemon=True, name="media-cleanup").start()
    except Exception as e:
        log.error(f"⛔ خطا در راه‌اندازی Thread مربوط به Media Server: {e}")
