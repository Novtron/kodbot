"""
سرگرمی: ترکیب ایموجی، یونیکد و ایموجی به GIF.

هر جست‌وجو چند درخواست HTTP در نخ پردازش آپدیت می‌زند؛ برای اینکه چند کاربر (یا پیام‌های پیاپی یک
کاربر) همه‌ی نخ‌ها را اشغال نکنند، هر کاربر یک درخواست هم‌زمان با فاصله‌ی حداقل و کل سیستم تعداد
محدودی درخواست هم‌زمان دارد.
"""

import threading
import time

from kodbot.bale.client import api, delete_message, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.core.logger import log
from kodbot.db.user_state import clear_state, set_state
from kodbot.services.emoji import _emoji_to_gif_url, _extract_emojis, _fetch_image, _find_kitchen_url

EMOJI_COOLDOWN_SECONDS = 3.0
EMOJI_MAX_CONCURRENT = 3

_emoji_slots = threading.BoundedSemaphore(EMOJI_MAX_CONCURRENT)
_emoji_users_lock = threading.Lock()
_emoji_busy_users = set()
_emoji_last_request = {}

_WAIT_TEXT = "⏳ لطفاً چند ثانیه صبر کنید و دوباره بفرستید."


def _acquire_emoji_slot(user_id: int) -> bool:
    now = time.monotonic()
    with _emoji_users_lock:
        last = _emoji_last_request.get(user_id)
        if user_id in _emoji_busy_users or (last is not None and now - last < EMOJI_COOLDOWN_SECONDS):
            return False
        if not _emoji_slots.acquire(blocking=False):
            return False
        _emoji_busy_users.add(user_id)
        _emoji_last_request[user_id] = now
        if len(_emoji_last_request) > 1000:
            for uid, ts in list(_emoji_last_request.items()):
                if now - ts >= EMOJI_COOLDOWN_SECONDS:
                    del _emoji_last_request[uid]
    return True


def _release_emoji_slot(user_id: int) -> None:
    with _emoji_users_lock:
        _emoji_busy_users.discard(user_id)
    _emoji_slots.release()


def handle_emoji_mixer_menu(query: dict):
    """منوی اصلی ترکیبگر ایموجی"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    set_state(user_id, "emoji_mix_waiting")

    edit_message(
        chat_id, msg_id,
        "🎨 *ترکیبگر ایموجی*\n\n"
        "دو ایموجی را کنار هم بنویس تا یک تصویر ترکیبی بسازم!\n\n"
        "📝 *نحوه استفاده:*\n"
        "فقط دو ایموجی بفرست، مثلاً:\n"
        "`😀🔥` یا `😂💀` یا `🐱🍕`\n\n"
        "⚡ از پایگاه داده Google Emoji Kitchen استفاده می‌شود\n"
        "🎯 بیش از ۵۰۰۰ ترکیب پشتیبانی می‌شود",
        reply_markup=inline_keyboard([
            [("💡 نمونه ترکیب‌ها", "emoji_mixer_help")],
            [("🔙 بازگشت", "main_menu")]
        ])
    )


def handle_emoji_mixer_help(query: dict):
    """نمایش نمونه ترکیب‌ها"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    edit_message(
        chat_id, msg_id,
        "💡 *نمونه ترکیب‌های جالب:*\n\n"
        "😀🔥 — صورت خندان + آتش\n"
        "😂💀 — خنده + جمجمه\n"
        "🐱🍕 — گربه + پیتزا\n"
        "😍🌈 — عاشق + رنگین‌کمان\n"
        "👻🎃 — روح + کدو\n"
        "🦊🌸 — روباه + گل\n"
        "😎🍦 — کول + بستنی\n"
        "🤡💔 — دلقک + قلب شکسته\n\n"
        "هر دو ایموجی را کنار هم بفرست:",
        reply_markup=inline_keyboard([
            [("🔙 بازگشت به ترکیبگر", "emoji_mixer")]
        ])
    )


def _mix_and_send(chat_id: int, user_id: int, e1: str, e2: str) -> None:
    waiting_msg = send_message(chat_id, f"⏳ در حال ترکیب {e1} و {e2} ...")
    url = _find_kitchen_url(e1, e2)
    if waiting_msg.get("ok"):
        delete_message(chat_id, waiting_msg["result"]["message_id"])

    if not url:
        send_message(
            chat_id,
            f"😔 ترکیب {e1}+{e2} در پایگاه داده موجود نیست.\n\n"
            "💡 ایموجی‌های صورت بیشترین ترکیب را دارند.\n"
            "مثلاً: `😀🔥`، `😂💀`، `😍🌈`",
            reply_markup=inline_keyboard([
                [("🔄 دوباره", "emoji_mixer")],
                [("💡 نمونه‌ها", "emoji_mixer_help"), ("🔙 بازگشت", "main_menu")]
            ])
        )
        clear_state(user_id)
        return

    image = _fetch_image(url)
    if not image:
        send_message(
            chat_id,
            f"❌ خطا در ترکیب {e1}+{e2}. دوباره امتحان کن.",
            reply_markup=inline_keyboard([
                [("🔄 دوباره", "emoji_mixer"), ("🔙 بازگشت", "main_menu")]
            ])
        )
        clear_state(user_id)
        return

    res = api("sendSticker", {"chat_id": chat_id}, files={"sticker": ("emoji.png", image)})
    # اگه استیکر قبول نشد، عکس بفرست
    if not res or not res.get("ok"):
        api("sendPhoto", {"chat_id": chat_id, "caption": f"🎨 {e1}+{e2}"}, files={"photo": ("emoji.png", image)})

    # state حفظ می‌شود تا کاربر بتواند جفت بعدی را بفرستد.
    send_message(
        chat_id,
        f"✅ ترکیب {e1}+{e2} آماده شد!\n\nدو ایموجی دیگر بفرست:",
        reply_markup=inline_keyboard([
            [("🔄 ترکیب جدید", "emoji_mixer")],
            [("🔙 منوی اصلی", "main_menu")]
        ])
    )


def handle_emoji_mix_input(message: dict):
    """پردازش ورودی کاربر و ترکیب ایموجی‌ها"""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    text = (message.get("text") or "").strip()

    emojis = _extract_emojis(text)

    if len(emojis) < 2:
        send_message(
            chat_id,
            "❌ لطفاً *دقیقاً دو ایموجی* بفرست.\n\n"
            "مثال: `😀🔥` یا `😂💀`",
            reply_markup=inline_keyboard([
                [("💡 نمونه‌ها", "emoji_mixer_help"), ("🔙 بازگشت", "main_menu")]
            ])
        )
        return

    if not _acquire_emoji_slot(user_id):
        send_message(chat_id, _WAIT_TEXT)
        return
    try:
        _mix_and_send(chat_id, user_id, emojis[0], emojis[1])
    except Exception:
        log.exception("emoji mix error")
        send_message(chat_id, "❌ خطا در ترکیب. دوباره امتحان کن.")
        clear_state(user_id)
    finally:
        _release_emoji_slot(user_id)


def handle_unicode_fun_menu(query: dict):
    """منوی سرگرمی یونیکد"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    edit_message(
        chat_id, msg_id,
        "🎭 *سرگرمی یونیکد*\n\n"
        "با ایموجی‌ها کارهای جالب انجام بده!\n\n"
        "🖼 *ایموجی به GIF* — هر ایموجی رو به انیمیشن تبدیل کن\n"
        "🎨 *ترکیبگر ایموجی* — دو ایموجی رو با هم ترکیب کن",
        reply_markup=inline_keyboard([
            [("🖼 ایموجی به GIF", "emoji_to_gif"), ("🎨 ترکیب ایموجی", "emoji_mixer")],
            [("🔙 بازگشت", "assistant_code_menu")]
        ])
    )


def handle_emoji_to_gif_menu(query: dict):
    """منوی ایموجی به GIF"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    set_state(user_id, "emoji_to_gif_waiting")
    edit_message(
        chat_id, msg_id,
        "🖼 *ایموجی به GIF*\n\n"
        "یک ایموجی بفرست تا انیمیشن GIF آن را برایت بفرستم!\n\n"
        "مثال: `😂` یا `🔥` یا `❤️`\n\n"
        "⚡ از Noto Emoji گوگل استفاده می‌شود",
        reply_markup=inline_keyboard([
            [("🔙 بازگشت", "unicode_fun_menu")]
        ])
    )


def _send_emoji_gif(chat_id: int, user_id: int, emoji: str) -> None:
    gif = _fetch_image(_emoji_to_gif_url(emoji), timeout=8.0)
    if not gif:
        send_message(
            chat_id,
            f"😔 متأسفانه GIF برای {emoji} پیدا نشد.\nایموجی دیگری امتحان کن.",
            reply_markup=inline_keyboard([
                [("🔄 دوباره", "emoji_to_gif")],
                [("🔙 بازگشت", "unicode_fun_menu")]
            ])
        )
        clear_state(user_id)
        return

    api("sendAnimation", {"chat_id": chat_id, "caption": f"🎬 {emoji}"}, files={"animation": ("emoji.gif", gif)})
    send_message(
        chat_id,
        "✅ ایموجی دیگری بفرست:",
        reply_markup=inline_keyboard([
            [("🎨 ترکیب ایموجی", "emoji_mixer")],
            [("🔙 بازگشت", "unicode_fun_menu")]
        ])
    )


def handle_emoji_to_gif_input(message: dict):
    """پردازش ایموجی و ارسال GIF"""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    text = (message.get("text") or "").strip()

    emojis = _extract_emojis(text)
    if not emojis:
        send_message(
            chat_id,
            "❌ لطفاً یک ایموجی بفرست.\nمثال: `😂` یا `🔥`",
            reply_markup=inline_keyboard([
                [("🔙 بازگشت", "unicode_fun_menu")]
            ])
        )
        return

    if not _acquire_emoji_slot(user_id):
        send_message(chat_id, _WAIT_TEXT)
        return
    try:
        _send_emoji_gif(chat_id, user_id, emojis[0])
    except Exception:
        log.exception("emoji_to_gif error")
        send_message(chat_id, "❌ خطا در ساخت GIF. دوباره امتحان کن.")
        clear_state(user_id)
    finally:
        _release_emoji_slot(user_id)
