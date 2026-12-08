"""
تست‌های رگرسیون اصلاحات V1_payments: زنجیره‌ی فاکتور سمت سرور (C-12)، فعال‌سازی اتمی و idempotent
(C-13, M-28)، مصرف اتمی کد تخفیف (C-07)، مدت yearly (C-17/L-11)، اعتبارسنجی enter_discount (M-44)،
فروشگاه اتمی با پلن مؤثر (H-45/C-14)، تخلیه‌ی صف آپدیت‌ها در استارت (C-15) و ترتیب per-user (H-01).

اجرا:  python -m unittest discover -s tests -v
"""
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap

import threading  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402
from unittest import mock  # noqa: E402

try:
    from tests._fakes import BaleRecorder, cb
except ImportError:
    from _fakes import BaleRecorder, cb

from kodbot.config import paths  # noqa: E402
from kodbot.config.plans import PLANS  # noqa: E402
from kodbot.db import connection, schema, settings_store, user_state, users  # noqa: E402
from kodbot.handlers.commerce import shop, subscription  # noqa: E402
from kodbot.handlers.routes import commerce as commerce_routes  # noqa: E402
from kodbot.services import discounts, payments, pricing  # noqa: E402

ADMIN, USER, OTHER = 111, 222, 333


def _q(uid, data="x"):
    return cb(uid, data)["callback_query"]


def _db(sql, args=()):
    with connection.get_db() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _exec(sql, args=()):
    with connection.get_db() as conn:
        conn.execute(sql, args)


def _user(uid):
    return _db("SELECT * FROM users WHERE user_id=?", (uid,))[0]


def _invoice_sends(rec):
    return rec.payloads("sendInvoice")


class _PayBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(_bootstrap.TEST_DATA_DIR)
        schema.init_db()

    def setUp(self):
        for t in ("invoices", "payments", "discount_codes", "discount_uses", "user_states"):
            _exec(f"DELETE FROM {t}")
        future = (datetime.now() + timedelta(days=10)).isoformat()
        for uid in (USER, OTHER):
            users.upsert_user(uid, f"u{uid}", "F L")
            _exec("UPDATE users SET plan='basic', plan_expires_at=?, points=0, total_spent=0, basic_buy_count=0,"
                  " extra_memory_mb=0 WHERE user_id=?", (future, uid))
        users.upsert_user(ADMIN, "admin", "A")
        self._prices = {(p, d): s["price"] for p, v in PLANS.items() for d, s in v["subscriptions"].items()}

    def tearDown(self):
        for (p, d), price in self._prices.items():
            PLANS[p]["subscriptions"][d]["price"] = price
        settings_store.set_setting("payment_token", "")

    # ── helpers ──
    def checkout(self, rec, uid, plan="professional", duration="monthly", code=None):
        subscription.handle_checkout(_q(uid), plan, duration)
        if code:
            q = _q(uid, f"enter_discount:{plan}:{duration}")
            commerce_routes.route_callback(q, uid, q["data"], uid, 7, users.get_user(uid))
            st = user_state.get_state(uid)
            commerce_routes.route_state({}, {}, uid, uid, code, "u", "F", users.get_user(uid), st, st["state"])

    def pay_now(self, uid):
        subscription.handle_pay_now(_q(uid, "pay_now"))

    def last_invoice(self, rec):
        return _invoice_sends(rec)[-1]

    def pre_checkout(self, rec, uid, inv_payload, total, currency="IRR"):
        subscription.handle_pre_checkout({"pre_checkout_query": {
            "id": "pc1", "from": {"id": uid}, "currency": currency, "total_amount": total,
            "invoice_payload": inv_payload}})
        return rec.payloads("answerPreCheckoutQuery")[-1]

    def paid(self, uid, inv_payload, total, charge="CH-1"):
        subscription.handle_successful_payment({"from": {"id": uid}, "successful_payment": {
            "currency": "IRR", "total_amount": total, "invoice_payload": inv_payload,
            "telegram_payment_charge_id": charge, "provider_payment_charge_id": "P-" + charge}})

    def new_code(self, value=50, max_uses=1, **kw):
        code = discounts.create_discount_code("special", value, True, ADMIN, max_uses=max_uses, **kw)
        return code, _db("SELECT id FROM discount_codes WHERE code=?", (code,))[0]["id"]


# ── C-12 / M-28 / C-13: چرخه‌ی فاکتور ──
class InvoiceChainTests(_PayBase):
    def test_pay_now_issues_one_server_side_invoice_and_consumes_state(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            self.pay_now(USER)  # کلیک دوم: state مصرف شده → فاکتور دوم صادر نمی‌شود
        sends = _invoice_sends(rec)
        self.assertEqual(len(sends), 1)
        self.assertTrue(sends[0]["payload"].startswith("inv_"))
        self.assertEqual(sends[0]["prices"][0]["amount"], 200000 * 10)
        self.assertIsNone(user_state.get_state(USER)["state"])
        inv = _db("SELECT * FROM invoices WHERE user_id=?", (USER,))
        self.assertEqual([(i["status"], i["total_amount"]) for i in inv], [("pending", 2000000)])

    def test_new_invoice_cancels_previous_pending_invoice(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            first = self.last_invoice(rec)["payload"]
            self.checkout(rec, USER)
            self.pay_now(USER)
            second = self.last_invoice(rec)["payload"]
            self.assertNotEqual(first, second)
            self.assertFalse(self.pre_checkout(rec, USER, first, 2000000)["ok"])
            self.assertTrue(self.pre_checkout(rec, USER, second, 2000000)["ok"])
        statuses = {i["nonce"]: i["status"] for i in _db("SELECT * FROM invoices")}
        self.assertEqual(statuses, {first: "cancelled", second: "pending"})

    def test_pre_checkout_rejects_tampered_or_foreign_queries(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            payload = self.last_invoice(rec)["payload"]
            self.assertFalse(self.pre_checkout(rec, USER, payload, 10)["ok"])            # مبلغ دستکاری‌شده
            self.assertFalse(self.pre_checkout(rec, OTHER, payload, 2000000)["ok"])      # پرداخت‌کننده‌ی دیگر
            self.assertFalse(self.pre_checkout(rec, USER, "sub_professional_yearly_222_0_0", 10)["ok"])
            self.assertFalse(self.pre_checkout(rec, USER, "random", 10)["ok"])
            ans = self.pre_checkout(rec, USER, payload, 2000000, currency="USD")
            self.assertFalse(ans["ok"])
            self.assertTrue(ans["error_message"])
            self.assertTrue(self.pre_checkout(rec, USER, payload, 2000000)["ok"])
            _exec("UPDATE invoices SET expires_at=? WHERE nonce=?", ((datetime.now() - timedelta(seconds=1)).isoformat(), payload))
            self.assertFalse(self.pre_checkout(rec, USER, payload, 2000000)["ok"])
        self.assertEqual(_db("SELECT status FROM invoices WHERE nonce=?", (payload,))[0]["status"], "expired")

    def test_price_change_invalidates_old_invoice(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            payload = self.last_invoice(rec)["payload"]
            PLANS["professional"]["subscriptions"]["monthly"]["price"] = 250000
            self.assertFalse(self.pre_checkout(rec, USER, payload, 2000000)["ok"])

    def test_successful_payment_activates_once_and_redelivery_is_ignored(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            payload = self.last_invoice(rec)["payload"]
            self.paid(USER, payload, 2000000, charge="TX1")
            self.paid(USER, payload, 2000000, charge="TX1")
        u = _user(USER)
        self.assertEqual(u["plan"], "professional")
        self.assertEqual(u["points"], 500 + 200)   # gift + buy points، فقط یک بار
        self.assertEqual(u["total_spent"], 200000)
        pays = _db("SELECT * FROM payments WHERE user_id=?", (USER,))
        self.assertEqual(len(pays), 1)
        self.assertEqual((pays[0]["status"], pays[0]["charge_id"]), ("paid", "TX1"))
        inv = _db("SELECT * FROM invoices WHERE nonce=?", (payload,))[0]
        self.assertEqual((inv["status"], inv["payment_id"], inv["telegram_charge_id"]), ("paid", pays[0]["id"], "TX1"))
        expires = datetime.fromisoformat(u["plan_expires_at"])
        self.assertAlmostEqual((expires - datetime.now()).total_seconds(), 30 * 86400, delta=120)

    def test_second_payment_of_paid_invoice_is_recorded_for_review(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            payload = self.last_invoice(rec)["payload"]
            self.paid(USER, payload, 2000000, charge="TX1")
            self.paid(USER, payload, 2000000, charge="TX2")
        pays = {p["charge_id"]: p["status"] for p in _db("SELECT * FROM payments WHERE user_id=?", (USER,))}
        self.assertEqual(pays, {"TX1": "paid", "TX2": payments.STATUS_DUPLICATE_PAYMENT})
        self.assertEqual(_user(USER)["points"], 700)
        self.assertTrue(any("بررسی دستی" in t for t in rec.texts(ADMIN)))

    def test_paid_cancelled_invoice_still_activates(self):
        # پرداختِ تأییدشده‌ای که بعد از لغو فاکتور (فاکتور تازه) می‌رسد نباید گم شود.
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            first = self.last_invoice(rec)["payload"]
            self.checkout(rec, USER)
            self.pay_now(USER)
            self.paid(USER, first, 2000000, charge="TX-OLD")
        self.assertEqual(_user(USER)["plan"], "professional")
        self.assertEqual(_db("SELECT status FROM invoices WHERE nonce=?", (first,))[0]["status"], "paid")

    def test_concurrent_deliveries_activate_once(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            payload = self.last_invoice(rec)["payload"]
            threads = [threading.Thread(target=self.paid, args=(USER, payload, 2000000, "TX-C")) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(10)
        self.assertEqual(len(_db("SELECT * FROM payments WHERE user_id=?", (USER,))), 1)
        self.assertEqual(_user(USER)["points"], 700)

    def test_unknown_payload_is_recorded_and_admins_notified(self):
        rec = BaleRecorder()
        with rec.patch():
            self.paid(USER, "other_x", 10000, charge="TX-U")
            self.paid(USER, "other_x", 10000, charge="TX-U")   # تکراری: دوباره ثبت/اعلان نمی‌شود
        pays = _db("SELECT * FROM payments WHERE user_id=?", (USER,))
        self.assertEqual([(p["status"], p["charge_id"]) for p in pays], [("unmatched", "TX-U")])
        self.assertEqual(_user(USER)["plan"], "basic")
        self.assertEqual(sum("بررسی دستی" in t for t in rec.texts(ADMIN)), 1)

    def test_amount_mismatch_is_not_activated(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER)
            self.pay_now(USER)
            payload = self.last_invoice(rec)["payload"]
            self.paid(USER, payload, 10, charge="TX-M")
        self.assertEqual(_user(USER)["plan"], "basic")
        self.assertEqual(_db("SELECT status FROM payments WHERE charge_id='TX-M'")[0]["status"], "review")

    def test_legacy_payload_in_flight_at_deploy_is_activated_once(self):
        rec = BaleRecorder()
        with rec.patch():
            self.paid(USER, f"sub_professional_monthly_{USER}_1700000000_0", 2000000, charge="TX-L")
            self.paid(USER, f"sub_professional_monthly_{USER}_1700000000_0", 2000000, charge="TX-L")
        self.assertEqual(_user(USER)["plan"], "professional")
        self.assertEqual(len(_db("SELECT * FROM payments WHERE user_id=?", (USER,))), 1)
        self.assertTrue(any("نسخه‌ی قبلی" in t for t in rec.texts(ADMIN)))

    def test_send_invoice_refuses_when_token_cannot_be_read(self):
        rec = BaleRecorder()
        with rec.patch(), mock.patch.object(payments, "get_payment_token",
                                            side_effect=settings_store.SettingsReadError("payment_token")):
            self.checkout(rec, USER)
            self.pay_now(USER)
        self.assertEqual(_invoice_sends(rec), [])
        self.assertEqual(_db("SELECT status FROM invoices WHERE user_id=?", (USER,))[0]["status"], "cancelled")
        self.assertEqual(user_state.get_state(USER)["state"], "awaiting_payment")   # تلاش دوباره ممکن است


# ── C-17 / L-11 ──
class DurationTests(_PayBase):
    def test_yearly_purchase_gets_365_days_and_label(self):
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER, plan="basic", duration="yearly")
            self.pay_now(USER)
            inv = self.last_invoice(rec)
            self.paid(USER, inv["payload"], 6000000, charge="TX-Y")
        self.assertIn("یک ساله", inv["description"])
        expires = datetime.fromisoformat(_user(USER)["plan_expires_at"])
        self.assertAlmostEqual((expires - datetime.now()).total_seconds(), 365 * 86400, delta=120)

    def test_unknown_duration_is_refused(self):
        self.assertEqual(payments._activate_subscription(USER, "basic", "weekly", 1000, "p"), "invalid")
        self.assertEqual(_db("SELECT * FROM payments"), [])


# ── C-07 / C-13: کد تخفیف ──
class DiscountTests(_PayBase):
    def test_single_use_code_cannot_be_shared_between_users(self):
        code, cid = self.new_code(50, max_uses=1)
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER, code=code)
            self.pay_now(USER)
            inv = self.last_invoice(rec)
            self.assertEqual(inv["prices"][0]["amount"], 100000 * 10)
            valid, _v, reason = discounts.validate_discount_code(code, OTHER, "professional")
            self.assertFalse(valid)                      # استفاده‌ی رزروشده توسط فاکتور pending کاربر اول
            self.paid(USER, inv["payload"], 1000000, charge="TX-D1")
            valid, _v, _r = discounts.validate_discount_code(code, OTHER, "professional")
            self.assertFalse(valid)
            self.assertFalse(discounts.validate_discount_code(code, USER, "professional")[0])
        self.assertEqual(_db("SELECT used_count FROM discount_codes WHERE id=?", (cid,))[0]["used_count"], 1)

    def test_code_consumed_meanwhile_does_not_lose_paid_activation(self):
        code, cid = self.new_code(50, max_uses=1)
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER, code=code)
            self.pay_now(USER)
            inv = self.last_invoice(rec)
            _exec("UPDATE discount_codes SET used_count=max_uses WHERE id=?", (cid,))
            self.paid(USER, inv["payload"], 1000000, charge="TX-D2")
        self.assertEqual(_user(USER)["plan"], "professional")
        self.assertEqual(_db("SELECT status FROM payments WHERE charge_id='TX-D2'")[0]["status"], "paid")
        self.assertEqual(_db("SELECT used_count FROM discount_codes WHERE id=?", (cid,))[0]["used_count"], 1)
        self.assertTrue(any("قابل مصرف نبود" in t for t in rec.texts(ADMIN)))

    def test_same_user_code_already_used_still_activates_without_crash(self):
        # پیش‌تر: IntegrityError روی discount_uses → پرداخت بدون فعال‌سازی و بدون رکورد.
        code, cid = self.new_code(50, max_uses=5)
        _exec("INSERT INTO discount_uses (code_id, user_id, used_at) VALUES (?,?,?)", (cid, USER, "x"))
        status = payments._activate_subscription(USER, "professional", "monthly", 100000, "p",
                                                 discount_code_id=cid, charge_id="TX-D3")
        self.assertEqual(status, "activated")
        self.assertEqual(len(_db("SELECT * FROM payments WHERE charge_id='TX-D3'")), 1)

    def test_free_100_percent_path_is_atomic_and_idempotent(self):
        code, cid = self.new_code(100, max_uses=1)
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER, code=code)
            self.pay_now(USER)
            self.pay_now(USER)
        self.assertEqual(_invoice_sends(rec), [])
        self.assertEqual(_user(USER)["plan"], "professional")
        pays = _db("SELECT * FROM payments WHERE user_id=?", (USER,))
        self.assertEqual([(p["amount"], p["status"]) for p in pays], [(0, "paid")])
        self.assertEqual(_db("SELECT used_count FROM discount_codes WHERE id=?", (cid,))[0]["used_count"], 1)
        inv = _db("SELECT * FROM invoices WHERE user_id=?", (USER,))[0]
        self.assertEqual(payments.complete_free_invoice(inv), "duplicate")

    def test_free_path_refused_when_code_exhausted(self):
        code, cid = self.new_code(100, max_uses=1)
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER, code=code)
            _exec("UPDATE discount_codes SET used_count=1 WHERE id=?", (cid,))
            self.pay_now(USER)
        self.assertEqual(_user(USER)["plan"], "basic")
        self.assertEqual(_db("SELECT * FROM payments"), [])

    def test_consume_is_conditional(self):
        _code, cid = self.new_code(10, max_uses=1)
        with connection.get_db() as conn:
            self.assertTrue(discounts.consume_discount_in_tx(conn, cid, USER))
            self.assertFalse(discounts.consume_discount_in_tx(conn, cid, OTHER))
        self.assertEqual(_db("SELECT used_count FROM discount_codes WHERE id=?", (cid,))[0]["used_count"], 1)


# ── M-44 ──
class EnterDiscountValidationTests(_PayBase):
    def _route(self, uid, data):
        q = _q(uid, data)
        return commerce_routes.route_callback(q, uid, data, uid, 7, users.get_user(uid))

    def test_free_or_unknown_plan_is_rejected(self):
        code, _cid = self.new_code(10, max_uses=5)
        rec = BaleRecorder()
        with rec.patch():
            for data in ("enter_discount:free:monthly", "enter_discount:enterprise:monthly",
                         "enter_discount:basic:weekly", "enter_discount:x"):
                self._route(USER, data)
                self.assertIsNone(user_state.get_state(USER)["state"], data)
            user_state.set_state(USER, "enter_discount_code", {"plan": "free", "duration": "monthly"})
            st = user_state.get_state(USER)
            commerce_routes.route_state({}, {}, USER, USER, code, "u", "F", users.get_user(USER), st, st["state"])
        self.assertIsNone(user_state.get_state(USER)["state"])
        self.assertEqual(_user(USER)["plan"], "basic")
        self.assertEqual(_db("SELECT * FROM payments"), [])

    def test_valid_discount_flow_still_works(self):
        code, _cid = self.new_code(10, max_uses=5)
        rec = BaleRecorder()
        with rec.patch():
            self.checkout(rec, USER, plan="basic", duration="monthly", code=code)
        st = user_state.get_state(USER)
        self.assertEqual(st["state"], "awaiting_payment")
        self.assertEqual((st["data"]["final_price"], st["data"]["amount_off"]), (45000, 5000))


# ── H-45 / C-14: فروشگاه ──
class ShopTests(_PayBase):
    def test_buy_item_is_atomic_and_uses_effective_plan(self):
        _exec("UPDATE users SET points=100 WHERE user_id=?", (USER,))
        rec = BaleRecorder()
        with rec.patch():
            shop.handle_buy_item(_q(USER), "extra_memory")
        u = _user(USER)
        self.assertEqual((u["points"], u["extra_memory_mb"]), (85, 100))
        _exec("UPDATE users SET plan_expires_at=? WHERE user_id=?", ((datetime.now() - timedelta(days=1)).isoformat(), USER))
        with rec.patch():
            shop.handle_buy_item(_q(USER), "extra_memory")   # پلن منقضی → free → آیتم در دسترس نیست
        u = _user(USER)
        self.assertEqual((u["points"], u["extra_memory_mb"]), (85, 100))

    def test_insufficient_points_change_nothing(self):
        _exec("UPDATE users SET points=3 WHERE user_id=?", (USER,))
        rec = BaleRecorder()
        with rec.patch():
            shop.handle_buy_item(_q(USER), "extra_bot")
        u = _user(USER)
        self.assertEqual((u["points"], u["extra_bots"]), (3, 0))


# ── M-19/M-41: قیمت‌های ذخیره‌شده ──
class PricingTests(_PayBase):
    def tearDown(self):
        _exec("DELETE FROM admin_settings WHERE key LIKE 'price_%'")
        super().tearDown()

    def test_saved_price_applied_and_db_error_reported(self):
        settings_store.set_setting("price_basic_monthly", "55000")
        self.assertEqual(pricing.load_saved_prices_into_plans(), [])
        self.assertEqual(PLANS["basic"]["subscriptions"]["monthly"]["price"], 55000)
        PLANS["basic"]["subscriptions"]["monthly"]["price"] = 50000
        with mock.patch.object(pricing, "get_setting_strict", side_effect=settings_store.SettingsReadError("k")):
            failed = pricing.load_saved_prices_into_plans()
        self.assertIn("price_basic_monthly", failed)
        self.assertEqual(PLANS["basic"]["subscriptions"]["monthly"]["price"], 50000)


def _load_app():
    from kodbot import app
    return app


# ── C-15 / H-01: استارت و dispatch ──
class AppStartupTests(unittest.TestCase):
    def test_drain_processes_payments_and_drops_the_rest(self):
        app = _load_app()
        queue = {0: [{"update_id": 41, "message": {"successful_payment": {}, "from": {"id": 1}}},
                     {"update_id": 42, "message": {"text": "old", "from": {"id": 1}}},
                     {"update_id": 43, "pre_checkout_query": {"id": "old"}}],
                 44: [{"update_id": 44, "callback_query": {"id": "c", "from": {"id": 2}}}],
                 45: []}
        offsets, processed = [], []

        def fake_get_updates(offset=0, timeout=30):
            offsets.append(offset)
            return {"ok": True, "result": queue.get(offset, [])}
        with mock.patch.object(app, "get_updates", fake_get_updates), \
                mock.patch.object(app, "process_update", processed.append):
            self.assertEqual(app._drain_pending_updates(), 45)
        self.assertEqual(offsets, [0, 44, 45])
        self.assertEqual([u["update_id"] for u in processed], [41])

    def test_drain_failure_falls_back_to_last_offset(self):
        app = _load_app()
        calls = []

        def fake_get_updates(offset=0, timeout=30):
            calls.append(offset)
            if offset == 0:
                return {"ok": True, "result": [{"update_id": 7, "message": {"text": "x"}}]}
            raise ConnectionError("down")
        with mock.patch.object(app, "get_updates", fake_get_updates):
            self.assertEqual(app._drain_pending_updates(), 8)
        with mock.patch.object(app, "get_updates", side_effect=ConnectionError("down")):
            self.assertEqual(app._drain_pending_updates(), 0)

    def test_dispatcher_serializes_each_user_but_runs_users_in_parallel(self):
        app = _load_app()
        active, overlap, order = {}, [], []
        lock = threading.Lock()
        both_users_active = threading.Event()

        def handler(update):
            uid = update["message"]["from"]["id"]
            with lock:
                if active.get(uid):
                    overlap.append(uid)
                active[uid] = True
                if active.get(1) and active.get(2):
                    both_users_active.set()
            time.sleep(0.05)
            with lock:
                order.append((uid, update["update_id"]))
                active[uid] = False

        with ThreadPoolExecutor(max_workers=4) as ex:
            d = app._PerUserDispatcher(ex, handler)
            for i in range(5):
                d.submit({"update_id": i, "message": {"from": {"id": 1}}})
                d.submit({"update_id": 100 + i, "message": {"from": {"id": 2}}})
            deadline = time.time() + 5
            while len(order) < 10 and time.time() < deadline:
                time.sleep(0.02)
        self.assertEqual(overlap, [])
        self.assertEqual([i for u, i in order if u == 1], list(range(5)))
        self.assertTrue(both_users_active.is_set())

    def test_dispatcher_cap_never_drops_successful_payment(self):
        app = _load_app()
        seen = []
        gate = threading.Event()

        def handler(update):
            gate.wait(5)
            seen.append(update["update_id"])
        with ThreadPoolExecutor(max_workers=2) as ex:
            d = app._PerUserDispatcher(ex, handler)
            for i in range(app.MAX_QUEUED_PER_USER + 10):
                d.submit({"update_id": i, "message": {"from": {"id": 9}, "text": "spam"}})
            d.submit({"update_id": 999, "message": {"from": {"id": 9}, "successful_payment": {}}})
            gate.set()
            deadline = time.time() + 5
            while 999 not in seen and time.time() < deadline:
                time.sleep(0.02)
        self.assertIn(999, seen)
        self.assertLessEqual(len(seen), app.MAX_QUEUED_PER_USER + 2)


if __name__ == "__main__":
    unittest.main()
