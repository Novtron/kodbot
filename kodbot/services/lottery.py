"""
قرعه‌کشی.
"""

import json
import secrets
from datetime import datetime

from kodbot.access.admins import get_admin_ids
from kodbot.bale.client import send_message
from kodbot.bale.messaging import md_escape
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.services.points import _credit

WINNER_POINTS = 50

_rng = secrets.SystemRandom()


def _pick_winners(entries, max_winners: int) -> list:
    """هر ورودی یک شانس؛ هر کاربر حداکثر یک بار برنده می‌شود."""
    all_entries = list(entries)
    _rng.shuffle(all_entries)
    max_w = min(max(1, max_winners or 1), len(all_entries))
    seen_users = set()
    winners = []
    for e in all_entries:
        if e["user_id"] not in seen_users:
            winners.append(e)
            seen_users.add(e["user_id"])
        if len(winners) >= max_w:
            break
    return winners


def draw_lottery(lottery_id: int, admin_id: int) -> str:
    """انجام قرعه‌کشی (وزن‌دار: هر ورودی یک شانس).

    خروجی: 'drawn' | 'already_drawn' | 'not_found' | 'no_entries'.
    انتخاب برندگان، تغییر وضعیت active→drawn، ثبت winners و اعطای امتیاز در یک تراکنش انجام می‌شود؛
    به‌روزرسانی شرطی (WHERE status='active') تضمین می‌کند دو کلیک هم‌زمان دو بار جایزه ندهند.
    پیام‌ها پس از commit ارسال می‌شوند.
    """
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        lottery = conn.execute("SELECT * FROM lotteries WHERE id=?", (lottery_id,)).fetchone()
        if not lottery:
            status = "not_found"
        elif lottery["status"] != "active":
            status = "already_drawn"
        else:
            entries = conn.execute(
                "SELECT le.user_id, u.full_name FROM lottery_entries le JOIN users u ON le.user_id=u.user_id WHERE le.lottery_id=?",
                (lottery_id,)
            ).fetchall()
            if not entries:
                status = "no_entries"
            else:
                winners = _pick_winners(entries, lottery["max_winners"])
                cur = conn.execute(
                    "UPDATE lotteries SET status='drawn', drawn_at=?, winners=? WHERE id=? AND status='active'",
                    (datetime.now().isoformat(), json.dumps([w["user_id"] for w in winners]), lottery_id)
                )
                if cur.rowcount != 1:
                    status = "already_drawn"
                else:
                    for w in winners:
                        _credit(conn, w["user_id"], WINNER_POINTS)
                    status = "drawn"

    if status == "not_found":
        send_message(admin_id, "❌ قرعه‌کشی یافت نشد!")
        return status
    if status == "already_drawn":
        send_message(admin_id, "⚠️ این قرعه‌کشی قبلاً انجام شده است.")
        return status
    if status == "no_entries":
        send_message(admin_id, "❌ هیچ شرکت‌کننده‌ای وجود ندارد!")
        return status

    log.info(f"قرعه‌کشی {lottery_id} انجام شد؛ برندگان: {[w['user_id'] for w in winners]}")
    title = md_escape(lottery["title"])
    winner_text = "\n".join([f"🏆 {md_escape(w['full_name'])}" for w in winners])
    msg = f"🎉 *نتایج قرعه‌کشی «{title}»*\n\nبرندگان:\n{winner_text}"

    for aid in get_admin_ids():
        send_message(aid, msg)

    for winner in winners:
        send_message(winner["user_id"], f"🎊 تبریک! شما در قرعه‌کشی «{title}» برنده شدید!\nجایزه: {md_escape(lottery['prize'])}")
    return status
