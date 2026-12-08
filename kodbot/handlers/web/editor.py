"""
ویرایش HTML/CSS/JS پروژه‌ی وب.
"""

from kodbot.bale.client import answer_callback, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, get_state, set_state
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK
from kodbot.handlers.web.helpers import append_project_code, project_code, replace_project_code
from kodbot.utils.files import _md_code


RAW_INPUT_STATES = {"web_raw_html_input": "html", "web_raw_css_input": "css", "web_raw_js_input": "js"}
_KIND_LABELS = {"html": "HTML", "css": "CSS", "js": "JavaScript"}
MAX_ADD_TEXT = 2000


def _state_project_id(user_id: int):
    return get_state(user_id).get("data", {}).get("project_id")


def _owned_project(user_id: int, project_id):
    if not project_id:
        return None
    with get_db() as conn:
        return conn.execute("SELECT * FROM web_projects WHERE id=? AND user_id=?", (project_id, user_id)).fetchone()


def _project_nav(project_id) -> list:
    return [[("👁 پیش‌نمایش", "web_preview")], [("🔙 پروژه", f"web_edit_project:{project_id}")]]


def handle_web_edit_html(query: dict):
    """ویرایش HTML بدون کد - دکمه‌های کمکی"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    project_id = _state_project_id(user_id) or 0

    buttons = [
        [("📝 متن", "web_add_text"), ("🖼️ عکس", "web_add_image")],
        [("🎬 فیلم", "web_add_video"), ("🔊 صوت", "web_add_audio")],
        [("📚 عنوان", "web_add_heading"), ("📋 لیست", "web_add_list")],
        [("🔗 لینک", "web_add_link"), ("🔲 جدول", "web_add_table")],
        [("✏️ کد خام", "web_edit_html_code")],
        [("🔙 بازگشت", f"web_edit_project:{project_id}")]
    ]

    edit_message(chat_id, msg_id,
        "📄 *ویرایش HTML*\n\n"
        "برای کسانی که کد بلد نیستند! 🎯\n\n"
        "دکمه مورد نظر را زنید تا عنصر اضافه کنید:",
        reply_markup=inline_keyboard(buttons)
    )


def _start_raw_input(query: dict, kind: str):
    """درخواست کد خام کامل (جایگزینی کل HTML/CSS/JS)؛ state فقط برای پروژه‌ی متعلق به کاربر ثبت می‌شود."""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    project_id = _state_project_id(user_id)
    proj = _owned_project(user_id, project_id)
    if not proj:
        answer_callback(query["id"], "❌ پروژه یافت نشد.", True)
        return

    current = project_code(proj)[kind]
    state = next(st for st, k in RAW_INPUT_STATES.items() if k == kind)
    set_state(user_id, state, {"project_id": project_id})
    label = _KIND_LABELS[kind]
    short = "JS" if kind == "js" else label
    preview = current[:300] + ("…" if len(current) > 300 else "")
    edit_message(chat_id, msg_id,
        f"✏️ *ویرایش مستقیم کد {label}*\n\n"
        f"کد فعلی (نمایش تا ۳۰۰ کاراکتر):\n`{_md_code(preview) or 'خالی'}`\n\n"
        f"کد {short} کامل جدید را در یک پیام ارسال کنید.\n"
        f"⚠️ توجه: کل {short} فعلی با آنچه بفرستید جایگزین می‌شود (نسخه‌ی قبلی ذخیره می‌شود).",
        reply_markup=inline_keyboard([
            [("🔙 بازگشت به پروژه", f"web_edit_project:{project_id}")],
            [("❌ انصراف", CANCEL_FLOW_CALLBACK)]
        ])
    )


def handle_web_edit_html_code(query: dict):
    """دکمه‌ی «✏️ کد خام» HTML: ورودی کد کامل (state web_raw_html_input)."""
    _start_raw_input(query, "html")


def handle_web_add_text(query: dict):
    """افزودن یک پاراگراف متن به HTML پروژه‌ی باز."""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    project_id = _state_project_id(user_id)
    if not _owned_project(user_id, project_id):
        answer_callback(query["id"], "❌ ابتدا یک پروژه را باز کنید.", True)
        return
    set_state(user_id, "web_add_text", {"project_id": project_id})
    send_message(chat_id,
        "📝 *افزودن متن*\n\n"
        "متن مورد نظر را بنویسید:\n"
        "مثال: سلام، این یک متن ساده است!",
        reply_markup=inline_keyboard([
            [("🔙 بازگشت به پروژه", f"web_edit_project:{project_id}")],
            [("❌ انصراف", CANCEL_FLOW_CALLBACK)]
        ])
    )


def handle_web_add_text_input(message: dict, state: dict, text: str):
    """state web_add_text: افزودن <p>متن</p> و بازگشت به حالت ویرایش همان پروژه."""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    project_id = (state.get("data") or {}).get("project_id")
    if not project_id:
        send_message(chat_id, "❌ ابتدا یک پروژه را باز کنید.")
        clear_state(user_id)
        return
    body = (text or "").strip()
    if not body:
        send_message(chat_id, "❌ لطفاً متن را به‌صورت پیام متنی بفرستید.")
        return
    if len(body) > MAX_ADD_TEXT:
        send_message(chat_id, f"❌ متن حداکثر {MAX_ADD_TEXT} کاراکتر می‌تواند باشد.")
        return
    if not append_project_code(user_id, project_id, "html", f"\n<p>{body}</p>"):
        send_message(chat_id, "❌ پروژه یافت نشد.")
        clear_state(user_id)
        return
    set_state(user_id, "web_editing", {"project_id": project_id})
    send_message(chat_id, "✅ متن به HTML اضافه شد.",
        reply_markup=inline_keyboard([
            [("✏️ ادامه ویرایش HTML", "web_edit_html"), ("👁 پیش‌نمایش", "web_preview")],
            [("🔙 پروژه", f"web_edit_project:{project_id}")]
        ])
    )


def handle_web_raw_code_input(message: dict, state: dict, st: str, text: str):
    """stateهای web_raw_*_input: جایگزینی کامل کد (پیام غیرمتنی/خالی رد می‌شود و state می‌ماند)."""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    kind = RAW_INPUT_STATES[st]
    project_id = (state.get("data") or {}).get("project_id")
    if not project_id:
        send_message(chat_id, "❌ ابتدا یک پروژه را باز کنید.")
        clear_state(user_id)
        return
    if not (text or "").strip():
        send_message(chat_id, f"❌ کد {_KIND_LABELS[kind]} را به‌صورت پیام متنی بفرستید (کد فعلی تغییری نکرد).")
        return
    if not replace_project_code(user_id, project_id, kind, text):
        send_message(chat_id, "❌ پروژه یافت نشد.")
        clear_state(user_id)
        return
    set_state(user_id, "web_editing", {"project_id": project_id})
    send_message(chat_id, f"✅ کد {_KIND_LABELS[kind]} جایگزین شد.",
                 reply_markup=inline_keyboard(_project_nav(project_id)))


def handle_web_edit_css(query: dict):
    """ویرایش CSS بدون کد"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    project_id = _state_project_id(user_id) or 0

    buttons = [
        [("🌈 رنگ", "web_css_color"), ("↔️ فاصله", "web_css_spacing")],
        [("🔤 فونت", "web_css_font"), ("⬜ پس‌زمینه", "web_css_background")],
        [("📐 سایز", "web_css_size"), ("🔳 حدود", "web_css_border")],
        [("✏️ کد خام", "web_edit_css_code")],
        [("🔙 بازگشت", f"web_edit_project:{project_id}")]
    ]

    edit_message(chat_id, msg_id,
        "🎨 *ویرایش CSS (زیبایی)*\n\n"
        "عنصر مورد نظر را انتخاب کنید:",
        reply_markup=inline_keyboard(buttons)
    )


def handle_web_edit_css_code(query: dict):
    """دکمه‌ی «✏️ کد خام» CSS (state web_raw_css_input)."""
    _start_raw_input(query, "css")


def handle_web_edit_js(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    project_id = _state_project_id(user_id) or 0

    buttons = [
        [("🖱️ کلیک", "web_js_click"), ("📨 فرم", "web_js_form")],
        [("⏰ تایمر", "web_js_timer"), ("💬 پیام", "web_js_alert")],
        [("✏️ کد خام", "web_edit_js_code")],
        [("🔙 بازگشت", f"web_edit_project:{project_id}")]
    ]

    edit_message(chat_id, msg_id,
        "⚙️ *ویرایش JavaScript (تعاملات)*\n\n"
        "عنصر تعاملی را انتخاب کنید:",
        reply_markup=inline_keyboard(buttons)
    )


def handle_web_edit_js_code(query: dict):
    """دکمه‌ی «✏️ کد خام» JS (state web_raw_js_input)."""
    _start_raw_input(query, "js")
