"""
تعریف پلن‌ها، مدت‌های اشتراک و آیتم‌های فروشگاه. PLANS در زمان اجرا با قیمت‌های ذخیره‌شده
به‌روز می‌شود (درجا، بدون rebinding) — رجوع کنید به services.pricing.
"""

from typing import Optional


PLANS = {
    "free": {
        "name": "🟢 رایگان",
        # ربات‌ها
        "max_bots": 1,
        "max_code_lines": 50,
        "max_memory_mb": 50,
        "max_libraries": 1,
        # وب دستیار
        "max_web_projects": 0,
        "web_assistant": False,
        # لاگ و پشتیبانی
        "log_retention_days": 1,
        "support_level": "معمولی",
        "max_support_tickets": 2,
        # درایو و بند‌پهنا
        "monthly_bandwidth_gb": 1,
        "max_concurrent_connections": 2,
        # uptime و قابلیت‌ها
        "bot_uptime_hours": 240,
        "auto_recovery": False,
        "powerful_terminal": False,
        "custom_library": False,
        "personal_mirror": False,
        "processing_priority": "low",
        # درآمد
        "max_discount_codes": 0,
        "subscriptions": {
            "monthly": {"price": 0, "gift_points": 10, "max_buy": 1}
        }
    },
    "basic": {
        "name": "🔵 پایه",
        "max_bots": 3,
        "max_code_lines": 500,
        "max_memory_mb": 150,
        "max_libraries": 10,
        "max_web_projects": 3,
        "web_assistant": True,
        "log_retention_days": 7,
        "support_level": "سریع",
        "max_support_tickets": 10,
        "monthly_bandwidth_gb": 10,
        "max_concurrent_connections": 5,
        "bot_uptime_hours": 720,
        "auto_recovery": True,
        "powerful_terminal": True,
        "custom_library": True,
        "personal_mirror": True,
        "processing_priority": "normal",
        "max_discount_codes": 5,
        "subscriptions": {
            "monthly": {"price": 50000, "gift_points": 120, "max_buy": 12},
            "yearly": {"price": 600000, "gift_points": 1500, "max_buy": 1}
        }
    },
    "professional": {
        "name": "🔴 حرفه‌ای",
        "max_bots": 10,
        "max_code_lines": 999999,
        "max_memory_mb": 500,
        "max_libraries": 999,
        "max_web_projects": 999,
        "web_assistant": True,
        "log_retention_days": 30,
        "support_level": "فوری",
        "max_support_tickets": 999,
        "monthly_bandwidth_gb": 100,
        "max_concurrent_connections": 20,
        "bot_uptime_hours": 999,
        "auto_recovery": True,
        "powerful_terminal": True,
        "custom_library": True,
        "personal_mirror": True,
        "processing_priority": "high",
        "max_discount_codes": 999,
        "subscriptions": {
            "monthly": {"price": 200000, "gift_points": 500, "max_buy": 12},
            "yearly": {"price": 2400000, "gift_points": 6000, "max_buy": 1}
        }
    },
    "enterprise": {
        "name": "⚫ سازمانی",
        "max_bots": 999,
        "max_code_lines": 999999,
        "max_memory_mb": 2048,
        "max_libraries": 999,
        "max_web_projects": 999,
        "web_assistant": True,
        "log_retention_days": 365,
        "support_level": "اختصاصی",
        "max_support_tickets": 999,
        "monthly_bandwidth_gb": 1000,
        "max_concurrent_connections": 100,
        "bot_uptime_hours": 999,
        "auto_recovery": True,
        "powerful_terminal": True,
        "custom_library": True,
        "personal_mirror": True,
        "processing_priority": "highest",
        "max_discount_codes": 999,
        "subscriptions": {}
    }
}

# منبع واحد مدت اشتراک: کلید → (روز، برچسب فارسی). quarterly/biannual/annual کلیدهای قدیمی‌اند
# (در نگاشت‌های قبلی و احتمالاً payments.duration ردیف‌های قدیمی) و برای سازگاری می‌مانند.
DURATIONS = {
    "monthly": {"days": 30, "label": "یک ماهه"},
    "quarterly": {"days": 90, "label": "سه ماهه"},
    "biannual": {"days": 180, "label": "شش ماهه"},
    "yearly": {"days": 365, "label": "یک ساله"},
    "annual": {"days": 365, "label": "یک ساله"},
}


def duration_days(key: str) -> Optional[int]:
    """تعداد روز یک مدت اشتراک؛ None برای کلید ناشناخته (فراخوان باید خطا بدهد، نه پیش‌فرض بی‌صدا)."""
    d = DURATIONS.get(key)
    return d["days"] if d else None


def duration_label(key: str) -> str:
    """برچسب فارسی مدت؛ برای کلید ناشناخته خود کلید."""
    d = DURATIONS.get(key)
    return d["label"] if d else str(key)


# column/amount: ستون users که آیتم افزایش می‌دهد و مقدار هر خرید. نام ستون فقط از این
# نگاشت ثابت (SHOP_ITEM_COLUMNS) در SQL قرار می‌گیرد، هرگز از ورودی کاربر.
SHOP_ITEMS = {
    "extra_bot": {
        "name": "🤖 ربات اضافه",
        "desc": "افزایش سقف تعداد ربات‌ها",
        "points": {"free": None, "basic": 25, "professional": 15, "enterprise": 10},
        "column": "extra_bots", "amount": 1,
    },
    "extra_memory": {
        "name": "💾 حافظه اضافی",
        "desc": "۱۰۰ مگابایت حافظه",
        "points": {"free": None, "basic": 15, "professional": 10, "enterprise": 5},
        "column": "extra_memory_mb", "amount": 100,
    },
    "extra_log": {
        "name": "📋 لاگ اضافی",
        "desc": "۷ روز لاگ اضافی",
        "points": {"free": None, "basic": 10, "professional": 7, "enterprise": 3},
        "column": "extra_log_days", "amount": 7,
    },
    "extra_library": {
        "name": "📦 کتابخانه اضافی",
        "desc": "افزایش سقف کتابخانه‌ها",
        "points": {"free": None, "basic": 8, "professional": 5, "enterprise": 2},
        "column": "extra_libraries", "amount": 1,
    },
    "extra_bandwidth": {
        "name": "🌐 بند‌پهنا اضافی",
        "desc": "۱ گیگابایت بند‌پهنا",
        "points": {"free": None, "basic": 20, "professional": 12, "enterprise": 5},
        "column": "extra_bandwidth_gb", "amount": 1,
    }
}
SHOP_ITEM_COLUMNS = frozenset(item["column"] for item in SHOP_ITEMS.values())
