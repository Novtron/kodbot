"""
آمار لحظه‌ای و داشبورد آمار.
"""

import time
from datetime import datetime, timedelta

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_document
from kodbot.bale.keyboards import inline_keyboard
from kodbot.config.paths import LOGS_DIR
from kodbot.db.connection import get_db
from kodbot.services.reports import handle_weekly_stats_send
from kodbot.utils.jalali import format_persian_date, format_persian_datetime


def handle_realtime_stats(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(user_id):
        return

    with get_db() as conn:
        total_users = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
        active_users = conn.execute("SELECT COUNT(*) as c FROM users WHERE is_active=1").fetchone()["c"]
        blocked_users = conn.execute("SELECT COUNT(*) as c FROM users WHERE is_blocked=1").fetchone()["c"]
        total_bots = conn.execute("SELECT COUNT(*) as c FROM deployed_bots").fetchone()["c"]
        running_bots = conn.execute("SELECT COUNT(*) as c FROM deployed_bots WHERE status='running'").fetchone()["c"]
        pending_reqs = conn.execute("SELECT COUNT(*) as c FROM pending_requests WHERE status='pending'").fetchone()["c"]
        total_revenue_row = conn.execute("SELECT SUM(amount) as s FROM payments WHERE status='paid'").fetchone()
        total_revenue = total_revenue_row["s"] or 0
        open_tickets = conn.execute("SELECT COUNT(*) as c FROM tickets WHERE status='open'").fetchone()["c"]

    edit_message(
        chat_id, msg_id,
        f"📊 *آمار لحظه‌ای*\n"
        f"⏰ {format_persian_datetime(datetime.now())}\n\n"
        f"👥 کاربران: {total_users} (فعال: {active_users}, مسدود: {blocked_users})\n"
        f"🤖 ربات‌ها: {total_bots} (در حال اجرا: {running_bots})\n"
        f"⏳ درخواست‌های در انتظار: {pending_reqs}\n"
        f"🎫 تیکت‌های باز: {open_tickets}\n"
        f"💰 کل درآمد: {total_revenue:,} تومان",
        reply_markup=inline_keyboard([
            [("🔄 بروزرسانی", "realtime_stats")],
            [("🔙 پنل مدیریت", "admin_panel")]
        ])
    )


def handle_stats_dashboard(query: dict):
    """داشبورد ۱۴ روزه (کاربران جدید، ربات‌های مستقر، درآمد) به صورت فایل HTML."""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return

    answer_callback(query["id"], "⏳ در حال ساخت نمودار...", False)

    days = 14
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    day_keys = [(today - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(days - 1, -1, -1)]
    labels = [format_persian_date(today - timedelta(days=i)) for i in range(days - 1, -1, -1)]
    since = day_keys[0]

    # یک کوئری GROUP BY برای هر جدول (به‌جای ۳ کوئری برای هر روز)؛ ستون‌ها رشته‌ی ISO هستند.
    with get_db() as conn:
        users_by_day = {r["d"]: r["v"] for r in conn.execute(
            "SELECT substr(joined_at,1,10) AS d, COUNT(*) AS v FROM users WHERE joined_at>=? GROUP BY d", (since,))}
        revenue_by_day = {r["d"]: r["v"] or 0 for r in conn.execute(
            "SELECT substr(created_at,1,10) AS d, SUM(amount) AS v FROM payments WHERE status='paid' AND created_at>=? GROUP BY d",
            (since,))}
        bots_by_day = {r["d"]: r["v"] for r in conn.execute(
            "SELECT substr(deployed_at,1,10) AS d, COUNT(*) AS v FROM deployed_bots WHERE deployed_at>=? GROUP BY d", (since,))}
    new_users_series = [users_by_day.get(k, 0) for k in day_keys]
    revenue_series = [revenue_by_day.get(k, 0) for k in day_keys]
    bots_series = [bots_by_day.get(k, 0) for k in day_keys]

    def svg_bar_chart(values, color, title, unit=""):
        w, h, pad = 760, 220, 30
        max_v = max(values) if max(values) > 0 else 1
        bar_w = (w - 2 * pad) / len(values)
        bars = ""
        for idx, v in enumerate(values):
            bar_h = (v / max_v) * (h - 2 * pad)
            x = pad + idx * bar_w
            y = h - pad - bar_h
            bars += f'<rect x="{x+2}" y="{y}" width="{bar_w-4}" height="{bar_h}" fill="{color}" rx="3"/>'
            if idx % 2 == 0:
                bars += f'<text x="{x+bar_w/2}" y="{h-8}" font-size="9" fill="#8b949e" text-anchor="middle">{labels[idx].split()[0]}</text>'
        return f"""
        <div class="chart-box">
          <h3>{title}</h3>
          <svg viewBox="0 0 {w} {h}" style="width:100%">{bars}</svg>
          <div class="chart-total">مجموع {days} روز: <b>{sum(values):,}{unit}</b></div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="UTF-8">
<title>داشبورد آمار کدبات</title>
<style>
  body {{ background:#0d1117; color:#c9d1d9; font-family:Tahoma,sans-serif; padding:20px; }}
  .header {{ background:linear-gradient(135deg,#1f6feb,#388bfd); padding:18px; border-radius:12px; margin-bottom:20px; text-align:center; }}
  .header h1 {{ color:#fff; font-size:22px; }}
  .chart-box {{ background:#161b22; border:1px solid #30363d; border-radius:12px; padding:16px; margin-bottom:16px; }}
  .chart-box h3 {{ margin-bottom:10px; color:#58a6ff; font-size:15px; }}
  .chart-total {{ margin-top:8px; font-size:13px; color:#8b949e; }}
</style></head><body>
<div class="header"><h1>📉 داشبورد آمار کدبات — {days} روز اخیر</h1></div>
{svg_bar_chart(new_users_series, "#58a6ff", "👥 کاربران جدید")}
{svg_bar_chart(bots_series, "#3fb950", "🤖 ربات‌های مستقرشده")}
{svg_bar_chart(revenue_series, "#f0883e", "💰 درآمد روزانه", " تومان")}
</body></html>"""

    tmp = LOGS_DIR / f"dashboard_{admin_id}_{int(time.time())}.html"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)
    send_document(chat_id, tmp, "📉 داشبورد گرافیکی آمار")
    try:
        tmp.unlink()
    except Exception:
        pass


def handle_weekly_stats(query: dict):
    """آمار هفتگی سیستم (درآمد، کاربران، نام برترین‌ها) فقط برای مدیر."""
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return
    msg = handle_weekly_stats_send(query)
    if msg:
        edit_message(query["message"]["chat"]["id"], query["message"]["message_id"], msg,
                     reply_markup=inline_keyboard([[("🔙 پنل مدیریت", "admin_panel")]]))
