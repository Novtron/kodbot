"""
هندلرهای نصب کتابخانه، میرور شخصی و کتابخانه‌ی اختصاصی.
دسترسی (کاربر فعال + ویژگی پلن مؤثر) در هر هندلر سمت سرور بررسی می‌شود، نه فقط با نمایش دکمه.
"""

import json
import secrets
import sqlite3
import string
import threading
from datetime import datetime

from kodbot.access.admins import get_admin_ids, is_admin
from kodbot.access.membership import is_active_user
from kodbot.access.plans import check_plan_limit, get_effective_plan, plan_resource_lock
from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.config.constants import IRAN_MIRRORS
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, get_state, set_state
from kodbot.db.users import get_user
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow
from kodbot.services.libraries import (
    MAX_CUSTOM_LIB_NAME_LEN,
    _do_lib_install,
    add_mappings_from_text,
    is_mirror_allowed,
    validate_library_spec,
)
from kodbot.utils.files import _md_code

# سقف درخواست‌های نصب در انتظار/در حال پردازش هر کاربر (جلوگیری از اسپم مدیران و صف pip).
MAX_PENDING_LIB_REQUESTS = 3
MAX_REJECT_REASON_LEN = 1000
MAX_SHOWN_MAPPINGS = 50

_CODE_ALPHABET = string.ascii_uppercase + string.digits
_INACTIVE_TEXT = "❌ ابتدا ربات را فعال کنید!"
_PLAN_DENIED_TEXT = "❌ این قابلیت برای پلن شما فعال نیست."
_CANCEL_ROW = [("❌ انصراف", CANCEL_FLOW_CALLBACK)]


def _random_code(prefix: str, length: int) -> str:
    return prefix + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(length))


def _active_or_admin(user_id: int) -> bool:
    return is_admin(user_id) or is_active_user(user_id)


def _plan_allows(user_id: int, feature: str) -> bool:
    return bool(get_effective_plan(user_id).get(feature))


def _feature_denial(user_id: int, feature: str = None):
    """None اگر کاربر اجازه دارد، وگرنه متن رد (کاربر فعال یا مدیر + ویژگی پلن مؤثر)."""
    if not _active_or_admin(user_id):
        return _INACTIVE_TEXT
    if feature and not _plan_allows(user_id, feature):
        return _PLAN_DENIED_TEXT
    return None


def _request_data(req) -> dict:
    try:
        data = json.loads(req["data"] or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _start_install(*args):
    """اجرای _do_lib_install در ترد جدا (pip تا چند دقیقه طول می‌کشد؛ PIP_LOCK آن‌ها را پشت سر هم اجرا می‌کند)."""
    threading.Thread(target=_do_lib_install, args=args, daemon=True).start()


# ─── نصب کتابخانه ───
def handle_install_lib(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    denied = _feature_denial(user_id)
    if denied:
        send_message(chat_id, denied)
        return

    ok, reason = check_plan_limit(user_id, "libraries", include_pending=True)
    if not ok:
        edit_message(
            chat_id, msg_id,
            f"❌ *محدودیت پلن*\n\n{reason}",
            reply_markup=inline_keyboard([[("🔙 بازگشت", "main_menu")]])
        )
        return

    start_managed_flow(user_id, "install_lib_name")
    buttons = [_CANCEL_ROW]
    if _plan_allows(user_id, "personal_mirror"):
        buttons.insert(0, [("🌐 میرور", "set_mirror")])

    edit_message(
        chat_id, msg_id,
        "📦 *نصب کتابخانه جدید*\n\nنام کتابخانه را ارسال کنید:\n\n"
        "مثال: `requests`, `numpy`, `flask`",
        reply_markup=inline_keyboard(buttons)
    )


def handle_set_mirror_menu(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    denied = _feature_denial(user_id, "personal_mirror")
    if denied:
        send_message(chat_id, denied)
        return

    buttons = [[("🔗 میرور سفارشی", "custom_mirror")]]
    for mirror in IRAN_MIRRORS:
        buttons.append([(f"🇮🇷 {mirror['name']}", f"select_mirror:{mirror['name']}")])
    buttons.append(_CANCEL_ROW)
    edit_message(
        chat_id, msg_id,
        "🌐 *انتخاب میرور برای نصب کتابخانه*\n\nمیرورهای ایران برای سرعت بیشتر:\n",
        reply_markup=inline_keyboard(buttons)
    )


def handle_custom_mirror(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    denied = _feature_denial(user_id, "personal_mirror")
    if denied:
        send_message(chat_id, denied)
        return

    set_state(user_id, "set_mirror")
    send_message(
        chat_id,
        "🌐 آدرس میرور سفارشی را وارد کنید:\n"
        "(فقط https و یکی از میرورهای فهرست یا PyPI رسمی؛ مثال: `https://pypi.org/simple/`)",
        reply_markup=inline_keyboard([_CANCEL_ROW])
    )


def handle_select_mirror(query: dict, mirror_name: str):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    denied = _feature_denial(user_id, "personal_mirror")
    if denied:
        send_message(chat_id, denied)
        return

    mirror_url = next((m["url"] for m in IRAN_MIRRORS if m["name"] == mirror_name), None)
    if not mirror_url:
        send_message(chat_id, "❌ میرور یافت نشد.")
        return
    set_state(user_id, "install_lib_name", {"mirror": mirror_url})
    send_message(chat_id, f"✅ میرور انتخاب شد: *{md_escape(mirror_name)}*\n\nحالا نام کتابخانه را وارد کنید:",
                 reply_markup=inline_keyboard([_CANCEL_ROW]))


def handle_set_mirror_text(message: dict, text: str):
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]

    denied = _feature_denial(user_id, "personal_mirror")
    if denied:
        clear_state(user_id)
        send_message(chat_id, denied)
        return

    mirror = (text or "").strip()
    # pip هر چیزی را از این ایندکس اجرا می‌کند (setup.py)؛ فقط ایندکس‌های شناخته‌شده و https (C-06).
    if not mirror or not is_mirror_allowed(mirror):
        send_message(
            chat_id,
            "❌ این میرور مجاز نیست.\nفقط آدرس https یکی از میرورهای فهرست یا PyPI رسمی "
            "(`https://pypi.org/simple/`) پذیرفته می‌شود. دوباره وارد کنید یا انصراف دهید.",
            reply_markup=inline_keyboard([_CANCEL_ROW])
        )
        return
    set_state(user_id, "install_lib_name", {"mirror": mirror})
    send_message(chat_id, f"✅ میرور تنظیم شد: `{_md_code(mirror)}`\n\nحالا نام کتابخانه را وارد کنید:",
                 reply_markup=inline_keyboard([_CANCEL_ROW]))


def _count_open_lib_requests(user_id: int) -> int:
    with get_db() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM pending_requests WHERE user_id=? AND type='install_lib' "
            "AND status IN ('pending','processing')", (user_id,)
        ).fetchone()[0]


def _is_approved_library(spec: str) -> bool:
    with get_db() as conn:
        return conn.execute(
            "SELECT 1 FROM approved_libraries WHERE name=? AND is_active=1", (spec,)
        ).fetchone() is not None


def _create_install_request(user_id: int, spec: str, mirror, auto: bool) -> tuple:
    """ثبت library_installs (pending) و pending_requests؛ نصب خودکار مستقیم 'processing' ثبت می‌شود
    تا مدیر نتواند هم‌زمان همان درخواست را تایید کند. خروجی: (install_id، req_id، کد پیگیری)."""
    tracking_code = _random_code("LIB-", 8)
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO library_installs (user_id, library_name, mirror_url, status, tracking_code) VALUES (?,?,?,?,?)",
            (user_id, spec, mirror, "pending", tracking_code)
        )
        install_id = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO pending_requests (type, user_id, data, status, created_at) VALUES (?,?,?,?,?)",
            ("install_lib", user_id,
             json.dumps({"install_id": install_id, "lib_name": spec, "tracking": tracking_code, "mirror": mirror}),
             "processing" if auto else "pending", datetime.now().isoformat())
        )
        req_id = cur.lastrowid
    return install_id, req_id, tracking_code


def handle_install_lib_name(message: dict):
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    state = get_state(user_id)

    # فقط مشخصه‌ی PEP 508 (نام، extras، نسخه)؛ گزینه‌ی pip، URL، مسیر و نام فایل رد می‌شود.
    spec, err = validate_library_spec(message.get("text") or "")
    if err:
        send_message(chat_id, f"❌ نام کتابخانه معتبر نیست: {md_escape(err)}\n"
                              "فقط اسم پکیج PyPI (مثال: `requests` یا `numpy==1.26.0`) مجاز است.")
        return

    denied = _feature_denial(user_id)
    if denied:
        clear_state(user_id)
        send_message(chat_id, denied)
        return

    mirror = (state.get("data") or {}).get("mirror") or None
    if mirror and (not _plan_allows(user_id, "personal_mirror") or not is_mirror_allowed(mirror)):
        clear_state(user_id)
        send_message(chat_id, "❌ میرور انتخاب‌شده مجاز نیست؛ دوباره از «نصب کتابخانه» شروع کنید.")
        return

    # بررسی سقف (با درخواست‌های pending) و ثبت درخواست زیر یک قفل per-user تا درخواست‌های هم‌زمان از سقف عبور نکنند.
    with plan_resource_lock(user_id):
        ok, reason = check_plan_limit(user_id, "libraries", include_pending=True)
        if not ok:
            clear_state(user_id)
            send_message(chat_id, f"❌ *محدودیت پلن*\n\n{reason}")
            return
        if _count_open_lib_requests(user_id) >= MAX_PENDING_LIB_REQUESTS:
            clear_state(user_id)
            send_message(chat_id, f"⏳ شما {MAX_PENDING_LIB_REQUESTS} درخواست نصب در انتظار دارید؛ "
                                  "پس از بررسی آن‌ها دوباره تلاش کنید.")
            return
        auto = _is_approved_library(spec)
        install_id, req_id, tracking_code = _create_install_request(user_id, spec, mirror, auto)

    clear_state(user_id)
    shown = _md_code(spec)
    if auto:
        send_message(chat_id, f"⚡ کتابخانه `{shown}` قبلاً تایید شده — در حال نصب خودکار...")
        _start_install(spec, mirror, install_id, req_id, None, chat_id, 0, user_id)
        return

    u = get_user(user_id)
    who = md_escape(u["full_name"]) if u and u["full_name"] else str(user_id)
    for admin_id in get_admin_ids():
        send_message(
            admin_id,
            f"📦 *درخواست نصب کتابخانه*\n\n"
            f"👤 کاربر: {who} (`{user_id}`)\n"
            f"📦 کتابخانه: `{shown}`\n"
            f"🌐 میرور: {f'`{_md_code(mirror)}`' if mirror else 'پیش‌فرض (PyPI)'}\n"
            f"🔖 کد پیگیری: `{tracking_code}`",
            reply_markup=inline_keyboard([
                [("✅ تایید و نصب", f"admin_approve_lib:{req_id}"), ("❌ رد", f"admin_reject_lib:{req_id}")]
            ])
        )

    send_message(
        chat_id,
        f"✅ *درخواست نصب ثبت شد!*\n\n"
        f"📦 کتابخانه: `{shown}`\n"
        f"🔖 کد پیگیری: `{tracking_code}`\n\n"
        f"پس از تایید مدیر نصب انجام می‌شود.",
        reply_markup=inline_keyboard([[("🔙 منوی اصلی", "main_menu")]])
    )


# ─── تایید / رد مدیر ───
def _claim_lib_request(req_id: int, new_status: str):
    """تصاحب اتمی درخواست install_lib که هنوز pending است؛ dict ردیف یا None اگر قبلاً پردازش شده."""
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE pending_requests SET status=? WHERE id=? AND type='install_lib' AND status='pending'",
            (new_status, req_id)
        )
        if cur.rowcount != 1:
            return None
        return dict(conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone())


def handle_admin_approve_lib(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return

    # دو کلیک یا دو مدیر هم‌زمان: فقط یکی درخواست را از pending خارج می‌کند و pip را اجرا می‌کند.
    req = _claim_lib_request(req_id, "processing")
    if req is None:
        answer_callback(query["id"], "قبلاً پردازش شده!", True)
        return

    req_data = _request_data(req)
    install_id = req_data.get("install_id")
    lib_name = req_data.get("lib_name")
    if not install_id or not lib_name:
        with get_db() as conn:
            conn.execute("UPDATE pending_requests SET status='failed' WHERE id=?", (req_id,))
        edit_message(chat_id, msg_id, "❌ داده‌ی این درخواست ناقص است.")
        return

    edit_message(chat_id, msg_id, f"⏳ در حال نصب `{_md_code(lib_name)}`...")
    _start_install(lib_name, req_data.get("mirror"), install_id, req_id, admin_id, chat_id, msg_id, req["user_id"])


def handle_admin_reject_lib(query: dict, req_id: int):
    admin_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not is_admin(admin_id):
        answer_callback(query["id"], "دسترسی ندارید!", True)
        return

    with get_db() as conn:
        req = conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone()

    if not req or req["type"] != "install_lib" or req["status"] != "pending":
        answer_callback(query["id"], "این درخواست قبلاً پردازش شده!", True)
        return

    set_state(admin_id, "reject_lib_reason", {
        "req_id": req_id,
        "msg_id": msg_id,
        "chat_id": chat_id,
        "user_id": req["user_id"]
    })
    send_message(admin_id, "❓ دلیل رد درخواست کتابخانه را وارد کنید:",
                 reply_markup=inline_keyboard([_CANCEL_ROW]))


def finish_reject_lib(admin_id: int, state: dict, reason: str) -> None:
    """پایان رد درخواست نصب کتابخانه (state مدیر reject_lib_reason).
    اتمیک: فقط اگر درخواست هنوز pending و از نوع install_lib باشد رد می‌شود و به صاحبش اطلاع داده می‌شود؛
    در غیر این صورت به مدیر «قبلاً پردازش شده» می‌گوید. state مدیر پاک می‌شود."""
    if not is_admin(admin_id):
        return
    clear_state(admin_id)
    try:
        req_id = int(((state or {}).get("data") or {}).get("req_id"))
    except (TypeError, ValueError):
        send_message(admin_id, "⚠️ درخواست نامعتبر است.")
        return

    with get_db() as conn:
        cur = conn.execute(
            "UPDATE pending_requests SET status='rejected' WHERE id=? AND type='install_lib' AND status='pending'",
            (req_id,)
        )
        req = None
        if cur.rowcount == 1:
            req = dict(conn.execute("SELECT * FROM pending_requests WHERE id=?", (req_id,)).fetchone())
            install_id = _request_data(req).get("install_id")
            if install_id is not None:
                conn.execute(
                    "UPDATE library_installs SET status='rejected' WHERE id=? AND user_id=? AND status='pending'",
                    (install_id, req["user_id"])
                )

    if req is None:
        send_message(admin_id, "این درخواست قبلاً پردازش شده.")
        return

    lib_name = _request_data(req).get("lib_name") or ""
    reason = (reason or "").strip()[:MAX_REJECT_REASON_LEN]
    send_message(req["user_id"],
                 f"❌ درخواست نصب کتابخانه `{_md_code(lib_name)}` رد شد.\nدلیل: {md_escape(reason)}")
    send_message(admin_id, "✅ رد ثبت شد.")


# ─── کتابخانه‌ی اختصاصی ───
def handle_custom_lib(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    if not _active_or_admin(user_id):
        send_message(chat_id, _INACTIVE_TEXT)
        return
    if not _plan_allows(user_id, "custom_library"):
        edit_message(
            chat_id, msg_id,
            "❌ این قابلیت برای پلن شما فعال نیست.\nبرای دسترسی به کتابخانه اختصاصی، پلن حرفه‌ای یا بالاتر را تهیه کنید.",
            reply_markup=inline_keyboard([[("💳 ارتقای پلن", "sub_menu"), ("🔙 بازگشت", "main_menu")]])
        )
        return

    with get_db() as conn:
        libs = conn.execute("SELECT lib_name, lib_key FROM custom_libraries WHERE user_id=?", (user_id,)).fetchall()

    text = "🔑 *کتابخانه اختصاصی*\n\nدر اینجا می‌توانید متدها و کتابخانه‌های سفارشی تعریف کنید.\n"
    text += "حتی می‌توانید نام‌ها را به فارسی تغییر دهید!\n\n"

    if libs:
        text += "کتابخانه‌های شما:\n"
        for lib in libs:
            text += f"📚 {md_escape(lib['lib_name'])} (کلید: `{_md_code(lib['lib_key'])}`)\n"

    buttons = [
        [("➕ کتابخانه جدید", "new_custom_lib"), ("🔑 کلید", "use_lib_key")],
        [("🔙 بازگشت", "main_menu")]
    ]
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard(buttons))


def handle_new_custom_lib(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    denied = _feature_denial(user_id, "custom_library")
    if denied:
        send_message(chat_id, denied)
        return

    start_managed_flow(user_id, "custom_lib_name")
    edit_message(
        chat_id, msg_id,
        "📚 *کتابخانه اختصاصی جدید*\n\nنام کتابخانه را وارد کنید:\n(می‌تواند فارسی باشد، مثلاً: کتابخانه\\_من)",
        reply_markup=inline_keyboard([_CANCEL_ROW])
    )


def handle_custom_lib_name(message: dict, text: str):
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]

    denied = _feature_denial(user_id, "custom_library")
    if denied:
        clear_state(user_id)
        send_message(chat_id, denied)
        return

    lib_name = (text or "").strip()
    if not lib_name or len(lib_name) > MAX_CUSTOM_LIB_NAME_LEN:
        send_message(chat_id, f"❌ نام کتابخانه باید ۱ تا {MAX_CUSTOM_LIB_NAME_LEN} کاراکتر باشد. دوباره وارد کنید:",
                     reply_markup=inline_keyboard([_CANCEL_ROW]))
        return

    lib_key = _random_code("KEY-", 12)
    set_state(user_id, "custom_lib_mappings", {"lib_name": lib_name, "lib_key": lib_key, "mappings": {}})
    send_message(
        chat_id,
        f"📚 کتابخانه: *{md_escape(lib_name)}*\n🔑 کلید: `{lib_key}`\n\n"
        f"حالا mapping ها را وارد کنید.\nهر خط یک mapping: `نام_سفارشی=نام_اصلی`\n\n"
        f"مثال:\n`درخواست=requests`\n`دریافت=get`\n`ارسال=post`\n\n"
        f"وقتی تمام شد «ذخیره» بنویسید:",
        reply_markup=inline_keyboard([_CANCEL_ROW])
    )


def _save_custom_lib(user_id: int, chat_id: int, data: dict):
    lib_name = data.get("lib_name")
    lib_key = data.get("lib_key")
    mappings = data.get("mappings") or {}
    clear_state(user_id)
    if not lib_name or not lib_key:
        send_message(chat_id, "❌ اطلاعات کتابخانه ناقص است؛ دوباره از «کتابخانه جدید» شروع کنید.")
        return
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO custom_libraries (user_id, lib_name, lib_key, mappings, created_at) VALUES (?,?,?,?,?)",
                (user_id, lib_name, lib_key, json.dumps(mappings, ensure_ascii=False), datetime.now().isoformat())
            )
    except sqlite3.IntegrityError:
        log.warning(f"کلید تکراری کتابخانه‌ی اختصاصی برای کاربر {user_id}")
        send_message(chat_id, "❌ ذخیره انجام نشد (کلید تکراری)؛ دوباره از «کتابخانه جدید» شروع کنید.")
        return
    send_message(
        chat_id,
        f"✅ کتابخانه اختصاصی *{md_escape(lib_name)}* ذخیره شد!\n🔑 کلید: `{lib_key}`\n"
        f"📎 تعداد mapping: {len(mappings)}",
        reply_markup=inline_keyboard([[("🔑 کتابخانه اختصاصی", "custom_lib")]])
    )


def handle_custom_lib_mappings(message: dict, text: str, state: dict):
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]

    denied = _feature_denial(user_id, "custom_library")
    if denied:
        clear_state(user_id)
        send_message(chat_id, denied)
        return

    text = text or ""
    data = dict((state or {}).get("data") or {})
    if text.strip() == "ذخیره":
        _save_custom_lib(user_id, chat_id, data)
    elif "=" in text:
        mappings, added, errors = add_mappings_from_text(text, data.get("mappings") or {})
        # state در هر پیام از دیتابیس خوانده می‌شود؛ بدون set_state mappingها از دست می‌روند.
        data["mappings"] = mappings
        set_state(user_id, "custom_lib_mappings", data)
        reply = f"✅ {added} mapping اضافه شد (مجموع: {len(mappings)}).\n"
        if errors:
            reply += "\n⚠️ رد شد:\n" + "\n".join(f"• {md_escape(k)}: {md_escape(e)}" for k, e in errors[:5]) + "\n"
        reply += "\nادامه دهید یا «ذخیره» بنویسید."
        send_message(chat_id, reply, reply_markup=inline_keyboard([_CANCEL_ROW]))
    else:
        send_message(chat_id, "❓ mapping را به شکل `نام_سفارشی=نام_اصلی` وارد کنید یا «ذخیره» بنویسید.")


def handle_use_lib_key(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    denied = _feature_denial(user_id, "custom_library")
    if denied:
        send_message(chat_id, denied)
        return

    start_managed_flow(user_id, "use_lib_key")
    send_message(chat_id, "🔑 کلید کتابخانه اختصاصی را وارد کنید:", reply_markup=inline_keyboard([_CANCEL_ROW]))


def handle_use_lib_key_text(message: dict, text: str):
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    clear_state(user_id)

    denied = _feature_denial(user_id, "custom_library")
    if denied:
        send_message(chat_id, denied)
        return

    lib_key = (text or "").strip()[:64]
    with get_db() as conn:
        lib = conn.execute("SELECT lib_name, mappings FROM custom_libraries WHERE lib_key=?", (lib_key,)).fetchone()
    if not lib:
        send_message(chat_id, "❌ کتابخانه‌ای با این کلید یافت نشد.")
        return

    try:
        mappings = json.loads(lib["mappings"] or "{}")
    except (TypeError, ValueError):
        mappings = {}
    if not isinstance(mappings, dict):
        mappings = {}
    items = list(mappings.items())
    lines = [f"• `{_md_code(k)}` → `{_md_code(v)}`" for k, v in items[:MAX_SHOWN_MAPPINGS]]
    if len(items) > MAX_SHOWN_MAPPINGS:
        lines.append(f"… و {len(items) - MAX_SHOWN_MAPPINGS} مورد دیگر")
    send_message(
        chat_id,
        f"📚 *کتابخانه: {md_escape(lib['lib_name'])}*\n\nMappingها:\n{chr(10).join(lines) or 'ندارد'}",
        reply_markup=inline_keyboard([[("🔙 بازگشت", "custom_lib")]])
    )
