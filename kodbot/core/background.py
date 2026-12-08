"""
اجرای عملیات طولانی در پس‌زمینه با ثبت خطا.
"""

import traceback
from concurrent.futures import ThreadPoolExecutor

from kodbot.core.logger import log


# سقف threadهای هم‌زمان عملیات پس‌زمینه؛ کارهای بیشتر در صف می‌مانند (به‌جای ساخت thread نامحدود).
BACKGROUND_WORKERS = 8
_executor = ThreadPoolExecutor(max_workers=BACKGROUND_WORKERS, thread_name_prefix="kodbot-bg")


def _run_async(fn, *args, **kwargs):
    """اجرای عملیات طولانی در pool پس‌زمینه تا workerهای callback اشغال نشوند"""
    def runner():
        try:
            fn(*args, **kwargs)
        except Exception as e:
            log.error(f"خطا در عملیات پس‌زمینه {getattr(fn, '__name__', fn)}: {e}\n{traceback.format_exc()}")
    _executor.submit(runner)
