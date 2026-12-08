"""
جدول مسیر دامنه‌ی میزبانی ربات (شاخه‌ها عیناً از روتر قبلی).
"""

from pathlib import Path

from kodbot.access.admins import is_admin
from kodbot.access.membership import is_active_user
from kodbot.bale.client import answer_callback, send_document, send_message
from kodbot.bale.messaging import md_escape
from kodbot.handlers.hosting.bots import (
    handle_bot_full_export,
    handle_bot_info,
    handle_bot_monitor,
    handle_bot_redeploy,
    handle_bot_redeploy_ok,
    handle_bots_menu,
    handle_delete_bot_confirm,
    handle_delete_bot_final,
    handle_restart_bot,
    handle_stop_bot,
)
from kodbot.handlers.hosting.database import (
    handle_bot_db,
    handle_bot_db_del,
    handle_bot_db_del_ok,
    handle_bot_db_dl,
    handle_bot_db_file,
    handle_bot_db_pick,
    handle_bot_db_rep,
    handle_bot_db_rep_ok,
    handle_bot_db_reset,
    handle_bot_db_reset_ok,
    handle_bot_db_up,
)
from kodbot.handlers.hosting.deploy import (
    handle_deploy_name,
    handle_deploy_new,
    handle_deploy_states_message,
    handle_deploy_submit,
)
from kodbot.handlers.hosting.env import (
    handle_bot_env,
    handle_bot_env_add,
    handle_bot_env_clear,
    handle_bot_env_clear_ok,
    handle_bot_env_del,
    handle_bot_env_del_ok,
    handle_bot_env_file,
    handle_bot_env_import,
    handle_bot_env_show,
    handle_bot_env_text,
)
from kodbot.handlers.hosting.update import handle_bot_update, handle_bot_update_submit
from kodbot.handlers.hosting.upload import handle_deploy_entry_pick, handle_flow_cancel
from kodbot.handlers.routes.base import NOT_HANDLED, cb_int, cb_parts
from kodbot.services.hosting.project import get_bot_row


def _id(data: str) -> int:
    """شناسه‌ی بخش دوم callback_data؛ ورودی دستکاری‌شده → ValueError (روتر «درخواست نامعتبر» می‌دهد)."""
    value = cb_int(data, 1)
    if value is None:
        raise ValueError("invalid callback argument")
    return value


def _id_and_rest(data: str) -> tuple:
    """(bot_id, بخش سوم) برای callbackهای سه‌بخشی مثل bot_env_show:<id>:<key>."""
    parts = cb_parts(data, 3)
    if parts is None or not parts[2]:
        raise ValueError("invalid callback arguments")
    return _id(data), parts[2]


def _ensure_active(query, user_id) -> bool:
    if is_active_user(user_id) or is_admin(user_id):
        return True
    answer_callback(query["id"], "ابتدا ربات را فعال کنید!", True)
    return False


def route_callback(query, user_id, data, chat_id, msg_id, u):
    """مسیریابی callbackهای مدیریت ربات‌ها (استقرار، آپدیت، دیتابیس، متغیرهای محیطی، لاگ).

    اگر callback به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    ترتیب مهم است: پیشوندهای *_ok پیش از پیشوند کوتاه‌ترِ هم‌ریشه بررسی می‌شوند.
    """
    if data == "bots_menu":
        handle_bots_menu(query)
    elif data.startswith("bot_info:"):
        handle_bot_info(query, _id(data))
    elif data.startswith("delete_bot_confirm:"):
        handle_delete_bot_confirm(query, _id(data))
    elif data.startswith("delete_bot_final:"):
        handle_delete_bot_final(query, _id(data))
    elif data.startswith("bot_full_export:"):
        handle_bot_full_export(query, _id(data))
    elif data.startswith("bot_update:"):
        handle_bot_update(query, _id(data))
    elif data == "bot_update_submit":
        handle_bot_update_submit(query)
    elif data.startswith("bot_redeploy_ok:"):
        handle_bot_redeploy_ok(query, _id(data))
    elif data.startswith("bot_redeploy:"):
        handle_bot_redeploy(query, _id(data))
    elif data.startswith("deploy_entry:"):
        handle_deploy_entry_pick(query, _id(data))
    elif data.startswith("flow_cancel:"):
        handle_flow_cancel(query, _id(data))
    elif data.startswith("bot_db_dl:"):
        handle_bot_db_dl(query, _id(data))
    elif data.startswith("bot_db_reset_ok:"):
        handle_bot_db_reset_ok(query, _id(data))
    elif data.startswith("bot_db_reset:"):
        handle_bot_db_reset(query, _id(data))
    elif data.startswith("bot_db_del_ok:"):
        handle_bot_db_del_ok(query, _id(data))
    elif data.startswith("bot_db_del:"):
        handle_bot_db_del(query, _id(data))
    elif data.startswith("bot_db_rep_ok:"):
        handle_bot_db_rep_ok(query, _id(data))
    elif data.startswith("bot_db_rep:"):
        handle_bot_db_rep(query, _id(data))
    elif data.startswith("bot_db_up:"):
        handle_bot_db_up(query, _id(data))
    elif data.startswith("bot_db_pick:"):
        handle_bot_db_pick(query, *_id_and_rest(data))
    elif data.startswith("bot_db:"):
        handle_bot_db(query, _id(data))
    elif data.startswith("bot_env_show:"):
        handle_bot_env_show(query, *_id_and_rest(data))
    elif data.startswith("bot_env_del_ok:"):
        handle_bot_env_del_ok(query, *_id_and_rest(data))
    elif data.startswith("bot_env_del:"):
        handle_bot_env_del(query, *_id_and_rest(data))
    elif data.startswith("bot_env_clear_ok:"):
        handle_bot_env_clear_ok(query, _id(data))
    elif data.startswith("bot_env_clear:"):
        handle_bot_env_clear(query, _id(data))
    elif data.startswith("bot_env_add:"):
        handle_bot_env_add(query, _id(data))
    elif data.startswith("bot_env_import:"):
        handle_bot_env_import(query, _id(data))
    elif data.startswith("bot_env:"):
        handle_bot_env(query, _id(data))
    elif data == "deploy_new":
        if _ensure_active(query, user_id):
            handle_deploy_new(query)
    elif data == "deploy_submit":
        if _ensure_active(query, user_id):
            handle_deploy_submit(query)
    elif data.startswith("view_log:"):
        bot = get_bot_row(_id(data))
        if bot and bot["user_id"] != user_id and not is_admin(user_id):
            bot = None
        if bot and bot["log_file"] and Path(bot["log_file"]).exists():
            send_document(user_id, bot["log_file"], f"📋 لاگ ربات *{md_escape(bot['bot_name'])}*")
        else:
            answer_callback(query["id"], "فایل لاگ موجود نیست.", True)
    elif data.startswith("stop_bot:"):
        handle_stop_bot(query, _id(data))
    elif data.startswith("restart_bot:"):
        handle_restart_bot(query, _id(data))
    elif data.startswith("bot_monitor:"):
        handle_bot_monitor(query, _id(data))
    else:
        return NOT_HANDLED


def route_state(message, user, user_id, chat_id, text, username, full_name, u, state, st):
    """مسیریابی stateهای متنی/فایلی جریان‌های استقرار، آپدیت، دیتابیس و متغیرهای محیطی.

    اگر state به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if st == "deploy_waiting_name":
        handle_deploy_name(message)
    elif st in ("deploy_file", "deploy_confirm", "deploy_pick_entry",
                "bot_update_wait_file", "bot_update_confirm", "bot_update_pick_entry"):
        handle_deploy_states_message(message, st)
    elif st == "bot_db_wait_file":
        handle_bot_db_file(message)
    elif st == "bot_env_wait_text":
        handle_bot_env_text(message)
    elif st == "bot_env_wait_file":
        handle_bot_env_file(message)
    elif st in ("bot_db_pick", "bot_db_confirm", "bot_db_confirm_apply"):
        send_message(chat_id, "از دکمه‌های پیام قبلی استفاده کنید یا «❌ انصراف» را بزنید.")
    else:
        return NOT_HANDLED
