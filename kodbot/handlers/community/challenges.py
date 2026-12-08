"""
چالش‌ها و قرعه‌کشی‌های سمت کاربر.
"""

import threading
from datetime import datetime

from kodbot.bale.client import answer_callback, edit_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.services.points import _debit, get_points

# تنها گزینه‌های مجاز خرج امتیاز در قرعه‌کشی؛ در منو و در اجرای spend_lottery هر دو از همین استفاده می‌شود.
LOTTERY_SPEND_OPTIONS = (1, 5, 10, 25, 50)


def handle_challenges(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        challenges = conn.execute(
            "SELECT * FROM code_challenges WHERE status='active' ORDER BY created_at DESC"
        ).fetchall()

    if not challenges:
        edit_message(
            chat_id, msg_id,
            "🎯 *چالش‌های کد*\n\nهیچ چالش فعالی وجود ندارد.",
            reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]])
        )
        return

    buttons = [[(f"🏆 {c['title']}", f"view_challenge:{c['id']}")] for c in challenges]
    buttons.append([("🔙 بازگشت", "main_menu")])
    edit_message(chat_id, msg_id, "🎯 *چالش‌های کد*\n\nچالش مورد نظر را انتخاب کنید:", reply_markup=inline_keyboard(buttons))


def handle_challenge_lottery_menu(query: dict):
    """زیرمنوی چالش و قرعه‌کشی برای کاربر"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    edit_message(chat_id, msg_id, "🏅 *چالش‌های کد و قرعه‌کشی* 🎯\n\nدر مسابقات برنامه‌نویسی شرکت کنید و جوایز بگیرید!\nهر چالش حل‌شده = امتیاز و جایزه!\n\n📌 *انتخاب کنید:*", reply_markup=inline_keyboard([
        [("🎟 چالش‌های کد", "challenges"), ("🎪 قرعه‌کشی", "lottery_menu")],
        [("🔙 بازگشت", "main_menu")]
    ]))


def handle_lottery_menu(query: dict):
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        lotteries = conn.execute(
            "SELECT * FROM lotteries WHERE status='active' ORDER BY created_at DESC"
        ).fetchall()

    if not lotteries:
        edit_message(
            chat_id, msg_id,
            "🎪 *قرعه‌کشی*\n\nهیچ قرعه‌کشی فعالی وجود ندارد.",
            reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]])
        )
        return

    buttons = [[(f"🎪 {l['title']} (نیاز: {l['min_points']} امتیاز)", f"join_lottery:{l['id']}")] for l in lotteries]
    buttons.append([("🔙 بازگشت", "main_menu")])
    edit_message(chat_id, msg_id, "🎪 *قرعه‌کشی‌های فعال*\n\nبرای شرکت روی نام بزنید:", reply_markup=inline_keyboard(buttons))


_lottery_join_lock = threading.Lock()


def handle_join_lottery(query: dict, lottery_id: int):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        lottery = conn.execute("SELECT * FROM lotteries WHERE id=? AND status='active'", (lottery_id,)).fetchone()

    if not lottery:
        answer_callback(query["id"], "قرعه‌کشی یافت نشد یا پایان یافته!", True)
        return

    points = get_points(user_id)
    if points < lottery["min_points"]:
        edit_message(
            chat_id, msg_id,
            f"❌ امتیاز کافی ندارید!\nنیاز: *{lottery['min_points']}*\nموجودی: *{points}*",
            reply_markup=inline_keyboard([[("🔙 بازگشت", "lottery_menu")]])
        )
        return

    # چک «قبلاً ثبت‌نام نکرده» و insert باید با هم اتمی باشند تا دو کلیک هم‌زمان دو ورودی نسازند.
    with _lottery_join_lock:
        with get_db() as conn:
            existing = conn.execute(
                "SELECT id FROM lottery_entries WHERE lottery_id=? AND user_id=?",
                (lottery_id, user_id)
            ).fetchone()
            if existing:
                answer_callback(query["id"], "قبلاً ثبت‌نام کرده‌اید!", True)
                return
            conn.execute(
                "INSERT INTO lottery_entries (lottery_id, user_id, entered_at) VALUES (?,?,?)",
                (lottery_id, user_id, datetime.now().isoformat())
            )
            conn.commit()

    edit_message(
        chat_id, msg_id,
        f"✅ *ثبت‌نام در قرعه‌کشی*\n\n«{md_escape(lottery['title'])}» موفقیت‌آمیز بود!\n\nجایزه: {md_escape(lottery['prize'])}",
        reply_markup=inline_keyboard([[("🔙 بازگشت", "lottery_menu")]])
    )


def handle_lottery_menu_new(query: dict):
    """منوی قرعه‌کشی با امکان خرج امتیاز"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        lotteries = conn.execute(
            "SELECT * FROM lotteries WHERE status='active' ORDER BY created_at DESC"
        ).fetchall()

    if not lotteries:
        edit_message(chat_id, msg_id,
            "🎪 *قرعه‌کشی*\n\nهیچ قرعه‌کشی فعالی وجود ندارد.",
            reply_markup=inline_keyboard([[("🔙 بازگشت", "challenge_lottery_menu")]]))
        return

    user_points = get_points(user_id)
    text = f"🎪 *قرعه‌کشی‌های فعال*\n\n💰 امتیاز شما: *{user_points}*\n\n"
    buttons = []
    for l in lotteries:
        text += f"🏆 *{md_escape(l['title'])}*\nجایزه: {md_escape(l['prize'])}\nحداقل امتیاز: {l['min_points']}\n\n"
        buttons.append([(f"🎪 {l['title']}", f"join_lottery_points:{l['id']}")])

    buttons.append([("🔙 بازگشت", "challenge_lottery_menu")])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_join_lottery_points(query: dict, lottery_id: int):
    """ورود به قرعه‌کشی با خرج کردن امتیاز - هر ۱ امتیاز = یک شانس"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    user_id = query["from"]["id"]

    with get_db() as conn:
        lottery = conn.execute("SELECT * FROM lotteries WHERE id=? AND status='active'", (lottery_id,)).fetchone()

    if not lottery:
        answer_callback(query["id"], "قرعه‌کشی یافت نشد یا پایان یافته!", True)
        return

    user_points = get_points(user_id)
    if lottery["min_points"] > 0 and user_points < lottery["min_points"]:
        edit_message(chat_id, msg_id,
            f"❌ حداقل امتیاز لازم: *{lottery['min_points']}*\nموجودی شما: *{user_points}*",
            reply_markup=inline_keyboard([[("🔙 بازگشت", "lottery_menu")]]))
        return

    available = [c for c in LOTTERY_SPEND_OPTIONS if user_points >= c]
    if not available:
        edit_message(chat_id, msg_id,
            f"❌ امتیاز کافی ندارید!\nموجودی: *{user_points}* امتیاز",
            reply_markup=inline_keyboard([[("🔙 بازگشت", "lottery_menu")]]))
        return

    buttons = [[(f"🎟 {c} امتیاز = {c} شانس", f"spend_lottery:{lottery_id}:{c}")] for c in available]
    buttons.append([("🔙 بازگشت", "lottery_menu")])

    edit_message(chat_id, msg_id,
        f"🎪 *{md_escape(lottery['title'])}*\n\nجایزه: {md_escape(lottery['prize'])}\n💰 موجودی امتیاز: *{user_points}*\n\n"
        f"هر امتیاز = یک شانس بیشتر!\nچند امتیاز می‌خواهید خرج کنید؟",
        reply_markup=inline_keyboard(buttons))


def spend_points_on_lottery(user_id: int, lottery_id: int, points_to_spend: int):
    """کسر امتیاز و ثبت ورودی‌ها در یک تراکنش اتمی.

    خروجی: (code, lottery_row) با code یکی از:
    'ok' | 'bad_amount' | 'not_found' (قرعه‌کشی نیست یا فعال نیست) | 'min_points' | 'insufficient'.
    هر خطای DB تراکنش را rollback می‌کند (نه امتیازی کم می‌شود نه ورودی ثبت می‌شود).
    """
    if points_to_spend not in LOTTERY_SPEND_OPTIONS:
        return "bad_amount", None
    now = datetime.now().isoformat()
    with get_db() as conn:
        # قفل نوشتن از ابتدا: وضعیت فعال قرعه‌کشی، موجودی و درج ورودی‌ها با draw هم‌زمان تداخل نکنند.
        conn.execute("BEGIN IMMEDIATE")
        lottery = conn.execute(
            "SELECT * FROM lotteries WHERE id=? AND status='active'", (lottery_id,)
        ).fetchone()
        if not lottery:
            return "not_found", None
        user = conn.execute("SELECT points FROM users WHERE user_id=?", (user_id,)).fetchone()
        balance = user["points"] if user else 0
        min_points = lottery["min_points"] or 0
        if min_points > 0 and balance < min_points:
            return "min_points", lottery
        if not _debit(conn, user_id, points_to_spend):
            return "insufficient", lottery
        conn.executemany(
            "INSERT INTO lottery_entries (lottery_id, user_id, entered_at) VALUES (?,?,?)",
            [(lottery_id, user_id, now)] * points_to_spend
        )
    return "ok", lottery


def handle_spend_lottery(query: dict, lottery_id: int, points_to_spend: int):
    """خرج کردن امتیاز در قرعه‌کشی"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    code, lottery = spend_points_on_lottery(user_id, lottery_id, points_to_spend)
    if code == "bad_amount":
        answer_callback(query["id"], "مقدار امتیاز نامعتبر است!", True)
        return
    if code == "not_found":
        answer_callback(query["id"], "قرعه‌کشی یافت نشد!", True)
        return
    if code == "min_points":
        answer_callback(query["id"], f"حداقل امتیاز لازم: {lottery['min_points']}", True)
        return
    if code == "insufficient":
        answer_callback(query["id"], "امتیاز کافی ندارید!", True)
        return

    edit_message(chat_id, msg_id,
        f"✅ *{points_to_spend} امتیاز خرج شد!*\n\n"
        f"🎪 «{md_escape(lottery['title'])}»\n"
        f"🎟 {points_to_spend} شانس به اسم شما ثبت شد!\n"
        f"💰 امتیاز باقی‌مانده: *{get_points(user_id)}*",
        reply_markup=inline_keyboard([
            [("🎟 شانس بیشتر", f"join_lottery_points:{lottery_id}")],
            [("🔙 بازگشت", "lottery_menu")]
        ]))
