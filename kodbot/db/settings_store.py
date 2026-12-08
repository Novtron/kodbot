"""
خواندن/نوشتن تنظیمات key-value در جدول admin_settings و اعمال تنظیمات ذخیره‌شده‌ی
پنل مدیریت روی kodbot.config.settings در استارت.
"""

import json
import sqlite3

from kodbot.config import settings
from kodbot.core.logger import log, register_secret
from kodbot.db.connection import get_db


class SettingsReadError(Exception):
    """خواندن تنظیمات به‌خاطر خطای دیتابیس (نه نبودِ کلید) ممکن نشد."""


def _is_missing_table(e: Exception) -> bool:
    return isinstance(e, sqlite3.OperationalError) and "no such table" in str(e)


def get_setting_strict(key: str, default=None):
    """مقدار کلید، یا default اگر کلید (یا جدول) وجود ندارد.
    خطای دیتابیس (مثلاً database is locked) با SettingsReadError گزارش می‌شود و هرگز به default تبدیل نمی‌شود.
    برای کلیدهای حساس (مثل payment_token) از همین تابع استفاده کنید."""
    try:
        with get_db() as conn:
            row = conn.execute("SELECT value FROM admin_settings WHERE key=?", (key,)).fetchone()
    except Exception as e:
        if _is_missing_table(e):
            return default
        log.error(f"خواندن تنظیم {key!r} ناموفق: {type(e).__name__}: {e}")
        raise SettingsReadError(key) from e
    return row["value"] if row else default


def get_setting(key: str, default=None):
    """مثل get_setting_strict ولی در خطای دیتابیس (پس از ثبت log.error) default برمی‌گرداند؛
    فقط برای تنظیمات غیرحساس (متن‌ها، کانال، قیمت نمایشی)."""
    try:
        return get_setting_strict(key, default)
    except SettingsReadError:
        return default


def set_setting(key: str, value: str):
    with get_db() as conn:
        # init_db این جدول را می‌سازد؛ این DDL فقط برای ابزارهایی است که پیش از init_db می‌نویسند.
        conn.execute(
            "CREATE TABLE IF NOT EXISTS admin_settings (key TEXT PRIMARY KEY, value TEXT)"
        )
        conn.execute(
            "INSERT INTO admin_settings (key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value)
        )


def _json_get_setting(key: str, default):
    raw = get_setting(key, None)
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        log.warning(f"مقدار JSON تنظیم {key!r} نامعتبر است؛ مقدار پیش‌فرض استفاده شد.")
        return default


def _json_set_setting(key: str, value):
    set_setting(key, json.dumps(value, ensure_ascii=False))


def get_payment_token() -> str:
    """توکن مؤثر درگاه: مقدار پنل مدیریت (payment_token) ← env PAYMENT_TOKEN ← توکن تستی داخلی.
    در خطای دیتابیس SettingsReadError می‌دهد (هرگز بی‌صدا به توکن env/تستی برنمی‌گردد)."""
    saved = get_setting_strict("payment_token", None)
    token = (saved or "").strip() or settings.PAYMENT_TOKEN
    if token != settings.DEFAULT_TEST_PAYMENT_TOKEN:
        register_secret(token)
    return token


def is_test_payment_token(token) -> bool:
    return (token or "").strip() == settings.DEFAULT_TEST_PAYMENT_TOKEN or (token or "").startswith("WALLET-TEST-")


def _normalize_channel(value):
    ch = str(value or "").strip()
    if not ch:
        return None
    ch = "@" + ch.lstrip("@")
    return ch if len(ch) > 1 and " " not in ch else None


def load_runtime_settings() -> dict:
    """اعمال مقادیر ذخیره‌شده‌ی پنل (channel_username، invite_base، required_invites) روی settings.
    باید در استارت بعد از init_db و پیش از پردازش آپدیت‌ها صدا زده شود. مقادیر نامعتبر با هشدار
    نادیده گرفته می‌شوند و مقدار کد می‌ماند. خروجی: کلیدهای اعمال‌شده."""
    applied = {}
    raw_channel = get_setting("channel_username", None)
    channel = _normalize_channel(raw_channel)
    if channel:
        settings.CHANNEL_USERNAME = channel
        applied["channel_username"] = channel
    elif raw_channel:
        log.warning("channel_username ذخیره‌شده نامعتبر است؛ مقدار پیش‌فرض ماند.")

    invite_base = (get_setting("invite_base", None) or "").strip()
    if invite_base:
        if invite_base.startswith(("https://", "http://")):
            settings.INVITE_BASE = invite_base
            applied["invite_base"] = invite_base
        else:
            log.warning("invite_base ذخیره‌شده با http(s):// شروع نمی‌شود؛ مقدار پیش‌فرض ماند.")

    raw_invites = get_setting("required_invites", None)
    if raw_invites is not None:
        raw_invites = str(raw_invites).strip()
        if raw_invites.isdigit():
            settings.REQUIRED_INVITES = int(raw_invites)
            applied["required_invites"] = settings.REQUIRED_INVITES
        else:
            log.warning(f"required_invites ذخیره‌شده عدد نیست ({raw_invites[:20]!r})؛ مقدار پیش‌فرض ماند.")
    if applied:
        log.info(f"تنظیمات ذخیره‌شده‌ی پنل اعمال شد: {sorted(applied)}")
    return applied
