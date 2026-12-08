"""
رجیستری‌های در حافظه‌ی پروسه‌های ربات‌های کاربران (مشترک بین سرویس‌ها و watchdog).
"""

import subprocess
from typing import Dict


bot_processes: Dict[int, subprocess.Popen] = {}
bot_restart_count: Dict[int, int] = {}
bot_last_restart: Dict[int, float] = {}  # زمان آخرین (ری)استارت (time.time)
# لاگ هر ربات append است؛ offset شروع خروجی اجرای فعلی تا stream_logs خروجی اجرای قبلی را نفرستد.
bot_log_offsets: Dict[int, int] = {}
