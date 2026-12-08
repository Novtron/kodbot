"""
ساخت کیبوردهای inline و شیشه‌ای.
"""


def inline_keyboard(buttons: list) -> dict:
    """buttons = [[("متن", "callback_data"), ...], ...]؛ دکمه‌ی لینک: ("متن", "url", "https://...")"""
    keyboard = []
    for row in buttons:
        r = []
        for btn in row:
            if len(btn) == 3 and btn[1] == "url":
                r.append({"text": btn[0], "url": btn[2]})
            else:
                r.append({"text": btn[0], "callback_data": btn[1]})
        keyboard.append(r)
    return {"inline_keyboard": keyboard}


def glass_keyboard(items: list, prefix: str, cols: int = 2) -> dict:
    """ساخت کیبورد شیشه‌ای از لیست آیتم‌ها"""
    rows = []
    row = []
    for i, item in enumerate(items):
        row.append((item["label"], f"{prefix}:{item['id']}"))
        if len(row) == cols:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return inline_keyboard(rows)
