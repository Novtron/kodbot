"""
اعمال قیمت‌های ذخیره‌شده در دیتابیس روی PLANS.
"""

from typing import List

from kodbot.config.plans import PLANS
from kodbot.core.logger import log
from kodbot.db.settings_store import SettingsReadError, get_setting_strict


def load_saved_prices_into_plans() -> List[str]:
    """قیمت‌هایی که مدیر در admin_settings (price_<plan>_<duration>) ذخیره کرده روی PLANS (درجا) اعمال می‌کند،
    چون PLANS در هر استارت از مقادیر کد ساخته می‌شود. یک بار در app.main پیش از پردازش آپدیت‌ها صدا زده شود.
    خروجی: کلیدهایی که به‌خاطر خطای دیتابیس خوانده نشدند (قیمت کد برایشان ماند)."""
    failed = []
    for plan_key, plan in PLANS.items():
        subs = plan.get("subscriptions")
        if not subs:
            continue
        for duration in list(subs.keys()):
            key = f"price_{plan_key}_{duration}"
            try:
                saved = get_setting_strict(key)
            except SettingsReadError:
                failed.append(key)
                continue
            if saved is None:
                continue
            try:
                subs[duration]["price"] = int(saved)
            except (ValueError, TypeError):
                log.warning(f"مقدار ذخیره‌شده برای {key} عدد معتبر نیست: {saved!r} — نادیده گرفته شد.")
    if failed:
        log.error(f"⛔ قیمت‌های ذخیره‌شده‌ی {failed} خوانده نشد؛ قیمت پیش‌فرض کد برای آن‌ها اعمال است.")
    return failed
