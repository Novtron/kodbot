"""
جدول مسیر دامنه‌ی کتابخانه‌ها: نصب کتابخانه، میرور شخصی و کتابخانه‌ی اختصاصی.
مجوزها (کاربر فعال، ویژگی پلن، اعتبار میرور) در خود هندلرهای handlers/libraries بررسی می‌شوند.
"""

from kodbot.handlers.libraries import (
    handle_custom_lib,
    handle_custom_lib_mappings,
    handle_custom_lib_name,
    handle_custom_mirror,
    handle_install_lib,
    handle_install_lib_name,
    handle_new_custom_lib,
    handle_select_mirror,
    handle_set_mirror_menu,
    handle_set_mirror_text,
    handle_use_lib_key,
    handle_use_lib_key_text,
)
from kodbot.handlers.routes.base import NOT_HANDLED


def route_callback(query, user_id, data, chat_id, msg_id, u):
    """مسیریابی callbackهای نصب کتابخانه، کتابخانه‌ی اختصاصی و میرورها.

    اگر callback به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if data == "install_lib":
        handle_install_lib(query)
    elif data == "custom_lib":
        handle_custom_lib(query)
    elif data == "new_custom_lib":
        handle_new_custom_lib(query)
    elif data == "set_mirror":
        handle_set_mirror_menu(query)
    elif data == "custom_mirror":
        handle_custom_mirror(query)
    elif data.startswith("select_mirror:"):
        handle_select_mirror(query, data.split(":", 1)[1])
    elif data == "use_lib_key":
        handle_use_lib_key(query)
    else:
        return NOT_HANDLED


def route_state(message, user, user_id, chat_id, text, username, full_name, u, state, st):
    """مسیریابی stateهای نصب کتابخانه، کتابخانه‌ی اختصاصی و میرور.

    اگر state به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if st == "install_lib_name":
        handle_install_lib_name(message)
    elif st == "custom_lib_name":
        handle_custom_lib_name(message, text)
    elif st == "custom_lib_mappings":
        handle_custom_lib_mappings(message, text, state)
    elif st == "set_mirror":
        handle_set_mirror_text(message, text)
    elif st == "use_lib_key":
        handle_use_lib_key_text(message, text)
    else:
        return NOT_HANDLED
