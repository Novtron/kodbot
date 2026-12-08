"""
گزارش‌ها: آمار هفتگی سیستم و اعلام برندگان هفته.
"""

from datetime import datetime, timedelta

from kodbot.access.admins import get_admin_ids
from kodbot.bale.client import send_message
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.services.discounts import create_discount_code
from kodbot.services.points import add_points
from kodbot.utils.files import _md_code
from kodbot.utils.jalali import format_persian_date

# created_by کدهای تخفیفی که سیستم (نه یک مدیر) می‌سازد.
SYSTEM_ACTOR_ID = 0


def handle_weekly_stats_send(query=None):
    """متن آمار هفتگی. query=None (زمان‌بند): برای همه‌ی مدیران ارسال می‌شود و None برمی‌گردد؛
    در غیر این صورت فقط متن برگردانده می‌شود. بررسی دسترسی با فراخوان است (handlers/admin/stats)."""
    with get_db() as conn:
        week_start = (datetime.now() - timedelta(days=7)).isoformat()

        total_users = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
        new_users = conn.execute("SELECT COUNT(*) as c FROM users WHERE joined_at>=?", (week_start,)).fetchone()["c"]
        active_users = conn.execute("SELECT COUNT(*) as c FROM users WHERE last_active>=?", (week_start,)).fetchone()["c"]
        running_bots = conn.execute("SELECT COUNT(*) as c FROM deployed_bots WHERE status='running'").fetchone()["c"]
        stopped_bots = conn.execute("SELECT COUNT(*) as c FROM deployed_bots WHERE status='stopped'").fetchone()["c"]
        lib_installs = conn.execute("SELECT COUNT(*) as c FROM library_installs WHERE status='installed' AND installed_at>=?", (week_start,)).fetchone()["c"]
        top_libs = conn.execute(
            "SELECT library_name, COUNT(*) as c FROM library_installs WHERE status='installed' GROUP BY library_name ORDER BY c DESC LIMIT 3"
        ).fetchall()
        revenue_row = conn.execute("SELECT SUM(amount) as s FROM payments WHERE status='paid' AND created_at>=?", (week_start,)).fetchone()
        revenue = revenue_row["s"] or 0

        top_deployer = conn.execute(
            "SELECT u.full_name, COUNT(*) as c FROM deployed_bots b JOIN users u ON b.user_id=u.user_id WHERE b.deployed_at>=? GROUP BY b.user_id ORDER BY c DESC LIMIT 1",
            (week_start,)
        ).fetchone()
        top_installer = conn.execute(
            "SELECT u.full_name, COUNT(*) as c FROM library_installs l JOIN users u ON l.user_id=u.user_id WHERE l.installed_at>=? GROUP BY l.user_id ORDER BY c DESC LIMIT 1",
            (week_start,)
        ).fetchone()
        top_inviter = conn.execute(
            "SELECT full_name, invite_count FROM users ORDER BY invite_count DESC LIMIT 1"
        ).fetchone()

    top_libs_text = "\n".join([f"  • `{_md_code(l['library_name'])}` ({l['c']} بار)" for l in top_libs]) if top_libs else "  ندارد"
    week_end_dt = datetime.now()
    week_start_dt = week_end_dt - timedelta(days=7)
    week_end_str = format_persian_date(week_end_dt)
    week_start_str = format_persian_date(week_start_dt)

    msg = (
        f"📊 *آمار هفتگی سیستم* 📊\n\n"
        f"⏰ دوره: `{week_start_str}` تا `{week_end_str}`\n\n"
        f"*👥 کاربران*\n"
        f"کاربران کل: *{total_users}*\n"
        f"کاربران فعال این هفته: *{active_users}*\n"
        f"کاربران جدید: *{new_users}*\n"
        f"رشد هفتگی: *{round(new_users/max(total_users-new_users,1)*100,1)}٪*\n\n"
        f"*🤖 ربات‌ها*\n"
        f"ربات‌های فعال: *{running_bots}*\n"
        f"ربات‌های متوقف: *{stopped_bots}*\n\n"
        f"*📦 کتابخانه‌ها*\n"
        f"نصب موفق این هفته: *{lib_installs}*\n"
        f"پرکاربردترین:\n{top_libs_text}\n\n"
        f"*💰 درآمد*\n"
        f"درآمد این هفته: *{revenue:,} تومان*\n\n"
        f"*🏆 برترین‌های هفته*\n"
        f"۱. بیشترین استقرار: *{md_escape(top_deployer['full_name']) if top_deployer else 'ندارد'}*\n"
        f"۲. بیشترین نصب: *{md_escape(top_installer['full_name']) if top_installer else 'ندارد'}*\n"
        f"۳. بیشترین دعوت: *{md_escape(top_inviter['full_name']) if top_inviter else 'ندارد'}*\n\n"
        f"*🔮 پیش‌بینی هفته آینده*\n"
        f"📈 رشد ۲۰٪ کاربران جدید\n"
        f"🤖 اضافه شدن ۵۰ ربات جدید\n"
        f"📦 نصب ۱۰۰ کتابخانه جدید\n\n"
        f"⚡ *سیستم همیشه در دسترس*\n"
        f"🛠 پشتیبانی ۲۴/۷ | 🔒 امنیت تضمینی | 🚀 سرعت بالا\n\n"
        f"🎉 *با تشکر از همراهی شما!*\n"
        f"تیم پشتیبانی 🤖"
    )

    if query is None:
        for admin_id in get_admin_ids():
            send_message(admin_id, msg)
        return None
    return msg


def announce_weekly_winners():
    """جایزه (امتیاز + کد تخفیف) به سه کاربر برتر و گزارش به مدیران. یک‌بار-اجرا را tasks/weekly تضمین می‌کند."""
    with get_db() as conn:
        top_users = conn.execute(
            "SELECT user_id, full_name, points FROM users WHERE is_active=1 ORDER BY points DESC LIMIT 3"
        ).fetchall()

    prizes = [30, 20, 10]
    medals = ["🥇", "🥈", "🥉"]
    discounts = [30, 20, 10]

    msg = "🏆 *برندگان هفته اعلام شدند!*\n\n"
    for i, u in enumerate(top_users):
        prize_points = prizes[i]
        discount = discounts[i]
        add_points(u["user_id"], prize_points, "برنده هفته")
        dc_code = create_discount_code(
            "weekly_winner", discount, True, SYSTEM_ACTOR_ID,
            max_uses=1, plan_target=None
        )
        send_message(
            u["user_id"],
            f"🎉 {medals[i]} شما برنده هفته شدید!\n"
            f"🎁 {prize_points} امتیاز هدیه داده شد.\n"
            f"🎟 کد تخفیف {discount}٪ شما: `{dc_code}`"
        )
        msg += f"{medals[i]} {md_escape(u['full_name'])} (+{prize_points} امتیاز)\n"

    for admin_id in get_admin_ids():
        send_message(admin_id, msg)
