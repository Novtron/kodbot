"""
آپلود پروژه (.py / .zip / فایل جانبی) — مشترک بین استقرار جدید و آپدیت.
"""

import os
import shutil
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Dict

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.config.constants import MB
from kodbot.config.settings import MAX_UNZIPPED_MB, MAX_ZIP_FILES, MAX_ZIP_MB
from kodbot.db.user_state import get_state, set_state
from kodbot.handlers.admin.bots import handle_admin_bot_detail
from kodbot.handlers.hosting.bots import handle_bot_info
from kodbot.handlers.hosting.common import _UPLOAD_FLOWS, CANCEL_FLOW_CALLBACK, abort_any_flow
from kodbot.services.hosting.code_analysis import (
    prepare_project_from_zip,
    summarize_project,
    validate_project_code,
)
from kodbot.services.hosting.errors import DeployError
from kodbot.services.hosting.project import (
    build_manifest,
    diff_manifests,
    get_bot_manifest,
    get_bot_row,
    list_project_files,
)
from kodbot.services.hosting.staging import download_bale_file, new_staging_dir, staging_root
from kodbot.ui.menus import main_menu
from kodbot.utils.files import _dir_size, _md_code, sanitize_filename


# هر فایل یک update جداست و موازی پردازش می‌شود؛ read-modify-write روی state/staging هر کاربر باید سریال باشد.
_upload_locks: Dict[int, threading.RLock] = {}
_upload_locks_guard = threading.Lock()


@contextmanager
def upload_lock(user_id: int):
    """قفل per-user جریان آپلود پروژه (آپلود، انتخاب نقطه‌ی ورود و ثبت درخواست)."""
    with _upload_locks_guard:
        lk = _upload_locks.get(user_id)
        if lk is None:
            lk = _upload_locks[user_id] = threading.RLock()
    with lk:
        yield


def _cancel_cb(data: dict) -> str:
    bot_id = data.get("bot_id")
    return f"flow_cancel:{bot_id}" if bot_id else CANCEL_FLOW_CALLBACK


def _project_summary_text(kind: str, data: dict, project: Path) -> str:
    entry = data.get("entry")
    info = summarize_project(project, entry)
    lines = [
        "✅ *پروژه آماده شد!*\n",
        f"📌 نقطه‌ی ورود: `{_md_code(entry)}`",
        f"📁 تعداد فایل: *{info['file_count']}*",
        f"📏 مجموع خطوط کد: *{info['total_lines']}*",
        f"📦 requirements.txt: {'دارد' if info['has_requirements'] else 'ندارد'}",
    ]
    if info["db_files"]:
        lines.append("🗄 فایل دیتابیس (داده‌ی اولیه): " + "، ".join(f"`{_md_code(x)}`" for x in info["db_files"][:5]))
    if kind == "update":
        bot = get_bot_row(data.get("bot_id", 0))
        if bot:
            new_manifest = build_manifest(project, info["files"])
            d = diff_manifests(get_bot_manifest(bot), new_manifest)
            lines.append(f"\n🔄 تغییرات نسبت به نسخه‌ی فعلی: ➕ {len(d['added'])} | ✏️ {len(d['changed'])} | ➖ {len(d['removed'])}")
            if d["removed"]:
                lines.append("⚠️ فایل‌های کدیِ قبلی که در این ارسال نیستند حذف می‌شوند.")
    return "\n".join(lines)


def _upload_buttons(kind: str, data: dict) -> dict:
    cfg = _UPLOAD_FLOWS[kind]
    if kind == "update":
        return inline_keyboard([
            [("✅ اعمال آپدیت" if data.get("admin_direct") else "📤 ثبت درخواست آپدیت", cfg["submit"])],
            [("❌ انصراف", _cancel_cb(data))]
        ])
    return inline_keyboard([[("📤 درخواست", cfg["submit"])], [("❌ انصراف", _cancel_cb(data))]])


def _show_entry_pick(chat_id: int, data: dict):
    cands = data.get("candidates", [])[:20]
    rows = [[(c, f"deploy_entry:{i}")] for i, c in enumerate(cands)]
    rows.append([("❌ انصراف", _cancel_cb(data))])
    send_message(
        chat_id,
        "📌 *چند فایل اجرایی پیدا شد.*\n\nکدام فایل نقطه‌ی ورود (فایل اصلی ربات) است؟",
        reply_markup=inline_keyboard(rows)
    )


def _handle_project_upload(message: dict, kind: str):
    """پردازش یک فایل ارسالی برای استقرار جدید (kind='new') یا آپدیت (kind='update')"""
    with upload_lock(message["from"]["id"]):
        _handle_project_upload_locked(message, kind)


def _handle_project_upload_locked(message: dict, kind: str):
    cfg = _UPLOAD_FLOWS[kind]
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    state = get_state(user_id)
    if state["state"] not in (cfg["wait"], cfg["confirm"], cfg["pick"]):
        send_message(chat_id, "نشست منقضی شده؛ دوباره از اول شروع کنید.")
        return
    data = dict(state["data"])
    # کد آپدیت مدیر با پلن و mapping صاحب ربات سنجیده می‌شود، نه مدیر.
    owner_id = data.get("owner_id", user_id)

    document = message.get("document")
    if not document:
        send_message(chat_id, "❌ لطفاً یک فایل ارسال کنید.")
        return
    if state["state"] == cfg["pick"]:
        send_message(chat_id, "ابتدا نقطه‌ی ورود پروژه را از دکمه‌های بالا انتخاب کنید.")
        return

    # امنیت: file_name را کاربر انتخاب کرده؛ فقط جزء نهایی معتبر است
    raw_file_name = document.get("file_name", "") or "file"
    base = os.path.basename(raw_file_name.replace("\\", "/"))
    if not base or base in (".", ".."):
        send_message(chat_id, "❌ نام فایل معتبر نیست.")
        return
    file_name = sanitize_filename(base)
    lower = file_name.lower()
    is_zip = lower.endswith(".zip")
    is_py = lower.endswith(".py")

    hint = document.get("file_size")
    if hint and int(hint) > MAX_ZIP_MB * MB:
        send_message(chat_id, f"❌ حجم فایل بیشتر از سقف مجاز ({MAX_ZIP_MB} مگابایت) است.")
        return

    # staging (اگر منقضی شده بود از اول)
    sid = data.get("staging_id")
    root = staging_root(sid) if sid else None
    if root is None or not root.exists():
        had_prior = bool(data.get("mode") or data.get("entry"))
        sid, root, _p = new_staging_dir(user_id)
        data = {k: v for k, v in data.items() if k in ("bot_name", "bot_id", "owner_id", "admin_direct")}
        data["staging_id"] = sid
        if had_prior:
            send_message(chat_id, "ℹ️ نشست قبلی منقضی شده بود؛ فایل‌ها را از اول ارسال کنید.")
    project = root / "project"
    project.mkdir(exist_ok=True)

    if is_zip:
        if data.get("mode"):
            send_message(
                chat_id,
                "❌ فایل zip فقط به‌عنوان *اولین* فایل پذیرفته می‌شود.\n"
                "برای استفاده از zip، انصراف بدهید و از اول با zip شروع کنید."
            )
            return
        zip_path = root / "original.zip"
        dl = download_bale_file(document["file_id"], zip_path, MAX_ZIP_MB * MB)
        if not dl["ok"]:
            send_message(chat_id, f"❌ {dl['error']}")
            return
        send_message(chat_id, "⏳ در حال بررسی پروژه...")
        info = prepare_project_from_zip(zip_path, project, owner_id)
        if not info["ok"]:
            shutil.rmtree(project, ignore_errors=True)
            project.mkdir(exist_ok=True)
            zip_path.unlink(missing_ok=True)
            set_state(user_id, cfg["wait"], data)
            send_message(chat_id, info["error"] + "\n\nپروژه‌ی اصلاح‌شده را دوباره ارسال کنید.",
                         reply_markup=inline_keyboard([[("❌ انصراف", _cancel_cb(data))]]))
            return
        data.update(mode="zip", original_zip=str(zip_path), candidates=info["candidates"], entry=info["entry"])
        if info["entry"]:
            set_state(user_id, cfg["confirm"], data)
            send_message(chat_id, _project_summary_text(kind, data, project) +
                         "\n\nمی‌توانید فایل‌های کمکی دیگر هم بفرستید یا درخواست را ثبت کنید:",
                         reply_markup=_upload_buttons(kind, data))
        else:
            set_state(user_id, cfg["pick"], data)
            _show_entry_pick(chat_id, data)
        return

    # فایل منفرد (.py یا جانبی)
    dest = project / file_name
    prev = dest.read_bytes() if dest.is_file() else None

    def _undo():
        try:
            if prev is not None:
                dest.write_bytes(prev)
            else:
                dest.unlink(missing_ok=True)
        except OSError:
            pass

    dl = download_bale_file(document["file_id"], dest, MAX_ZIP_MB * MB)
    if not dl["ok"]:
        _undo()
        send_message(chat_id, f"❌ {dl['error']}")
        return
    if len(list_project_files(project)) > MAX_ZIP_FILES or _dir_size(project) > MAX_UNZIPPED_MB * MB:
        _undo()
        send_message(chat_id, "❌ تعداد یا حجم فایل‌های پروژه از سقف مجاز بیشتر می‌شود.")
        return
    if is_py:
        try:
            validate_project_code(project, owner_id, only=[file_name])
        except DeployError as e:
            _undo()
            send_message(chat_id, str(e))
            return

    first_py = is_py and not data.get("entry")
    if first_py:
        data["entry"] = file_name
    if not data.get("mode"):
        data["mode"] = "files"
    new_state = cfg["confirm"] if data.get("entry") else cfg["wait"]
    set_state(user_id, new_state, data)

    if first_py:
        if kind == "update":
            send_message(chat_id, _project_summary_text(kind, data, project) +
                         "\n\nمی‌توانید فایل‌های دیگر (ماژول کمکی، config، requirements.txt) هم بفرستید:",
                         reply_markup=_upload_buttons(kind, data))
        else:
            send_message(
                chat_id,
                f"✅ فایل دریافت شد!\n\n"
                f"*مرحله ۳/۳:* آیا می‌خواهید فایل‌های دیگری اضافه کنید؟\n"
                f"(مثلاً فایل config، requirements.txt و ...)\n\n"
                f"اگر نه، روی «ارسال درخواست» بزنید:",
                reply_markup=_upload_buttons(kind, data)
            )
    else:
        extra_note = " (به‌عنوان ماژول کمکی)" if is_py else ""
        send_message(
            chat_id,
            f"✅ فایل *{md_escape(file_name)}* اضافه شد{extra_note}.\nمی‌توانید فایل بیشتری ارسال کنید یا درخواست را ثبت کنید:",
            reply_markup=_upload_buttons(kind, data)
        )


def handle_deploy_entry_pick(query: dict, n: int):
    with upload_lock(query["from"]["id"]):
        _deploy_entry_pick_locked(query, n)


def _deploy_entry_pick_locked(query: dict, n: int):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    state = get_state(user_id)
    kind = "new" if state["state"] == "deploy_pick_entry" else (
        "update" if state["state"] == "bot_update_pick_entry" else None)
    if not kind:
        answer_callback(query["id"], "وضعیت نامعتبر!", True)
        return
    cfg = _UPLOAD_FLOWS[kind]
    data = dict(state["data"])
    cands = data.get("candidates", [])
    root = staging_root(data.get("staging_id"))
    if n < 0 or n >= len(cands) or root is None or not (root / "project" / cands[n]).is_file():
        answer_callback(query["id"], "گزینه نامعتبر یا منقضی است.", True)
        return
    data["entry"] = cands[n]
    set_state(user_id, cfg["confirm"], data)
    edit_message(
        chat_id, msg_id,
        _project_summary_text(kind, data, root / "project") +
        "\n\nمی‌توانید فایل‌های کمکی دیگر هم بفرستید یا درخواست را ثبت کنید:",
        reply_markup=_upload_buttons(kind, data)
    )


def handle_flow_cancel(query: dict, bot_id: int):
    """❌ انصراف از هر مرحله‌ی استقرار/آپدیت/دیتابیس/متغیرها: staging پاک و state خالی می‌شود"""
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    abort_any_flow(uid)
    bot = get_bot_row(bot_id) if bot_id else None
    if bot and (bot["user_id"] == uid or is_admin(uid)):
        if bot["user_id"] == uid:
            handle_bot_info(query, bot_id)
        else:
            handle_admin_bot_detail(query, bot_id)
        return
    edit_message(chat_id, msg_id, "🏠 *منوی اصلی*\n\nانتخاب کنید:", reply_markup=main_menu(uid))
