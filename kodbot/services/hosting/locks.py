"""
قفل عملیات هر ربات و حالت نگه‌داری (maintenance).
"""

import threading
from collections import Counter
from contextlib import contextmanager
from typing import Dict

from kodbot.services.hosting.errors import BUSY_MESSAGE, BotBusyError


bot_op_locks: Dict[int, threading.Lock] = {}
_bot_op_locks_guard = threading.Lock()
# شمارش ارجاعی تا عملیات همپوشان، ربات را زودتر از پایان آخرین عملیات به watchdog برنگردانند.
bots_in_maintenance: Counter = Counter()
_maintenance_guard = threading.Lock()


def _get_bot_op_lock(bot_id: int) -> threading.Lock:
    with _bot_op_locks_guard:
        lk = bot_op_locks.get(bot_id)
        if lk is None:
            lk = threading.Lock()
            bot_op_locks[bot_id] = lk
        return lk


@contextmanager
def bot_op_lock(bot_id: int, wait: float = 0):
    """قفل عملیات هر ربات؛ اگر قفل گرفته بود BotBusyError می‌دهد (wait ثانیه صبر می‌کند)."""
    lk = _get_bot_op_lock(bot_id)
    got = lk.acquire(timeout=wait) if wait and wait > 0 else lk.acquire(blocking=False)
    if not got:
        raise BotBusyError(BUSY_MESSAGE)
    try:
        yield
    finally:
        lk.release()


@contextmanager
def maintenance(bot_id: int):
    """پنهان کردن ربات از watchdog تا پایان عملیات؛ همیشه در finally آزاد می‌شود."""
    with _maintenance_guard:
        bots_in_maintenance[bot_id] += 1
    try:
        yield
    finally:
        with _maintenance_guard:
            bots_in_maintenance[bot_id] -= 1
            if bots_in_maintenance[bot_id] <= 0:
                del bots_in_maintenance[bot_id]


def is_bot_in_maintenance(bot_id: int) -> bool:
    with _maintenance_guard:
        return bots_in_maintenance.get(bot_id, 0) > 0


@contextmanager
def bot_operation(bot_id: int, wait: float = 0):
    """هر دو را با هم می‌گیرد: قفل عملیات + حالت نگهداری (پنهان از watchdog)."""
    with bot_op_lock(bot_id, wait):
        with maintenance(bot_id):
            yield
