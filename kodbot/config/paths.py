"""
مسیرهای ذخیره‌سازی روی دیسک پایدار (Volume ریلوای) و ساخت پوشه‌ها در زمان import.
"""

import os
from pathlib import Path

from kodbot.core.logger import log


_data_dir_env = os.getenv("DATA_DIR")
DATA_DIR = Path(_data_dir_env or "/app/data")
log.info(f"📁 تلاش برای استفاده از DATA_DIR: {DATA_DIR}" + ("" if _data_dir_env else " (پیش‌فرض — env var DATA_DIR تنظیم نشده)"))
try:
    DATA_DIR.mkdir(exist_ok=True, parents=True)
except PermissionError as e:
    log.error(
        f"⛔ عدم دسترسی نوشتن در {DATA_DIR} ({e}). "
        f"این معمولاً یعنی Volume پایدار سرور روی این مسیر mount نشده و داده‌های قبلی اینجا نیستند. "
        f"در حال fallback به /mnt/data/kodbot_runtime — این مسیر پایدار نیست و با هر دیپلوی ممکن است خالی شود."
    )
    DATA_DIR = Path("/mnt/data/kodbot_runtime")
    DATA_DIR.mkdir(exist_ok=True, parents=True)
DB_PATH = str(DATA_DIR / "kodbot.db")

# دیتابیس تازه یعنی احتمالاً Volume درست mount نشده؛ main() در این حالت به ادمین‌ها هشدار می‌دهد.
DB_IS_FRESH = not Path(DB_PATH).exists()
if DB_IS_FRESH:
    log.warning(
        f"⚠️ هیچ فایل دیتابیسی در {DB_PATH} پیدا نشد — یک دیتابیس خالی جدید ساخته می‌شود. "
        f"اگر انتظار بارگذاری داده‌های قبلی را داشتید، مسیر DATA_DIR و mount شدن Volume را بررسی کنید."
    )
else:
    log.info(f"✅ فایل دیتابیس موجود پیدا شد: {DB_PATH}")
BOTS_DIR = DATA_DIR / "deployed_bots"
LOGS_DIR = DATA_DIR / "bot_logs"
BOTS_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)

# staging: محل آماده‌سازی و اعتبارسنجی فایل‌های استقراری، پیش از انتقال به پوشه‌ی نهایی ربات
STAGING_DIR = DATA_DIR / "deploy_staging"

# درخواست‌های آپدیت در انتظار تأیید ادمین (نسخه‌ی جدید کد تا زمان تأیید اینجا نگه‌داری می‌شود)
PENDING_UPDATES_DIR = DATA_DIR / "deploy_pending"

# بکاپ‌های خودکار دیتابیس/کد هر ربات: BACKUPS_DIR/{bot_id}/{timestamp}/
BACKUPS_DIR = DATA_DIR / "bot_backups"

# فایل‌های موقت خروجی (دانلود دیتابیس و ...)
TMP_EXPORT_DIR = DATA_DIR / "tmp_exports"
for _d in (STAGING_DIR, PENDING_UPDATES_DIR, BACKUPS_DIR, TMP_EXPORT_DIR):
    try:
        _d.mkdir(exist_ok=True, parents=True)
    except Exception as _e:
        log.error(f"⛔ عدم امکان ساخت پوشه‌ی {_d}: {_e}")

# فایل‌های رسانه‌ی عمومی که media/server.py سرو می‌کند (قرارداد ربات‌های زیرمجموعه).
MEDIA_DIR = DATA_DIR / "media"
try:
    MEDIA_DIR.mkdir(exist_ok=True, parents=True)
except Exception as e:
    log.error(f"⛔ عدم امکان ساخت MEDIA_DIR ({MEDIA_DIR}): {e}")


def _env_hours(name: str) -> float:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return 0.0
    try:
        value = float(raw)
    except ValueError:
        log.warning(f"{name}={raw[:20]!r} نامعتبر است؛ نادیده گرفته شد.")
        return 0.0
    return value if value > 0 else 0.0


# سیاست نگه‌داری رسانه: 0 (پیش‌فرض) = هیچ فایلی خودکار حذف نمی‌شود.
MEDIA_RETENTION_HOURS = _env_hours("MEDIA_RETENTION_HOURS")
