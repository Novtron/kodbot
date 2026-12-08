"""
پروژه‌های دستیار وب: ساخت، پیش‌نمایش، دانلود، حذف، قالب و اشتراک‌گذاری.

مجوز ساخت پروژه (قابلیت web_assistant و سقف max_web_projects پلن مؤثر) هم در نقطه‌های شروع
(web_new_project، web_template:، use_template:) و هم — قطعی — در create_web_project هنگام INSERT
بررسی می‌شود؛ چون callback_data در اختیار کاربر است و منوها دور زده می‌شوند.
"""

import html as html_lib
import io
import zipfile
from datetime import datetime

from kodbot.access.plans import get_effective_plan
from kodbot.bale.client import answer_callback, api, edit_message, send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.bale.messaging import md_escape
from kodbot.db.connection import get_db
from kodbot.db.user_state import clear_state, get_state, set_state
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK
from kodbot.handlers.web.helpers import project_code
from kodbot.services.web_templates import WEB_TEMPLATES_DATA
from kodbot.utils.files import _md_code


PROJECT_NAME_MIN, PROJECT_NAME_MAX = 2, 30
GROUP_NAME_MAX = 50


def project_menu_keyboard() -> dict:
    """کیبورد ویرایش پروژه‌ی باز (پس از ساخت یا پیام متنی در حالت ویرایش)."""
    return inline_keyboard([
        [("✏️ HTML", "web_edit_html"), ("🎨 CSS", "web_edit_css"), ("⚡ JS", "web_edit_js")],
        [("➕ المان", "web_add_text"), ("👁 پیش‌نمایش", "web_preview")],
        [("📥 دانلود", "web_download"), ("🔙 پروژه‌ها", "web_manage_projects")]
    ])


def _count_projects(conn, user_id: int) -> int:
    return conn.execute("SELECT COUNT(*) AS c FROM web_projects WHERE user_id=?", (user_id,)).fetchone()["c"]


def _allowance(plan: dict, count: int) -> str:
    """'ok' | 'no_plan' (پلن قابلیت ندارد) | 'full' (به سقف رسیده). max=-1 یعنی نامحدود."""
    max_projects = plan.get("max_web_projects", 0)
    if not plan.get("web_assistant", False) or max_projects == 0:
        return "no_plan"
    if max_projects != -1 and count >= max_projects:
        return "full"
    return "ok"


def _web_project_allowance(user_id: int) -> tuple:
    """(وضعیت، سقف، تعداد فعلی) بر اساس پلن مؤثر."""
    plan = get_effective_plan(user_id)
    with get_db() as conn:
        count = _count_projects(conn, user_id)
    return _allowance(plan, count), plan.get("max_web_projects", 0), count


def _limit_view(status: str, max_projects: int, count: int) -> tuple:
    if status == "no_plan":
        return (
            "❌ *محدودیت پلن شما*\n\n"
            "شما می‌توانید پروژه وب بسازید! 😊\n"
            "برای شروع، پلن خود را ارتقا دهید.\n\n"
            "🚀 *پلن Basic* - ۳ پروژه\n"
            "🚀 *پلن Professional* - نامحدود",
            inline_keyboard([[("💳 ارتقا", "upgrade_plan_menu"), ("🔙", "web_assistant_menu")]])
        )
    return (
        f"❌ *محدودیت پروژه رسید*\n\n"
        f"شما {count} پروژه دارید و حداکثر {max_projects} مجاز است.\n\n"
        f"🗑 یک پروژه قدیم را حذف کنید یا پلن را ارتقا دهید.",
        inline_keyboard([[("💳 ارتقا", "upgrade_plan_menu"), ("🔙", "web_manage_projects")]])
    )


def _check_can_create(query: dict, use_edit: bool = True) -> bool:
    """نمایش پیام محدودیت و False اگر کاربر اجازه‌ی ساخت پروژه‌ی جدید ندارد."""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    status, max_projects, count = _web_project_allowance(user_id)
    if status == "ok":
        return True
    text, markup = _limit_view(status, max_projects, count)
    if use_edit:
        edit_message(chat_id, query["message"]["message_id"], text, reply_markup=markup)
    else:
        send_message(chat_id, text, reply_markup=markup)
    return False


def create_web_project(user_id: int, name: str, template_type: str) -> tuple:
    """ساخت پروژه با بررسی پلن و سقف در همان تراکنش INSERT (دو پیام هم‌زمان از سقف عبور نمی‌کنند).
    خروجی: (project_id, None) یا (None, 'no_plan' | 'full')."""
    plan = get_effective_plan(user_id)
    tpl = WEB_TEMPLATES_DATA.get(template_type, {})
    html_val, css_val, js_val = tpl.get("html", ""), tpl.get("css", ""), tpl.get("js", "")
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        status = _allowance(plan, _count_projects(conn, user_id))
        if status != "ok":
            return None, status
        # هر دو دسته ستون (اسکیمای اولیه و migration) پر می‌شوند؛ توضیح در handlers/web/helpers.
        cur = conn.execute(
            "INSERT INTO web_projects "
            "(user_id, project_name, html_code, css_code, js_code, name, html, css, js, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (user_id, name, html_val, css_val, js_val, name, html_val, css_val, js_val, now, now)
        )
        return cur.lastrowid, None


def _load_project(user_id: int, project_id):
    if not project_id:
        return None
    with get_db() as conn:
        return conn.execute("SELECT * FROM web_projects WHERE id=? AND user_id=?", (project_id, user_id)).fetchone()


def build_project_html(code: dict) -> str:
    """فایل HTML کامل (پیش‌نمایش و دانلود) از project_code(...)."""
    return f"""<!DOCTYPE html>
<html dir="rtl" lang="fa">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html_lib.escape(code['name'])}</title>
    <style>
        {code['css']}
    </style>
</head>
<body>
    {code['html']}
    <script>
        {code['js']}
    </script>
</body>
</html>"""


def _send_bytes(chat_id, filename: str, content: bytes, caption: str) -> dict:
    return api("sendDocument", {"chat_id": chat_id, "caption": caption},
               files={"document": (filename, content)})


def handle_web_assistant_menu(query: dict):
    """منوی اصلی دستیار وب"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    plan = get_effective_plan(user_id)

    if not plan.get("web_assistant", False):
        edit_message(
            chat_id, msg_id,
            "🎨 *دستیار HTML/CSS/JS*\n\n"
            "این قابلیت مخصوص پلن پایه و بالاتر است.\n"
            "برای ساخت صفحه وب، ابتدا پلن خود را ارتقا دهید.",
            reply_markup=inline_keyboard([
                [("🚀 ارتقای پلن", "upgrade_plan_menu")],
                [("🔙 بازگشت", "web_site_assistant")]
            ])
        )
        return

    with get_db() as conn:
        proj_count = _count_projects(conn, user_id)
    max_projects = plan.get("max_web_projects", 0)

    status_text = f"📊 پروژه‌های شما: *{proj_count}*"
    if max_projects > 0:
        status_text += f" از {max_projects}"
    elif max_projects == -1:
        status_text += " (بی‌محدود)"

    buttons = [
        [("➕ جدید", "web_new_project"), ("📂 پروژه‌ها", "web_manage_projects")],
        [("🎓 راهنما", "web_tutorial"), ("💡 نمونه‌ها", "web_examples")],
        [("🔙 بازگشت", "web_site_assistant")]
    ]

    edit_message(
        chat_id, msg_id,
        f"🎨 *دستیار HTML/CSS/JS*\n\n{status_text}\n\n"
        f"برای کسانی که کدنویسی بلد نیستند! 😊",
        reply_markup=inline_keyboard(buttons)
    )


def handle_web_manage_projects(query: dict):
    """مدیریت پروژه‌های موجود"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    with get_db() as conn:
        projects = conn.execute(
            "SELECT id, project_name, name FROM web_projects WHERE user_id=? ORDER BY updated_at DESC",
            (user_id,)
        ).fetchall()

    if not projects:
        edit_message(
            chat_id, msg_id,
            "📂 *مدیریت پروژه‌ها*\n\nهیچ پروژه‌ای ندارید! 📭\n\nپروژه جدید بسازید و شروع کنید! 🎨",
            reply_markup=inline_keyboard([[("➕ جدید", "web_new_project"), ("🔙", "web_assistant_menu")]])
        )
        return

    buttons = [[(f"📁 {proj['name'] or proj['project_name']}", f"web_edit_project:{proj['id']}")] for proj in projects]
    buttons.append([("➕ جدید", "web_new_project")])
    buttons.append([("🔙 بازگشت", "web_assistant_menu")])

    edit_message(
        chat_id, msg_id,
        "📂 *مدیریت پروژه‌ها*\n\nپروژه‌های شما و ویرایش آنها:\n\nیکی را برای ویرایش انتخاب کنید:",
        reply_markup=inline_keyboard(buttons)
    )


def handle_web_new_project(query: dict):
    """نوع پروژه جدید را انتخاب کن"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if not _check_can_create(query):
        return

    buttons = [
        [("🏠 ساده", "web_template:simple"), ("🎨 با سبک", "web_template:styled")],
        [("⚙️ تعاملی", "web_template:interactive")],
        [("🔙 بازگشت", "web_manage_projects")]
    ]

    edit_message(chat_id, msg_id,
        "🎨 *ساخت پروژه جدید*\n\n"
        "نوع پروژه را انتخاب کنید:\n\n"
        "🏠 *ساده* - فقط HTML\n"
        "🎨 *با سبک* - HTML + CSS زیبا\n"
        "⚙️ *تعاملی* - HTML + CSS + JavaScript",
        reply_markup=inline_keyboard(buttons)
    )


def _name_prompt_keyboard(back: str = None) -> dict:
    rows = [[("🔙 بازگشت", back)]] if back else []
    rows.append([("❌ انصراف", CANCEL_FLOW_CALLBACK)])
    return inline_keyboard(rows)


def handle_web_new_project_with_template(query: dict, template_type: str):
    """شروع ساخت پروژه با قالب (درخواست نام)"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    if template_type not in WEB_TEMPLATES_DATA:
        answer_callback(query["id"], "❌ قالب یافت نشد.", True)
        return
    if not _check_can_create(query):
        return

    set_state(user_id, "web_project_name", {"template": template_type})
    edit_message(chat_id, msg_id,
        "✏️ *نام پروژه را وارد کنید*\n\n"
        f"نام باید بین {PROJECT_NAME_MIN} تا {PROJECT_NAME_MAX} کاراکتر باشد.\n"
        "مثال: *پورتفولیو من*، *وب‌سایت فروشگاه*، و غیره",
        reply_markup=_name_prompt_keyboard("web_new_project")
    )


def handle_web_project_name(message: dict, state: dict, text: str):
    """state web_project_name: اعتبارسنجی نام و ساخت پروژه."""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    proj_name = (text or "").strip()
    if not proj_name:
        send_message(chat_id, "❌ نام پروژه نمی‌تواند خالی باشد.")
        return
    if not PROJECT_NAME_MIN <= len(proj_name) <= PROJECT_NAME_MAX:
        send_message(chat_id, f"❌ نام باید بین {PROJECT_NAME_MIN} تا {PROJECT_NAME_MAX} کاراکتر باشد.")
        return
    template_type = (state.get("data") or {}).get("template", "blank")
    proj_id, err = create_web_project(user_id, proj_name, template_type)
    if err:
        clear_state(user_id)
        _status, max_projects, count = _web_project_allowance(user_id)
        text_, markup = _limit_view(err, max_projects, count)
        send_message(chat_id, text_, reply_markup=markup)
        return
    set_state(user_id, "web_editing", {"project_id": proj_id})
    send_message(chat_id, f"✅ پروژه *{md_escape(proj_name)}* ایجاد شد!", reply_markup=project_menu_keyboard())


def handle_web_editing_text(message: dict, state: dict):
    """پیام متنی در حالت web_editing: نمایش دوباره‌ی منوی پروژه."""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    proj = _load_project(user_id, (state.get("data") or {}).get("project_id"))
    if not proj:
        send_message(chat_id, "❌ پروژه یافت نشد.",
                     reply_markup=inline_keyboard([[("📂 پروژه‌ها", "web_manage_projects")]]))
        return
    send_message(chat_id, f"📁 *پروژه: {md_escape(project_code(proj)['name'])}*\n\nانتخاب کنید:",
                 reply_markup=project_menu_keyboard())


def handle_web_edit_project(query: dict, project_id: int):
    """ویرایش پروژه موجود"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    proj = _load_project(user_id, project_id)
    if not proj:
        send_message(chat_id, "❌ پروژه یافت نشد!")
        return

    buttons = [
        [("📄 HTML", "web_edit_html"), ("🎨 CSS", "web_edit_css")],
        [("⚙️ JS", "web_edit_js"), ("👁️ پیش‌نمایش", "web_preview")],
        [("📥 دانلود", "web_download"), ("🗑 حذف", f"web_delete:{project_id}")],
        [("🔙 بازگشت", "web_manage_projects")]
    ]

    set_state(user_id, "web_editing", {"project_id": project_id})

    edit_message(chat_id, msg_id,
        f"📁 *{md_escape(project_code(proj)['name'])}*\n\n"
        f"قسمت مورد نظر را برای ویرایش انتخاب کنید:\n\n"
        f"📄 *HTML* - ساختار صفحه\n"
        f"🎨 *CSS* - رنگ و شکل\n"
        f"⚙️ *JavaScript* - تعاملات",
        reply_markup=inline_keyboard(buttons)
    )


def _state_project(query: dict):
    user_id = query["from"]["id"]
    project_id = get_state(user_id).get("data", {}).get("project_id")
    return project_id, _load_project(user_id, project_id)


def handle_web_preview(query: dict):
    """پیش‌نمایش: فایل HTML کامل پروژه‌ی باز ارسال می‌شود."""
    chat_id = query["message"]["chat"]["id"]
    project_id, proj = _state_project(query)
    if not proj:
        send_message(chat_id, "❌ پروژه یافت نشد!")
        return

    code = project_code(proj)
    res = _send_bytes(chat_id, f"web_preview_{project_id}.html", build_project_html(code).encode("utf-8"),
                      f"👁️ پیش‌نمایش: {code['name']}")
    if not res.get("ok"):
        send_message(chat_id, "❌ ارسال فایل پیش‌نمایش ناموفق بود؛ دوباره تلاش کنید.")
        return
    send_message(chat_id,
        f"👁️ *پیش‌نمایش: {md_escape(code['name'])}*\n\n"
        f"فایل HTML به شما ارسال شد. برای مشاهده، فایل را باز کنید.",
        reply_markup=inline_keyboard([[("📥 دانلود HTML", f"web_download_preview:{project_id}")]])
    )


def handle_web_download(query: dict):
    """دانلود پروژه"""
    chat_id = query["message"]["chat"]["id"]
    project_id, proj = _state_project(query)
    if not proj:
        send_message(chat_id, "❌ پروژه یافت نشد!")
        return

    buttons = [
        [("📦 ZIP", f"web_download_zip:{project_id}"), ("📄 HTML", f"web_download_html:{project_id}")],
        [("🔙 بازگشت", f"web_edit_project:{project_id}")]
    ]

    edit_message(chat_id,
        query["message"]["message_id"],
        f"📥 *دانلود {md_escape(project_code(proj)['name'])}*\n\n"
        f"فرمت دانلود را انتخاب کنید:\n\n"
        f"📦 *ZIP* - HTML، CSS، JS جدا\n"
        f"📄 *HTML* - همه در یک فایل",
        reply_markup=inline_keyboard(buttons)
    )


def handle_web_download_zip(query: dict, project_id: int):
    """دانلود پروژه وب به صورت ZIP"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    proj = _load_project(user_id, project_id)
    if not proj:
        answer_callback(query["id"], "❌ پروژه پیدا نشد.", True)
        return
    code = project_code(proj)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("index.html", code["html"])
        zf.writestr("style.css", code["css"])
        zf.writestr("script.js", code["js"])
    res = _send_bytes(chat_id, f"web_{user_id}_{project_id}.zip", buf.getvalue(), f"📦 پروژه: {code['name']}")
    answer_callback(query["id"], "✅ ZIP ارسال شد." if res.get("ok") else "❌ ارسال ناموفق بود.", not res.get("ok"))


def handle_web_download_html(query: dict, project_id: int):
    """دانلود پروژه وب به صورت HTML تکی"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    proj = _load_project(user_id, project_id)
    if not proj:
        answer_callback(query["id"], "❌ پروژه پیدا نشد.", True)
        return
    code = project_code(proj)
    res = _send_bytes(chat_id, f"web_{user_id}_{project_id}.html", build_project_html(code).encode("utf-8"),
                      f"📄 {code['name']}.html")
    answer_callback(query["id"], "✅ HTML ارسال شد." if res.get("ok") else "❌ ارسال ناموفق بود.", not res.get("ok"))


def handle_web_download_preview(query: dict, project_id: int):
    """پیش‌نمایش متنی HTML پروژه"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]
    proj = _load_project(user_id, project_id)
    if not proj:
        answer_callback(query["id"], "❌ پروژه پیدا نشد.", True)
        return
    code = project_code(proj)
    edit_message(chat_id, msg_id,
        f"👁 *پیش‌نمایش: {md_escape(code['name'])}*\n\n"
        f"```html\n{_md_code(code['html'][:500])}\n```",
        reply_markup=inline_keyboard([
            [("📦 دانلود ZIP", f"web_download_zip:{project_id}"),
             ("📄 دانلود HTML", f"web_download_html:{project_id}")],
            [("🔙 بازگشت", f"web_edit_project:{project_id}")]
        ])
    )


def handle_web_delete_project(query: dict, project_id: int):
    """حذف پروژه (تایید دوبار). project_id از callback همان دکمه می‌آید، نه از state."""
    user_id = query["from"]["id"]

    proj = _load_project(user_id, project_id)
    if not proj:
        answer_callback(query["id"], "❌ پروژه یافت نشد.", True)
        return

    edit_message(query["message"]["chat"]["id"],
        query["message"]["message_id"],
        f"⚠️ *حذف پروژه «{md_escape(project_code(proj)['name'])}»*\n\n"
        "آیا مطمئن هستید؟ این عمل برگشت‌ناپذیر است! 🗑️\n\n"
        "تمام فایل‌ها برای همیشه حذف می‌شوند.",
        reply_markup=inline_keyboard([
            [("✅ بله، حذف کن", f"web_delete_confirm:{project_id}"), ("❌ انصراف", f"web_edit_project:{project_id}")]
        ])
    )


def handle_web_delete_confirm(query: dict, project_id: int):
    """تایید حذف پروژه: پروژه و نسخه‌ها/اشتراک‌های آن در یک تراکنش حذف می‌شوند."""
    user_id = query["from"]["id"]

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        deleted = conn.execute("DELETE FROM web_projects WHERE id=? AND user_id=?", (project_id, user_id)).rowcount == 1
        if deleted:
            conn.execute("DELETE FROM web_project_versions WHERE project_id=?", (project_id,))
            conn.execute("DELETE FROM web_project_shares WHERE project_id=?", (project_id,))
    if not deleted:
        answer_callback(query["id"], "❌ پروژه یافت نشد.", True)
        return

    if get_state(user_id).get("data", {}).get("project_id") == project_id:
        clear_state(user_id)

    edit_message(query["message"]["chat"]["id"],
        query["message"]["message_id"],
        "✅ *پروژه حذف شد*\n\n"
        "پروژه شما با موفقیت حذف شد.",
        reply_markup=inline_keyboard([[("📂 پروژه‌ها", "web_manage_projects")]])
    )


def handle_web_templates(query: dict):
    """نمایش قالب‌های آماده"""
    chat_id = query["message"]["chat"]["id"]
    msg_id = query["message"]["message_id"]

    buttons = [[("🎨 " + v["name"], f"use_template:{k}")] for k, v in WEB_TEMPLATES_DATA.items()]
    buttons.append([("🔙 بازگشت", "web_assistant_menu")])

    edit_message(chat_id, msg_id,
        "🎨 *قالب‌های آماده*\n\nیکی را انتخاب کنید تا پروژه جدید شروع کنید:",
        reply_markup=inline_keyboard(buttons)
    )


def handle_use_template(query: dict, template_id: str):
    """شروع ساخت پروژه از یکی از قالب‌های آماده"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    if template_id not in WEB_TEMPLATES_DATA:
        send_message(chat_id, "❌ قالب یافت نشد!")
        return
    if not _check_can_create(query, use_edit=False):
        return

    set_state(user_id, "web_project_name", {"template": template_id})
    send_message(chat_id,
        "✏️ *نام پروژه را وارد کنید*\n\nمثال: پروژه من، وبسایت شرکت",
        reply_markup=_name_prompt_keyboard()
    )


def handle_web_create_group(query: dict):
    """ایجاد گروپ اشتراک"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    set_state(user_id, "web_group_name")
    send_message(chat_id,
        "👥 *نام گروپ را وارد کنید*\n\nمثال: تیم توسعه، دوستان",
        reply_markup=_name_prompt_keyboard()
    )


def handle_web_group_name(message: dict, text: str):
    """state web_group_name: ثبت گروه."""
    user_id = message["from"]["id"]
    chat_id = message["chat"]["id"]
    group_name = (text or "").strip()
    if not group_name:
        send_message(chat_id, "❌ نام گروه خالی است.")
        return
    if len(group_name) > GROUP_NAME_MAX:
        send_message(chat_id, f"❌ نام گروه حداکثر {GROUP_NAME_MAX} کاراکتر می‌تواند باشد.")
        return
    with get_db() as conn:
        conn.execute(
            "INSERT INTO web_groups (owner_id, group_name, created_at) VALUES (?,?,?)",
            (user_id, group_name, datetime.now().isoformat())
        )
    send_message(chat_id, f"✅ گروه *{md_escape(group_name)}* ایجاد شد.",
                 reply_markup=inline_keyboard([[("📂 پروژه‌هایم", "web_manage_projects")]]))
    clear_state(user_id)


def handle_web_share_project(query: dict, project_id: int):
    """اشتراک پروژه با گروپ"""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    if not _load_project(user_id, project_id):
        send_message(chat_id, "❌ پروژه یافت نشد!")
        return

    with get_db() as conn:
        groups = conn.execute(
            "SELECT id, group_name FROM web_groups WHERE owner_id=?",
            (user_id,)
        ).fetchall()

    if not groups:
        send_message(chat_id, "❌ گروپی ندارید. ابتدا گروپ بسازید!")
        return

    buttons = [[("📁 " + g["group_name"], f"share_to_group:{project_id}:{g['id']}")] for g in groups]
    buttons.append([("🔙 بازگشت", "web_manage_projects")])

    send_message(chat_id,
        "🔗 *گروپ را برای اشتراک انتخاب کنید*",
        reply_markup=inline_keyboard(buttons)
    )


def handle_share_to_group(query: dict, project_id: int, group_id: int):
    """ثبت اشتراک فقط اگر پروژه و گروه هر دو متعلق به کاربر باشند؛ اشتراک تکراری ثبت نمی‌شود."""
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        owned = conn.execute(
            "SELECT 1 FROM web_projects p, web_groups g WHERE p.id=? AND p.user_id=? AND g.id=? AND g.owner_id=?",
            (project_id, user_id, group_id, user_id)
        ).fetchone()
        if owned:
            conn.execute(
                "INSERT INTO web_project_shares (project_id, group_id, permission, shared_at) "
                "SELECT ?, ?, 'view', ? WHERE NOT EXISTS "
                "(SELECT 1 FROM web_project_shares WHERE project_id=? AND group_id=?)",
                (project_id, group_id, datetime.now().isoformat(), project_id, group_id)
            )
    if not owned:
        send_message(chat_id, "❌ پروژه یا گروه یافت نشد.")
        return
    send_message(chat_id, "✅ پروژه با گروپ اشتراک شد!")
