"""
صدور فاکتور سمت سرور، اعتبارسنجی pre_checkout، پردازش پرداخت موفق و فعال‌سازی اتمی اشتراک.

زنجیره (C-12): create_invoice (ردیف invoices با nonce یکتا = payload فاکتور بله؛ فاکتور pending قبلی
همان کاربر لغو می‌شود) → send_invoice → validate_pre_checkout (فقط فاکتور pending و منقضی‌نشده با
مبلغ/ارز/پرداخت‌کننده‌ی درست، قیمت فعلی پلن و کد تخفیف قابل مصرف) → process_successful_payment
(idempotent روی telegram_payment_charge_id) → _activate_subscription (ثبت پرداخت، پلن، امتیاز و مصرف
کد تخفیف در یک تراکنش). پرداختی که با هیچ فاکتوری تطبیق نکند هرگز گم نمی‌شود: در payments با وضعیت
غیر paid ثبت و به مدیران اطلاع داده می‌شود.
"""

import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Optional, Tuple

from kodbot.bale.client import api, send_message
from kodbot.config.plans import PLANS, duration_days
from kodbot.core.logger import log
from kodbot.db.connection import get_db
from kodbot.db.settings_store import SettingsReadError, get_payment_token, is_test_payment_token
from kodbot.services.discounts import consume_discount_in_tx, discount_amount_off, discount_problem
from kodbot.services.notifications import _notify_admins
from kodbot.ui.menus import main_menu
from kodbot.utils.files import _md_code

CURRENCY = "IRR"
RIAL_PER_TOMAN = 10
# پس از این مهلت pre_checkout فاکتور را رد می‌کند (قیمت/تخفیف کهنه)؛ پرداختی که پیش‌تر تأیید شده همچنان اعمال می‌شود.
INVOICE_TTL = timedelta(hours=1)
NONCE_PREFIX = "inv_"
# payload فاکتورهای نسخه‌ی پیشین: sub_<plan>_<duration>_<user_id>_<ts>_<discount_id>
LEGACY_PAYLOAD_PREFIX = "sub_"

# وضعیت‌های payments برای پرداخت‌هایی که فعال‌سازی خودکار نشدند (در گزارش درآمد paid شمرده نمی‌شوند).
STATUS_UNMATCHED = "unmatched"
STATUS_REVIEW = "review"
STATUS_DUPLICATE_PAYMENT = "duplicate_payment"


class _Abort(Exception):
    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


def get_purchasable_subscription(plan_key, duration) -> Optional[dict]:
    """دوره‌ی اشتراک قابل خرید با درگاه: پلن و دوره موجود، مدت شناخته‌شده و قیمت مثبت؛ وگرنه None."""
    plan = PLANS.get(plan_key) if isinstance(plan_key, str) else None
    if not plan or not isinstance(duration, str):
        return None
    sub = plan.get("subscriptions", {}).get(duration)
    if not sub or duration_days(duration) is None:
        return None
    price = sub.get("price")
    if not isinstance(price, int) or price <= 0:
        return None
    return sub


def _invoice_by_nonce(conn, nonce: str):
    if not nonce or not nonce.startswith(NONCE_PREFIX):
        return None
    return conn.execute("SELECT * FROM invoices WHERE nonce=?", (nonce,)).fetchone()


def create_invoice(user_id: int, plan_key: str, duration: str,
                   discount_code_id=None) -> Tuple[Optional[dict], Optional[str]]:
    """ساخت فاکتور pending با قیمت فعلی پلن و (در صورت وجود) کد تخفیفِ دوباره‌اعتبارسنجی‌شده.
    فاکتورهای pending قبلی همین کاربر لغو می‌شوند. خروجی: (invoice dict, None) یا (None, پیام خطا)."""
    sub = get_purchasable_subscription(plan_key, duration)
    if not sub:
        return None, "پلن یا دوره‌ی اشتراک نامعتبر است."
    price = int(sub["price"])
    now = datetime.now()
    now_iso = now.isoformat()
    nonce = NONCE_PREFIX + secrets.token_hex(12)
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        code_id, amount_off = None, 0
        if discount_code_id:
            try:
                code_id = int(discount_code_id)
            except (TypeError, ValueError):
                return None, "کد تخفیف معتبر نیست"
            dc = conn.execute("SELECT * FROM discount_codes WHERE id=?", (code_id,)).fetchone()
            problem = discount_problem(conn, dc, user_id, plan_key, now_iso)
            if problem:
                return None, problem
            amount_off = discount_amount_off(dc, price)
        amount = price - amount_off
        conn.execute("UPDATE invoices SET status='cancelled', updated_at=? WHERE user_id=? AND status='pending'",
                     (now_iso, user_id))
        cur = conn.execute(
            "INSERT INTO invoices (nonce, user_id, plan, duration, amount, total_amount, currency, discount_code_id,"
            " amount_off, status, created_at, expires_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,'pending',?,?,?)",
            (nonce, user_id, plan_key, duration, amount, amount * RIAL_PER_TOMAN, CURRENCY, code_id,
             amount_off, now_iso, (now + INVOICE_TTL).isoformat(), now_iso),
        )
        invoice_id = cur.lastrowid
    return {
        "id": invoice_id, "nonce": nonce, "user_id": user_id, "plan": plan_key, "duration": duration,
        "price": price, "amount": amount, "amount_off": amount_off, "total_amount": amount * RIAL_PER_TOMAN,
        "currency": CURRENCY, "discount_code_id": code_id,
    }, None


def cancel_invoice(invoice_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("UPDATE invoices SET status='cancelled', updated_at=? WHERE id=? AND status='pending'",
                           (datetime.now().isoformat(), invoice_id))
        return cur.rowcount == 1


def send_invoice(chat_id, title, description, payload, prices, photo_url=None, reply_to=None):
    """ارسال فاکتور بله. اگر توکن درگاه از دیتابیس خوانده نشود فاکتوری صادر نمی‌شود (هرگز fallback بی‌صدا)."""
    try:
        token = get_payment_token()
    except SettingsReadError:
        log.error("صدور فاکتور متوقف شد: توکن پرداخت از دیتابیس خوانده نشد.")
        return {"ok": False, "error": "SettingsReadError"}
    if is_test_payment_token(token):
        # عمداً رد نمی‌شود (سازگاری با استقرارهای آزمایشی)؛ استارت هم به مدیران هشدار می‌دهد.
        log.warning("فاکتور با توکن پرداخت تستی صادر می‌شود — پرداخت واقعی نیست.")
    d = {
        "chat_id": chat_id,
        "title": title,
        "description": description,
        "payload": payload,
        "provider_token": token,
        "currency": CURRENCY,
        "prices": prices
    }
    if photo_url:
        d["photo_url"] = photo_url
    if reply_to:
        d["reply_to_message_id"] = reply_to
    return api("sendInvoice", d)


def _to_int(value) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def validate_pre_checkout(query: dict) -> Tuple[bool, Optional[str]]:
    """تصمیم answerPreCheckoutQuery: (True, None) یا (False, پیام خطای فارسی برای کاربر)."""
    payload = str(query.get("invoice_payload") or "")
    payer = (query.get("from") or {}).get("id")
    total = _to_int(query.get("total_amount"))
    now_iso = datetime.now().isoformat()
    with get_db() as conn:
        inv = _invoice_by_nonce(conn, payload)
        if not inv:
            log.warning(f"pre_checkout رد شد: payload ناشناخته از کاربر {payer}: {payload[:64]!r}")
            return False, "این فاکتور معتبر نیست. لطفاً از منوی «خرید اشتراک» دوباره اقدام کنید."
        if inv["status"] != "pending":
            return False, "این فاکتور دیگر معتبر نیست (لغو یا پرداخت شده). از منوی «خرید اشتراک» دوباره اقدام کنید."
        if inv["expires_at"] and inv["expires_at"] <= now_iso:
            conn.execute("UPDATE invoices SET status='expired', updated_at=? WHERE id=? AND status='pending'",
                         (now_iso, inv["id"]))
            return False, "مهلت پرداخت این فاکتور تمام شده. از منوی «خرید اشتراک» فاکتور تازه بگیرید."
        if payer != inv["user_id"]:
            log.warning(f"pre_checkout رد شد: فاکتور {inv['id']} کاربر {inv['user_id']} توسط {payer}")
            return False, "این فاکتور متعلق به حساب دیگری است."
        currency = query.get("currency")
        if total != inv["total_amount"] or (currency and currency != inv["currency"]):
            log.warning(f"pre_checkout رد شد: مبلغ/ارز فاکتور {inv['id']} ناهمخوان ({total} {currency!r})")
            return False, "مبلغ فاکتور معتبر نیست. از منوی «خرید اشتراک» دوباره اقدام کنید."
        sub = get_purchasable_subscription(inv["plan"], inv["duration"])
        if not sub or int(sub["price"]) != inv["amount"] + (inv["amount_off"] or 0):
            return False, "قیمت این اشتراک تغییر کرده است. از منوی «خرید اشتراک» فاکتور تازه بگیرید."
        if inv["discount_code_id"]:
            dc = conn.execute("SELECT * FROM discount_codes WHERE id=?", (inv["discount_code_id"],)).fetchone()
            problem = discount_problem(conn, dc, inv["user_id"], inv["plan"], now_iso)
            if problem:
                return False, f"کد تخفیف این فاکتور دیگر قابل استفاده نیست ({problem})."
    return True, None


def _record_unactivated(user_id, payload: str, amount: int, charge_id, provider_charge_id: str,
                        status: str, reason: str, plan=None, duration=None) -> str:
    """ثبت پرداخت دریافت‌شده‌ای که خودکار فعال نشد + اطلاع به مدیران و کاربر (پول هرگز بی‌رد گم نمی‌شود)."""
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO payments (user_id, plan, duration, amount, status, transaction_id, provider_id, payload,"
                " created_at, charge_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (user_id, plan, duration, amount, status, charge_id or "", provider_charge_id or "", payload,
                 datetime.now().isoformat(), charge_id),
            )
    except sqlite3.IntegrityError:
        log.info(f"پرداخت تکراری (charge {str(charge_id)[:24]}) قبلاً ثبت شده بود.")
        return "duplicate"
    log.error(f"⛔ پرداخت نیازمند بررسی: کاربر {user_id}، مبلغ {amount}، وضعیت {status}، دلیل: {reason}")
    _notify_admins(
        "⚠️ *پرداخت نیازمند بررسی دستی*\n\n"
        f"کاربر: `{_md_code(str(user_id))}`\n"
        f"مبلغ: {amount:,} تومان\n"
        f"وضعیت: `{status}`\n"
        f"دلیل: {reason}\n"
        f"شناسه‌ی تراکنش: `{_md_code(str(charge_id or '-'))}`\n"
        f"payload: `{_md_code(payload[:64])}`"
    )
    if user_id:
        send_message(
            user_id,
            "✅ پرداخت شما دریافت شد ولی خودکار با فاکتور شما تطبیق داده نشد.\n"
            "مدیران آن را بررسی و نتیجه را اعلام می‌کنند.\n"
            f"شناسه‌ی پیگیری: `{_md_code(str(charge_id or '-'))}`"
        )
    return status


def _process_legacy_payload(user_id, payload: str, amount: int, charge_id, provider_charge_id: str) -> str:
    # فاکتورهایی که پیش از استقرار این نسخه صادر و تأیید شده‌اند؛ پول گرفته شده، پس فعال‌سازی می‌شوند.
    parts = payload.split("_")
    plan_key = parts[1] if len(parts) > 1 else None
    duration = parts[2] if len(parts) > 2 else None
    if len(parts) > 3 and parts[3] != str(user_id):
        return _record_unactivated(user_id, payload, amount, charge_id, provider_charge_id, STATUS_REVIEW,
                                   "فاکتور قدیمی متعلق به کاربر دیگری است", plan_key, duration)
    if not get_purchasable_subscription(plan_key, duration):
        return _record_unactivated(user_id, payload, amount, charge_id, provider_charge_id, STATUS_REVIEW,
                                   "پلن/دوره‌ی فاکتور قدیمی نامعتبر است", plan_key, duration)
    discount_code_id = _to_int(parts[5]) if len(parts) > 5 else 0
    status = _activate_subscription(user_id, plan_key, duration, amount, payload,
                                    discount_code_id=discount_code_id or 0, charge_id=charge_id or "",
                                    provider_charge_id=provider_charge_id)
    if status == "activated":
        _notify_admins(
            "ℹ️ *پرداخت با فاکتور نسخه‌ی قبلی*\n\n"
            f"کاربر `{_md_code(str(user_id))}` اشتراک {PLANS[plan_key]['name']} ({duration}) را با "
            f"{amount:,} تومان پرداخت کرد و فعال شد (قیمت فعلی: {PLANS[plan_key]['subscriptions'][duration]['price']:,}).\n"
            "در صورت مغایرت مبلغ، بررسی کنید."
        )
    return status


def process_successful_payment(user_id, payment: dict) -> str:
    """پردازش پیام successful_payment بله. خروجی: 'activated' | 'duplicate' | وضعیت ثبت بدون فعال‌سازی."""
    payload = str(payment.get("invoice_payload") or "")
    charge_id = str(payment.get("telegram_payment_charge_id") or "").strip() or None
    provider_charge_id = str(payment.get("provider_payment_charge_id") or "")
    total = _to_int(payment.get("total_amount")) or 0
    currency = payment.get("currency")
    amount = total // RIAL_PER_TOMAN
    log.info(f"successful_payment: کاربر {user_id}، payload {payload[:40]!r}، مبلغ {total} {currency!r}، "
             f"charge {str(charge_id)[:24]}")

    if charge_id:
        with get_db() as conn:
            seen = conn.execute("SELECT id FROM payments WHERE charge_id=?", (charge_id,)).fetchone()
        if seen:
            log.info(f"successful_payment تکراری (charge {charge_id[:24]}) نادیده گرفته شد.")
            return "duplicate"

    with get_db() as conn:
        inv = _invoice_by_nonce(conn, payload)
        inv = dict(inv) if inv else None
    if inv:
        args = (user_id, payload, amount, charge_id, provider_charge_id)
        if user_id != inv["user_id"]:
            return _record_unactivated(*args, STATUS_REVIEW, f"پرداخت‌کننده با صاحب فاکتور {inv['id']} یکی نیست",
                                       inv["plan"], inv["duration"])
        if total != inv["total_amount"] or (currency and currency != inv["currency"]):
            return _record_unactivated(*args, STATUS_REVIEW,
                                       f"مبلغ پرداختی با فاکتور {inv['id']} ({inv['total_amount']} {inv['currency']}) نمی‌خواند",
                                       inv["plan"], inv["duration"])
        if inv["status"] == "paid":
            if not charge_id:
                # بدون شناسه‌ی تراکنش نمی‌توان پرداخت دوم را از تحویل دوباره‌ی همان آپدیت تشخیص داد.
                log.warning(f"successful_payment بدون charge id برای فاکتور پرداخت‌شده‌ی {inv['id']} نادیده گرفته شد.")
                return "duplicate"
            return _record_unactivated(*args, STATUS_DUPLICATE_PAYMENT,
                                       f"فاکتور {inv['id']} قبلاً پرداخت و اعمال شده بود (پرداخت دوم)",
                                       inv["plan"], inv["duration"])
        status = _activate_subscription(
            user_id, inv["plan"], inv["duration"], inv["amount"], payload,
            discount_code_id=inv["discount_code_id"] or 0, charge_id=charge_id or "",
            provider_charge_id=provider_charge_id, invoice_id=inv["id"],
        )
        if status == "invalid":
            return _record_unactivated(*args, STATUS_REVIEW, f"پلن/دوره‌ی فاکتور {inv['id']} نامعتبر است",
                                       inv["plan"], inv["duration"])
        return status
    if payload.startswith(LEGACY_PAYLOAD_PREFIX):
        return _process_legacy_payload(user_id, payload, amount, charge_id, provider_charge_id)
    return _record_unactivated(user_id, payload, amount, charge_id, provider_charge_id, STATUS_UNMATCHED,
                               "payload با هیچ فاکتوری تطبیق ندارد")


def complete_free_invoice(invoice: dict) -> str:
    """فعال‌سازی فاکتور با مبلغ صفر (تخفیف ۱۰۰٪) بدون درگاه؛ کد تخفیف باید همین حالا قابل مصرف باشد."""
    status = _activate_subscription(
        invoice["user_id"], invoice["plan"], invoice["duration"], 0, invoice["nonce"],
        discount_code_id=invoice.get("discount_code_id") or 0, invoice_id=invoice["id"], require_discount=True,
    )
    if status != "activated":
        cancel_invoice(invoice["id"])
    return status


def _activate_subscription(user_id: int, plan_key: str, duration: str, amount: int,
                           payload: str, discount_code_id: int = 0,
                           charge_id: str = "", provider_charge_id: str = "",
                           invoice_id: int = None, require_discount: bool = False) -> str:
    """فعال‌سازی مشترک مسیر پرداخت و تخفیف ۱۰۰٪، همه در یک تراکنش: ثبت payments (یکتا روی charge_id و
    invoice_id → تکرار بی‌اثر)، paid کردن فاکتور، مصرف شرطی کد تخفیف، پلن/انقضا و امتیازها.
    مصرف‌نشدن کد در مسیر پولی مانع فعال‌سازی نمی‌شود (پول گرفته شده) و به مدیران اطلاع داده می‌شود؛
    با require_discount=True (مسیر رایگان) فعال‌سازی لغو می‌شود.
    خروجی: 'activated' | 'duplicate' | 'invalid' | 'discount_unavailable'."""
    plan = PLANS.get(plan_key)
    days = duration_days(duration)
    if not plan or days is None:
        log.error(f"فعال‌سازی رد شد: پلن/مدت ناشناخته {plan_key!r}/{duration!r} برای کاربر {user_id}")
        return "invalid"
    now = datetime.now()
    now_iso = now.isoformat()
    expires_at = (now + timedelta(days=days)).isoformat()
    gift_points = int(plan.get("subscriptions", {}).get(duration, {}).get("gift_points", 0) or 0)
    buy_points = max(0, int(amount)) // 1000
    discount_consumed = None
    basic_count = 0
    try:
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    "INSERT INTO payments (user_id, plan, duration, amount, status, transaction_id, provider_id,"
                    " payload, created_at, charge_id, invoice_id) VALUES (?,?,?,?,'paid',?,?,?,?,?,?)",
                    (user_id, plan_key, duration, amount, charge_id or "", provider_charge_id or "", payload,
                     now_iso, charge_id or None, invoice_id),
                )
            except sqlite3.IntegrityError:
                raise _Abort("duplicate")
            payment_id = cur.lastrowid
            if invoice_id is not None:
                cur = conn.execute(
                    "UPDATE invoices SET status='paid', paid_at=?, updated_at=?, telegram_charge_id=?,"
                    " provider_charge_id=?, payment_id=? WHERE id=? AND status!='paid'",
                    (now_iso, now_iso, charge_id or None, provider_charge_id or None, payment_id, invoice_id),
                )
                if cur.rowcount != 1:
                    raise _Abort("duplicate")
            if discount_code_id:
                discount_consumed = consume_discount_in_tx(conn, int(discount_code_id), user_id, now_iso)
                if not discount_consumed and require_discount:
                    raise _Abort("discount_unavailable")
            conn.execute("INSERT OR IGNORE INTO users (user_id, joined_at) VALUES (?, ?)", (user_id, now_iso))
            if plan_key == "basic":
                row = conn.execute("SELECT basic_buy_count FROM users WHERE user_id=?", (user_id,)).fetchone()
                basic_count = (row["basic_buy_count"] or 0) + 1
                conn.execute(
                    "UPDATE users SET plan=?, plan_expires_at=?, total_spent=total_spent+?, basic_buy_count=?,"
                    " points=points+? WHERE user_id=?",
                    (plan_key, expires_at, amount, basic_count, gift_points + buy_points, user_id)
                )
            else:
                conn.execute(
                    "UPDATE users SET plan=?, plan_expires_at=?, total_spent=total_spent+?, points=points+?"
                    " WHERE user_id=?",
                    (plan_key, expires_at, amount, gift_points + buy_points, user_id)
                )
    except _Abort as e:
        log.info(f"فعال‌سازی اشتراک کاربر {user_id} انجام نشد: {e.status} (invoice={invoice_id})")
        return e.status

    log.info(f"اشتراک {plan_key}/{duration} کاربر {user_id} فعال شد (پرداخت {payment_id}، "
             f"امتیاز هدیه {gift_points} + خرید {buy_points}).")
    if discount_code_id and not discount_consumed:
        _notify_admins(
            "⚠️ *کد تخفیف هنگام پرداخت قابل مصرف نبود*\n\n"
            f"کاربر `{_md_code(str(user_id))}` با کد تخفیف شماره‌ی {int(discount_code_id)} مبلغ {amount:,} تومان "
            f"پرداخت کرد؛ کد در این فاصله تمام/منقضی/غیرفعال شده بود. اشتراک فعال شد."
        )
    if basic_count >= 3:
        send_message(
            user_id,
            "⚠️ *توجه:* شما ۳ بار اشتراک پایه خریداری کرده‌اید.\n"
            "از این به بعد برای خرید اشتراک پایه، ابتدا باید یک بار اشتراک حرفه‌ای تهیه کنید."
        )
    send_message(
        user_id,
        f"🎉 *پرداخت موفق!*\n\n"
        f"✅ اشتراک {plan['name']} فعال شد!\n"
        f"💰 مبلغ: {amount:,} تومان\n"
        f"📅 انقضا: {expires_at[:10]}\n"
        f"🎁 امتیاز هدیه: {gift_points} امتیاز",
        reply_markup=main_menu(user_id)
    )
    return "activated"
