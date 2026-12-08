"""
شروع درخواست پنل سازمانی.
"""

from kodbot.bale.client import send_message
from kodbot.bale.keyboards import inline_keyboard
from kodbot.handlers.hosting.common import CANCEL_FLOW_CALLBACK, start_managed_flow


def handle_enterprise_request(query: dict):
    user_id = query["from"]["id"]
    chat_id = query["message"]["chat"]["id"]

    start_managed_flow(user_id, "enterprise_company_name")
    send_message(chat_id,
        "🏢 *نام شرکت خود را وارد کنید*\n\nمثال: شرکت فن‌آوری ABC",
        reply_markup=inline_keyboard([[("❌ انصراف", CANCEL_FLOW_CALLBACK)]])
    )
