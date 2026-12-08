"""
پیام همگانی.
"""

from datetime import datetime

from kodbot.access.admins import is_admin
from kodbot.bale.client import edit_message, send_message
from kodbot.db.connection import get_db
from kodbot.db.user_state import pop_state_if, set_state
from kodbot.handlers.admin import audit_admin_action, cancel_markup
from kodbot.services.broadcast import start_broadcast

_MEDIA_KINDS = ("document", "photo", "video", "audio", "voice", "animation", "sticker")


def _extract_media(message: dict):
    for kind in _MEDIA_KINDS:
        if kind in message:
            item = message[kind][-1] if kind == "photo" else message[kind]
            return {"kind": kind, "file_id": item["file_id"]}
    return None


def handle_broadcast_msg(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(user_id):
        return
    set_state(user_id, "broadcast_waiting_msg")
    edit_message(chat_id, msg_id, "📢 *پیام همگانی*\n\nپیام یا محتوای مورد نظر را ارسال کنید:\n"
                                  "(متن، فایل، عکس، ویدیو، صدا، گیف یا استیکر — فقط یک پیام؛ آلبوم پشتیبانی نمی‌شود)",
                 reply_markup=cancel_markup())


def handle_broadcast_content(message: dict):
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    if not is_admin(user_id):
        return
    text = message.get("text") or message.get("caption") or ""
    media = _extract_media(message)
    if not text.strip() and not media:
        send_message(chat_id, "❌ این نوع پیام (مثلاً مکان یا مخاطب) پشتیبانی نمی‌شود؛ متن یا رسانه بفرستید.",
                     reply_markup=cancel_markup())
        return
    # تصاحب اتمی پیش از ارسال: پیام‌های هم‌زمان (عکس‌های یک آلبوم، ارسال دوباره) همگانی دوم نمی‌سازند.
    if pop_state_if(user_id, "broadcast_waiting_msg") is None:
        return
    audit_admin_action(user_id, "broadcast", None, f"media={media['kind'] if media else 'none'}")

    def record(ok: int, fail: int):
        now = datetime.now().isoformat()
        with get_db() as conn:
            conn.execute("INSERT INTO news_items (content, broadcasted, created_at, broadcasted_at) VALUES (?,?,?,?)",
                         (text or "[رسانه]", 1 if ok else 0, now, now if ok else None))

    send_message(chat_id, "⏳ ارسال همگانی در پس‌زمینه شروع شد؛ نتیجه پس از پایان اعلام می‌شود.")
    start_broadcast(text, parse_mode="Markdown", media=media, retries=3,
                    notify_chat_id=chat_id, label="پیام همگانی", on_done=record)
