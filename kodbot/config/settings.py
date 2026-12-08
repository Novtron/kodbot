"""
تنظیمات خوانده‌شده از متغیرهای محیطی و تنظیمات قابل‌تغییر در زمان اجرا.

مقادیر ADMIN_IDS، PAYMENT_TOKEN، CHANNEL_USERNAME، INVITE_BASE و REQUIRED_INVITES
در حین اجرا عوض می‌شوند؛ برای اینکه همه‌ی ماژول‌ها مقدار تازه را ببینند،
همیشه به‌صورت `settings.NAME` خوانده/نوشته می‌شوند (نه با from-import).

- BASE_ADMIN_IDS: مدیران اصلی، فقط از env و تغییرناپذیر. ADMIN_IDS فهرست مؤثر
  (پایه ∪ مدیران اضافه‌ی دیتابیس) است که فقط access.admins.sync_admin_globals آن را می‌سازد.
- مقادیر ذخیره‌شده‌ی پنل (کانال، لینک دعوت، تعداد دعوت) در استارت با
  db.settings_store.load_runtime_settings روی این ماژول اعمال می‌شوند.
"""

import os
import re

from kodbot.core.logger import log, register_secret


def _parse_admin_ids(raw) -> tuple:
    """شناسه‌های عددی مثبت جداشده با کاما/فاصله/نقطه‌ویرگول؛ مقادیر نامعتبر با هشدار نادیده گرفته می‌شوند."""
    ids = []
    for part in re.split(r"[,;\s]+", raw or ""):
        if not part:
            continue
        if part.isdigit() and int(part) > 0:
            if int(part) not in ids:
                ids.append(int(part))
        else:
            log.warning(f"ADMIN_IDS: مقدار نامعتبر {part[:20]!r} نادیده گرفته شد.")
    return tuple(ids)


TOKEN = (os.getenv("BOT_TOKEN") or "").strip() or None
register_secret(TOKEN)
BASE_URL = f"https://tapi.bale.ai/bot{TOKEN}"
FILE_BASE_URL = f"https://tapi.bale.ai/file/bot{TOKEN}"

# fail-closed: بدون ADMIN_IDS هیچ مدیر پیش‌فرضی وجود ندارد (قبلاً یک شناسه‌ی ثابت مدیر می‌شد).
BASE_ADMIN_IDS = _parse_admin_ids(os.getenv("ADMIN_IDS"))
if not BASE_ADMIN_IDS:
    log.error("⛔ ADMIN_IDS تنظیم نشده یا معتبر نیست — هیچ مدیر اصلی تعریف نشده است.")
ADMIN_IDS = list(BASE_ADMIN_IDS)

# توکن تستی کیف‌پول فقط برای سازگاری نگه داشته شده؛ app.main در این حالت هشدار و اعلان می‌دهد.
DEFAULT_TEST_PAYMENT_TOKEN = "WALLET-TEST-1111111111111111"
PAYMENT_TOKEN = (os.getenv("PAYMENT_TOKEN") or "").strip() or DEFAULT_TEST_PAYMENT_TOKEN
if PAYMENT_TOKEN != DEFAULT_TEST_PAYMENT_TOKEN:
    register_secret(PAYMENT_TOKEN)

CHANNEL_USERNAME = "@koddan"
INVITE_BASE = "https://ble.ir/kodbot?start="
REQUIRED_INVITES = 1


def _env_int(name: str, default: int) -> int:
    """خواندن یک عدد صحیح مثبت از متغیر محیطی؛ در صورت نبود/نامعتبر بودن مقدار پیش‌فرض"""
    try:
        v = int(os.getenv(name, ""))
        return v if v > 0 else default
    except (TypeError, ValueError):
        return default


# سقف‌های قابل‌تنظیم با متغیر محیطی
MAX_ZIP_MB = _env_int("MAX_ZIP_MB", 50)                 # حداکثر حجم فایل دانلودی از بله (zip یا فایل منفرد)
MAX_ZIP_FILES = _env_int("MAX_ZIP_FILES", 500)          # حداکثر تعداد فایل‌های پروژه
MAX_UNZIPPED_MB = _env_int("MAX_UNZIPPED_MB", 100)      # حداکثر حجم باز‌شده‌ی پروژه (با شمارنده‌ی بایت)
MAX_ZIP_RATIO = _env_int("MAX_ZIP_RATIO", 500)          # سقف نسبت فشرده‌سازی (ضد zip bomb)
BALE_UPLOAD_LIMIT_MB = _env_int("BALE_UPLOAD_LIMIT_MB", 50)  # سقف آپلود فایل به بله
MAX_DB_UPLOAD_MB = _env_int("MAX_DB_UPLOAD_MB", 50)     # حداکثر حجم فایل دیتابیس آپلودی
MEDIA_SERVER_PORT = int(os.getenv("PORT", "8080"))
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
