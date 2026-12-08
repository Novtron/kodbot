"""
استثناهای اختصاصی لایه‌ی میزبانی ربات.
"""


class DeployError(Exception):
    """خطای قابل‌نمایش به کاربر؛ متن استثنا همان پیام فارسی است."""


class BotBusyError(Exception):
    """عملیات دیگری همین الان روی همین ربات در حال انجام است."""


BUSY_MESSAGE = "⏳ عملیات دیگری روی این ربات در حال انجام است. چند لحظه بعد دوباره تلاش کنید."


class _TooBigError(Exception):
    pass


class _UpdateFailed(Exception):
    pass
