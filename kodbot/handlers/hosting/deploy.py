"""
جریان استقرار ربات جدید و تأیید/رد آن توسط مدیر.
"""

import json
import os
import random
import re
import shutil
import string
import threading
import zipfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from kodbot.access.admins import is_admin
from kodbot.access.plans import check_plan_limit, plan_resource_lock
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import _edit_md_safe, _send_document_big, _send_md_safe, md_escape
from kodbot.config import settings
from kodbot.config.paths import BOTS_DIR
from kodbot.core.background import _run_async
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, get_state, set_state
from kodbot.db.users import get_user
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow
from kodbot.handlers.hosting.update import handle_bot_update_file
from kodbot.handlers.hosting.upload import _handle_project_upload, upload_lock
from kodbot.services.hosting.backups import create_bot_backup
from kodbot.services.hosting.code_analysis import summarize_project
from kodbot.services.hosting.control import _reset_restart_counters
from kodbot.services.hosting.errors import BUSY_MESSAGE, BotBusyError, DeployError
from kodbot.services.hosting.locks import bot_operation
from kodbot.services.hosting.logs import stream_logs
from kodbot.services.hosting.process import start_bot_process
from kodbot.services.hosting.project import bot_name_exists, build_manifest, get_bot_row, list_project_files
from kodbot.services.hosting.requirements import format_install_report, install_bot_requirements_sync
from kodbot.services.hosting.staging import finalize_staged_project, remove_staging, staging_root
from kodbot.services.hosting.updates import claim_pending_request, finish_request
from kodbot.utils.files import _is_within, _md_code


# درخواست‌های باز استقرار هر کاربر (هر کدام پوشه‌ای تا ۱۰۰MB روی Volume و یک پیام برای همه‌ی مدیران است).
MAX_PENDING_DEPLOYS_PER_USER = 2


def _deploy_quota_error(user_id: int) -> Optional[str]:
    """سقف ربات پلن (running + pending) و سقف درخواست‌های باز استقرار؛ None یعنی مجاز.
    داخل plan_resource_lock(user_id) صدا زده شود تا بررسی و ثبت اتمیک باشند."""
    ok, reason = check_plan_limit(user_id, "bots", include_pending=True)
    if not ok:
        return reason
    with get_db() as conn:
        open_reqs = conn.execute(
            "SELECT COUNT(*) FROM pending_requests WHERE type='deploy' AND user_id=? AND status IN ('pending','processing')",
            (user_id,)).fetchone()[0]
    if open_reqs >= MAX_PENDING_DEPLOYS_PER_USER:
        return (f"شما {open_reqs} درخواست استقرار در انتظار بررسی دارید؛ "
                f"تا بررسی آن‌ها درخواست جدیدی ثبت نمی‌شود.")
    return None


def handle_deploy_new(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with plan_resource_lock(user_id):
        reason = _deploy_quota_error(user_id)
    if reason:
        edit_message(
            chat_id, msg_id,
            f"❌ *محدودیت پلن*\n\n{reason}\n\nبرای افزایش سقف، آیتم «ربات اضافه» بخرید یا پلن ارتقا دهید.",
            reply_markup=inline_keyboard([
                [("🏪 فروشگاه آیتم", "shop_menu"), ("💳 ارتقای پلن", "sub_menu")],
                [("🔙 بازگشت", "main_menu")]
            ])
        )
        return

    start_managed_flow(user_id, "deploy_waiting_name")
    edit_message(
        chat_id, msg_id,
        "🚀 *استقرار ربات جدید*\n\n*مرحله ۱/۳:* نام ربات خود را ارسال کنید.\n\n"
        "مثال: `MyAwesomeBot`",
        reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]])
    )


def handle_deploy_states_message(message: dict, st: str):
    """پیام‌های stateهای استقرار و آپدیت (از routes/hosting.route_state)."""
    chat_id = message["chat"]["id"]
    if "document" in message:
        if st in ("bot_update_wait_file", "bot_update_confirm", "bot_update_pick_entry"):
            handle_bot_update_file(message)
        else:
            handle_deploy_file(message)
    else:
        if st in ("deploy_pick_entry", "bot_update_pick_entry"):
            send_message(chat_id, "ابتدا نقطه‌ی ورود پروژه را از دکمه‌های بالا انتخاب کنید.")
        else:
            send_message(chat_id, "📎 لطفاً فایل `.py` یا `.zip` پروژه را ارسال کنید.")


def handle_deploy_name(message: dict):
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    bot_name = message.get("text", "").strip()

    if not bot_name or len(bot_name) < 2:
        send_message(chat_id, "❌ نام ربات معتبر نیست. دوباره وارد کنید:")
        return

    # bot_name در نام پوشه‌ی ربات (BOTS_DIR) به کار می‌رود؛ فقط [\w-] تا مسیر بیرون از آن هدف نشود.
    if not re.fullmatch(r"[\w\-]{2,50}", bot_name, flags=re.UNICODE):
        send_message(chat_id, "❌ نام ربات فقط می‌تواند شامل حروف، اعداد، خط‌تیره و آندرلاین باشد. دوباره وارد کنید:")
        return

    # نام تکراری برای همان کاربر (غیرحساس به حروف؛ رباتهای rejected حساب نمی‌شوند)
    if bot_name_exists(user_id, bot_name):
        send_message(chat_id, "❌ شما قبلاً رباتی با این نام دارید. نام دیگری انتخاب کنید:")
        return

    set_state(user_id, "deploy_file", {"bot_name": bot_name})
    send_message(
        chat_id,
        f"✅ نام ربات: *{md_escape(bot_name)}*\n\n"
        f"*مرحله ۲/۳:* حالا فایل `.py` یا `.zip` پروژه‌ی ربات را ارسال کنید.\n\n"
        f"می‌توانید کنار فایل پایتون، فایل‌های دیگر نیز ارسال کنید.",
        reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]])
    )


def handle_deploy_file(message: dict):
    _handle_project_upload(message, "new")


def _structure_block(files: List[str], limit: int = 40) -> str:
    shown = files[:limit]
    txt = "\n".join(shown)
    if len(files) > limit:
        txt += f"\n... و {len(files) - limit} فایل دیگر"
    return "```\n" + txt.replace("```", "'''") + "\n```"


def _remove_bot_dir(bot_dir, user_id: int, exclude_bot_id: Optional[int] = None) -> bool:
    """حذف امن پوشه‌ی کد یک استقرار ردشده/ثبت‌نشده: فقط زیرپوشه‌ی BOTS_DIR که هیچ ربات دیگری از همان
    کاربر به آن اشاره نکند (همان منطق «پوشه‌ی مشترک» حذف ربات)."""
    if not bot_dir:
        return False
    d = Path(bot_dir)
    if not d.is_dir() or not _is_within(d, BOTS_DIR) or d.resolve() == BOTS_DIR.resolve():
        return False
    with get_db() as conn:
        rows = conn.execute("SELECT id, file_path FROM deployed_bots WHERE user_id=?", (user_id,)).fetchall()
    for r in rows:
        if r["id"] != exclude_bot_id and r["file_path"] and _is_within(r["file_path"], d):
            return False
    shutil.rmtree(d, ignore_errors=True)
    return True


def handle_deploy_submit(query: dict):
    # همان قفل آپلود: ثبت باید بعد از آخرین فایلِ در حال پردازش همین کاربر اجرا شود (M-12).
    with upload_lock(query["from"]["id"]):
        _deploy_submit_locked(query)


def _deploy_submit_locked(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    state = get_state(user_id)

    if state["state"] not in ("deploy_confirm", "deploy_file"):
        answer_callback(query["id"], "وضعیت نامعتبر!", True)
        return

    data = state["data"]
    bot_name = data.get("bot_name", "نامشخص")
    entry = data.get("entry")
    sid = data.get("staging_id")

    if not entry:
        answer_callback(query["id"], "ابتدا فایل پایتون ارسال کنید!", True)
        return
    root = staging_root(sid)
    if root is None or not (root / "project" / entry).is_file():
        clear_state(user_id)
        answer_callback(query["id"], "نشست منقضی شده؛ دوباره از «استقرار جدید» شروع کنید.", True)
        return
    if bot_name_exists(user_id, bot_name):
        answer_callback(query["id"], "رباتی با این نام دارید؛ استقرار را از اول با نام دیگر شروع کنید.", True)
        return

    tracking_code = "DEP-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
    # سقف پلن سمت سرور دوباره و همراه با ثبت، زیر قفل کاربر (مرحله‌ی deploy_new قابل دور زدن است).
    with plan_resource_lock(user_id):
        reason = _deploy_quota_error(user_id)
        if reason:
            answer_callback(query["id"], reason, True)
            return
        # انتقال از staging؛ هیچ پوشه‌ی موجودی بازنویسی نمی‌شود
        try:
            final_dir = finalize_staged_project(root / "project", user_id, bot_name)
        except DeployError as e:
            answer_callback(query["id"], str(e), True)
            return
        files = list_project_files(final_dir)
        manifest = build_manifest(final_dir, files)
        file_path = str(final_dir / entry)
        extra_files = [str(final_dir / r) for r in files if r != entry]
        try:
            with get_db() as conn:     # ربات و درخواست در یک تراکنش
                cur = conn.execute(
                    "INSERT INTO deployed_bots (user_id, bot_name, file_path, extra_files, status, deployed_manifest) VALUES (?,?,?,?,?,?)",
                    (user_id, bot_name, file_path, json.dumps(extra_files), "pending", json.dumps(manifest))
                )
                bot_id = cur.lastrowid
                cur = conn.execute(
                    "INSERT INTO pending_requests (type, user_id, data, created_at) VALUES (?,?,?,?)",
                    ("deploy", user_id, json.dumps({"bot_id": bot_id, "bot_name": bot_name, "tracking": tracking_code}),
                     datetime.now().isoformat())
                )
                req_id = cur.lastrowid
        except Exception as e:
            log.error(f"ثبت درخواست استقرار کاربر {user_id} ناموفق: {type(e).__name__}")
            _remove_bot_dir(final_dir, user_id)
            answer_callback(query["id"], "ثبت درخواست ناموفق بود؛ دوباره تلاش کنید.", True)
            return

    summary = summarize_project(final_dir, entry)
    clear_state(user_id)
    edit_message(
        chat_id, msg_id,
        f"✅ *درخواست استقرار ثبت شد!*\n\n"
        f"🔖 کد پیگیری: `{tracking_code}`\n\n"
        f"پس از تایید مدیر، ربات شما مستقر خواهد شد.",
        reply_markup=inline_keyboard([[("🔙 منوی اصلی", "main_menu")]])
    )
    # اعلان به مدیران (پیام + یک فایل بررسی) در پس‌زمینه؛ staging همان‌جا پاک می‌شود.
    _run_async(_notify_admins_of_deploy, req_id, user_id, bot_name, tracking_code, file_path, files, summary,
               data.get("mode"), data.get("original_zip"), sid)


def _build_review_zip(project_dir: Path, files: List[str], out_dir: Path) -> Optional[str]:
    try:
        out = Path(out_dir) / "review.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel in files:
                zf.write(Path(project_dir) / rel, rel)
        return str(out)
    except Exception as e:
        log.warning(f"ساخت zip بررسی ناموفق: {type(e).__name__}")
        return None


def _notify_admins_of_deploy(req_id: int, user_id: int, bot_name: str, tracking_code: str, file_path: str,
                             files: List[str], summary: dict, mode: Optional[str], original_zip: Optional[str],
                             sid: Optional[str]):
    """پیام درخواست و دقیقاً یک فایل بررسی برای هر مدیر (zip اصلی، فایل تکی یا یک zip از فایل‌های پروژه)."""
    try:
        final_dir = Path(file_path).parent
        is_zip_project = mode == "zip" and original_zip and os.path.exists(original_zip)
        u = get_user(user_id)
        owner = md_escape(u["full_name"]) if u and u["full_name"] else str(user_id)
        text = (
            f"📬 *درخواست استقرار ربات جدید*\n\n"
            f"👤 کاربر: {owner} (`{user_id}`)\n"
            f"🤖 نام ربات: *{md_escape(bot_name)}*\n"
            f"🔖 کد پیگیری: `{tracking_code}`\n"
            f"📁 فایل: `{_md_code(Path(file_path).name)}`\n"
        )
        if is_zip_project or len(files) > 1:
            text += f"📏 مجموع خطوط کد: *{summary['total_lines']}*\n🗂 ساختار پروژه:\n{_structure_block(files)}\n"
        text += "\n⚠️ فایل ربات پیوست است. لطفاً بررسی کنید:"
        if is_zip_project:
            review = original_zip
            caption = f"📦 پروژه‌ی zip ربات {bot_name} از کاربر {user_id} برای بررسی"
        elif len(files) <= 1:
            review = file_path
            caption = f"📄 فایل ربات {bot_name} از کاربر {user_id} برای بررسی"
        else:
            root = staging_root(sid)
            review = _build_review_zip(final_dir, files, root) if root is not None and root.exists() else None
            caption = f"📦 فایل‌های پروژه‌ی ربات {bot_name} از کاربر {user_id} برای بررسی"
        kb = inline_keyboard([
            [("✅ تایید", f"admin_approve_deploy:{req_id}"), ("❌ رد", f"admin_reject_deploy:{req_id}")]
        ])
        for admin_id in list(settings.ADMIN_IDS):
            res = _send_md_safe(admin_id, text, reply_markup=kb)
            if res.get("ok"):
                with get_db() as conn:
                    conn.execute("UPDATE pending_requests SET admin_msg_id=? WHERE id=?",
                                 (res["result"]["message_id"], req_id))
            if review and os.path.exists(review):
                _send_document_big(admin_id, review, caption)
    except Exception as e:
        log.error(f"اعلان درخواست استقرار {req_id} به مدیران ناموفق: {type(e).__name__}")
    finally:
        remove_staging(sid)


def _deploy_retry_kb(req_id: int) -> dict:
    return inline_keyboard([
        [("✅ تایید", f"admin_approve_deploy:{req_id}"), ("❌ رد", f"admin_reject_deploy:{req_id}")]
    ])


def handle_admin_approve_deploy(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return
    # claim اتمیک (فقط type='deploy')؛ کلیک دوم یا مدیر دوم اینجا متوقف می‌شود.
    if not claim_pending_request(req_id, "deploy"):
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده!", True)
        return
    edit_message(chat_id, msg_id, "⏳ در حال نصب کتابخانه‌ها و اجرای ربات ...\nممکن است تا چند دقیقه طول بکشد.")
    _run_async(_do_approve_deploy, req_id, admin_id, chat_id, msg_id)


def _do_approve_deploy(req_id: int, admin_id: int, chat_id: int, msg_id: int):
    """تأیید استقرار در پس‌زمینه: داخل bot_operation (قفل + پنهان از watchdog) ابتدا وابستگی‌ها نصب، سپس
    زیر قفل پلن صاحب سقف ربات‌های فعال بررسی و ربات اجرا می‌شود؛ شکست اجرا → وضعیت error."""
    try:
        with get_db() as conn:
            req = conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone()
        try:
            req_data = json.loads(req["data"]) if req else {}
        except (json.JSONDecodeError, TypeError):
            req_data = {}
        bot_id = req_data.get("bot_id")
        bot = get_bot_row(bot_id) if bot_id else None
        if not bot or bot["status"] != "pending":
            finish_request(req_id, "cancelled")
            edit_message(chat_id, msg_id, "❌ این ربات دیگر در انتظار تأیید نیست (حذف یا پردازش شده)؛ درخواست لغو شد.")
            return
        user_id = bot["user_id"]
        with bot_operation(bot_id, wait=5):
            inst = install_bot_requirements_sync(bot_id, bot["file_path"], user_id, 120)
            with plan_resource_lock(user_id):
                ok, reason = check_plan_limit(user_id, "bots")
                if not ok:
                    finish_request(req_id, "pending")
                    _edit_md_safe(chat_id, msg_id,
                                  f"⚠️ سقف ربات‌های فعال پلن صاحب ربات پر است ({md_escape(reason)})؛ "
                                  f"ربات اجرا نشد و درخواست در انتظار ماند.",
                                  _deploy_retry_kb(req_id))
                    return
                _reset_restart_counters(bot_id)
                log_file = start_bot_process(bot_id, bot["file_path"], bot["bot_name"], user_id)
                with get_db() as conn:
                    conn.execute(
                        "UPDATE deployed_bots SET status=?, approved_by=?, deployed_at=? WHERE id=?",
                        ("running" if log_file else "error", admin_id, datetime.now().isoformat(), bot_id))
                    if not log_file:
                        conn.execute("UPDATE deployed_bots SET pid=NULL WHERE id=?", (bot_id,))
    except BotBusyError:
        finish_request(req_id, "pending")
        edit_message(chat_id, msg_id, f"{BUSY_MESSAGE}\nدرخواست همچنان در انتظار است.",
                     reply_markup=_deploy_retry_kb(req_id))
        return
    except Exception as e:
        log.error(f"تأیید استقرار درخواست {req_id} ناموفق: {type(e).__name__}: {e}")
        finish_request(req_id, "pending")
        edit_message(chat_id, msg_id, f"❌ تأیید ناموفق بود ({type(e).__name__})؛ درخواست همچنان در انتظار است.",
                     reply_markup=_deploy_retry_kb(req_id))
        return

    finish_request(req_id, "approved")
    # بکاپ اولیه‌ی کد: پایه‌ی بازیابی فایل‌های گم‌شده در «استقرار دوباره»
    try:
        create_bot_backup(bot_id, "deploy", code=True)
    except Exception as e:
        log.warning(f"بکاپ اولیه‌ی ربات {bot_id} ناموفق: {type(e).__name__}")

    name = md_escape(bot["bot_name"])
    report = format_install_report(inst)
    report_block = f"\n\n{report}" if report else ""
    if log_file:
        admin_text = f"✅ ربات *{name}* تایید و اجرا شد.{report_block}"
        user_text = (f"🎉 *ربات شما تایید شد!*\n\n"
                     f"🤖 نام: *{name}*\n"
                     f"✅ وضعیت: در حال اجرا\n\n"
                     f"اولین لاگ‌ها به زودی ارسال می‌شوند.{report_block}")
    else:
        admin_text = f"⚠️ ربات *{name}* تأیید شد ولی اجرای آن ناموفق بود (وضعیت: خطا).{report_block}"
        user_text = (f"⚠️ *ربات شما تأیید شد ولی اجرا نشد.*\n\n"
                     f"🤖 نام: *{name}*\n"
                     f"لاگ را ببینید و پس از رفع مشکل از «🔁 استقرار دوباره» استفاده کنید.{report_block}")
    _edit_md_safe(chat_id, msg_id, admin_text, inline_keyboard([[("✅ تایید شد", "noop")]]))
    _send_md_safe(user_id, user_text,
                  reply_markup=inline_keyboard([[("📋 مشاهده لاگ", f"view_log:{bot_id}")]]))
    if log_file:
        threading.Thread(target=stream_logs, args=(bot_id, user_id, bot["bot_name"]), daemon=True).start()


def handle_admin_reject_deploy(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return

    with get_db() as conn:
        req = conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone()

    if not req or req["status"] != "pending" or req["type"] != "deploy":
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده!", True)
        return

    start_managed_flow(admin_id, "reject_deploy_reason", {
        "req_id": req_id,
        "msg_id": msg_id,
        "chat_id": chat_id,
        "user_id": req["user_id"]
    })
    send_message(admin_id, "❓ دلیل رد درخواست را وارد کنید:",
                 reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]]))


def finish_reject_deploy(admin_id: int, state: dict, reason: str) -> None:
    """ثبت رد استقرار (state ادمین reject_deploy_reason): اتمیک و فقط اگر درخواست هنوز pending و از نوع
    deploy باشد؛ ربات pending → rejected، پوشه‌ی کدش پاک و به صاحب اطلاع داده می‌شود. state را فراخواننده پاک می‌کند."""
    req_id = ((state or {}).get("data") or {}).get("req_id")
    bot = None
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE pending_requests SET status='rejected' WHERE id=? AND type='deploy' AND status='pending'",
            (req_id,))
        claimed = cur.rowcount == 1
        req = conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone() if claimed else None
        try:
            data = json.loads(req["data"]) if req else {}
        except (json.JSONDecodeError, TypeError):
            data = {}
        if data.get("bot_id"):
            conn.execute("UPDATE deployed_bots SET status='rejected' WHERE id=? AND status='pending'", (data["bot_id"],))
            bot = conn.execute("SELECT * FROM deployed_bots WHERE id=?", (data["bot_id"],)).fetchone()
    if not claimed:
        send_message(admin_id, "این درخواست قبلاً پردازش شده.")
        return
    if bot is not None and bot["status"] == "rejected" and bot["file_path"]:
        _remove_bot_dir(Path(bot["file_path"]).parent, bot["user_id"], exclude_bot_id=bot["id"])
    send_message(req["user_id"],
                 f"❌ درخواست استقرار ربات *{md_escape(data.get('bot_name', ''))}* رد شد.\nدلیل: {md_escape(reason)}")
    send_message(admin_id, "✅ رد درخواست ثبت شد.")
