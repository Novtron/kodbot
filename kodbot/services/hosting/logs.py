"""
لاگ ربات‌ها: فایل لاگ (append + چرخش)، ساخت HTML، ارسال و خواندن انتهای لاگ.
"""

import html
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from kodbot.bale.client import send_document
from kodbot.config.paths import LOGS_DIR
from kodbot.core.logger import log
from kodbot.core.runtime import bot_log_offsets
from kodbot.services.hosting.project import open_nofollow, write_file_atomic
from kodbot.utils.jalali import format_persian_datetime


MB = 1024 * 1024
LOG_ROTATE_BYTES = 10 * MB   # هنگام (ری)استارت، لاگ بزرگ‌تر از این به bot_<id>.log.1 منتقل می‌شود
LOG_MAX_BYTES = 20 * MB      # سقف لاگ زنده (watchdog)؛ زیر RLIMIT_FSIZE=200MB تا نوشتن ربات خطا ندهد
LOG_TAIL_BYTES = 64 * 1024   # برای نمایش فقط انتهای فایل خوانده می‌شود، نه کل آن

STREAM_CHECK_INTERVAL = 5
STREAM_IDLE_CYCLES = 12      # 12 × 5s = 60s بدون لاگ جدید → پایان
STREAM_MAX_SECONDS = 180     # سقف کل مدت ارسال لاگ زنده
STREAM_MAX_SENDS = 10        # سقف تعداد سند ارسالی در یک stream (شامل سند اولیه)
STREAM_MAX_LINES = 200

_active_streams: set = set()
_streams_guard = threading.Lock()


def bot_log_path(bot_id: int) -> Path:
    return LOGS_DIR / f"bot_{bot_id}.log"


def previous_bot_log_path(bot_id: int) -> Path:
    return LOGS_DIR / f"bot_{bot_id}.log.1"


def _line_level(line: str) -> str:
    low = line.lower()
    if any(k in low for k in ("error", "exception", "traceback")):
        return "ERROR"
    if "warn" in low:
        return "WARNING"
    return "INFO"


def _read_tail_bytes(path, max_bytes: int = LOG_TAIL_BYTES) -> bytes:
    """حداکثر max_bytes انتهای فایل (بدون دنبال کردن symlink)؛ خط ناقص ابتدای برش حذف می‌شود."""
    with open_nofollow(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        start = max(0, size - max_bytes)
        f.seek(start)
        data = f.read(max_bytes)
    if start > 0:
        nl = data.find(b"\n")
        data = data[nl + 1:] if nl != -1 else b""
    return data


def prepare_bot_log_file(bot_id: int) -> Path:
    """پیش از اجرای ربات: لاگ بزرگ‌تر از LOG_ROTATE_BYTES به .log.1 منتقل می‌شود؛ خروجی اجرای قبلی
    (مثلاً traceback کرش) در غیر این صورت در همان فایل می‌ماند چون لاگ append باز می‌شود."""
    path = bot_log_path(bot_id)
    try:
        if path.is_symlink():
            path.unlink()
        elif path.is_file() and path.stat().st_size > LOG_ROTATE_BYTES:
            os.replace(path, previous_bot_log_path(bot_id))
    except OSError as e:
        log.warning(f"چرخش لاگ ربات {bot_id} ناموفق: {type(e).__name__}")
    return path


def enforce_bot_log_size(bot_id: int, max_bytes: int = LOG_MAX_BYTES) -> bool:
    """copy-truncate لاگ زنده‌ی بزرگ‌تر از max_bytes: انتها به .log.1 و فایل اصلی خالی می‌شود.
    امن است چون فرزند با O_APPEND می‌نویسد. True اگر بریده شد."""
    path = bot_log_path(bot_id)
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size <= max_bytes:
            return False
        write_file_atomic(previous_bot_log_path(bot_id), _read_tail_bytes(path, LOG_ROTATE_BYTES))
        with open_nofollow(path, "r+b") as f:
            f.truncate(0)
        bot_log_offsets[bot_id] = 0
        log.info(f"لاگ ربات {bot_id} از {max_bytes // MB}MB بیشتر شد و چرخانده شد.")
        return True
    except OSError as e:
        log.warning(f"کوتاه‌سازی لاگ ربات {bot_id} ناموفق: {type(e).__name__}")
        return False


def generate_html_log(bot_name: str, log_lines: list) -> str:
    colors = {"INFO": "#00ff88", "ERROR": "#ff4444", "WARNING": "#ffbb00", "SUCCESS": "#00ccff"}
    lines_html = ""
    for line in log_lines:
        level = line.get("level", "INFO")
        lines_html += (
            f'<tr><td class="ts">{html.escape(str(line.get("ts", "")))}</td>'
            f'<td class="level" style="color:{colors.get(level, "#ffffff")}">{html.escape(str(level))}</td>'
            f'<td class="msg">{html.escape(str(line.get("msg", "")))}</td></tr>\n'
        )
    name = html.escape(str(bot_name))

    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>لاگ ربات {name}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: #0d1117; color: #c9d1d9; font-family: 'Courier New', monospace; padding: 20px; }}
  .header {{ background: linear-gradient(135deg, #1f6feb, #388bfd); padding: 20px; border-radius: 12px; margin-bottom: 20px; text-align: center; }}
  .header h1 {{ font-size: 24px; color: white; }}
  .header p {{ color: rgba(255,255,255,0.8); font-size: 14px; margin-top: 5px; }}
  .stats {{ display: flex; gap: 10px; margin-bottom: 20px; flex-wrap: wrap; }}
  .stat-card {{ background: #161b22; border: 1px solid #30363d; border-radius: 8px; padding: 12px 20px; flex: 1; min-width: 120px; text-align: center; }}
  .stat-card .num {{ font-size: 24px; font-weight: bold; color: #58a6ff; }}
  .stat-card .label {{ font-size: 12px; color: #8b949e; }}
  table {{ width: 100%; border-collapse: collapse; background: #161b22; border-radius: 12px; overflow: hidden; }}
  thead {{ background: #21262d; }}
  th {{ padding: 12px 16px; text-align: right; color: #8b949e; font-size: 13px; border-bottom: 1px solid #30363d; }}
  td {{ padding: 10px 16px; border-bottom: 1px solid #21262d; font-size: 13px; }}
  .ts {{ color: #8b949e; white-space: nowrap; }}
  .level {{ font-weight: bold; }}
  .msg {{ word-break: break-all; }}
  tr:hover {{ background: #1c2128; }}
  .footer {{ text-align: center; margin-top: 20px; color: #8b949e; font-size: 12px; }}
</style>
</head>
<body>
<div class="header">
  <h1>🤖 {name}</h1>
  <p>آخرین بروزرسانی: {format_persian_datetime(datetime.now())}</p>
</div>
<div class="stats">
  <div class="stat-card"><div class="num">{len(log_lines)}</div><div class="label">تعداد لاگ</div></div>
  <div class="stat-card"><div class="num">{sum(1 for l in log_lines if l.get('level')=='ERROR')}</div><div class="label">خطا</div></div>
  <div class="stat-card"><div class="num">{sum(1 for l in log_lines if l.get('level')=='WARNING')}</div><div class="label">هشدار</div></div>
</div>
<table>
<thead><tr><th>زمان</th><th>سطح</th><th>پیام</th></tr></thead>
<tbody>
{lines_html}
</tbody>
</table>
<div class="footer">Poro Bot Logger &copy; {datetime.now().year}</div>
</body>
</html>"""


def _render_html_log_from_file(bot_name: str, log_file_path: str) -> str:
    lines = []
    if log_file_path and os.path.exists(log_file_path):
        try:
            text = _read_tail_bytes(log_file_path).decode("utf-8", errors="ignore")
            ts = datetime.now().strftime("%H:%M:%S")
            for ln in text.splitlines()[-250:]:
                if ln.strip():
                    lines.append({"ts": ts, "msg": ln, "level": _line_level(ln)})
        except OSError:
            pass
    if not lines:
        lines = [{"ts": datetime.now().strftime("%H:%M:%S"), "msg": "هنوز لاگی ثبت نشده است.", "level": "INFO"}]
    return generate_html_log(bot_name, lines)


def _send_bot_log_html(chat_id: int, bot_name: str, log_file_path: str, caption: str):
    html_path = LOGS_DIR / f"render_{secrets.token_hex(8)}.html"
    try:
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(_render_html_log_from_file(bot_name, log_file_path))
        return send_document(chat_id, str(html_path), caption)
    finally:
        try:
            html_path.unlink(missing_ok=True)
        except OSError:
            pass


def stream_logs(bot_id: int, user_id: int, bot_name: str):
    """ارسال لاگ زنده‌ی ربات به صاحبش پس از استقرار/آپدیت (فقط وقتی لاگ جدید هست).
    محدود است: یک stream هم‌زمان برای هر ربات، حداکثر STREAM_MAX_SECONDS و STREAM_MAX_SENDS سند،
    و پایان زودتر پس از ۶۰ ثانیه بدون لاگ جدید؛ بعد از آن کاربر از «📋 مشاهده لاگ» استفاده می‌کند."""
    with _streams_guard:
        if bot_id in _active_streams:
            return
        _active_streams.add(bot_id)
    try:
        _stream_logs(bot_id, user_id, bot_name)
    except Exception as e:
        log.error(f"خطا در stream_logs ربات {bot_id}: {type(e).__name__}: {e}")
    finally:
        with _streams_guard:
            _active_streams.discard(bot_id)


def _stream_logs(bot_id: int, user_id: int, bot_name: str):
    time.sleep(3)
    log_file = bot_log_path(bot_id)
    html_path = LOGS_DIR / f"bot_{bot_id}_log.html"
    log_lines = deque(maxlen=STREAM_MAX_LINES)
    log_lines.append({"ts": datetime.now().strftime("%H:%M:%S"),
                      "msg": f"✅ ربات {bot_name} با موفقیت راه‌اندازی شد", "level": "SUCCESS"})

    def _send(caption: str) -> dict:
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(generate_html_log(bot_name, list(log_lines)))
        return send_document(user_id, html_path, caption)

    if not _send(f"📋 لاگ اولیه ربات *{bot_name}*").get("ok"):
        return
    sends = 1
    pos = bot_log_offsets.get(bot_id, 0)
    idle = 0
    deadline = time.monotonic() + STREAM_MAX_SECONDS

    while sends < STREAM_MAX_SENDS and time.monotonic() < deadline:
        time.sleep(STREAM_CHECK_INTERVAL)
        if not log_file.exists():
            break
        size = log_file.stat().st_size
        if size < pos:  # چرخانده/کوتاه شد
            pos = 0
        if size == pos:
            idle += 1
            if idle >= STREAM_IDLE_CYCLES:
                break
            continue
        start = max(pos, size - LOG_TAIL_BYTES)
        with open_nofollow(log_file, "rb") as f:
            f.seek(start)
            chunk = f.read(size - start)
        pos = start + len(chunk)
        text = chunk.decode("utf-8", errors="ignore")
        if not text.strip():
            idle += 1
            if idle >= STREAM_IDLE_CYCLES:
                break
            continue
        idle = 0
        ts = datetime.now().strftime("%H:%M:%S")
        for line in text.splitlines():
            if line.strip():
                log_lines.append({"ts": ts, "msg": line.strip(), "level": _line_level(line)})
        _send(f"📋 بروزرسانی لاگ ربات *{bot_name}*")
        sends += 1


def read_bot_log_tail(bot_id: int, lines: int = 25, max_chars: int = 1500) -> str:
    try:
        lf = bot_log_path(bot_id)
        if not lf.exists():
            return ""
        data = _read_tail_bytes(lf).decode("utf-8", errors="ignore")
        tail = "\n".join(data.strip().splitlines()[-lines:])
        return tail[-max_chars:]
    except Exception:
        return ""
