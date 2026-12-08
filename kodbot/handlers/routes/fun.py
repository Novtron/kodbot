"""
جدول مسیر سرگرمی (ایموجی/یونیکد).
"""

from kodbot.handlers.fun import (
    handle_emoji_mix_input,
    handle_emoji_mixer_help,
    handle_emoji_mixer_menu,
    handle_emoji_to_gif_input,
    handle_emoji_to_gif_menu,
    handle_unicode_fun_menu,
)
from kodbot.handlers.routes.base import NOT_HANDLED


def route_callback(query, user_id, data, chat_id, msg_id, u):
    """مسیریابی callbackهای سرگرمی (ایموجی/یونیکد).

    اگر callback به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if data == "unicode_fun_menu":
        handle_unicode_fun_menu(query)
    elif data == "emoji_to_gif":
        handle_emoji_to_gif_menu(query)
    elif data == "emoji_mixer":
        handle_emoji_mixer_menu(query)
    elif data == "emoji_mixer_help":
        handle_emoji_mixer_help(query)
    else:
        return NOT_HANDLED


def route_state(message, user, user_id, chat_id, text, username, full_name, u, state, st):
    """مسیریابی stateهای سرگرمی (ایموجی).

    اگر state به این دامنه تعلق نداشته باشد NOT_HANDLED برمی‌گرداند.
    """
    if st == "emoji_to_gif_waiting":
        handle_emoji_to_gif_input(message)
    elif st == "emoji_mix_waiting":
        handle_emoji_mix_input(message)
    else:
        return NOT_HANDLED
