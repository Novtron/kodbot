"""
متن‌های قابل‌ویرایش اخبار و درباره‌ی ما.
"""

from kodbot.db.settings_store import get_setting


def _render_news_text() -> str:
    content = get_setting("news_content", "هنوز خبری ثبت نشده است.")
    updated = get_setting("news_updated_at", "")
    suffix = f"\n\n🕒 آخرین بروزرسانی: `{updated[:19].replace('T',' ')}`" if updated else ""
    return f"📰 *اخبار*\n\n{content}{suffix}"


def _render_about_text() -> str:
    content = get_setting("about_us_content", "هنوز محتوایی برای درباره ما ثبت نشده است.")
    return f"ℹ️ *درباره ما*\n\n{content}"
