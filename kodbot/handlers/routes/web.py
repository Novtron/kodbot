"""
جدول مسیر دستیار وب و ابزار دریافت سایت؛ فقط dispatch — منطق و بررسی مالکیت/مجوز در handlers/web/*.
"""

from kodbot.access.admins import is_admin
from kodbot.bale.client import send_message
from kodbot.handlers.routes.base import NOT_HANDLED, cb_int
from kodbot.handlers.web.editor import (
    handle_web_add_text,
    handle_web_add_text_input,
    handle_web_edit_css,
    handle_web_edit_css_code,
    handle_web_edit_html,
    handle_web_edit_html_code,
    handle_web_edit_js,
    handle_web_edit_js_code,
    handle_web_raw_code_input,
)
from kodbot.handlers.web.helpers import (
    handle_web_add_element,
    handle_web_css_helper,
    handle_web_examples,
    handle_web_js_snippet,
    handle_web_tutorial,
)
from kodbot.handlers.web.projects import (
    handle_share_to_group,
    handle_use_template,
    handle_web_assistant_menu,
    handle_web_create_group,
    handle_web_delete_confirm,
    handle_web_delete_project,
    handle_web_download,
    handle_web_download_html,
    handle_web_download_preview,
    handle_web_download_zip,
    handle_web_edit_project,
    handle_web_editing_text,
    handle_web_group_name,
    handle_web_manage_projects,
    handle_web_new_project,
    handle_web_new_project_with_template,
    handle_web_preview,
    handle_web_project_name,
    handle_web_share_project,
    handle_web_templates,
)
from kodbot.handlers.web.tools import (
    handle_scrape_approve,
    handle_scrape_reject,
    handle_scrape_reject_reason,
    handle_web_scrape_menu,
    handle_web_scrape_request_prompt,
    handle_web_scrape_url_input,
    handle_web_site_assistant,
    handle_web_tools_menu,
)


INVALID_REQUEST_TEXT = "⚠️ درخواست نامعتبر است."


def _with_id(query, chat_id, data, handler):
    """شناسه‌ی عددی بخش دوم callback_data؛ مقدار نامعتبر به هندلر نمی‌رسد."""
    item_id = cb_int(data)
    if item_id is None:
        send_message(chat_id, INVALID_REQUEST_TEXT)
        return
    handler(query, item_id)


def _share_to_group(query, chat_id, data):
    project_id, group_id = cb_int(data, 1), cb_int(data, 2)
    if project_id is None or group_id is None or data.count(":") != 2:
        send_message(chat_id, INVALID_REQUEST_TEXT)
        return
    handle_share_to_group(query, project_id, group_id)


def route_callback(query, user_id, data, chat_id, msg_id, u):
    """مسیریابی callbackهای دستیار وب و ابزارهای سایت.

    اگر callback به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if data == "web_assistant_menu":
        handle_web_assistant_menu(query)
    elif data == "web_manage_projects":
        handle_web_manage_projects(query)
    elif data == "web_new_project":
        handle_web_new_project(query)
    elif data.startswith("web_template:"):
        handle_web_new_project_with_template(query, data.split(":", 1)[1])
    elif data.startswith("web_edit_project:"):
        _with_id(query, chat_id, data, handle_web_edit_project)
    elif data == "web_edit_html":
        handle_web_edit_html(query)
    elif data == "web_add_text":
        handle_web_add_text(query)
    elif data == "web_edit_css":
        handle_web_edit_css(query)
    elif data == "web_edit_js":
        handle_web_edit_js(query)
    elif data == "web_preview":
        handle_web_preview(query)
    elif data == "web_download":
        handle_web_download(query)
    elif data.startswith("web_download_zip:"):
        _with_id(query, chat_id, data, handle_web_download_zip)
    elif data.startswith("web_download_html:"):
        _with_id(query, chat_id, data, handle_web_download_html)
    elif data.startswith("web_download_preview:"):
        _with_id(query, chat_id, data, handle_web_download_preview)
    elif data.startswith("web_delete:"):
        _with_id(query, chat_id, data, handle_web_delete_project)
    elif data.startswith("web_delete_confirm:"):
        _with_id(query, chat_id, data, handle_web_delete_confirm)
    elif data == "web_templates":
        handle_web_templates(query)
    elif data.startswith("use_template:"):
        handle_use_template(query, data.split(":", 1)[1])
    elif data == "web_create_group":
        handle_web_create_group(query)
    elif data.startswith("web_share_project:"):
        _with_id(query, chat_id, data, handle_web_share_project)
    elif data.startswith("share_to_group:"):
        _share_to_group(query, chat_id, data)
    elif data == "web_tutorial":
        handle_web_tutorial(query)
    elif data == "web_examples":
        handle_web_examples(query)
    elif data == "web_add_heading":
        handle_web_add_element(query, "heading")
    elif data == "web_add_image":
        handle_web_add_element(query, "image")
    elif data == "web_add_link":
        handle_web_add_element(query, "link")
    elif data == "web_add_list":
        handle_web_add_element(query, "list")
    elif data == "web_add_table":
        handle_web_add_element(query, "table")
    elif data == "web_add_audio":
        handle_web_add_element(query, "audio")
    elif data == "web_add_video":
        handle_web_add_element(query, "video")
    elif data == "web_css_color":
        handle_web_css_helper(query, "color")
    elif data == "web_css_font":
        handle_web_css_helper(query, "font")
    elif data == "web_css_size":
        handle_web_css_helper(query, "size")
    elif data == "web_css_background":
        handle_web_css_helper(query, "background")
    elif data == "web_css_border":
        handle_web_css_helper(query, "border")
    elif data == "web_css_spacing":
        handle_web_css_helper(query, "spacing")
    elif data == "web_edit_html_code":
        handle_web_edit_html_code(query)
    elif data == "web_edit_css_code":
        handle_web_edit_css_code(query)
    elif data == "web_edit_js_code":
        handle_web_edit_js_code(query)
    elif data == "web_js_alert":
        handle_web_js_snippet(query, "alert")
    elif data == "web_js_click":
        handle_web_js_snippet(query, "click")
    elif data == "web_js_form":
        handle_web_js_snippet(query, "form")
    elif data == "web_js_timer":
        handle_web_js_snippet(query, "timer")
    elif data == "web_site_assistant":
        handle_web_site_assistant(query)
    elif data == "web_tools_menu":
        handle_web_tools_menu(query)
    elif data == "web_scrape_menu":
        handle_web_scrape_menu(query)
    elif data == "web_scrape_request":
        handle_web_scrape_request_prompt(query)
    elif data.startswith("scrape_approve:"):
        _with_id(query, chat_id, data, handle_scrape_approve)
    elif data.startswith("scrape_reject:"):
        _with_id(query, chat_id, data, handle_scrape_reject)
    else:
        return NOT_HANDLED


def route_state(message, user, user_id, chat_id, text, username, full_name, u, state, st):
    """مسیریابی stateهای دستیار وب و ابزار دریافت سایت.

    اگر state به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if st == "web_project_name":
        handle_web_project_name(message, state, text)
    elif st == "web_group_name":
        handle_web_group_name(message, text)
    elif st == "web_editing":
        handle_web_editing_text(message, state)
    elif st == "scrape_reject_reason" and is_admin(user_id):
        handle_scrape_reject_reason(message)
    elif st == "web_scrape_url":
        handle_web_scrape_url_input(message)
    elif st == "web_add_text":
        handle_web_add_text_input(message, state, text)
    elif st in ("web_raw_html_input", "web_raw_css_input", "web_raw_js_input"):
        handle_web_raw_code_input(message, state, st, text)
    else:
        return NOT_HANDLED
