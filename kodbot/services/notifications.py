"""
اطلاع‌رسانی به مدیران.
"""

from typing import Optional

from kodbot.access.admins import get_admin_ids
from kodbot.bale.client import send_message


def _notify_admins(text: str, exclude: Optional[int] = None):
    for aid in get_admin_ids():
        if exclude is not None and aid == exclude:
            continue
        try:
            send_message(aid, text)
        except Exception:
            pass
