"""
تبدیل تاریخ میلادی به خورشیدی و قالب‌بندی فارسی تاریخ/زمان.
"""

from datetime import datetime


PERSIAN_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"
]
# ترتیب هفته‌ی ایرانی (شنبه اول)؛ برای datetime.weekday() (دوشنبه=0) از _weekday_name استفاده شود.
PERSIAN_WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنج‌شنبه", "جمعه"]

_G_DAYS_BEFORE_MONTH = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)


def gregorian_to_jalali(gy, gm, gd):
    """تبدیل تاریخ میلادی به خورشیدی؛ خروجی (سال، ماه، روز).

    الگوریتم حسابی رایج jdf (چرخه‌ی ۳۳ساله‌ی خیام/بیرونی)؛ برای سال‌های
    خورشیدی معاصر با تقویم رسمی منطبق است (مثلاً ۲۰۲۶-۰۳-۲۱ → ۱۴۰۵/۱/۱).
    """
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400
            + gd + _G_DAYS_BEFORE_MONTH[gm - 1])
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def _weekday_name(dt: datetime) -> str:
    return PERSIAN_WEEKDAYS[(dt.weekday() + 2) % 7]


def format_persian_datetime(dt: datetime) -> str:
    """تبدیل datetime به فرمت فارسی: روز‌هفته روز ماه سال - ساعت:دقیقه:ثانیه"""
    try:
        jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
        return f"{_weekday_name(dt)} {jd} {PERSIAN_MONTHS[jm - 1]} {jy} - {dt.strftime('%H:%M:%S')}"
    except Exception:
        return dt.strftime('%Y-%m-%d %H:%M:%S')


def format_persian_date(dt: datetime) -> str:
    """تبدیل datetime به فرمت فارسی فقط تاریخ: روز ماه سال"""
    try:
        jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
        return f"{jd} {PERSIAN_MONTHS[jm - 1]} {jy}"
    except Exception:
        return dt.strftime('%Y-%m-%d')
