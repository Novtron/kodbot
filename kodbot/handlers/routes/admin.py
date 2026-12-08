"""
جدول مسیر پنل مدیریت: callbackها و stateهای ورودی مدیر را به هندلرهای handlers/admin/* (و هندلرهای
مدیریتی دامنه‌های میزبانی/کتابخانه) واگذار می‌کند.

دسترسی deny-by-default: هر callback/state متعلق به این دامنه (فهرست‌های _ADMIN_CALLBACKS* و
_ADMIN_STATES*) برای غیرمدیر پیش از هر شاخه رد می‌شود؛ بررسی is_admin داخل هندلرها دفاع در عمق است.
tests/test_fix_v5.py هم‌خوانی این فهرست‌ها با شاخه‌های زنجیره را بررسی می‌کند.
"""

from kodbot.access.admins import is_admin
from kodbot.bale.client import answer_callback, send_message
from kodbot.core.logger import log
from kodbot.db.user_state import clear_state, pop_state_if
from kodbot.handlers.admin import cancel_markup
from kodbot.handlers.admin.bot_store import (
    handle_admin_bot_store,
    handle_admin_botstore_review,
    handle_botstore_approve,
    handle_botstore_reject,
)
from kodbot.handlers.admin.bots import (
    handle_admin_bot_detail,
    handle_admin_bot_owner,
    handle_admin_bots_list,
    handle_admin_bots_menu,
    handle_admin_promote_bot,
    handle_admin_promote_bot_prompt,
    handle_admin_search_bot_input,
    handle_admin_search_bot_prompt,
    handle_admin_view_bot_log,
)
from kodbot.handlers.admin.communication import handle_broadcast_content, handle_broadcast_msg
from kodbot.handlers.admin.content import (
    handle_admin_about_menu,
    handle_admin_content_prompt,
    handle_admin_edit_help_guide,
    handle_admin_news_input,
    handle_admin_news_menu,
)
from kodbot.handlers.admin.engagement import (
    handle_challenge_admin,
    handle_do_draw,
    handle_draw_lottery_menu,
    handle_list_challenges_admin,
    handle_lottery_admin,
    handle_new_challenge_deadline,
    handle_new_challenge_desc,
    handle_new_challenge_prompt,
    handle_new_challenge_title,
    handle_new_lottery_min_points,
    handle_new_lottery_prize,
    handle_new_lottery_prompt,
    handle_new_lottery_title,
)
from kodbot.handlers.admin.finance import (
    handle_change_payment_token,
    handle_create_discount_date,
    handle_create_discount_hours,
    handle_create_discount_prompt,
    handle_create_discount_value,
    handle_discount_panel,
    handle_list_discounts,
    handle_payment_token_input,
    handle_payment_token_panel,
    handle_plan_subscribers,
    handle_revenue_panel,
    handle_subscription_mgmt,
)
from kodbot.handlers.admin.libraries import (
    handle_admin_delete_library,
    handle_admin_libraries_menu,
    handle_admin_library_detail,
    handle_admin_library_owner,
)
from kodbot.handlers.admin.managers import (
    handle_admin_add_channel,
    handle_admin_add_channel_prompt,
    handle_admin_add_manager,
    handle_admin_add_manager_prompt,
    handle_admin_channels_menu,
    handle_admin_make_manager,
    handle_admin_make_manager_ok,
    handle_admin_managers_menu,
    handle_admin_remove_channel,
    handle_admin_remove_channel_prompt,
    handle_admin_remove_manager,
    handle_admin_remove_manager_prompt,
)
from kodbot.handlers.admin.panel import (
    handle_admin_challenge_lottery_menu,
    handle_admin_communication_menu,
    handle_admin_manage_menu,
    handle_admin_panel,
    handle_admin_payment_menu,
    handle_admin_stats_menu,
)
from kodbot.handlers.admin.requests import (
    handle_admin_approve_enterprise,
    handle_admin_reject_enterprise,
    handle_pending_requests,
    handle_view_request,
)
from kodbot.handlers.admin.settings import (
    handle_admin_settings,
    handle_change_channel,
    handle_change_channel_input,
    handle_change_invite_base,
    handle_change_plan_price,
    handle_change_prices,
    handle_change_required_invites,
    handle_edit_price,
    handle_edit_price_input,
    handle_invite_base_input,
    handle_required_invites_input,
)
from kodbot.handlers.admin.stats import handle_realtime_stats, handle_stats_dashboard, handle_weekly_stats
from kodbot.handlers.admin.tickets import (
    handle_admin_close_ticket,
    handle_admin_reply_ticket_input,
    handle_admin_reply_ticket_prompt,
    handle_admin_view_ticket,
    handle_tickets_admin,
)
from kodbot.handlers.admin.users import (
    handle_admin_block_user,
    handle_admin_change_plan,
    handle_admin_deduct_points_input,
    handle_admin_deduct_points_prompt,
    handle_admin_gift_points_input,
    handle_admin_gift_points_prompt,
    handle_admin_search_user,
    handle_admin_send_user_input,
    handle_admin_send_user_prompt,
    handle_admin_unblock_user,
    handle_admin_user_detail,
    handle_block_confirm,
    handle_search_user_prompt,
    handle_set_user_plan,
    handle_user_management,
    handle_view_users_list,
)
from kodbot.handlers.hosting.bots import (
    handle_admin_delete_bot,
    handle_admin_delete_bot_ok,
    handle_admin_redeploy_bot,
    handle_admin_restart_bot,
    handle_admin_stop_bot,
)
from kodbot.handlers.hosting.database import handle_admin_bot_db
from kodbot.handlers.hosting.deploy import finish_reject_deploy, handle_admin_approve_deploy, handle_admin_reject_deploy
from kodbot.handlers.hosting.update import (
    finish_reject_update,
    handle_admin_approve_update,
    handle_admin_reject_update,
)
from kodbot.handlers.libraries import finish_reject_lib, handle_admin_approve_lib, handle_admin_reject_lib
from kodbot.handlers.routes.base import NOT_HANDLED, cb_int, cb_parts

# ─── دامنه‌ی مدیر (deny-by-default) ───
_ADMIN_CALLBACKS = frozenset({
    "admin_panel", "broadcast_msg", "realtime_stats", "weekly_stats", "pending_requests", "revenue_panel",
    "stats_dashboard", "user_management", "search_user_prompt", "discount_panel", "subscription_mgmt",
    "payment_token_panel", "change_payment_token", "lottery_admin", "challenge_admin", "list_challenges_admin",
    "tickets_admin", "admin_settings", "change_channel", "change_invite_base", "change_required_invites",
    "change_prices", "new_lottery", "draw_lottery", "new_challenge", "list_discounts", "admin_manage_menu",
    "admin_communication_menu", "admin_challenge_lottery_menu", "admin_stats_menu", "admin_payment_menu",
    "admin_edit_help_guide", "admin_news_menu", "admin_about_menu", "admin_bots_menu", "admin_channels_menu",
    "admin_managers_menu", "admin_libraries_menu", "admin_bot_store", "admin_search_bot_prompt",
    "admin_edit_news", "admin_broadcast_news", "admin_edit_about", "admin_add_channel", "admin_remove_channel",
    "admin_add_manager", "admin_remove_manager",
})
_ADMIN_CALLBACK_PREFIXES = (
    "pending_requests:", "view_request:", "admin_approve_deploy:", "admin_reject_deploy:", "admin_approve_update:",
    "admin_reject_update:", "admin_approve_lib:", "admin_reject_lib:", "admin_approve_enterprise:",
    "admin_reject_enterprise:", "view_users_list:", "admin_user_detail:", "admin_block_user:", "block_confirm:",
    "admin_unblock_user:", "admin_gift_points:", "admin_send_user:", "admin_change_plan:", "set_user_plan:",
    "create_discount:", "plan_subscribers:", "tickets_admin:", "admin_view_ticket:", "admin_reply_ticket:",
    "admin_close_ticket:", "change_plan_price:", "edit_price:", "admin_deduct_points:", "do_draw:",
    "admin_bots_list:", "admin_library_detail:", "admin_delete_library:", "admin_delete_bot_ok:",
    "admin_delete_bot:", "admin_redeploy_bot:", "admin_bot_db:", "admin_stop_bot:", "admin_restart_bot:",
    "admin_view_bot_log:", "admin_bot_detail:", "admin_promote_bot:", "admin_library_owner:",
    "admin_make_manager_ok:", "admin_make_manager:", "admin_bot_owner:", "botstore_approve:", "botstore_reject:",
    "admin_botstore_review:",
)
_ADMIN_STATES = frozenset({
    "broadcast_waiting_msg", "admin_search_user", "reject_deploy_reason", "reject_update_reason",
    "reject_lib_reason", "admin_gift_points", "admin_send_user_msg", "change_payment_token",
    "admin_change_channel", "admin_change_invite_base", "admin_change_required_invites", "admin_edit_price",
    "admin_deduct_points", "admin_reply_ticket", "create_discount_special", "create_discount_hourly",
    "create_discount_occasion", "create_discount_hourly_hours", "create_discount_occasion_date",
    "new_lottery_title", "new_lottery_prize", "new_lottery_min_points", "new_challenge_title",
    "new_challenge_desc", "new_challenge_deadline", "admin_add_manager", "admin_remove_manager",
    "admin_add_channel", "admin_remove_channel", "admin_edit_news", "admin_broadcast_news", "admin_edit_about",
    "admin_edit_help_guide", "admin_promote_bot", "admin_search_bot",
})


def is_admin_callback(data: str) -> bool:
    return data in _ADMIN_CALLBACKS or data.startswith(_ADMIN_CALLBACK_PREFIXES)


def is_admin_state(st) -> bool:
    return bool(st) and st in _ADMIN_STATES


def _id(data: str, index: int = 1) -> int:
    """عدد صحیح بخش index از callback_data؛ در ورودی دستکاری‌شده ValueError (روتر پاسخ «درخواست نامعتبر» می‌دهد)."""
    value = cb_int(data, index)
    if value is None:
        raise ValueError("invalid callback argument")
    return value


def _parts(data: str, count: int) -> list:
    parts = cb_parts(data, count)
    if parts is None or not all(parts):
        raise ValueError("invalid callback arguments")
    return parts


def _finish_reject(admin_id: int, chat_id: int, st: str, text: str, finish) -> None:
    """دلیل رد درخواست (استقرار/آپدیت/کتابخانه): state یک بار تصاحب و به finish_* مالک دامنه سپرده می‌شود."""
    reason = (text or "").strip()
    if not reason:
        send_message(chat_id, "❌ دلیل رد را به‌صورت متن بفرستید.", reply_markup=cancel_markup())
        return
    data = pop_state_if(admin_id, st)
    if data is None:
        return
    finish(admin_id, {"state": st, "data": data}, reason)


def route_callback(query, user_id, data, chat_id, msg_id, u):
    """مسیریابی callbackهای پنل مدیریت.

    اگر callback به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if is_admin_callback(data) and not is_admin(user_id):
        log.warning(f"callback مدیریتی از غیرمدیر {user_id} رد شد: {data[:64]!r}")
        answer_callback(query["id"], "⛔ دسترسی ندارید!", True)
        return None

    if data == "admin_panel":
        handle_admin_panel(query)
    elif data == "broadcast_msg":
        handle_broadcast_msg(query)
    elif data == "realtime_stats":
        handle_realtime_stats(query)
    elif data == "weekly_stats":
        handle_weekly_stats(query)
    elif data == "pending_requests":
        handle_pending_requests(query)
    elif data.startswith("pending_requests:"):
        handle_pending_requests(query, _id(data))
    elif data.startswith("view_request:"):
        handle_view_request(query, _id(data))
    elif data.startswith("admin_approve_deploy:"):
        handle_admin_approve_deploy(query, _id(data))
    elif data.startswith("admin_reject_deploy:"):
        handle_admin_reject_deploy(query, _id(data))
    elif data.startswith("admin_approve_update:"):
        handle_admin_approve_update(query, _id(data))
    elif data.startswith("admin_reject_update:"):
        handle_admin_reject_update(query, _id(data))
    elif data.startswith("admin_approve_lib:"):
        handle_admin_approve_lib(query, _id(data))
    elif data.startswith("admin_reject_lib:"):
        handle_admin_reject_lib(query, _id(data))
    elif data.startswith("admin_approve_enterprise:"):
        handle_admin_approve_enterprise(query, _id(data))
    elif data.startswith("admin_reject_enterprise:"):
        handle_admin_reject_enterprise(query, _id(data))
    elif data == "revenue_panel":
        handle_revenue_panel(query)
    elif data == "stats_dashboard":
        handle_stats_dashboard(query)
    elif data == "user_management":
        handle_user_management(query)
    elif data == "search_user_prompt":
        handle_search_user_prompt(query)
    elif data.startswith("view_users_list:"):
        handle_view_users_list(query, _id(data))
    elif data.startswith("admin_user_detail:"):
        handle_admin_user_detail(query, _id(data))
    elif data.startswith("admin_block_user:"):
        handle_admin_block_user(query, _id(data))
    elif data.startswith("block_confirm:"):
        parts = _parts(data, 3)
        handle_block_confirm(query, _id(data), parts[2])
    elif data.startswith("admin_unblock_user:"):
        handle_admin_unblock_user(query, _id(data))
    elif data.startswith("admin_gift_points:"):
        handle_admin_gift_points_prompt(query, _id(data))
    elif data.startswith("admin_send_user:"):
        handle_admin_send_user_prompt(query, _id(data))
    elif data.startswith("admin_change_plan:"):
        handle_admin_change_plan(query, _id(data))
    elif data.startswith("set_user_plan:"):
        parts = _parts(data, 3)
        handle_set_user_plan(query, _id(data), parts[2])
    elif data == "discount_panel":
        handle_discount_panel(query)
    elif data.startswith("create_discount:"):
        handle_create_discount_prompt(query, _parts(data, 2)[1])
    elif data == "subscription_mgmt":
        handle_subscription_mgmt(query)
    elif data.startswith("plan_subscribers:"):
        parts = _parts(data, 3)
        handle_plan_subscribers(query, parts[1], _id(data, 2))
    elif data == "payment_token_panel":
        handle_payment_token_panel(query)
    elif data == "change_payment_token":
        handle_change_payment_token(query)
    elif data == "lottery_admin":
        handle_lottery_admin(query)
    elif data == "challenge_admin":
        handle_challenge_admin(query)
    elif data == "list_challenges_admin":
        handle_list_challenges_admin(query)
    elif data == "tickets_admin":
        handle_tickets_admin(query)
    elif data.startswith("tickets_admin:"):
        handle_tickets_admin(query, _id(data))
    elif data.startswith("admin_view_ticket:"):
        handle_admin_view_ticket(query, _id(data))
    elif data.startswith("admin_reply_ticket:"):
        handle_admin_reply_ticket_prompt(query, _id(data))
    elif data.startswith("admin_close_ticket:"):
        handle_admin_close_ticket(query, _id(data))
    elif data == "admin_settings":
        handle_admin_settings(query)
    elif data == "change_channel":
        handle_change_channel(query)
    elif data == "change_invite_base":
        handle_change_invite_base(query)
    elif data == "change_required_invites":
        handle_change_required_invites(query)
    elif data == "change_prices":
        handle_change_prices(query)
    elif data.startswith("change_plan_price:"):
        handle_change_plan_price(query, _parts(data, 2)[1])
    elif data.startswith("edit_price:"):
        parts = _parts(data, 3)
        handle_edit_price(query, parts[1], parts[2])
    elif data.startswith("admin_deduct_points:"):
        handle_admin_deduct_points_prompt(query, _id(data))
    elif data == "new_lottery":
        handle_new_lottery_prompt(query)
    elif data == "draw_lottery":
        handle_draw_lottery_menu(query)
    elif data.startswith("do_draw:"):
        handle_do_draw(query, _id(data))
    elif data == "new_challenge":
        handle_new_challenge_prompt(query)
    elif data == "list_discounts":
        handle_list_discounts(query)
    elif data == "admin_manage_menu":
        handle_admin_manage_menu(query)
    elif data == "admin_communication_menu":
        handle_admin_communication_menu(query)
    elif data == "admin_challenge_lottery_menu":
        handle_admin_challenge_lottery_menu(query)
    elif data == "admin_stats_menu":
        handle_admin_stats_menu(query)
    elif data == "admin_payment_menu":
        handle_admin_payment_menu(query)
    elif data == "admin_edit_help_guide":
        handle_admin_edit_help_guide(query)
    elif data == "admin_news_menu":
        handle_admin_news_menu(query)
    elif data == "admin_about_menu":
        handle_admin_about_menu(query)
    elif data == "admin_bots_menu":
        handle_admin_bots_menu(query)
    elif data == "admin_channels_menu":
        handle_admin_channels_menu(query)
    elif data == "admin_managers_menu":
        handle_admin_managers_menu(query)
    elif data == "admin_libraries_menu":
        handle_admin_libraries_menu(query)
    elif data == "admin_bot_store":
        handle_admin_bot_store(query)
    elif data.startswith("admin_bots_list:"):
        handle_admin_bots_list(query, _id(data))
    elif data == "admin_search_bot_prompt":
        handle_admin_search_bot_prompt(query)
    elif data.startswith("admin_library_detail:"):
        handle_admin_library_detail(query, _id(data))
    elif data.startswith("admin_delete_library:"):
        handle_admin_delete_library(query, _id(data))
    elif data.startswith("admin_delete_bot_ok:"):
        handle_admin_delete_bot_ok(query, _id(data))
    elif data.startswith("admin_delete_bot:"):
        handle_admin_delete_bot(query, _id(data))
    elif data.startswith("admin_redeploy_bot:"):
        handle_admin_redeploy_bot(query, _id(data))
    elif data.startswith("admin_bot_db:"):
        handle_admin_bot_db(query, _id(data))
    elif data.startswith("admin_stop_bot:"):
        handle_admin_stop_bot(query, _id(data))
    elif data.startswith("admin_restart_bot:"):
        handle_admin_restart_bot(query, _id(data))
    elif data.startswith("admin_view_bot_log:"):
        handle_admin_view_bot_log(query, _id(data))
    elif data.startswith("admin_bot_detail:"):
        handle_admin_bot_detail(query, _id(data))
    elif data.startswith("admin_promote_bot:"):
        handle_admin_promote_bot_prompt(query, _id(data))
    elif data.startswith("admin_library_owner:"):
        handle_admin_library_owner(query, _id(data))
    elif data.startswith("admin_make_manager_ok:"):
        handle_admin_make_manager_ok(query, _id(data))
    elif data.startswith("admin_make_manager:"):
        handle_admin_make_manager(query, _id(data))
    elif data.startswith("admin_bot_owner:"):
        handle_admin_bot_owner(query, _id(data))
    elif data.startswith("botstore_approve:"):
        handle_botstore_approve(query, _id(data))
    elif data.startswith("botstore_reject:"):
        handle_botstore_reject(query, _id(data))
    elif data.startswith("admin_botstore_review:"):
        handle_admin_botstore_review(query, _id(data))
    elif data in ("admin_edit_news", "admin_broadcast_news", "admin_edit_about"):
        handle_admin_content_prompt(query, data)
    elif data == "admin_add_channel":
        handle_admin_add_channel_prompt(query)
    elif data == "admin_remove_channel":
        handle_admin_remove_channel_prompt(query)
    elif data == "admin_add_manager":
        handle_admin_add_manager_prompt(query)
    elif data == "admin_remove_manager":
        handle_admin_remove_manager_prompt(query)
    else:
        return NOT_HANDLED


def route_state(message, user, user_id, chat_id, text, username, full_name, u, state, st):
    """مسیریابی stateهای ورودی پنل مدیریت.

    اگر state به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if is_admin_state(st) and not is_admin(user_id):
        # مثلاً مدیری که حذف شده و state نیمه‌کاره دارد؛ state پاک و پیام به fallback روتر سپرده می‌شود.
        log.warning(f"state مدیریتی {st!r} برای غیرمدیر {user_id} پاک شد.")
        clear_state(user_id)
        return NOT_HANDLED

    if st == "broadcast_waiting_msg":
        handle_broadcast_content(message)
    elif st == "admin_search_user":
        handle_admin_search_user(message)
    elif st == "reject_deploy_reason":
        _finish_reject(user_id, chat_id, st, text, finish_reject_deploy)
    elif st == "reject_update_reason":
        _finish_reject(user_id, chat_id, st, text, finish_reject_update)
    elif st == "reject_lib_reason":
        _finish_reject(user_id, chat_id, st, text, finish_reject_lib)
    elif st == "admin_gift_points":
        handle_admin_gift_points_input(message, state)
    elif st == "admin_send_user_msg":
        handle_admin_send_user_input(message, state)
    elif st == "change_payment_token":
        handle_payment_token_input(message)
    elif st == "admin_change_channel":
        handle_change_channel_input(message)
    elif st == "admin_change_invite_base":
        handle_invite_base_input(message)
    elif st == "admin_change_required_invites":
        handle_required_invites_input(message)
    elif st == "admin_edit_price":
        handle_edit_price_input(message, state)
    elif st == "admin_deduct_points":
        handle_admin_deduct_points_input(message, state)
    elif st == "admin_reply_ticket":
        handle_admin_reply_ticket_input(message, state)
    # تطبیق دقیق (نه startswith): stateهای مرحله‌ی دوم هم پیشوند create_discount_ دارند.
    elif st in ("create_discount_special", "create_discount_hourly", "create_discount_occasion"):
        handle_create_discount_value(message, st[len("create_discount_"):])
    elif st == "create_discount_hourly_hours":
        handle_create_discount_hours(message, state)
    elif st == "create_discount_occasion_date":
        handle_create_discount_date(message, state)
    elif st == "new_lottery_title":
        handle_new_lottery_title(message)
    elif st == "new_lottery_prize":
        handle_new_lottery_prize(message, state)
    elif st == "new_lottery_min_points":
        handle_new_lottery_min_points(message)
    elif st == "new_challenge_title":
        handle_new_challenge_title(message)
    elif st == "new_challenge_desc":
        handle_new_challenge_desc(message, state)
    elif st == "new_challenge_deadline":
        handle_new_challenge_deadline(message)
    elif st == "admin_add_manager":
        handle_admin_add_manager(message)
    elif st == "admin_remove_manager":
        handle_admin_remove_manager(message)
    elif st == "admin_add_channel":
        handle_admin_add_channel(message)
    elif st == "admin_remove_channel":
        handle_admin_remove_channel(message)
    elif st in ("admin_edit_news", "admin_broadcast_news", "admin_edit_about", "admin_edit_help_guide"):
        handle_admin_news_input(message)
    elif st == "admin_promote_bot":
        handle_admin_promote_bot(message)
    elif st == "admin_search_bot":
        handle_admin_search_bot_input(message)
    else:
        return NOT_HANDLED
