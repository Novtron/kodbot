"""
متغیرهای محیطی ربات‌ها و ساخت محیط امن پروسه.
"""

import os
import re
from datetime import datetime
from typing import Dict, List, Optional

from kodbot.config.constants import (
    ENV_KEY_RE,
    FORBIDDEN_ENV_KEYS,
    FORBIDDEN_ENV_PREFIXES,
    INFRA_ENV_KEYS,
    INFRA_ENV_PREFIXES,
    KODBOT_SECRET_KEYS,
    KODBOT_SECRET_PREFIXES,
    KODBOT_SECRET_WORDS,
    MAX_ENV_VALUE_BYTES,
    MAX_ENV_VARS_PER_BOT,
)
from kodbot.core.logger import log
from kodbot.db.connection import get_db


def is_forbidden_env_key(key: str) -> bool:
    k = (key or "").upper()
    return k in FORBIDDEN_ENV_KEYS or any(k.startswith(p) for p in FORBIDDEN_ENV_PREFIXES)


def normalize_env_key(key: str) -> Optional[str]:
    """کلید معتبر (حروف بزرگ) یا None"""
    key = (key or "").strip()
    if not ENV_KEY_RE.match(key):
        return None
    return key.upper()


# unescape تک‌گذره تا بک‌اسلشِ escape‌شده پیش از n مصرف شود: "C:\\new" → C:\new (نه خط جدید).
_DQ_ESCAPE_RE = re.compile(r'\\([\\"n])')
_DQ_ESCAPES = {"\\": "\\", '"': '"', "n": "\n"}
# کاراکترهای کنترلی (به‌جز tab و newline) در مقدار env: بایت null اجرای Popen را دائماً شکست می‌دهد.
_ENV_VALUE_BAD_CHARS_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def is_valid_env_value(value) -> bool:
    return isinstance(value, str) and not _ENV_VALUE_BAD_CHARS_RE.search(value)


def parse_env_text(text: str) -> tuple:
    """تبدیل متن KEY=VALUE (چند خطی / فایل .env) به (pairs: dict, errors: list[str]).
    کامنت # ، پیشوند export و مقدار داخل کوتیشن پشتیبانی می‌شود."""
    pairs: Dict[str, str] = {}
    errors: List[str] = []
    for lineno, raw in enumerate((text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        line = raw.strip().lstrip("\ufeff")
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            errors.append(f"خط {lineno}: فرمت KEY=VALUE نیست")
            continue
        key_raw, value = line.split("=", 1)
        key = normalize_env_key(key_raw)
        if key is None:
            errors.append(f"خط {lineno}: نام متغیر نامعتبر است")
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            quote = value[0]
            value = value[1:-1]
            if quote == '"':
                value = _DQ_ESCAPE_RE.sub(lambda m: _DQ_ESCAPES[m.group(1)], value)
        else:
            # کامنت انتهای خط برای مقدار بدون کوتیشن
            m = re.search(r"\s+#", value)
            if m:
                value = value[:m.start()].rstrip()
        pairs[key] = value
    return pairs, errors


def list_bot_env_vars(bot_id: int) -> List[dict]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT key, value, created_at, updated_at FROM bot_env_vars WHERE bot_id=? ORDER BY key",
            (bot_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def mask_env_value(value: str) -> str:
    """دو کاراکتر اول + •••  (برای مقدارهای خیلی کوتاه فقط •••)"""
    value = value or ""
    if len(value) <= 4:
        return "•••"
    return value[:2] + "•••"


def set_bot_env_vars(bot_id: int, pairs: Dict[str, str]) -> dict:
    """افزودن/تغییر متغیرها. خروجی: {ok, added, updated, rejected:[(key, reason)], error}"""
    result = {"ok": True, "added": [], "updated": [], "rejected": [], "error": ""}
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")     # شمارش سقف و نوشتن در یک تراکنش (درخواست‌های هم‌زمان)
        existing = {r["key"] for r in conn.execute(
            "SELECT key FROM bot_env_vars WHERE bot_id=?", (bot_id,)).fetchall()}
        total = len(existing)
        for key, value in pairs.items():
            if is_forbidden_env_key(key):
                result["rejected"].append((key, "کلید ممنوع است"))
                continue
            if not is_valid_env_value(value):
                result["rejected"].append((key, "مقدار کاراکتر کنترلی (مثل بایت null) دارد"))
                continue
            if len(value.encode("utf-8")) > MAX_ENV_VALUE_BYTES:
                result["rejected"].append((key, f"مقدار بیشتر از {MAX_ENV_VALUE_BYTES // 1024} کیلوبایت"))
                continue
            if key not in existing and total >= MAX_ENV_VARS_PER_BOT:
                result["rejected"].append((key, f"سقف {MAX_ENV_VARS_PER_BOT} متغیر پر شده"))
                continue
            conn.execute(
                "INSERT INTO bot_env_vars (bot_id, key, value, created_at, updated_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT(bot_id, key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (bot_id, key, value, now, now))
            if key in existing:
                result["updated"].append(key)
            else:
                existing.add(key)
                total += 1
                result["added"].append(key)
    return result


def delete_bot_env_var(bot_id: int, key: str) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM bot_env_vars WHERE bot_id=? AND key=?", (bot_id, key))
    return cur.rowcount > 0


def clear_bot_env_vars(bot_id: int) -> int:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM bot_env_vars WHERE bot_id=?", (bot_id,))
    return cur.rowcount


def _is_kodbot_secret_env(key: str) -> bool:
    k = key.upper()
    if k in INFRA_ENV_KEYS or any(k.startswith(p) for p in INFRA_ENV_PREFIXES):
        return False
    if k in KODBOT_SECRET_KEYS or any(k.startswith(p) for p in KODBOT_SECRET_PREFIXES):
        return True
    return any(w in k for w in KODBOT_SECRET_WORDS)


def _is_infra_env_key(key: str) -> bool:
    k = key.upper()
    return k in INFRA_ENV_KEYS or any(k.startswith(p) for p in INFRA_ENV_PREFIXES)


def build_bot_env(bot_id: int) -> Dict[str, str]:
    """محیط اجرای پروسه‌ی ربات کاربر:
    از محیط میزبان فقط کلیدهای زیرساختی allowlist (INFRA_ENV_KEYS / INFRA_ENV_PREFIXES) و آن هم پس از
    لایه‌ی دوم denylist اسرار (BOT_TOKEN، PAYMENT_TOKEN، ADMIN_IDS، RAILWAY_* و نام‌های شامل
    TOKEN/SECRET/PASSWORD/API_KEY/PRIVATE/CREDENTIAL)، سپس PYTHONUNBUFFERED=1 و در پایان متغیرهای خود کاربر
    (با اولویت بالاتر، به‌جز کلیدهای ممنوع و مقدارهای دارای کاراکتر کنترلی). مقدار متغیرها هیچ‌جا لاگ نمی‌شود."""
    env = {k: v for k, v in os.environ.items() if _is_infra_env_key(k) and not _is_kodbot_secret_env(k)}
    env["PYTHONUNBUFFERED"] = "1"
    try:
        for row in list_bot_env_vars(bot_id):
            if is_forbidden_env_key(row["key"]):
                continue
            if not is_valid_env_value(row["value"]):
                log.warning(f"متغیر {row['key']} ربات {bot_id} کاراکتر نامعتبر دارد و به پروسه داده نشد.")
                continue
            env[row["key"]] = row["value"]
    except Exception as e:
        log.error(f"خواندن متغیرهای محیطی ربات {bot_id} ناموفق (بدون متغیرهای کاربر اجرا می‌شود): {type(e).__name__}")
    return env
