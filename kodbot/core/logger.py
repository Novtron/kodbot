"""
پیکربندی logging و logger مشترک کل برنامه (`log`).
basicConfig مثل قبل در زمان import اجرا می‌شود.

امنیت: فیلتر redaction روی logger «KodBot» و همه‌ی handlerهای root نصب می‌شود تا توکن ربات
(و هر راز ثبت‌شده با register_secret) و شکل URL «/bot<TOKEN>/» در هیچ لاگی، حتی traceback
استثناهای requests، دیده نشود.
"""

import logging
import re
import threading


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
log = logging.getLogger("KodBot")

REDACTED = "***"
# رازهای کوتاه‌تر از این طول ثبت نمی‌شوند تا مقادیر آزمایشی مثل "T" کل لاگ را خراب نکنند.
_MIN_SECRET_LEN = 8
# شکل URL توکن‌دار Bot API بله، حتی اگر توکن ثبت نشده باشد.
_BOT_URL_RE = re.compile(r"(tapi\.bale\.ai/(?:file/)?bot)[^/\s'\"]+")

# رجیستری روی خود logger نگه‌داری می‌شود تا اگر ماژول دوباره بارگذاری شد (تست‌ها)، فیلترِ
# قبلاً نصب‌شده و ماژول جدید یک مجموعه‌ی مشترک را ببینند.
_secrets = getattr(log, "_kodbot_secrets", None)
if _secrets is None:
    _secrets = set()
    log._kodbot_secrets = _secrets
_secrets_lock = getattr(log, "_kodbot_secrets_lock", None)
if _secrets_lock is None:
    _secrets_lock = threading.Lock()
    log._kodbot_secrets_lock = _secrets_lock


def register_secret(value) -> None:
    """ثبت یک راز (توکن ربات، توکن پرداخت) برای حذف از همه‌ی لاگ‌ها."""
    if not value:
        return
    value = str(value)
    if len(value) < _MIN_SECRET_LEN:
        return
    with _secrets_lock:
        _secrets.add(value)


def redact(text) -> str:
    """نسخه‌ی بدون راز یک متن (برای لاگ یا پیام خطا)."""
    if text is None:
        return text
    s = str(text)
    with _secrets_lock:
        secrets = sorted(_secrets, key=len, reverse=True)
    for sec in secrets:
        if sec in s:
            s = s.replace(sec, REDACTED)
    return _BOT_URL_RE.sub(r"\1" + REDACTED, s)


class SecretRedactingFilter(logging.Filter):
    """پیام، آرگومان‌ها و traceback رکورد لاگ را پیش از قالب‌بندی پاک‌سازی می‌کند."""

    _kodbot_redactor = True

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            clean = redact(msg)
            if clean != msg:
                record.msg = clean
                record.args = ()
            if record.exc_info and not record.exc_text:
                record.exc_text = logging.Formatter().formatException(record.exc_info)
            if record.exc_text:
                record.exc_text = redact(record.exc_text)
            if record.stack_info:
                record.stack_info = redact(record.stack_info)
        except Exception:
            # فیلتر لاگ هرگز نباید خود لاگ‌کردن را از کار بیندازد.
            pass
        return True


def _install_filter(target) -> None:
    if not any(getattr(f, "_kodbot_redactor", False) for f in target.filters):
        target.addFilter(SecretRedactingFilter())


def install_redaction() -> None:
    """نصب فیلتر روی logger «KodBot» و handlerهای فعلی root (idempotent)."""
    _install_filter(log)
    for h in logging.getLogger().handlers:
        _install_filter(h)


install_redaction()
