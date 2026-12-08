"""
منوی ربات‌ها، اطلاعات ربات، توقف/ری‌استارت/استقرار دوباره/حذف.
"""

import json
import os
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import glass_keyboard, inline_keyboard
from kodbot.bale.messaging import _edit_md_safe, _send_document_big, md_escape
from kodbot.config.constants import MANAGEABLE_STATUSES, MB
from kodbot.config.paths import BOTS_DIR, TMP_EXPORT_DIR
from kodbot.config.settings import BALE_UPLOAD_LIMIT_MB
from kodbot.core.background import _run_async
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.handlers.admin.bots import handle_admin_bot_detail, handle_admin_bots_menu
from kodbot.handlers.hosting.common import (
    BOT_STATUS_MAP,
    _back_cb,
    _load_bot_for_actor,
    _log_cb,
    _notify_owner_of_admin_action,
    _status_dot,
)
from kodbot.services.hosting.db_files import _snapshot_or_copy, is_db_file_name, is_db_side_file_name
from kodbot.services.hosting.errors import BUSY_MESSAGE, BotBusyError
from kodbot.services.hosting.lifecycle import (
    delete_bot_service,
    redeploy_bot_service,
    restart_bot_service,
    stop_bot_service,
)
from kodbot.services.hosting.locks import bot_op_lock
from kodbot.services.hosting.process import get_bot_resources
from kodbot.services.hosting.project import get_bot_row
from kodbot.services.hosting.requirements import format_install_report
from kodbot.utils.files import _is_within, _md_code, fmt_size, sanitize_filename


def handle_bots_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        bots = conn.execute(
            "SELECT * FROM deployed_bots WHERE user_id=? ORDER BY id DESC",
            (user_id,)
        ).fetchall()

    if not bots:
        edit_message(
            chat_id, msg_id,
            "🤖 *ربات‌های شما*\n\nهنوز هیچ ربات مستقری ندارید.",
            reply_markup=inline_keyboard([
                [("🚀 استقرار", "deploy_new")],
                [("🔙 بازگشت", "main_menu")]
            ])
        )
        return

    items = [{"label": f"{_status_dot(b['status'])} {b['bot_name']}", "id": b["id"]} for b in bots]
    kb = glass_keyboard(items, "bot_info", cols=2)
    kb["inline_keyboard"].append([{"text": "🔙 بازگشت", "callback_data": "main_menu"}])

    edit_message(
        chat_id, msg_id,
        f"🤖 *ربات‌های شما* ({len(bots)} ربات)\n\nروی نام ربات بزنید:",
        reply_markup=kb
    )


def handle_bot_monitor(query: dict, bot_id: int):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        bot = conn.execute(
            "SELECT bot_name FROM deployed_bots WHERE id=? AND user_id=?",
            (bot_id, user_id)
        ).fetchone()

    if not bot:
        send_message(chat_id, "❌ ربات یافت نشد!")
        return

    resources = get_bot_resources(bot_id)

    text = (
        f"📊 *مانیتور: {md_escape(bot['bot_name'])}*\n\n"
        f"💾 حافظه: *{resources['memory']:.2f} MB*\n"
        f"⚡ پردازنده: *{resources['cpu']}%*\n"
        f"🔴 وضعیت: *{resources['status']}*"
    )

    edit_message(chat_id, msg_id, text,
        reply_markup=inline_keyboard([[("🔄 بروزرسانی", f"bot_monitor:{bot_id}"), ("🔙 بازگشت", "bots_menu")]])
    )


# پیش از فشرده‌سازی: پوشه‌ای بزرگ‌تر از این ضریبِ سقف آپلود بله اصلاً zip نمی‌شود (Volume پر نشود).
EXPORT_MAX_RAW_FACTOR = 4


def handle_bot_full_export(query: dict, bot_id: int):
    """خروجی ZIP کامل ربات (کد، snapshot دیتابیس‌ها، لاگ و اطلاعات) برای صاحب ربات و مدیر."""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    bot = get_bot_row(bot_id)
    if not bot or (bot["user_id"] != user_id and not is_admin(user_id)):
        answer_callback(query["id"], "❌ ربات یافت نشد!", True)
        return
    answer_callback(query["id"], "⏳ در حال آماده‌سازی خروجی...", False)
    _run_async(_do_full_export, chat_id, user_id, bot_id)


def _export_files(bot, bot_dir: Path) -> list:
    """فایل‌های واقعی داخل پوشه‌ی ربات (symlink و بیرون از پوشه رد). اگر پوشه خودِ BOTS_DIR یا بیرون از آن باشد
    (داده‌ی قدیمی)، فقط فایل اصلی و فایل‌های اضافه‌ی ثبت‌شده‌ی همین ربات."""
    if _is_within(bot_dir, BOTS_DIR) and bot_dir.resolve() != BOTS_DIR.resolve():
        candidates = sorted(bot_dir.rglob("*"))
    else:
        try:
            extra = json.loads(bot["extra_files"] or "[]")
        except (json.JSONDecodeError, TypeError):
            extra = []
        candidates = [Path(p) for p in [bot["file_path"], *extra] if p]
    return [f for f in candidates if f.is_file() and not f.is_symlink() and _is_within(f, bot_dir)]


def _do_full_export(chat_id: int, uid: int, bot_id: int):
    tmp = None
    try:
        with bot_op_lock(bot_id):       # ربات اجرا می‌ماند؛ هم‌زمان با عملیات دیگر روی همین ربات اجرا نمی‌شود
            bot = get_bot_row(bot_id)
            if not bot:
                send_message(chat_id, "❌ ربات یافت نشد.")
                return
            limit = BALE_UPLOAD_LIMIT_MB * MB
            bot_dir = Path(bot["file_path"]).parent if bot["file_path"] and os.path.exists(bot["file_path"]) else None
            files = _export_files(bot, bot_dir) if bot_dir else []
            raw = sum(f.stat().st_size for f in files)
            if raw > EXPORT_MAX_RAW_FACTOR * limit:
                send_message(chat_id, f"❌ حجم پوشه‌ی ربات ({fmt_size(raw)}) برای خروجی در بله بیش از حد است "
                                      f"(سقف آپلود {fmt_size(limit)}). دیتابیس را جداگانه از بخش «🗄 دیتابیس» بگیرید.")
                return
            with get_db() as conn:
                libs = [dict(r) for r in conn.execute(
                    "SELECT library_name, status, installed_at FROM library_installs WHERE user_id=?",
                    (bot["user_id"],)).fetchall()]
            tmp = Path(tempfile.mkdtemp(dir=str(TMP_EXPORT_DIR)))
            zip_path = tmp / f"{sanitize_filename(bot['bot_name'], 'bot')}_export.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for f in files:
                    rel = f.relative_to(bot_dir).as_posix()
                    if is_db_side_file_name(f.name):
                        continue                    # -wal/-shm داخل snapshot سازگار آمده است
                    if is_db_file_name(f.name):
                        snap = tmp / "snap" / rel
                        _snapshot_or_copy(f, snap)  # کپی خام دیتابیسِ در حال نوشتن ممکن است ناسازگار باشد
                        zf.write(snap, arcname=f"code/{rel}")
                    else:
                        zf.write(f, arcname=f"code/{rel}")
                if bot["log_file"] and os.path.exists(bot["log_file"]):
                    zf.write(bot["log_file"], arcname="logs/bot.log")
                info = {
                    "bot_name": bot["bot_name"],
                    "status": bot["status"],
                    "deployed_at": bot["deployed_at"],
                    "last_started": bot["last_started"],
                    "libraries": libs,
                    "exported_at": datetime.now().isoformat()
                }
                zf.writestr("bot_info.json", json.dumps(info, ensure_ascii=False, indent=2))
        size = zip_path.stat().st_size
        if size > limit:
            send_message(chat_id, f"❌ حجم خروجی ({fmt_size(size)}) بیشتر از سقف آپلود بله ({fmt_size(limit)}) است.")
            return
        sent = _send_document_big(chat_id, str(zip_path),
                                  f"📦 خروجی کامل ربات {bot['bot_name']}\nشامل: کد، دیتابیس، لاگ و اطلاعات کتابخانه‌ها")
        if not sent.get("ok"):
            send_message(chat_id, "❌ ارسال فایل خروجی به بله ناموفق بود؛ دوباره تلاش کنید.")
        elif bot["user_id"] != uid:
            log.info(f"مدیر {uid} از ربات {bot_id} ({bot['bot_name']!r}) خروجی ZIP گرفت.")
    except BotBusyError:
        send_message(chat_id, BUSY_MESSAGE)
    except Exception as e:
        log.error(f"خروجی ZIP ربات {bot_id} ناموفق: {type(e).__name__}: {e}")
        send_message(chat_id, f"❌ ساخت خروجی ناموفق بود ({type(e).__name__}).")
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def handle_bot_info(query: dict, bot_id: int):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        bot = conn.execute(
            "SELECT * FROM deployed_bots WHERE id=? AND user_id=?",
            (bot_id, user_id)
        ).fetchone()

    if not bot:
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return

    status = BOT_STATUS_MAP.get(bot["status"], bot["status"])
    try:
        version = bot["deploy_version"] or 1
    except (KeyError, IndexError):
        version = 1

    edit_message(
        chat_id, msg_id,
        f"🤖 *{md_escape(bot['bot_name'])}*\n\n"
        f"وضعیت: {status}\n"
        f"مستقر شده: {bot['deployed_at'] or 'هنوز نه'}\n"
        f"فایل: `{_md_code(Path(bot['file_path']).name) if bot['file_path'] else 'ندارد'}`\n"
        f"نسخه‌ی استقرار: {version}",
        reply_markup=inline_keyboard([
            [("📋 مشاهده لاگ", f"view_log:{bot_id}"), ("⏹ توقف", f"stop_bot:{bot_id}")],
            [("♻️ ری‌استارت", f"restart_bot:{bot_id}"), ("🔁 استقرار دوباره", f"bot_redeploy:{bot_id}")],
            [("🚀 استقرار جدید", f"bot_update:{bot_id}"), ("🗄 دیتابیس", f"bot_db:{bot_id}")],
            [("🔐 متغیرهای محیطی", f"bot_env:{bot_id}"), ("📦 خروجی کامل (ZIP)", f"bot_full_export:{bot_id}")],
            [("🗑 حذف ربات", f"delete_bot_confirm:{bot_id}")],
            [("🔙 لیست ربات‌ها", "bots_menu")]
        ])
    )


def handle_stop_bot(query: dict, bot_id: int):
    user_id = query["from"]["id"]
    bot = get_bot_row(bot_id)
    if not bot or bot["user_id"] != user_id:
        answer_callback(query["id"], "❌ ربات یافت نشد!", True)
        return
    res = stop_bot_service(bot_id, owner_id=user_id)
    if res["ok"]:
        answer_callback(query["id"], "✅ ربات متوقف شد.")
    else:
        answer_callback(query["id"], res["error"], True)


def handle_restart_bot(query: dict, bot_id: int):
    """♻️ ری‌استارت (کاربر): داخل قفل/نگهداری و با build_bot_env"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    bot = get_bot_row(bot_id)
    if not bot or bot["user_id"] != user_id:
        answer_callback(query["id"], "❌ ربات یافت نشد!", True)
        return
    res = restart_bot_service(bot_id, owner_id=user_id)
    if not res["ok"]:
        answer_callback(query["id"], "❌ " + res["error"], True)
        if not res["busy"]:
            edit_message(
                chat_id, msg_id, f"❌ *راه‌اندازی مجدد ناموفق بود*\n\n{md_escape(res['error'])}",
                reply_markup=inline_keyboard([
                    [("📋 مشاهده لاگ", f"view_log:{bot_id}"), ("🔁 استقرار دوباره", f"bot_redeploy:{bot_id}")],
                    [("🔙 لیست ربات‌ها", "bots_menu")]
                ])
            )
        return
    answer_callback(query["id"], "✅ ربات مجدداً راه‌اندازی شد.")
    edit_message(
        chat_id, msg_id,
        f"♻️ *راه‌اندازی مجدد موفق!*\n\n"
        f"🤖 ربات *{md_escape(bot['bot_name'])}* مجدداً راه‌اندازی شد.\n"
        f"✅ وضعیت: در حال اجرا",
        reply_markup=inline_keyboard([
            [("📋 مشاهده لاگ", f"view_log:{bot_id}"), ("⏹ توقف", f"stop_bot:{bot_id}")],
            [("🔙 لیست ربات‌ها", "bots_menu")]
        ])
    )


def handle_bot_redeploy(query: dict, bot_id: int):
    """🔁 استقرار دوباره — صفحه‌ی تأیید (مرحله‌ی اول از دو مرحله)"""
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    if bot["status"] not in MANAGEABLE_STATUSES:
        answer_callback(query["id"], "ربات باید تأیید شده باشد.", True)
        return
    edit_message(
        chat_id, msg_id,
        f"🔁 *استقرار دوباره‌ی {md_escape(bot['bot_name'])}*\n\n"
        f"همان کد تأییدشده‌ی ذخیره‌شده دوباره اجرا می‌شود:\n"
        f"• ربات متوقف می‌شود\n"
        f"• کتابخانه‌ها نصب/بررسی می‌شوند (تا ۲ دقیقه)\n"
        f"• شمارنده‌های راه‌اندازی مجدد ریست می‌شود (برای رباتِ «⚠️ خطا» مفید است)\n"
        f"• ربات اجرا می‌شود\n\n"
        f"🗄 دیتابیس و متغیرهای محیطی دست نمی‌خورند. نیازی به تأیید مدیر نیست.",
        reply_markup=inline_keyboard([
            [("✅ بله، استقرار دوباره", f"bot_redeploy_ok:{bot_id}")],
            [("❌ انصراف", _back_cb(uid, bot))]
        ])
    )


def handle_bot_redeploy_ok(query: dict, bot_id: int):
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    admin_ctx = bot["user_id"] != uid
    edit_message(chat_id, msg_id, f"⏳ در حال استقرار دوباره‌ی *{md_escape(bot['bot_name'])}* ...\n(ممکن است تا چند دقیقه طول بکشد)")
    _run_async(_do_redeploy, chat_id, msg_id, uid, bot, admin_ctx)


def _do_redeploy(chat_id, msg_id, uid, bot, admin_ctx: bool):
    bot_id = bot["id"]
    res = redeploy_bot_service(bot_id, owner_id=None if admin_ctx else uid, enforce_plan_limit=not admin_ctx)
    kb_back = [("📋 مشاهده لاگ", _log_cb(uid, bot))]
    if res["ok"]:
        text = f"✅ *استقرار دوباره انجام شد*\n\n🤖 ربات *{md_escape(bot['bot_name'])}* با کد ذخیره‌شده اجرا شد."
        report = format_install_report(res.get("install"))
        if report:
            text += "\n" + report
        if admin_ctx:
            _notify_owner_of_admin_action(uid, bot, "استقرار دوباره")
    elif res["busy"]:
        text = res["error"]
    elif res.get("no_file"):
        text = ("❌ *فایل ربات روی سرور پیدا نشد.*\n\n"
                "برای ارسال دوباره‌ی کد از دکمه‌ی «🚀 استقرار جدید» در منوی ربات استفاده کنید.")
    else:
        text = f"❌ *استقرار دوباره ناموفق بود*\n\n{md_escape(res['error'])}"
        if res.get("log_tail"):
            text += f"\n\n📋 آخرین خطوط لاگ:\n`{_md_code(res['log_tail'])[:900]}`"
    _edit_md_safe(chat_id, msg_id, text, inline_keyboard([kb_back, [("🔙 بازگشت", _back_cb(uid, bot))]]))


def handle_admin_redeploy_bot(query: dict, bot_id: int):
    if not is_admin(query["from"]["id"]):
        return
    handle_bot_redeploy(query, bot_id)


def handle_delete_bot_confirm(query: dict, bot_id: int):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    bot = get_bot_row(bot_id)
    if not bot or bot["user_id"] != user_id:
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return
    edit_message(
        chat_id, msg_id,
        f"⚠️ *آیا مطمئن هستید؟*\n\nمی‌خواهید ربات *{md_escape(bot['bot_name'])}* را حذف کنید؟\n\n"
        f"🗑 پوشه‌ی کامل ربات (کد و *دیتابیس*)، متغیرهای محیطی و بکاپ‌های آن حذف می‌شود.\n"
        f"این عمل برگشت‌پذیر نیست! اگر به داده‌های ربات نیاز دارید، پیش از حذف دیتابیس را دانلود کنید.",
        reply_markup=inline_keyboard([
            [("📥 دانلود دیتابیس قبل از حذف", f"bot_db_dl:{bot_id}")],
            [("✅ بله، حذف شود", f"delete_bot_final:{bot_id}")],
            [("❌ خیر، انصراف", f"bot_info:{bot_id}")]
        ])
    )


def handle_delete_bot_final(query: dict, bot_id: int):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    bot = get_bot_row(bot_id)
    if not bot or bot["user_id"] != user_id:
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return
    res = delete_bot_service(bot_id, owner_id=user_id)
    if res["busy"]:
        answer_callback(query["id"], BUSY_MESSAGE, True)
        return
    if not res["ok"]:
        answer_callback(query["id"], res["error"], True)
        return
    note = "\nℹ️ پوشه‌ی ربات با ربات دیگری مشترک بود و دست نخورد." if res["folder_shared"] else ""
    edit_message(
        chat_id, msg_id,
        f"✅ ربات *{md_escape(bot['bot_name'])}* با موفقیت حذف شد.{note}",
        reply_markup=inline_keyboard([[("🔙 لیست ربات‌ها", "bots_menu")]])
    )


def handle_admin_delete_bot(query: dict, bot_id: int):
    """حذف ربات توسط ادمین — چون حذف حالا پوشه و دیتابیس را هم پاک می‌کند، اول تأیید گرفته می‌شود"""
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        return
    bot = get_bot_row(bot_id)
    if not bot:
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return
    edit_message(
        chat_id, msg_id,
        f"⚠️ *حذف ربات {md_escape(bot['bot_name'])}؟*\n\n"
        f"پوشه‌ی کامل ربات (کد و دیتابیس)، متغیرهای محیطی و بکاپ‌ها پاک می‌شود و برگشت‌پذیر نیست.",
        reply_markup=inline_keyboard([
            [("📥 دانلود دیتابیس", f"bot_db_dl:{bot_id}")],
            [("✅ بله، حذف شود", f"admin_delete_bot_ok:{bot_id}")],
            [("❌ انصراف", f"admin_bot_detail:{bot_id}")]
        ])
    )


def handle_admin_delete_bot_ok(query: dict, bot_id: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    res = delete_bot_service(bot_id)
    if res["busy"]:
        answer_callback(query["id"], BUSY_MESSAGE, True)
        return
    if not res["ok"]:
        answer_callback(query["id"], res["error"], True)
        return
    bot = res["bot"]
    if bot and bot["user_id"] != admin_id:
        send_message(bot["user_id"], f"ℹ️ ربات *{md_escape(bot['bot_name'])}* توسط مدیر کدبات حذف شد.")
    answer_callback(query["id"], "✅ ربات حذف شد.", True)
    handle_admin_bots_menu(query)


def handle_admin_stop_bot(query: dict, bot_id: int):
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    res = stop_bot_service(bot_id)
    answer_callback(query["id"], "✅ ربات متوقف شد." if res["ok"] else res["error"], True)
    if res["ok"]:
        handle_admin_bot_detail(query, bot_id)


def handle_admin_restart_bot(query: dict, bot_id: int):
    """راه‌اندازی مجدد ربات توسط ادمین (سقف پلن صاحب ربات برای ادمین اعمال نمی‌شود)"""
    admin_id = query["from"]["id"]
    if not is_admin(admin_id):
        return
    if not get_bot_row(bot_id):
        answer_callback(query["id"], "❌ ربات یافت نشد!", True)
        return
    res = restart_bot_service(bot_id, enforce_plan_limit=False)
    answer_callback(query["id"], "✅ ربات مجدداً راه‌اندازی شد." if res["ok"] else "❌ " + res["error"], True)
    if res["ok"]:
        handle_admin_bot_detail(query, bot_id)
