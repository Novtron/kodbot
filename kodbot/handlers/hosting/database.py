"""
رابط مدیریت دیتابیس ربات (کاربر و مدیر).
"""

import os
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import _edit_md_safe, _send_document_big, _send_md_safe, md_escape
from kodbot.config.constants import MB
from kodbot.config.settings import MAX_DB_UPLOAD_MB
from kodbot.core.background import _run_async
from kodbot.core.logger import log
from kodbot.db.user_state import clear_state, get_state, set_state
from kodbot.handlers.hosting.common import (
    _back_cb,
    _load_bot_for_actor,
    _notify_owner_of_admin_action,
    abort_any_flow,
    start_managed_flow,
)
from kodbot.services.hosting.databases import (
    db_apply_files_service,
    db_delete_service,
    db_export_service,
    db_reset_service,
    extract_db_files_from_zip,
    list_bot_db_files,
)
from kodbot.services.hosting.db_files import is_db_file_name, validate_sqlite_file
from kodbot.services.hosting.errors import DeployError
from kodbot.services.hosting.project import get_bot_row
from kodbot.services.hosting.staging import (
    download_bale_file,
    new_staging_dir,
    remove_staging,
    staging_root,
)
from kodbot.utils.files import _md_code, fmt_size, sanitize_filename


# فهرست و دکمه‌های انتخاب فقط برای این تعداد فایل اول (متن پیام بله سقف طول دارد).
DB_LIST_SHOWN = 20


def _db_page_cb(uid: int, bot) -> str:
    return f"bot_db:{bot['id']}" if bot["user_id"] == uid else f"admin_bot_db:{bot['id']}"


def handle_bot_db(query: dict, bot_id: int):
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    abort_any_flow(uid)
    files = list_bot_db_files(bot_id, DB_LIST_SHOWN)
    back = _back_cb(uid, bot)
    name = md_escape(bot["bot_name"])
    if not files:
        text = (f"🗄 *دیتابیس ربات {name}*\n\n"
                f"هیچ فایل دیتابیسی (`.db` / `.sqlite` / `.sqlite3`) پیدا نشد.\n"
                f"دیتابیس ربات هنگام اجرا کنار کدش ساخته می‌شود؛ می‌توانید یک فایل هم آپلود کنید.")
        kb = [[("📤 آپلود", f"bot_db_up:{bot_id}")], [("🔙 بازگشت", back)]]
    else:
        lines = []
        for f in files[:DB_LIST_SHOWN]:
            tables = "؟" if f["tables"] is None else f["tables"]
            lines.append(f"• `{_md_code(f['rel'])[:80]}`\n  {fmt_size(f['size'])} | جدول: {tables} | {f['mtime'].replace('T', ' ')}")
        if len(files) > DB_LIST_SHOWN:
            lines.append(f"\n… و {len(files) - DB_LIST_SHOWN} فایل دیگر (عملیات «همه‌ی فایل‌ها» شامل آن‌ها هم می‌شود)")
        text = f"🗄 *دیتابیس ربات {name}*\n\n" + "\n".join(lines)
        kb = [
            [("📥 دانلود", f"bot_db_dl:{bot_id}"), ("♻️ ریست", f"bot_db_reset:{bot_id}")],
            [("🗑 حذف", f"bot_db_del:{bot_id}"), ("🔄 جایگزینی", f"bot_db_rep:{bot_id}")],
            [("📤 آپلود", f"bot_db_up:{bot_id}")],
            [("🔙 بازگشت", back)],
        ]
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(kb))


def _db_pick_or_continue(query: dict, bot, op: str, allow_all: bool):
    """اگر چند فایل دیتابیس هست انتخاب با دکمه؛ وگرنه ادامه با تنها فایل"""
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    files = [f["rel"] for f in list_bot_db_files(bot["id"], 0)]
    if not files:
        answer_callback(query["id"], "هیچ فایل دیتابیسی پیدا نشد.", True)
        return None
    if len(files) == 1:
        return files
    shown = files[:DB_LIST_SHOWN]
    start_managed_flow(uid, "bot_db_pick", {"bot_id": bot["id"], "op": op, "files": shown, "allow_all": allow_all})
    rows = [[(rel[:40], f"bot_db_pick:{bot['id']}:{i}")] for i, rel in enumerate(shown)]
    if allow_all:
        rows.append([("📦 همه‌ی فایل‌ها", f"bot_db_pick:{bot['id']}:a")])
    rows.append([("❌ انصراف", _db_page_cb(uid, bot))])
    text = "🗄 *کدام فایل دیتابیس؟*"
    if len(files) > len(shown):
        text += f"\n\nفقط {len(shown)} فایل اول از {len(files)} فایل نمایش داده شد."
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(rows))
    return None


def _db_dispatch_op(query: dict, bot, op: str, targets: Optional[List[str]]):
    """ادامه‌ی عملیات بعد از مشخص‌شدن فایل(ها)"""
    uid = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    bot_id = bot["id"]
    back = _db_page_cb(uid, bot)
    names = "همه‌ی فایل‌های دیتابیس" if targets is None else "، ".join(f"`{_md_code(t)}`" for t in targets)
    if op == "dl":
        edit_message(chat_id, msg_id, "⏳ در حال آماده‌سازی نسخه‌ی دیتابیس...")
        _run_async(_do_db_download, chat_id, msg_id, uid, bot, targets)
    elif op in ("reset", "delete"):
        start_managed_flow(uid, "bot_db_confirm", {"bot_id": bot_id, "op": op, "targets": targets})
        if op == "reset":
            text = (f"⚠️ *ریست دیتابیس*\n\n{names}\n\nهمه‌ی ردیف‌های همه‌ی جدول‌ها پاک می‌شود ولی ساختار جدول‌ها می‌ماند.\n"
                    f"پیش از اجرا از دیتابیس *بکاپ خودکار* گرفته می‌شود. ربات موقتاً متوقف و بعد دوباره اجرا می‌شود.")
            ok_cb = f"bot_db_reset_ok:{bot_id}"
        else:
            text = (f"⚠️ *حذف دیتابیس*\n\n{names}\n\nخود فایل‌های دیتابیس حذف می‌شوند و ربات هنگام اجرا دیتابیس تازه می‌سازد.\n"
                    f"پیش از اجرا از دیتابیس *بکاپ خودکار* گرفته می‌شود. ربات موقتاً متوقف و بعد دوباره اجرا می‌شود.")
            ok_cb = f"bot_db_del_ok:{bot_id}"
        edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([
            [("✅ بله، انجام شود", ok_cb)], [("❌ انصراف", back)]]))
    elif op == "replace" and targets:
        start_managed_flow(uid, "bot_db_wait_file", {"bot_id": bot_id, "op": "replace", "target_rel": targets[0]})
        edit_message(
            chat_id, msg_id,
            f"🔄 *جایگزینی دیتابیس*\n\nفایل جایگزین‌شونده: `{_md_code(targets[0])}`\n\n"
            f"فایل دیتابیس جدید (`.db` / `.sqlite` / `.sqlite3` یا zip شامل آن) را ارسال کنید.\n"
            f"سقف حجم: {MAX_DB_UPLOAD_MB} مگابایت. سلامت فایل (`integrity_check`) بررسی می‌شود.",
            reply_markup=inline_keyboard([[("❌ انصراف", f"flow_cancel:{bot_id}")]]))


def _db_simple_entry(query: dict, bot_id: int, op: str, allow_all: bool):
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    files = _db_pick_or_continue(query, bot, op, allow_all)
    if files is None:
        return
    _db_dispatch_op(query, bot, op, files)


def handle_bot_db_dl(query: dict, bot_id: int):
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    files = [f["rel"] for f in list_bot_db_files(bot_id, 0)]
    if not files:
        answer_callback(query["id"], "هیچ فایل دیتابیسی پیدا نشد.", True)
        return
    if len(files) > 1:
        _db_pick_or_continue(query, bot, "dl", True)
        return
    # برای دانلود قبل از حذف پیام فعلی (صفحه‌ی تأیید) را تغییر نمی‌دهیم؛ فایل جداگانه می‌آید
    answer_callback(query["id"], "⏳ در حال آماده‌سازی...")
    _run_async(_do_db_download, query["message"]["chat"]["id"], None, query["from"]["id"], bot, files)


def handle_bot_db_reset(query: dict, bot_id: int):
    _db_simple_entry(query, bot_id, "reset", True)


def handle_bot_db_del(query: dict, bot_id: int):
    _db_simple_entry(query, bot_id, "delete", True)


def handle_bot_db_rep(query: dict, bot_id: int):
    _db_simple_entry(query, bot_id, "replace", False)


def handle_bot_db_up(query: dict, bot_id: int):
    uid = query["from"]["id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    start_managed_flow(uid, "bot_db_wait_file", {"bot_id": bot_id, "op": "upload"})
    edit_message(
        query["message"]["chat"]["id"], query["message"]["message_id"],
        f"📤 *آپلود دیتابیس*\n\nفایل دیتابیس (`.db` / `.sqlite` / `.sqlite3` یا zip شامل آن‌ها) را ارسال کنید.\n"
        f"سقف حجم: {MAX_DB_UPLOAD_MB} مگابایت. فایل با نام خودش اضافه می‌شود؛ اگر هم‌نام فایل موجود بود، "
        f"جریان جایگزینی (با تأیید و بکاپ) اجرا می‌شود.",
        reply_markup=inline_keyboard([[("❌ انصراف", f"flow_cancel:{bot_id}")]]))


def handle_bot_db_pick(query: dict, bot_id: int, token: str):
    uid = query["from"]["id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    st = get_state(uid)
    d = st["data"]
    if st["state"] != "bot_db_pick" or d.get("bot_id") != bot_id:
        answer_callback(query["id"], "نشست منقضی شده؛ دوباره از منوی دیتابیس شروع کنید.", True)
        return
    files = d.get("files", [])
    op = d.get("op", "")
    if token == "a" and d.get("allow_all") and op != "replace":
        targets = None
    elif token.isdigit() and int(token) < len(files):
        targets = [files[int(token)]]
    else:
        answer_callback(query["id"], "گزینه نامعتبر است.", True)
        return
    _db_dispatch_op(query, bot, op, targets)


def _do_db_download(chat_id: int, msg_id: Optional[int], uid: int, bot, targets: Optional[List[str]]):
    bot_id = bot["id"]
    admin_ctx = bot["user_id"] != uid
    res = db_export_service(bot_id, targets, owner_id=None if admin_ctx else uid)
    back_kb = inline_keyboard([[("🔙 دیتابیس", _db_page_cb(uid, bot))]])
    try:
        if not res["ok"]:
            msg = f"❌ {res['error']}"
            if msg_id:
                edit_message(chat_id, msg_id, msg, reply_markup=back_kb)
            else:
                send_message(chat_id, msg)
            return
        sent = _send_document_big(chat_id, res["path"], f"🗄 دیتابیس ربات {bot['bot_name']}")
        if admin_ctx:
            log.info(f"مدیر {uid} دیتابیس ربات {bot_id} را دانلود کرد.")
        if sent.get("ok"):
            if msg_id:
                edit_message(chat_id, msg_id, "✅ فایل دیتابیس ارسال شد.", reply_markup=back_kb)
        else:
            err = "❌ ارسال فایل به بله ناموفق بود؛ دوباره تلاش کنید."
            if msg_id:
                edit_message(chat_id, msg_id, err, reply_markup=back_kb)
            else:
                send_message(chat_id, err)
    finally:
        if res.get("tmpdir"):
            shutil.rmtree(res["tmpdir"], ignore_errors=True)


def _db_result_text(title: str, res: dict, extra: str = "") -> str:
    if res["busy"]:
        return res["error"]
    if not res["ok"]:
        return f"❌ {title} ناموفق بود.\n\n{res['error']}"
    t = f"✅ {title} انجام شد.\n🛟 بکاپ خودکار گرفته شد (کد: {res.get('backup_id') or '-'})."
    if extra:
        t += "\n" + extra
    if res.get("restart_failed"):
        t += "\n⚠️ اجرای دوباره‌ی ربات ناموفق بود؛ از «🔁 استقرار دوباره» استفاده کنید."
    return t


def _confirmed_db_state(query: dict, bot_id: int, ops: tuple):
    """state تأیید را بررسی می‌کند؛ (bot, data) یا (None, None)"""
    uid = query["from"]["id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return None, None
    st = get_state(uid)
    d = st["data"]
    if st["state"] != "bot_db_confirm" or d.get("bot_id") != bot_id or d.get("op") not in ops:
        answer_callback(query["id"], "نشست منقضی شده؛ دوباره از منوی دیتابیس شروع کنید.", True)
        return None, None
    clear_state(uid)
    return bot, d


def handle_bot_db_reset_ok(query: dict, bot_id: int):
    bot, d = _confirmed_db_state(query, bot_id, ("reset",))
    if not bot:
        return
    edit_message(query["message"]["chat"]["id"], query["message"]["message_id"], "⏳ در حال ریست دیتابیس (بکاپ ← توقف ← ریست ← اجرا)...")
    _run_async(_do_db_destructive, query["message"]["chat"]["id"], query["message"]["message_id"],
               query["from"]["id"], bot, "reset", d.get("targets"))


def handle_bot_db_del_ok(query: dict, bot_id: int):
    bot, d = _confirmed_db_state(query, bot_id, ("delete",))
    if not bot:
        return
    edit_message(query["message"]["chat"]["id"], query["message"]["message_id"], "⏳ در حال حذف دیتابیس (بکاپ ← توقف ← حذف ← اجرا)...")
    _run_async(_do_db_destructive, query["message"]["chat"]["id"], query["message"]["message_id"],
               query["from"]["id"], bot, "delete", d.get("targets"))


def _do_db_destructive(chat_id: int, msg_id: int, uid: int, bot, op: str, targets):
    admin_ctx = bot["user_id"] != uid
    label = "ریست دیتابیس" if op == "reset" else "حذف دیتابیس"
    if admin_ctx:
        _notify_owner_of_admin_action(uid, bot, label)
    owner = None if admin_ctx else uid
    res = db_reset_service(bot["id"], targets, owner) if op == "reset" else db_delete_service(bot["id"], targets, owner)
    extra = ""
    if res.get("files"):
        extra = "فایل‌ها: " + "، ".join(f"`{_md_code(x)}`" for x in res["files"][:5])
    _edit_md_safe(chat_id, msg_id, _db_result_text(label, res, extra),
                  inline_keyboard([[("🔙 دیتابیس", _db_page_cb(uid, bot))]]))


def handle_bot_db_file(message: dict):
    """دریافت فایل برای «جایگزینی» یا «آپلود» دیتابیس (state: bot_db_wait_file)"""
    uid = message["from"]["id"]
    chat_id = message["chat"]["id"]
    st = get_state(uid)
    d = st["data"]
    bot_id = d.get("bot_id")
    bot = get_bot_row(bot_id) if bot_id else None
    document = message.get("document")
    if not bot or (bot["user_id"] != uid and not is_admin(uid)):
        clear_state(uid)
        send_message(chat_id, "❌ ربات یافت نشد.")
        return
    if not document:
        send_message(chat_id, "📎 لطفاً فایل دیتابیس (یا zip شامل آن) را ارسال کنید.")
        return
    base = os.path.basename((document.get("file_name") or "").replace("\\", "/"))
    name = sanitize_filename(base, "")
    low = name.lower()
    if not name or not (low.endswith(".zip") or is_db_file_name(name)):
        send_message(chat_id, "❌ فقط فایل `.db` / `.sqlite` / `.sqlite3` یا zip پذیرفته می‌شود.")
        return
    hint = document.get("file_size")
    if hint and int(hint) > MAX_DB_UPLOAD_MB * MB:
        send_message(chat_id, f"❌ حجم فایل بیشتر از سقف مجاز ({MAX_DB_UPLOAD_MB} مگابایت) است.")
        return

    sid, root, _p = new_staging_dir(uid)
    keep_staging = False
    try:
        up = root / "upload" / name
        dl = download_bale_file(document["file_id"], up, MAX_DB_UPLOAD_MB * MB)
        if not dl["ok"]:
            send_message(chat_id, f"❌ {dl['error']}")
            return
        try:
            items = extract_db_files_from_zip(up, root / "dbs") if low.endswith(".zip") else [(name, up)]
        except DeployError as e:
            send_message(chat_id, f"❌ {e}")
            return
        for nm, pth in items:
            err = validate_sqlite_file(pth)
            if err:
                send_message(chat_id, f"❌ فایل `{_md_code(nm)}` پذیرفته نشد: {err}")
                return

        existing = list_bot_db_files(bot_id, 0)
        by_base: Dict[str, str] = {}
        for f in existing:
            by_base.setdefault(Path(f["rel"]).name.lower(), f["rel"])

        plan_items = []
        if d.get("op") == "replace":
            target = d.get("target_rel", "")
            if len(items) == 1:
                pick = items[0]
            else:
                pick = next((it for it in items if it[0].lower() == Path(target).name.lower()), None)
            if pick is None:
                send_message(chat_id, "❌ در zip چند فایل دیتابیس هست و هیچ‌کدام هم‌نام فایل مقصد نیست؛ فقط یک فایل بفرستید.")
                return
            plan_items.append({"src": str(pick[1]), "target_rel": target, "replace": True})
        else:
            for nm, pth in items:
                rel = by_base.get(nm.lower())
                plan_items.append({"src": str(pth), "target_rel": rel or nm, "replace": rel is not None})

        needs_confirm = any(i["replace"] for i in plan_items)
        if not needs_confirm:
            # فقط افزودن فایل‌های جدید (هیچ داده‌ای بازنویسی نمی‌شود)
            keep_staging = True
            clear_state(uid)
            _run_async(_do_db_apply, chat_id, None, uid, bot, plan_items, sid)
            send_message(chat_id, "⏳ در حال افزودن فایل دیتابیس...")
            return
        set_state(uid, "bot_db_confirm_apply", {"bot_id": bot_id, "staging_id": sid, "items": plan_items})
        keep_staging = True
        names = "\n".join(f"• `{_md_code(i['target_rel'])}`" + (" (جایگزین)" if i["replace"] else " (جدید)") for i in plan_items)
        send_message(
            chat_id,
            f"⚠️ *تأیید جایگزینی دیتابیس*\n\n{names}\n\n"
            f"فایل(های) موجود با فایل جدید جایگزین می‌شوند. پیش از اجرا از دیتابیس *بکاپ خودکار* گرفته می‌شود "
            f"و ربات موقتاً متوقف و سپس دوباره اجرا می‌شود.",
            reply_markup=inline_keyboard([
                [("✅ بله، جایگزین شود", f"bot_db_rep_ok:{bot_id}")],
                [("❌ انصراف", f"flow_cancel:{bot_id}")]
            ])
        )
    finally:
        if not keep_staging:
            remove_staging(sid)


def handle_bot_db_rep_ok(query: dict, bot_id: int):
    uid = query["from"]["id"]
    bot = _load_bot_for_actor(query, bot_id)
    if not bot:
        return
    st = get_state(uid)
    d = st["data"]
    if st["state"] != "bot_db_confirm_apply" or d.get("bot_id") != bot_id:
        answer_callback(query["id"], "نشست منقضی شده؛ دوباره از منوی دیتابیس شروع کنید.", True)
        return
    root = staging_root(d.get("staging_id"))
    if root is None or not root.exists():
        clear_state(uid)
        answer_callback(query["id"], "فایل‌های آپلودی منقضی شده؛ دوباره آپلود کنید.", True)
        return
    clear_state(uid)
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    edit_message(chat_id, msg_id, "⏳ در حال جایگزینی دیتابیس (بکاپ ← توقف ← جایگزینی ← اجرا)...")
    _run_async(_do_db_apply, chat_id, msg_id, uid, bot, d["items"], d.get("staging_id"))


def _do_db_apply(chat_id: int, msg_id: Optional[int], uid: int, bot, items: List[dict], sid: Optional[str]):
    admin_ctx = bot["user_id"] != uid
    try:
        if admin_ctx and any(i["replace"] for i in items):
            _notify_owner_of_admin_action(uid, bot, "جایگزینی دیتابیس")
        res = db_apply_files_service(bot["id"], [{"src": i["src"], "target_rel": i["target_rel"]} for i in items],
                                     owner_id=None if admin_ctx else uid)
        extra = ""
        if res.get("replaced"):
            extra += "جایگزین‌شده: " + "، ".join(f"`{_md_code(x)}`" for x in res["replaced"][:5]) + "\n"
        if res.get("added"):
            extra += "افزوده‌شده: " + "، ".join(f"`{_md_code(x)}`" for x in res["added"][:5])
        if res["ok"] and not res.get("backup_id"):
            text = "✅ فایل دیتابیس اضافه شد.\n" + extra
        else:
            text = _db_result_text("جایگزینی دیتابیس", res, extra.strip())
        kb = inline_keyboard([[("🔙 دیتابیس", _db_page_cb(uid, bot))]])
        if msg_id:
            _edit_md_safe(chat_id, msg_id, text, kb)
        else:
            _send_md_safe(chat_id, text, kb)
    finally:
        remove_staging(sid)


def handle_admin_bot_db(query: dict, bot_id: int):
    """🗄 دیتابیس در پنل ادمین: همان صفحه و همان سرویس، بدون فیلتر مالکیت"""
    if not is_admin(query["from"]["id"]):
        return
    handle_bot_db(query, bot_id)
