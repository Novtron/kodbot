"""
ابزارهای کمکی افزودن المان، CSS، JS، آموزش و مثال‌ها؛ و توابع مشترک خواندن/نوشتن کد پروژه‌ی وب.

هر کد پروژه در دو ستون است: html/css/js/name (ستون‌های migration، منبع اصلی) و
html_code/css_code/js_code/project_name (اسکیمای اولیه). ردیف‌های قدیمی فقط ستون دوم را دارند،
پس خواندن با fallback است و هر نوشتن هر دو ستون را با یک مقدار به‌روز می‌کند.
"""

from datetime import datetime

from kodbot.bale.client import answer_callback, edit_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.db.connection import get_db
from kodbot.db.user_state import get_state
from kodbot.utils.files import _md_code


# allowlist نام ستون‌ها (در SQL درج می‌شوند): نوع کد → (ستون اصلی، ستون قدیمی)
CODE_COLUMNS = {"html": ("html", "html_code"), "css": ("css", "css_code"), "js": ("js", "js_code")}
MAX_PROJECT_VERSIONS = 5


def _current_sql(kind: str) -> str:
    new, legacy = CODE_COLUMNS[kind]
    return f"(CASE WHEN COALESCE({new},'')<>'' THEN {new} ELSE COALESCE({legacy},'') END)"


def project_code(proj) -> dict:
    """نام و کد مؤثر پروژه (ستون اصلی، در صورت خالی بودن ستون قدیمی)."""
    def pick(new, legacy):
        keys = proj.keys()
        value = proj[new] if new in keys else None
        if not value and legacy in keys:
            value = proj[legacy]
        return value or ""
    return {
        "name": pick("name", "project_name"),
        "html": pick("html", "html_code"),
        "css": pick("css", "css_code"),
        "js": pick("js", "js_code"),
    }


def save_project_version(conn, project_id: int) -> None:
    """نسخه‌ی فعلی کد پروژه را پیش از جایگزینی کامل در web_project_versions نگه می‌دارد (آخرین N نسخه)."""
    conn.execute(
        "INSERT INTO web_project_versions (project_id, version_number, html_code, css_code, js_code, created_at) "
        f"SELECT id, COALESCE((SELECT MAX(version_number) FROM web_project_versions WHERE project_id=?), 0) + 1, "
        f"{_current_sql('html')}, {_current_sql('css')}, {_current_sql('js')}, ? FROM web_projects WHERE id=?",
        (project_id, datetime.now().isoformat(), project_id)
    )
    conn.execute(
        "DELETE FROM web_project_versions WHERE project_id=? AND id NOT IN "
        "(SELECT id FROM web_project_versions WHERE project_id=? ORDER BY id DESC LIMIT ?)",
        (project_id, project_id, MAX_PROJECT_VERSIONS)
    )


def append_project_code(user_id: int, project_id: int, kind: str, addition: str) -> bool:
    """افزودن اتمی به انتهای کد (یک UPDATE، با بررسی مالکیت). False اگر پروژه‌ی کاربر نباشد."""
    new, legacy = CODE_COLUMNS[kind]
    current = _current_sql(kind)
    with get_db() as conn:
        cur = conn.execute(
            f"UPDATE web_projects SET {new}={current} || ?, {legacy}={current} || ?, updated_at=? "
            "WHERE id=? AND user_id=?",
            (addition, addition, datetime.now().isoformat(), project_id, user_id)
        )
    return cur.rowcount == 1


def replace_project_code(user_id: int, project_id: int, kind: str, text: str) -> bool:
    """جایگزینی کامل کد با نسخه‌گیری قبلی، در یک تراکنش. False اگر پروژه‌ی کاربر نباشد."""
    new, legacy = CODE_COLUMNS[kind]
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        owned = conn.execute("SELECT 1 FROM web_projects WHERE id=? AND user_id=?", (project_id, user_id)).fetchone()
        if not owned:
            return False
        save_project_version(conn, project_id)
        conn.execute(
            f"UPDATE web_projects SET {new}=?, {legacy}=?, updated_at=? WHERE id=?",
            (text, text, datetime.now().isoformat(), project_id)
        )
    return True


def handle_web_add_element(query: dict, element_type: str):
    """اضافه کردن المان HTML به پروژه"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    state = get_state(user_id)
    project_id = state.get("data", {}).get("project_id")
    if not project_id:
        answer_callback(query["id"], "❌ ابتدا یک پروژه را باز کنید.", True)
        return

    snippets = {
        "heading": '<h2>عنوان بخش</h2>',
        "image": '<img src="تصویر.jpg" alt="توضیح تصویر" style="max-width:100%;">',
        "link": '<a href="https://example.com">متن لینک</a>',
        "list": '<ul>\n  <li>مورد اول</li>\n  <li>مورد دوم</li>\n  <li>مورد سوم</li>\n</ul>',
        "table": '<table border="1">\n  <tr><th>عنوان ۱</th><th>عنوان ۲</th></tr>\n  <tr><td>داده ۱</td><td>داده ۲</td></tr>\n</table>',
        "audio": '<audio controls>\n  <source src="صدا.mp3" type="audio/mpeg">\n</audio>',
        "video": '<video controls width="100%">\n  <source src="ویدیو.mp4" type="video/mp4">\n</video>',
    }
    names = {
        "heading": "عنوان", "image": "تصویر", "link": "لینک",
        "list": "لیست", "table": "جدول", "audio": "صدا", "video": "ویدیو"
    }

    snippet = snippets.get(element_type, "")
    name = names.get(element_type, element_type)

    if not append_project_code(user_id, project_id, "html", "\n" + snippet):
        answer_callback(query["id"], "❌ پروژه یافت نشد.", True)
        return

    edit_message(chat_id, msg_id,
        f"✅ *{name}* به HTML اضافه شد!\n\nکد اضافه‌شده:\n`{_md_code(snippet[:100])}`",
        reply_markup=inline_keyboard([
            [("✏️ ویرایش HTML", "web_edit_html"), ("👁 پیش‌نمایش", "web_preview")],
            [("🔙 ویرایش پروژه", f"web_edit_project:{project_id}")]
        ])
    )


def handle_web_css_helper(query: dict, css_type: str):
    """کمک‌دهنده CSS برای ویرایش استایل"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    state = get_state(user_id)
    project_id = state.get("data", {}).get("project_id")

    templates = {
        "color": "color: #333333;\nbackground-color: #ffffff;",
        "font": "font-family: Arial, sans-serif;\nfont-size: 16px;\nfont-weight: bold;",
        "size": "width: 100%;\nmax-width: 800px;\nheight: auto;",
        "background": "background-color: #f5f5f5;\nbackground-image: linear-gradient(135deg, #667eea, #764ba2);",
        "border": "border: 1px solid #ccc;\nborder-radius: 8px;\nbox-shadow: 0 2px 4px rgba(0,0,0,0.1);",
        "spacing": "margin: 10px auto;\npadding: 20px;\ngap: 16px;",
    }
    names = {
        "color": "رنگ‌ها", "font": "فونت", "size": "اندازه",
        "background": "پس‌زمینه", "border": "کادر", "spacing": "فاصله‌گذاری"
    }

    snippet = templates.get(css_type, "")
    name = names.get(css_type, css_type)

    if project_id and snippet and append_project_code(user_id, project_id, "css", "\n/* " + name + " */\n" + snippet):
        edit_message(chat_id, msg_id,
            f"✅ کد CSS *{name}* اضافه شد!\n\n`{snippet}`",
            reply_markup=inline_keyboard([
                [("✏️ ویرایش CSS", "web_edit_css"), ("👁 پیش‌نمایش", "web_preview")],
                [("🔙 ویرایش پروژه", f"web_edit_project:{project_id}")]
            ])
        )
        return

    edit_message(chat_id, msg_id,
        f"💡 *قالب CSS برای {name}:*\n\n`{snippet}`\n\nابتدا یک پروژه را باز کنید تا اعمال شود.",
        reply_markup=inline_keyboard([
            [("📂 پروژه‌هایم", "web_manage_projects")],
            [("🔙 دستیار وب", "web_assistant_menu")]
        ])
    )


def handle_web_js_snippet(query: dict, js_type: str):
    """اضافه کردن قطعه کد JS آماده"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    state = get_state(user_id)
    project_id = state.get("data", {}).get("project_id")

    snippets = {
        "alert": 'function showAlert(msg) {\n  alert(msg || "پیام!");\n}\n// showAlert("سلام!");',
        "click": 'document.querySelector("#btn").addEventListener("click", function() {\n  alert("کلیک شد!");\n});',
        "form": 'document.querySelector("form").addEventListener("submit", function(e) {\n  e.preventDefault();\n  alert("فرم ارسال شد!");\n});',
        "timer": 'setTimeout(function() {\n  alert("زمان تمام شد!");\n}, 3000); // ۳ ثانیه',
    }
    names = {"alert": "پیام هشدار", "click": "رویداد کلیک", "form": "ارسال فرم", "timer": "تایمر"}

    snippet = snippets.get(js_type, "")
    name = names.get(js_type, js_type)

    if project_id and snippet and append_project_code(user_id, project_id, "js", "\n// " + name + "\n" + snippet):
        edit_message(chat_id, msg_id,
            f"✅ کد JS *{name}* اضافه شد!\n\n`{_md_code(snippet[:120])}`",
            reply_markup=inline_keyboard([
                [("✏️ ویرایش JS", "web_edit_js"), ("👁 پیش‌نمایش", "web_preview")],
                [("🔙 ویرایش پروژه", f"web_edit_project:{project_id}")]
            ])
        )
        return

    edit_message(chat_id, msg_id,
        f"💡 *قطعه کد JS - {name}:*\n\n`{_md_code(snippet)}`\n\nابتدا یک پروژه را باز کنید.",
        reply_markup=inline_keyboard([
            [("📂 پروژه‌هایم", "web_manage_projects")],
            [("🔙 دستیار وب", "web_assistant_menu")]
        ])
    )


def handle_web_tutorial(query: dict):
    """نمایش راهنمای دستیار وب"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    text = (
        "🎓 *راهنمای دستیار وب*\n\n"
        "با این ابزار می‌توانید وب‌سایت HTML/CSS/JS بسازید.\n\n"
        "📝 *مراحل ساخت سایت:*\n"
        "۱. یک پروژه جدید ایجاد کنید\n"
        "۲. HTML ساختار صفحه را بنویسید\n"
        "۳. CSS استایل را اعمال کنید\n"
        "۴. JS رفتار صفحه را تعریف کنید\n"
        "۵. پیش‌نمایش بگیرید\n"
        "۶. فایل نهایی را دانلود کنید\n\n"
        "💡 *نکته:* از دکمه «المان‌ها» برای اضافه کردن\n"
        "عناصر آماده استفاده کنید."
    )
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([
        [("🎨 شروع پروژه", "web_new_project"), ("📂 پروژه‌هایم", "web_manage_projects")],
        [("🔙 بازگشت", "web_assistant_menu")]
    ]))


def handle_web_examples(query: dict):
    """نمایش نمونه پروژه‌های وب"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    text = (
        "💡 *نمونه پروژه‌های آماده*\n\n"
        "قالب‌های زیر آماده استفاده هستند:\n\n"
        "📰 *وبلاگ* - مناسب برای نوشتن مطلب\n"
        "💼 *پورتفولیو* - نمایش کارهای شما\n"
        "🚀 *صفحه فرود* - معرفی محصول یا خدمات\n\n"
        "هر قالب شامل HTML، CSS و JS پایه است."
    )
    edit_message(chat_id, msg_id, text, reply_markup=inline_keyboard([
        [("📰 وبلاگ", "use_template:blog"), ("💼 پورتفولیو", "use_template:portfolio")],
        [("🚀 صفحه فرود", "use_template:landing")],
        [("🔙 بازگشت", "web_assistant_menu")]
    ]))
