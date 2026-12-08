"""
رابط مدیریت متغیرهای محیطی ربات.
"""

import heapq
import random
import threading
import time
from typing import List

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, delete_message, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import _send_plain, md_escape
from kodbot.config.constants import MAX_ENV_FILE_BYTES, MAX_ENV_VARS_PER_BOT
from kodbot.config.paths import TMP_EXPORT_DIR
from kodbot.core.logger import log
from kodbot.db.user_state import clear_state, get_state
from kodbot.handlers.hosting.common import (
    _back_cb,
    _load_bot_for_actor,
    _notify_owner_of_admin_action,
    abort_any_flow,
    start_managed_flow,
)
from kodbot.services.hosting.env_vars import (
    clear_bot_env_vars,
    delete_bot_env_var,
    list_bot_env_vars,
    mask_env_value,
    parse_env_text,
    set_bot_env_vars,
)
from kodbot.services.hosting.project import get_bot_row
from kodbot.services.hosting.staging import download_bale_file
from kodbot.utils.files import _md_code


SHOW_VALUE_SECONDS = 30

# حذف زمان‌بندی‌شده‌ی پیام‌های نمایش مقدار با یک ترد واحد (نه یک Timer برای هر کلیک).
_pending_deletes: list = []
_deletes_cv = threading.Condition()
_deleter_started = False


def _deleter_loop():
    while True:
        with _deletes_cv:
            while not _pending_deletes:
                _deletes_cv.wait()
            due, chat_id, mid = _pending_deletes[0]
            wait = due - time.monotonic()
            if wait > 0:
                _deletes_cv.wait(wait)
                continue
            heapq.heappop(_pending_deletes)
        try:
            delete_message(chat_id, mid)
        except Exception as e:
            log.warning(f"حذف پیام مقدار متغیر ناموفق: {type(e).__name__}")


def _schedule_delete(chat_id: int, mid: int, delay: float = SHOW_VALUE_SECONDS):
    global _deleter_started
    with _deletes_cv:
        heapq.heappush(_pending_deletes, (time.monotonic() + delay, chat_id, mid))
        if not _deleter_started:
            threading.Thread(target=_deleter_loop, name="env-value-deleter", daemon=True).start()
            _deleter_started = True
        _deletes_cv.notify()


def _env_restart_buttons(bot_id: int, admin_ctx: bool = False) -> dict:
    return inline_keyboard([
        [("♻️ ری‌استارت برای اعمال", f"admin_restart_bot:{bot_id}" if admin_ctx else f"restart_bot:{bot_id}")],
        [("🔐 متغیرها", f"bot_env:{bot_id}")]
    ])


def handle_bot_env(query: dict, bot_id: int):
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    abort_any_flow(uid)
    rows = list_bot_env_vars(bot_id)
    name = md_escape(bot["bot_name"])
    kb = []
    if rows:
        lines = [f"• `{r['key']}` = `{_md_code(mask_env_value(r['value']))}`" for r in rows]
        text = (f"🔐 *متغیرهای محیطی ربات {name}*\n\n{len(rows)} از {MAX_ENV_VARS_PER_BOT} متغیر\n\n"
                + "\n".join(lines) + "\n\nتغییرات در اجرای بعدی ربات اعمال می‌شود.")
        for r in rows:
            kb.append([(f"👁 {r['key']}", f"bot_env_show:{bot_id}:{r['key']}"),
                       (f"🗑 {r['key']}", f"bot_env_del:{bot_id}:{r['key']}")])
    else:
        text = (f"🔐 *متغیرهای محیطی ربات {name}*\n\nهنوز متغیری تعریف نشده.\n"
                f"مقدارها در کد با `os.environ.get(\"KEY\")` خوانده می‌شوند.")
    kb.append([("➕ افزودن/تغییر", f"bot_env_add:{bot_id}"), ("📄 ورود از فایل .env", f"bot_env_import:{bot_id}")])
    if rows:
        kb.append([("🗑 حذف همه", f"bot_env_clear:{bot_id}")])
    kb.append([("🔙 بازگشت", _back_cb(uid, bot))])
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(kb))


def handle_bot_env_add(query: dict, bot_id: int):
    uid = query["from"]["id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    start_managed_flow(uid, "bot_env_wait_text", {"bot_id": bot_id})
    edit_message(
        query["message"]["chat"]["id"], query["message"]["message_id"],
        "➕ *افزودن/تغییر متغیر*\n\nمتغیرها را به شکل `KEY=VALUE` بفرستید (هر خط یکی).\n\n"
        "مثال:\n`API_KEY=abc123`\n`ADMIN_ID=12345`\n\n"
        "🔒 پیام شما بلافاصله پس از دریافت پاک می‌شود. نام متغیر فقط حروف انگلیسی/عدد/آندرلاین (تا ۳۲ کاراکتر).",
        reply_markup=inline_keyboard([[("❌ انصراف", f"flow_cancel:{bot_id}")]]))


def handle_bot_env_import(query: dict, bot_id: int):
    uid = query["from"]["id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    start_managed_flow(uid, "bot_env_wait_file", {"bot_id": bot_id})
    edit_message(
        query["message"]["chat"]["id"], query["message"]["message_id"],
        "📄 *ورود از فایل .env*\n\nفایل `.env` (فرمت `KEY=VALUE`، کامنت با `#`، مقدار می‌تواند داخل کوتیشن باشد) را ارسال کنید.\n"
        "🔒 پیام شما پس از دریافت پاک می‌شود.",
        reply_markup=inline_keyboard([[("❌ انصراف", f"flow_cancel:{bot_id}")]]))


def _apply_env_pairs(chat_id: int, bot_id: int, pairs: dict, errors: List[str], admin_ctx: bool = False):
    if not pairs and not errors:
        send_message(chat_id, "❌ هیچ متغیر معتبری پیدا نشد. فرمت: `KEY=VALUE`")
        return
    res = set_bot_env_vars(bot_id, pairs) if pairs else {"added": [], "updated": [], "rejected": []}
    lines = ["🔐 *نتیجه*"]
    if res["added"]:
        lines.append("➕ افزوده شد: " + ", ".join(f"`{k}`" for k in res["added"]))
    if res["updated"]:
        lines.append("✏️ تغییر کرد: " + ", ".join(f"`{k}`" for k in res["updated"]))
    for k, why in res["rejected"]:
        lines.append(f"⛔ `{k}` رد شد: {why}")
    for e in errors[:8]:
        lines.append(f"⚠️ {e}")
    if res["added"] or res["updated"]:
        lines.append("\nتغییرات در اجرای بعدی اعمال می‌شود.")
    send_message(chat_id, "\n".join(lines), reply_markup=_env_restart_buttons(bot_id, admin_ctx))


def handle_bot_env_text(message: dict):
    uid = message["from"]["id"]
    chat_id = message["chat"]["id"]
    st = get_state(uid)
    bot_id = st["data"].get("bot_id")
    # پیام حاوی مقدار بلافاصله پاک می‌شود (best effort)
    try:
        delete_message(chat_id, message["message_id"])
    except Exception:
        pass
    bot = get_bot_row(bot_id) if bot_id else None
    if not bot or (bot["user_id"] != uid and not is_admin(uid)):
        clear_state(uid)
        send_message(chat_id, "❌ ربات یافت نشد.")
        return
    text = message.get("text")
    if not text:
        send_message(chat_id, "❌ لطفاً متن `KEY=VALUE` بفرستید.")
        return
    pairs, errors = parse_env_text(text)
    clear_state(uid)
    if pairs and bot["user_id"] != uid:
        _notify_owner_of_admin_action(uid, bot, "تغییر متغیرهای محیطی")
    _apply_env_pairs(chat_id, bot_id, pairs, errors, bot["user_id"] != uid)


def handle_bot_env_file(message: dict):
    uid = message["from"]["id"]
    chat_id = message["chat"]["id"]
    st = get_state(uid)
    bot_id = st["data"].get("bot_id")
    bot = get_bot_row(bot_id) if bot_id else None
    if not bot or (bot["user_id"] != uid and not is_admin(uid)):
        clear_state(uid)
        send_message(chat_id, "❌ ربات یافت نشد.")
        return
    document = message.get("document")
    if not document:
        send_message(chat_id, "📎 لطفاً فایل `.env` را ارسال کنید.")
        return
    tmp = TMP_EXPORT_DIR / f"env_{uid}_{int(time.time())}_{random.randint(1000, 9999)}"
    try:
        dl = download_bale_file(document["file_id"], tmp, MAX_ENV_FILE_BYTES)
        try:
            delete_message(chat_id, message["message_id"])
        except Exception:
            pass
        if not dl["ok"]:
            send_message(chat_id, f"❌ {dl['error']}")
            return
        content = tmp.read_text(encoding="utf-8", errors="ignore")
    finally:
        tmp.unlink(missing_ok=True)
    pairs, errors = parse_env_text(content)
    clear_state(uid)
    if pairs and bot["user_id"] != uid:
        _notify_owner_of_admin_action(uid, bot, "تغییر متغیرهای محیطی")
    _apply_env_pairs(chat_id, bot_id, pairs, errors, bot["user_id"] != uid)


def handle_bot_env_show(query: dict, bot_id: int, key: str):
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    rows = {r["key"]: r["value"] for r in list_bot_env_vars(bot_id)}
    if key not in rows:
        answer_callback(query["id"], "متغیر پیدا نشد.", True)
        return
    res = _send_plain(chat_id, f"🔑 {key}\n\n{rows[key]}\n\n⏳ این پیام ۳۰ ثانیه‌ی دیگر خودکار پاک می‌شود.")
    if res.get("ok"):
        _schedule_delete(chat_id, res["result"]["message_id"])


def handle_bot_env_del(query: dict, bot_id: int, key: str):
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    edit_message(
        query["message"]["chat"]["id"], query["message"]["message_id"],
        f"⚠️ متغیر `{_md_code(key)}` حذف شود؟",
        reply_markup=inline_keyboard([
            [("✅ بله، حذف شود", f"bot_env_del_ok:{bot_id}:{key}")],
            [("❌ انصراف", f"bot_env:{bot_id}")]
        ]))


def handle_bot_env_del_ok(query: dict, bot_id: int, key: str):
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    delete_bot_env_var(bot_id, key)
    admin_ctx = bot["user_id"] != query["from"]["id"]
    if admin_ctx:
        _notify_owner_of_admin_action(query["from"]["id"], bot, "حذف متغیر محیطی")
    edit_message(
        query["message"]["chat"]["id"], query["message"]["message_id"],
        f"✅ متغیر `{_md_code(key)}` حذف شد.\n\nتغییرات در اجرای بعدی اعمال می‌شود.",
        reply_markup=_env_restart_buttons(bot_id, admin_ctx))


def handle_bot_env_clear(query: dict, bot_id: int):
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    edit_message(
        query["message"]["chat"]["id"], query["message"]["message_id"],
        "⚠️ *حذف همه‌ی متغیرهای محیطی؟*\n\nاین عمل برگشت‌پذیر نیست.",
        reply_markup=inline_keyboard([
            [("✅ بله، همه حذف شود", f"bot_env_clear_ok:{bot_id}")],
            [("❌ انصراف", f"bot_env:{bot_id}")]
        ]))


def handle_bot_env_clear_ok(query: dict, bot_id: int):
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    n = clear_bot_env_vars(bot_id)
    admin_ctx = bot["user_id"] != query["from"]["id"]
    if admin_ctx:
        _notify_owner_of_admin_action(query["from"]["id"], bot, "حذف همه‌ی متغیرهای محیطی")
    edit_message(
        query["message"]["chat"]["id"], query["message"]["message_id"],
        f"✅ {n} متغیر حذف شد.\n\nتغییرات در اجرای بعدی اعمال می‌شود.",
        reply_markup=_env_restart_buttons(bot_id, admin_ctx))
