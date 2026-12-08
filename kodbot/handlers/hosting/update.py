"""
جریان آپدیت ربات موجود و تأیید/رد آن توسط مدیر.
"""

import json
import os
import random
import shutil
import string
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import _edit_md_safe, _send_document_big, _send_md_safe, _send_plain, md_escape
from kodbot.config import settings
from kodbot.config.constants import MANAGEABLE_STATUSES
from kodbot.config.paths import PENDING_UPDATES_DIR
from kodbot.core.background import _run_async
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, get_state
from kodbot.db.users import get_user
from kodbot.handlers.hosting.common import (
    CANCEL_FLOW_CALLBACK,
    _back_cb,
    _load_bot_for_actor,
    _log_cb,
    _notify_owner_of_admin_action,
    start_managed_flow,
)
from kodbot.handlers.hosting.upload import _handle_project_upload, upload_lock
from kodbot.services.hosting.code_analysis import summarize_project
from kodbot.services.hosting.control import _set_bot_fields
from kodbot.services.hosting.errors import BUSY_MESSAGE
from kodbot.services.hosting.logs import stream_logs
from kodbot.services.hosting.project import (
    build_manifest,
    diff_manifests,
    get_bot_manifest,
    get_bot_row,
    list_project_files,
)
from kodbot.services.hosting.requirements import format_install_report
from kodbot.services.hosting.staging import remove_staging, staging_root
from kodbot.services.hosting.updates import (
    apply_bot_update,
    claim_pending_request,
    finish_request,
    recover_stale_processing_requests,
)
from kodbot.utils.files import _is_within, _md_code


# بررسی «درخواست باز» و ثبت درخواست جدید برای یک ربات اتمیک باشد (صاحب و مدیر هم‌زمان).
_update_submit_guard = threading.Lock()


def _pending_update_for_bot(bot_id: int):
    # processing بی‌صاحب (کرش/ری‌استارت وسط اعمال) اول به صف برمی‌گردد تا ربات برای همیشه قفل نماند.
    recover_stale_processing_requests()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, data FROM pending_requests WHERE type='deploy_update' AND status IN ('pending','processing')"
        ).fetchall()
    for r in rows:
        try:
            if json.loads(r["data"]).get("bot_id") == bot_id:
                return r
        except (json.JSONDecodeError, TypeError):
            continue
    return None


def _remove_pending_dir(pending_dir) -> None:
    if pending_dir and _is_within(pending_dir, PENDING_UPDATES_DIR) \
            and Path(pending_dir).resolve() != PENDING_UPDATES_DIR.resolve():
        shutil.rmtree(pending_dir, ignore_errors=True)


def handle_bot_update(query: dict, bot_id: int):
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    if bot["status"] not in MANAGEABLE_STATUSES:
        answer_callback(query["id"], "این ربات هنوز تأیید نشده؛ آپدیت ممکن نیست.", True)
        return
    if _pending_update_for_bot(bot_id):
        answer_callback(query["id"], "یک درخواست آپدیت برای این ربات در انتظار بررسی مدیر است.", True)
        return
    admin_direct = is_admin(uid)
    start_managed_flow(uid, "bot_update_wait_file",
                       {"bot_id": bot_id, "owner_id": bot["user_id"], "admin_direct": admin_direct})
    approval_line = ("👑 به‌عنوان مدیر، نسخه‌ی جدید بدون نیاز به تأیید، مستقیم اعمال می‌شود (با بکاپ و بازگردانی خودکار در صورت خطا)."
                     if admin_direct else
                     "👮 نسخه‌ی جدید باید توسط مدیر تأیید شود؛ تا آن زمان نسخه‌ی فعلی بدون تغییر اجرا می‌شود.")
    edit_message(
        chat_id, msg_id,
        f"🚀 *استقرار جدید برای {md_escape(bot['bot_name'])}*\n\n"
        f"فایل `.py` یا `.zip` نسخه‌ی جدید پروژه را ارسال کنید (می‌توانید چند فایل هم بفرستید).\n\n"
        f"⚠️ نسخه‌ی جدید جایگزین *کل کدِ* قبلی می‌شود: فایل‌های کدیِ قبلی که در این ارسال نباشند حذف می‌شوند.\n"
        f"🗄 دیتابیس، فایل‌های ساخته‌شده توسط خود ربات و متغیرهای محیطی *حفظ می‌شوند*.\n"
        f"{approval_line}",
        reply_markup=inline_keyboard([[("❌ انصراف", f"flow_cancel:{bot_id}")]])
    )


def handle_bot_update_file(message: dict):
    _handle_project_upload(message, "update")


def handle_bot_update_submit(query: dict):
    # همان قفل آپلود: ثبت بعد از آخرین فایلِ در حال پردازش همین کاربر (M-12).
    with upload_lock(query["from"]["id"]):
        _bot_update_submit_locked(query)


def _bot_update_submit_locked(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    state = get_state(user_id)
    if state["state"] != "bot_update_confirm":
        answer_callback(query["id"], "وضعیت نامعتبر!", True)
        return
    data = state["data"]
    bot_id = data.get("bot_id")
    entry = data.get("entry")
    bot = get_bot_row(bot_id) if bot_id else None
    if not bot or (bot["user_id"] != user_id and not is_admin(user_id)):
        clear_state(user_id)
        answer_callback(query["id"], "ربات یافت نشد!", True)
        return
    if bot["status"] not in MANAGEABLE_STATUSES:
        answer_callback(query["id"], "این ربات در وضعیت فعلی قابل آپدیت نیست.", True)
        return
    sid = data.get("staging_id")
    root = staging_root(sid)
    if not entry or root is None or not (root / "project" / entry).is_file():
        clear_state(user_id)
        answer_callback(query["id"], "نشست منقضی شده؛ دوباره «استقرار جدید» را بزنید.", True)
        return

    with _update_submit_guard:
        if _pending_update_for_bot(bot_id):
            answer_callback(query["id"], "یک درخواست آپدیت در انتظار بررسی دارد.", True)
            return
        # انتقال نسخه‌ی جدید به محل نگهداری تا زمان تأیید (پوشه‌ی زنده‌ی ربات دست نمی‌خورد)
        pending_dir = PENDING_UPDATES_DIR / f"{bot_id}_{int(time.time())}_{random.randint(1000, 9999)}"
        pending_dir.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(root / "project"), str(pending_dir / "project"))
            if data.get("original_zip") and os.path.exists(data["original_zip"]):
                shutil.move(data["original_zip"], str(pending_dir / "original.zip"))
        except Exception as e:
            shutil.rmtree(pending_dir, ignore_errors=True)
            log.error(f"انتقال نسخه‌ی جدید به pending ناموفق: {type(e).__name__}")
            answer_callback(query["id"], "ثبت درخواست ناموفق بود؛ دوباره تلاش کنید.", True)
            return
        remove_staging(sid)

        if is_admin(user_id):
            # مدیر: بدون صف تأیید، مستقیم اعمال می‌شود
            clear_state(user_id)
            edit_message(chat_id, msg_id,
                         f"⏳ در حال اعمال آپدیت *{md_escape(bot['bot_name'])}* (بکاپ، جایگزینی، نصب کتابخانه، اجرا) ...\n"
                         f"ممکن است تا چند دقیقه طول بکشد.")
            _run_async(_do_admin_direct_update, chat_id, msg_id, user_id, bot, pending_dir, entry)
            return

        project = pending_dir / "project"
        files = list_project_files(project)
        d = diff_manifests(get_bot_manifest(bot), build_manifest(project, files))
        summary = summarize_project(project, entry)
        tracking = "UPD-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
        try:
            with get_db() as conn:
                cur = conn.execute(
                    "INSERT INTO pending_requests (type, user_id, data, created_at) VALUES (?,?,?,?)",
                    ("deploy_update", bot["user_id"], json.dumps({
                        "bot_id": bot_id, "bot_name": bot["bot_name"], "tracking": tracking,
                        "pending_dir": str(pending_dir), "entry": entry, "total_lines": summary["total_lines"],
                        "added": len(d["added"]), "changed": len(d["changed"]), "removed": len(d["removed"]),
                    }), datetime.now().isoformat())
                )
                req_id = cur.lastrowid
        except Exception as e:
            log.error(f"ثبت درخواست آپدیت ربات {bot_id} ناموفق: {type(e).__name__}")
            shutil.rmtree(pending_dir, ignore_errors=True)
            clear_state(user_id)
            answer_callback(query["id"], "ثبت درخواست ناموفق بود؛ دوباره تلاش کنید.", True)
            return

    clear_state(user_id)
    edit_message(
        chat_id, msg_id,
        f"✅ *درخواست آپدیت ثبت شد!*\n\n"
        f"🔖 کد پیگیری: `{tracking}`\n\n"
        f"پس از تأیید مدیر نسخه‌ی جدید اعمال می‌شود. تا آن زمان نسخه‌ی فعلی ربات بدون هیچ تغییری اجرا می‌شود.",
        reply_markup=inline_keyboard([[("🔙 ربات", f"bot_info:{bot_id}")]])
    )
    _run_async(_notify_admins_of_update, req_id, tracking, bot, entry, data.get("mode"), summary, d, files, pending_dir)


def _notify_admins_of_update(req_id: int, tracking: str, bot, entry: str, mode, summary: dict, d: dict, files,
                             pending_dir):
    """پیام درخواست آپدیت و یک zip بررسی برای هر مدیر (پس‌زمینه؛ کاربر منتظر ارسال‌ها نمی‌ماند)."""
    try:
        def _lst(title, items):
            if not items:
                return ""
            shown = "\n".join(items[:15]) + (f"\n... و {len(items) - 15} مورد دیگر" if len(items) > 15 else "")
            shown = shown.replace("```", "'''")
            return f"{title}\n```\n{shown}\n```\n"

        u = get_user(bot["user_id"])
        owner = md_escape(u["full_name"]) if u and u["full_name"] else str(bot["user_id"])
        text = (
            f"🔄 *درخواست آپدیت ربات*\n\n"
            f"👤 صاحب: {owner} (`{bot['user_id']}`)\n"
            f"🤖 ربات: *{md_escape(bot['bot_name'])}*\n"
            f"🔖 کد پیگیری: `{tracking}`\n"
            f"📌 نقطه‌ی ورود: `{_md_code(entry)}`\n"
            f"📏 مجموع خطوط: *{summary['total_lines']}* | 📁 فایل‌ها: *{summary['file_count']}*\n"
            f"📦 نوع: {'zip' if mode == 'zip' else 'فایل‌ها'}\n\n"
            f"*خلاصه‌ی تغییرات (مقایسه‌ی sha256 با manifest فعلی):*\n"
            + _lst("➕ اضافه:", d["added"]) + _lst("✏️ تغییرکرده:", d["changed"]) + _lst("➖ حذف:", d["removed"]) +
            "\n⚠️ تا زمان تأیید، نسخه‌ی فعلی بدون تغییر اجرا می‌شود."
        )
        # فایل برای بررسی: zip اصلی یا یک zip ساخته‌شده از فایل‌های جدید
        project = Path(pending_dir) / "project"
        review_zip = Path(pending_dir) / "original.zip"
        if not review_zip.exists():
            review_zip = Path(pending_dir) / "review.zip"
            try:
                with zipfile.ZipFile(review_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for rel in files:
                        zf.write(project / rel, rel)
            except Exception as e:
                log.warning(f"ساخت zip بررسی ناموفق: {type(e).__name__}")
        kb = inline_keyboard([
            [("✅ تایید", f"admin_approve_update:{req_id}"), ("❌ رد", f"admin_reject_update:{req_id}")]
        ])
        for admin_id in list(settings.ADMIN_IDS):
            res = _send_md_safe(admin_id, text, reply_markup=kb)
            if res.get("ok"):
                with get_db() as conn:
                    conn.execute("UPDATE pending_requests SET admin_msg_id=? WHERE id=?",
                                 (res["result"]["message_id"], req_id))
            if review_zip.exists():
                _send_document_big(admin_id, str(review_zip), f"📦 نسخه‌ی جدید ربات {bot['bot_name']} برای بررسی")
    except Exception as e:
        log.error(f"اعلان درخواست آپدیت {req_id} به مدیران ناموفق: {type(e).__name__}")


def _update_notes(res: dict, with_db_names: bool = False) -> str:
    notes = ""
    if res["skipped"]:
        notes += "\n⚠️ این فایل‌ها چون قبلاً توسط خود ربات ساخته شده بودند دست‌نخورده ماندند: " + \
                 ", ".join(f"`{_md_code(x)}`" for x in res["skipped"][:10])
    if res["skipped_db"]:
        notes += "\n🗄 فایل دیتابیس هم‌نام در zip نادیده گرفته شد (دیتابیس فعلی حفظ شد)"
        if with_db_names:
            notes += ": " + ", ".join(f"`{_md_code(x)}`" for x in res["skipped_db"][:5]) + \
                     "\nبرای جایگزینی از بخش «🗄 دیتابیس» استفاده کنید."
        else:
            notes += "."
    report = format_install_report(res.get("install"))
    if report:
        notes += "\n" + report
    return notes


def _do_admin_direct_update(chat_id: int, msg_id: int, admin_id: int, bot, pending_dir, entry: str):
    """🚀 استقرار جدید توسط مدیر: همان apply_bot_update (بکاپ + rollback خودکار)، بدون صف تأیید"""
    bot_id = bot["id"]
    owner_id = bot["user_id"]
    name = md_escape(bot["bot_name"])
    kb = inline_keyboard([
        [("📋 مشاهده لاگ", _log_cb(admin_id, bot))],
        [("🔙 بازگشت", _back_cb(admin_id, bot))]
    ])
    try:
        res = apply_bot_update(bot_id, Path(pending_dir) / "project", entry)
    except Exception as e:
        log.error(f"آپدیت مستقیم مدیر برای ربات {bot_id} ناموفق: {type(e).__name__}: {e}")
        _edit_md_safe(chat_id, msg_id, f"❌ *آپدیت ناموفق بود* ({type(e).__name__}).", kb)
        return
    finally:
        _remove_pending_dir(pending_dir)

    if res["busy"]:
        _edit_md_safe(chat_id, msg_id, f"{res['error']}\nفایل‌های آپلودی پاک شد؛ بعداً دوباره «🚀 استقرار جدید» را بزنید.", kb)
        return
    if res["ok"]:
        _set_bot_fields(bot_id, approved_by=admin_id)
        notes = _update_notes(res)
        if not res["started"]:
            notes += "\nℹ️ ربات اجرا نشد (متوقف بود یا سقف ربات‌های فعال پلن اجازه نداد)."
        _notify_owner_of_admin_action(admin_id, bot, "استقرار جدید (آپدیت کد)")
        _edit_md_safe(chat_id, msg_id, f"✅ آپدیت ربات *{name}* اعمال شد (نسخه‌ی {res['version']}).{notes}", kb)
        if res["started"]:
            threading.Thread(target=stream_logs, args=(bot_id, owner_id, bot["bot_name"]), daemon=True).start()
        return
    back_note = "✅ نسخه‌ی قبلی به‌طور خودکار بازگردانده شد." if res["rolled_back"] else "ربات بدون تغییر ماند."
    text = f"❌ *آپدیت ناموفق بود*\n\nدلیل: {md_escape(res['error'])}\n{back_note}"
    if res.get("log_tail"):
        text += f"\n\n📋 آخرین خطوط لاگ:\n`{_md_code(res['log_tail'])[:900]}`"
    _edit_md_safe(chat_id, msg_id, text, kb)


def handle_admin_approve_update(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return
    if not claim_pending_request(req_id, "deploy_update"):
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده!", True)
        return
    edit_message(chat_id, msg_id, "⏳ در حال اعمال آپدیت (بکاپ، جایگزینی، نصب کتابخانه، اجرا) ...\nممکن است تا چند دقیقه طول بکشد.")
    _run_async(_do_apply_update_request, req_id, admin_id, chat_id, msg_id)


def _retry_update_kb(req_id: int) -> dict:
    return inline_keyboard([
        [("✅ تایید", f"admin_approve_update:{req_id}"), ("❌ رد", f"admin_reject_update:{req_id}")]])


def _do_apply_update_request(req_id: int, admin_id: int, chat_id: int, msg_id: int):
    """اعمال درخواست claim‌شده؛ هر مسیر (حتی استثنا) درخواست را از processing بیرون می‌آورد."""
    pending_dir = None

    def finish(status: str):
        finish_request(req_id, status)
        _remove_pending_dir(pending_dir)

    try:
        with get_db() as conn:
            req = conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone()
        try:
            data = json.loads(req["data"]) if req else {}
        except (json.JSONDecodeError, TypeError):
            data = {}
        bot_id = data.get("bot_id")
        pending_dir = data.get("pending_dir")
        bot = get_bot_row(bot_id) if bot_id else None
        if not bot:
            finish("cancelled")
            edit_message(chat_id, msg_id, "❌ ربات دیگر وجود ندارد؛ درخواست لغو شد.")
            return
        if not pending_dir or not data.get("entry") or not (Path(pending_dir) / "project").is_dir():
            finish("failed")
            edit_message(chat_id, msg_id, "❌ فایل‌های نسخه‌ی جدید پیدا نشد؛ درخواست ناموفق ثبت شد.")
            return
        owner_id = bot["user_id"]
        res = apply_bot_update(bot_id, Path(pending_dir) / "project", data["entry"])
    except Exception as e:
        log.error(f"اعمال درخواست آپدیت {req_id} ناموفق: {type(e).__name__}: {e}")
        finish("failed")
        edit_message(chat_id, msg_id, f"❌ اعمال آپدیت با خطای غیرمنتظره متوقف شد ({type(e).__name__}).",
                     reply_markup=inline_keyboard([[("❌ ناموفق", "noop")]]))
        return

    name = md_escape(bot["bot_name"])
    if res["busy"]:
        finish_request(req_id, "pending")      # برگشت به صف تا مدیر بعداً دوباره تأیید کند
        edit_message(chat_id, msg_id, f"{BUSY_MESSAGE}\nدرخواست همچنان در انتظار است.",
                     reply_markup=_retry_update_kb(req_id))
        return

    if res["ok"]:
        finish("approved")
        _set_bot_fields(bot_id, approved_by=admin_id)
        notes = _update_notes(res, with_db_names=True)
        if not res["started"]:
            notes += "\nℹ️ ربات متوقف بود و سقف ربات‌های فعال پلن اجازه‌ی اجرا نداد؛ کد جدید اعمال شد ولی ربات متوقف ماند."
        _edit_md_safe(chat_id, msg_id, f"✅ آپدیت ربات *{name}* اعمال شد (نسخه‌ی {res['version']}).",
                      inline_keyboard([[("✅ تایید شد", "noop")]]))
        _send_md_safe(
            owner_id,
            f"🎉 *آپدیت ربات شما تأیید و اعمال شد!*\n\n🤖 نام: *{name}*\n"
            f"📌 نسخه‌ی استقرار: {res['version']}\n🗄 دیتابیس و متغیرهای شما حفظ شد.{notes}",
            reply_markup=inline_keyboard([[("📋 مشاهده لاگ", f"view_log:{bot_id}")]])
        )
        if res["started"]:
            threading.Thread(target=stream_logs, args=(bot_id, owner_id, bot["bot_name"]), daemon=True).start()
        return

    finish("failed")
    back_note = "✅ نسخه‌ی قبلی به‌طور خودکار بازگردانده شد." if res["rolled_back"] else "ربات بدون تغییر ماند."
    tail = res.get("log_tail") or ""
    user_text = (f"❌ آپدیت ربات {bot['bot_name']} ناموفق بود.\n\nدلیل: {res['error']}\n{back_note}")
    if tail:
        user_text += f"\n\n📋 آخرین خطوط لاگ:\n{tail[:1500]}"
    _send_plain(owner_id, user_text)
    _edit_md_safe(chat_id, msg_id, f"❌ آپدیت ربات *{name}* ناموفق بود.\n{back_note}",
                  inline_keyboard([[("❌ ناموفق", "noop")]]))
    if admin_id != owner_id:
        _send_plain(admin_id, user_text)


def handle_admin_reject_update(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return
    with get_db() as conn:
        req = conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone()
    if not req or req["status"] != "pending" or req["type"] != "deploy_update":
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده!", True)
        return
    start_managed_flow(admin_id, "reject_update_reason", {
        "req_id": req_id, "msg_id": msg_id, "chat_id": chat_id, "user_id": req["user_id"]
    })
    send_message(admin_id, "❓ دلیل رد درخواست آپدیت را وارد کنید:",
                 reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]]))


def finish_reject_update(admin_id: int, state: dict, reason: str):
    """ثبت رد آپدیت: نسخه‌ی جدید پاک می‌شود و نسخه‌ی فعلی بدون تغییر ادامه می‌دهد"""
    req_id = ((state or {}).get("data") or {}).get("req_id")
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE pending_requests SET status='rejected' WHERE id=? AND type='deploy_update' AND status='pending'",
            (req_id,))
        claimed = cur.rowcount == 1
        req = conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone() if claimed else None
    if not req:
        send_message(admin_id, "این درخواست قبلاً پردازش شده.")
        return
    try:
        data = json.loads(req["data"]) or {}
    except (json.JSONDecodeError, TypeError):
        data = {}
    _remove_pending_dir(data.get("pending_dir"))
    _send_md_safe(req["user_id"],
                  f"❌ درخواست آپدیت ربات *{md_escape(data.get('bot_name', ''))}* رد شد.\nدلیل: {md_escape(reason)}\n\n"
                  f"نسخه‌ی فعلی ربات بدون تغییر در حال اجراست.")
    send_message(admin_id, "✅ رد درخواست ثبت شد.")
