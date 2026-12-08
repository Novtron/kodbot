"""
راه‌انداز مشترک تست‌ها — باید اولین import هر فایل تست باشد (پیش از هر import از kodbot):

    from tests import _bootstrap  # noqa: F401  (یا import _bootstrap وقتی tests/ روی sys.path است)

- DATA_DIR همیشه (نه setdefault) روی یک پوشه‌ی موقت تازه‌ی همین پروسه تنظیم می‌شود؛ DATA_DIR
  محیطی (مثلاً Volume ریلوای) هرگز استفاده نمی‌شود.
- BOT_TOKEN/ADMIN_IDS/PAYMENT_TOKEN مقادیر آزمایشی می‌گیرند.
- اگر kodbot.config.paths قبلاً با مسیر دیگری بارگذاری شده باشد، تست‌ها متوقف می‌شوند (RuntimeError)
  تا هیچ تستی روی دیتابیس واقعی اجرا نشود.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# یک پوشه برای کل پروسه، حتی اگر این ماژول با دو نام (tests._bootstrap / _bootstrap) import شود.
if not getattr(sys, "_kodbot_test_data_dir", None):
    sys._kodbot_test_data_dir = tempfile.mkdtemp(prefix="kodbot_test_")
TEST_DATA_DIR = sys._kodbot_test_data_dir

os.environ["DATA_DIR"] = TEST_DATA_DIR
os.environ["BOT_TOKEN"] = "TEST_TOKEN"
os.environ["ADMIN_IDS"] = "111"
os.environ.pop("PAYMENT_TOKEN", None)

from kodbot.config import paths  # noqa: E402

if not os.path.abspath(paths.DB_PATH).startswith(os.path.abspath(TEST_DATA_DIR) + os.sep):
    raise RuntimeError(
        f"test isolation guard: DB_PATH={paths.DB_PATH!r} is not under the test temp dir; "
        "kodbot was imported before tests/_bootstrap.py — aborting to protect real data."
    )
