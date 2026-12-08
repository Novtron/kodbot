"""
تست‌های رگرسیون اصلاحات پایه (V0_foundation): اتصال دیتابیس، مهاجرت‌ها، مدیران، تنظیمات،
پلن مؤثر، حذف توکن از لاگ/خطا، Markdown، لغو FSM، callback نامعتبر و ابزارهای امن pip.

اجرا:  python -m unittest discover -s tests -v
"""
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap

import json  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402
import sqlite3  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import traceback  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

try:
    from tests._fakes import BaleRecorder, FakeResponse, cb, msg
except ImportError:
    from _fakes import BaleRecorder, FakeResponse, cb, msg

from kodbot import app  # noqa: E402
from kodbot.access import admins, plans as access_plans  # noqa: E402
from kodbot.bale import client as bale_client, messaging  # noqa: E402
from kodbot.config import paths, plans as config_plans, settings  # noqa: E402
from kodbot.core import background, logger as core_logger  # noqa: E402
from kodbot.db import connection, schema, settings_store, user_state, users  # noqa: E402
from kodbot.handlers import router  # noqa: E402
from kodbot.handlers.hosting import common as hosting_common  # noqa: E402
from kodbot.handlers.routes import base as routes_base  # noqa: E402
from kodbot.services.hosting import requirements as reqs  # noqa: E402

ADMIN, USER = 111, 222


def _clear_settings(*keys):
    with connection.get_db() as conn:
        for k in keys:
            conn.execute("DELETE FROM admin_settings WHERE key=?", (k,))


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(_bootstrap.TEST_DATA_DIR)
        schema.init_db()

    def setUp(self):
        self._saved = {k: getattr(settings, k) for k in
                       ("ADMIN_IDS", "PAYMENT_TOKEN", "CHANNEL_USERNAME", "INVITE_BASE", "REQUIRED_INVITES")}
        _clear_settings("extra_admin_ids")

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(settings, k, v)
        _clear_settings("extra_admin_ids", "channel_username", "invite_base", "required_invites", "payment_token")


# ── M-06: اتصال دیتابیس و init_db ──
class ConnectionTests(_Base):
    def test_connection_closed_after_with(self):
        with connection.get_db() as conn:
            self.assertEqual(conn.execute("SELECT 1").fetchone()[0], 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_commit_on_success_rollback_and_close_on_error(self):
        with connection.get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO admin_settings (key, value) VALUES ('t_commit', '1')")
        with self.assertRaises(RuntimeError):
            with connection.get_db() as conn2:
                conn2.execute("INSERT OR REPLACE INTO admin_settings (key, value) VALUES ('t_rollback', '1')")
                raise RuntimeError("boom")
        with self.assertRaises(sqlite3.ProgrammingError):
            conn2.execute("SELECT 1")
        self.assertEqual(settings_store.get_setting("t_commit"), "1")
        self.assertIsNone(settings_store.get_setting("t_rollback"))
        _clear_settings("t_commit")

    def test_init_db_idempotent_without_failures(self):
        self.assertEqual(schema.init_db(), [])
        self.assertEqual(schema.init_db(), [])
        with connection.get_db() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            pay_cols = {r["name"] for r in conn.execute("PRAGMA table_info(payments)")}
            lot_cols = {r["name"] for r in conn.execute("PRAGMA table_info(lotteries)")}
        for t in ("invoices", "schema_migrations", "bot_env_vars", "approved_sites"):
            self.assertIn(t, tables)
        self.assertTrue({"charge_id", "invoice_id"} <= pay_cols)
        self.assertTrue({"status", "drawn_at", "winners"} <= lot_cols)

    def test_payment_charge_id_is_unique_but_legacy_rows_tolerated(self):
        with connection.get_db() as conn:
            for _ in range(2):  # ردیف‌های قدیمی: transaction_id خالی/تکراری و charge_id خالی
                conn.execute("INSERT INTO payments (user_id, status, transaction_id) VALUES (1, 'paid', 'DUP')")
            conn.execute("INSERT INTO payments (user_id, status, charge_id) VALUES (1, 'paid', 'CH-UNIQ-1')")
        with self.assertRaises(sqlite3.IntegrityError):
            with connection.get_db() as conn:
                conn.execute("INSERT INTO payments (user_id, status, charge_id) VALUES (1, 'paid', 'CH-UNIQ-1')")
        with connection.get_db() as conn:
            conn.execute("DELETE FROM payments WHERE user_id=1")


class OldSchemaMigrationTests(unittest.TestCase):
    """init_db روی دیتابیس قدیمی: ستون‌ها افزوده، داده حفظ، مهاجرت داده‌ای فقط یک بار."""

    def _make_old_db(self, path):
        c = sqlite3.connect(path)
        c.executescript("""
            CREATE TABLE users (user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT,
                plan TEXT DEFAULT 'free', points INTEGER DEFAULT 0, invite_count INTEGER DEFAULT 0,
                invited_by INTEGER, is_active INTEGER DEFAULT 0, is_blocked INTEGER DEFAULT 0,
                block_reason TEXT, block_until TEXT, channel_joined INTEGER DEFAULT 0,
                joined_at TEXT, last_active TEXT, total_spent INTEGER DEFAULT 0, plan_expires_at TEXT);
            CREATE TABLE deployed_bots (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, bot_name TEXT,
                file_path TEXT, extra_files TEXT DEFAULT '[]', status TEXT DEFAULT 'pending',
                approved_by INTEGER, deployed_at TEXT, log_file TEXT, pid INTEGER);
            CREATE TABLE payments (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, plan TEXT,
                duration TEXT, amount INTEGER, status TEXT DEFAULT 'pending', transaction_id TEXT,
                provider_id TEXT, payload TEXT, created_at TEXT);
            CREATE TABLE lotteries (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, prize TEXT);
            CREATE TABLE web_projects (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
                project_name TEXT NOT NULL, html_code TEXT);
            CREATE TABLE approved_sites (id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT NOT NULL UNIQUE,
                approved_by INTEGER NOT NULL, approved_at TEXT NOT NULL);
            CREATE TABLE admin_settings (key TEXT PRIMARY KEY, value TEXT);
        """)
        t0 = datetime(2026, 1, 10, 12, 0, 0)
        rows = [
            # 7: خرید yearly که ۳۰ روز گرفت → باید زمان خرید + ۳۶۵ شود
            (7, "basic", (t0 + timedelta(days=30)).isoformat(), [("basic", "yearly", t0)]),
            # 8: خرید monthly درست → دست نمی‌خورد
            (8, "basic", (t0 + timedelta(days=30)).isoformat(), [("basic", "monthly", t0)]),
            # 9: پلن را مدیر بعد از خرید basic داده (professional) → بدون انقضا
            (9, "professional", (t0 + timedelta(days=30)).isoformat(), [("basic", "monthly", t0)]),
        ]
        for uid, plan, exp, pays in rows:
            c.execute("INSERT INTO users (user_id, plan, plan_expires_at, points) VALUES (?,?,?,5)", (uid, plan, exp))
            for pplan, dur, ts in pays:
                c.execute("INSERT INTO payments (user_id, plan, duration, amount, status, transaction_id, created_at)"
                          " VALUES (?,?,?,100,'paid','',?)", (uid, pplan, dur, (ts + timedelta(milliseconds=3)).isoformat()))
        c.execute("INSERT INTO deployed_bots (user_id, bot_name, status) VALUES (7, 'b', 'running')")
        c.commit()
        c.close()
        return t0

    def test_old_db_is_migrated_and_data_preserved(self):
        path = os.path.join(tempfile.mkdtemp(prefix="kodbot_old_"), "old.db")
        t0 = self._make_old_db(path)
        with mock.patch.object(connection, "DB_PATH", path), mock.patch.object(schema, "DB_PATH", path):
            self.assertEqual(schema.init_db(), [])
            self.assertEqual(schema.init_db(), [])
            with connection.get_db() as conn:
                users_rows = {r["user_id"]: dict(r) for r in conn.execute("SELECT * FROM users")}
                bot_cols = {r["name"] for r in conn.execute("PRAGMA table_info(deployed_bots)")}
                web_cols = {r["name"] for r in conn.execute("PRAGMA table_info(web_projects)")}
                done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations")}
                report = conn.execute("SELECT value FROM admin_settings WHERE key=?",
                                      ("migration_report_2026_11_yearly_duration_fix",)).fetchone()["value"]
                bots = conn.execute("SELECT COUNT(*) FROM deployed_bots").fetchone()[0]
        self.assertTrue({"last_started", "deployed_manifest", "deploy_version"} <= bot_cols)
        self.assertTrue({"html", "css", "js", "name"} <= web_cols)
        self.assertIn("extra_memory_mb", users_rows[7])
        self.assertEqual(bots, 1)
        self.assertEqual(users_rows[7]["points"], 5)
        self.assertEqual(datetime.fromisoformat(users_rows[7]["plan_expires_at"]), t0 + timedelta(days=365))
        self.assertEqual(datetime.fromisoformat(users_rows[8]["plan_expires_at"]), t0 + timedelta(days=30))
        self.assertIsNone(users_rows[9]["plan_expires_at"])
        self.assertEqual(len(json.loads(report)), 1)
        self.assertIn("2026_11_admin_granted_plan_no_expiry", done)


# ── C-01 / M-16 / M-02: مدیران ──
class AdminIdentityTests(_Base):
    def test_parse_admin_ids_is_robust(self):
        self.assertEqual(settings._parse_admin_ids("111, ,abc;222 111,-5"), (111, 222))
        self.assertEqual(settings._parse_admin_ids(""), ())
        self.assertEqual(settings._parse_admin_ids(None), ())
        self.assertEqual(settings.BASE_ADMIN_IDS, (ADMIN,))

    def test_removed_manager_loses_access_immediately_and_is_not_readded(self):
        rec = BaleRecorder()
        with rec.patch():
            user_state.set_state(ADMIN, "admin_add_manager")
            app.process_update(msg(ADMIN, "444"))
            self.assertTrue(admins.is_admin(444))
            user_state.set_state(ADMIN, "admin_remove_manager")
            app.process_update(msg(ADMIN, "444"))
            self.assertFalse(admins.is_admin(444))
            self.assertNotIn(444, settings.ADMIN_IDS)
            user_state.set_state(ADMIN, "admin_add_manager")
            app.process_update(msg(ADMIN, "555"))
        self.assertEqual(admins.get_extra_admin_ids(), [555])
        self.assertFalse(admins.is_admin(444))

    def test_helper_add_remove(self):
        self.assertEqual(admins.add_extra_admin(444, ADMIN), "added")
        self.assertEqual(admins.add_extra_admin(444, ADMIN), "already_admin")
        self.assertEqual(admins.remove_extra_admin(ADMIN, ADMIN), "base_admin")
        self.assertEqual(admins.remove_extra_admin(444, ADMIN), "removed")
        self.assertEqual(admins.remove_extra_admin(444, ADMIN), "not_admin")
        self.assertFalse(admins.is_admin(444))
        self.assertTrue(admins.is_admin(ADMIN))

    def test_extra_admins_survive_restart(self):
        settings_store._json_set_setting("extra_admin_ids", [444])
        settings.ADMIN_IDS = list(settings.BASE_ADMIN_IDS)   # وضعیت بعد از ری‌استارت
        admins.sync_admin_globals()
        self.assertEqual(settings.ADMIN_IDS, [ADMIN, 444])


# ── M-41: get_setting و توکن پرداخت ──
class SettingsStoreTests(_Base):
    def _locked_db(self):
        def boom():
            raise sqlite3.OperationalError("database is locked")
        return mock.patch.object(settings_store, "get_db", boom)

    def test_missing_vs_db_error(self):
        self.assertEqual(settings_store.get_setting("nope_key", "d"), "d")
        self.assertEqual(settings_store.get_setting_strict("nope_key", "d"), "d")
        settings_store.set_setting("payment_token", "REAL-PROVIDER-TOKEN-1")
        with self._locked_db(), self.assertLogs("KodBot", level="ERROR"):
            self.assertEqual(settings_store.get_setting("payment_token", "fallback"), "fallback")
        with self._locked_db(), self.assertRaises(settings_store.SettingsReadError):
            settings_store.get_payment_token()
        self.assertEqual(settings_store.get_payment_token(), "REAL-PROVIDER-TOKEN-1")

    def test_test_payment_token_detection_and_startup_warning(self):
        self.assertTrue(settings_store.is_test_payment_token(settings.DEFAULT_TEST_PAYMENT_TOKEN))
        self.assertEqual(settings_store.get_payment_token(), settings.DEFAULT_TEST_PAYMENT_TOKEN)
        with mock.patch.object(app, "_notify_admins") as notify, self.assertLogs("KodBot", level="WARNING") as logs:
            app._warn_if_test_payment_token()
        notify.assert_called_once()
        self.assertNotIn(settings.DEFAULT_TEST_PAYMENT_TOKEN, notify.call_args[0][0])
        self.assertFalse(any(settings.DEFAULT_TEST_PAYMENT_TOKEN in line for line in logs.output))
        settings_store.set_setting("payment_token", "REAL-PROVIDER-TOKEN-1")
        with mock.patch.object(app, "_notify_admins") as notify:
            app._warn_if_test_payment_token()
        notify.assert_not_called()


# ── M-19: تنظیمات ماندگار پنل ──
class RuntimeSettingsTests(_Base):
    def test_load_runtime_settings_after_restart(self):
        settings_store.set_setting("channel_username", "@saved_channel")
        settings_store.set_setting("invite_base", "https://ble.ir/newbot?start=")
        settings_store.set_setting("required_invites", "4")
        settings.CHANNEL_USERNAME, settings.INVITE_BASE, settings.REQUIRED_INVITES = "@koddan", "x", 1
        applied = settings_store.load_runtime_settings()
        self.assertEqual(settings.CHANNEL_USERNAME, "@saved_channel")
        self.assertEqual(settings.INVITE_BASE, "https://ble.ir/newbot?start=")
        self.assertEqual(settings.REQUIRED_INVITES, 4)
        self.assertEqual(set(applied), {"channel_username", "invite_base", "required_invites"})

    def test_invalid_saved_values_are_ignored(self):
        settings_store.set_setting("required_invites", "abc")
        settings_store.set_setting("invite_base", "javascript:alert(1)")
        settings.REQUIRED_INVITES, settings.INVITE_BASE = 1, "https://ble.ir/kodbot?start="
        settings_store.load_runtime_settings()
        self.assertEqual(settings.REQUIRED_INVITES, 1)
        self.assertEqual(settings.INVITE_BASE, "https://ble.ir/kodbot?start=")


# ── C-14 / L-05 / C-17: پلن مؤثر و مدت‌ها ──
class PlanTests(_Base):
    def _user(self, uid, plan, expires):
        with connection.get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO users (user_id, plan, plan_expires_at) VALUES (?,?,?)",
                         (uid, plan, expires))
            conn.execute("DELETE FROM deployed_bots WHERE user_id=?", (uid,))
            conn.execute("DELETE FROM library_installs WHERE user_id=?", (uid,))

    def test_resolver(self):
        past = (datetime.now() - timedelta(days=1)).isoformat()
        future = (datetime.now() + timedelta(days=1)).isoformat()
        r = access_plans.resolve_plan_key
        self.assertEqual(r({"plan": "professional", "plan_expires_at": past}), "free")
        self.assertEqual(r({"plan": "professional", "plan_expires_at": future}), "professional")
        self.assertEqual(r({"plan": "enterprise", "plan_expires_at": None}), "enterprise")
        self.assertEqual(r({"plan": "bogus", "plan_expires_at": None}), "free")
        self.assertEqual(r(None), "free")

    def test_check_plan_limit_uses_effective_plan(self):
        self._user(7001, "professional", "2020-01-01T00:00:00")
        with connection.get_db() as conn:
            conn.execute("INSERT INTO deployed_bots (user_id, bot_name, status) VALUES (7001, 'a', 'running')")
        ok, info = access_plans.check_plan_limit(7001, "bots")
        self.assertFalse(ok)              # منقضی → free (سقف ۱)
        self.assertEqual(access_plans.get_effective_plan(7001)["name"], config_plans.PLANS["free"]["name"])
        self._user(7002, "basic", None)
        self.assertEqual(access_plans.get_effective_plan_key(7002), "basic")

    def test_include_pending_and_distinct_libraries(self):
        self._user(7003, "free", None)
        with connection.get_db() as conn:
            conn.execute("INSERT INTO deployed_bots (user_id, bot_name, status) VALUES (7003, 'p', 'pending')")
        self.assertTrue(access_plans.check_plan_limit(7003, "bots")[0])
        self.assertFalse(access_plans.check_plan_limit(7003, "bots", include_pending=True)[0])
        self._user(7004, "basic", None)
        with connection.get_db() as conn:
            for name in ("Requests", "requests", "requests"):
                conn.execute("INSERT INTO library_installs (user_id, library_name, status) VALUES (7004, ?, 'installed')",
                             (name,))
        self.assertEqual(access_plans.check_plan_limit(7004, "libraries"), (True, 1))

    def test_plan_resource_lock_is_reentrant(self):
        with access_plans.plan_resource_lock(7005):
            with access_plans.plan_resource_lock(7005):
                pass

    def test_effective_limits_include_purchased_extras(self):
        self._user(7006, "basic", None)
        with connection.get_db() as conn:
            conn.execute("UPDATE users SET extra_memory_mb=100, extra_bots=2 WHERE user_id=7006")
        lim = access_plans.get_effective_limits(7006)
        self.assertEqual(lim["max_memory_mb"], config_plans.PLANS["basic"]["max_memory_mb"] + 100)
        self.assertEqual(lim["max_bots"], config_plans.PLANS["basic"]["max_bots"] + 2)

    def test_durations_table(self):
        self.assertEqual(config_plans.duration_days("monthly"), 30)
        self.assertEqual(config_plans.duration_days("yearly"), 365)
        self.assertEqual(config_plans.duration_days("annual"), 365)
        self.assertIsNone(config_plans.duration_days("weekly"))
        self.assertEqual(config_plans.duration_label("yearly"), "یک ساله")
        for plan in config_plans.PLANS.values():
            for dur in plan["subscriptions"]:
                self.assertIsNotNone(config_plans.duration_days(dur), dur)
        for item in config_plans.SHOP_ITEMS.values():
            self.assertIn(item["column"], config_plans.SHOP_ITEM_COLUMNS)


# ── M-01 / C-04 / H-22: حذف توکن ──
class SecretRedactionTests(_Base):
    def test_token_is_redacted_in_logs(self):
        token = settings.TOKEN
        self.assertTrue(token and len(token) >= 8)
        with self.assertLogs("KodBot", level="ERROR") as logs:
            core_logger.log.error(f"fail url={settings.BASE_URL}/sendMessage other=tapi.bale.ai/botOTHER:SECRET/x")
            try:
                raise ValueError(f"inner {token}")
            except ValueError:
                core_logger.log.exception("with traceback")
        joined = "\n".join(logs.output)
        self.assertNotIn(token, joined)
        self.assertNotIn("OTHER:SECRET", joined)
        self.assertIn("bot***", joined)

    def test_root_handler_filter_redacts(self):
        rec = logging.LogRecord("urllib3", logging.DEBUG, __file__, 1, "GET %s", (settings.BASE_URL + "/getMe",), None)
        core_logger.SecretRedactingFilter().filter(rec)
        self.assertNotIn(settings.TOKEN, rec.getMessage())

    def test_api_network_error_has_no_token(self):
        def boom(url, **kw):
            raise bale_client.requests.ConnectionError(f"Max retries exceeded with url: {url}")
        with mock.patch.object(bale_client.requests, "post", boom), self.assertLogs("KodBot", level="ERROR") as logs:
            res = bale_client.api("sendMessage", {"chat_id": 1, "text": "x"})
        self.assertFalse(res["ok"])
        self.assertTrue(res["network_error"])
        self.assertNotIn(settings.TOKEN, json.dumps(res))
        self.assertFalse(any(settings.TOKEN in line for line in logs.output))

    def test_download_error_has_no_token(self):
        dest = Path(tempfile.mkdtemp()) / "f.py"

        def get_boom(url, **kw):
            raise bale_client.requests.ConnectionError(f"failed {url}")
        rec = BaleRecorder({"getFile": {"ok": True, "result": {"file_path": "documents/f.py", "file_size": 5}}})
        with rec.patch(), mock.patch.object(bale_client.requests, "get", get_boom):
            with self.assertRaises(bale_client.BaleDownloadError) as ctx:
                bale_client.download_bale_file("FID", dest, max_bytes=1000)
        self.assertEqual(ctx.exception.reason, "network")
        self.assertNotIn(settings.TOKEN, str(ctx.exception))
        # زنجیره‌ی استثنا (from None) هم URL توکن‌دار را حمل نمی‌کند.
        self.assertNotIn(settings.TOKEN, "".join(traceback.format_exception(ctx.exception)))
        self.assertFalse(dest.exists())

    def test_download_size_cap_and_success(self):
        dest = Path(tempfile.mkdtemp()) / "f.bin"

        class Resp:
            status_code = 200
            headers = {}

            def __init__(self, data):
                self.data = data

            def iter_content(self, chunk_size=1):
                for i in range(0, len(self.data), 4):
                    yield self.data[i:i + 4]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch.object(bale_client.requests, "get", lambda url, **kw: Resp(b"x" * 20)):
            with self.assertRaises(bale_client.BaleDownloadError) as ctx:
                bale_client.download_bale_file(None, dest, max_bytes=10, file_path="documents/a")
            self.assertEqual(ctx.exception.reason, "too_big")
            self.assertFalse(dest.exists())
            self.assertEqual(bale_client.download_bale_file(None, dest, max_bytes=100, file_path="documents/a"), 20)

    def test_429_is_retried_once(self):
        calls = []

        def post(url, json=None, **kw):
            calls.append(url)
            if len(calls) == 1:
                return FakeResponse({"ok": False, "error_code": 429, "parameters": {"retry_after": 0}})
            return FakeResponse({"ok": True, "result": {}})
        with mock.patch.object(bale_client.requests, "post", post), mock.patch.object(bale_client.time, "sleep"):
            self.assertTrue(bale_client.api("sendMessage", {"chat_id": 1})["ok"])
        self.assertEqual(len(calls), 2)

    def test_get_updates_failure_logging_has_no_token(self):
        with self.assertLogs("KodBot", level="ERROR") as logs:
            app._log_get_updates_failure({"ok": False, "error_code": 401, "description": "Unauthorized"}, 1)
        self.assertIn("401", "\n".join(logs.output))
        self.assertFalse(any(settings.TOKEN in line for line in logs.output))

    def test_main_refuses_to_start_without_token(self):
        with mock.patch.object(settings, "TOKEN", None), mock.patch.object(app, "init_db") as init:
            with self.assertRaises(SystemExit):
                app.main()
        init.assert_not_called()


# ── M-42 / L-32: Markdown ──
class MarkdownTests(_Base):
    def test_md_escape(self):
        self.assertEqual(messaging.md_escape("a_b*c`d[e"), "a\\_b\\*c\\`d\\[e")
        self.assertEqual(messaging.md_escape(None), "")
        self.assertEqual(messaging._strip_md("*bold* " + messaging.md_escape("x_*y")), "bold x_*y")

    def test_send_md_safe_no_retry_on_network_error(self):
        with mock.patch.object(messaging, "send_message", return_value={"ok": False, "error": "ReadTimeout", "network_error": True}), \
                mock.patch.object(messaging, "_send_plain") as plain:
            res = messaging._send_md_safe(1, "*x*")
        plain.assert_not_called()
        self.assertFalse(res["ok"])

    def test_send_md_safe_retries_plain_on_parse_error(self):
        with mock.patch.object(messaging, "send_message", return_value={"ok": False, "error_code": 400,
                                                                         "description": "can't parse entities"}), \
                mock.patch.object(messaging, "_send_plain", return_value={"ok": True}) as plain:
            self.assertTrue(messaging._send_md_safe(1, "*x_*")["ok"])
        self.assertEqual(plain.call_args[0][1], "x_")

    def test_edit_md_safe_returns_fallback_result(self):
        with mock.patch.object(messaging, "edit_message", return_value={"ok": False, "error_code": 400}), \
                mock.patch.object(messaging, "api", return_value={"ok": True, "result": {}}):
            self.assertTrue(messaging._edit_md_safe(1, 2, "*x*")["ok"])


# ── C-16 / L-35 / L-14 / H-04: FSM و روتر ──
class FlowAndRouterTests(_Base):
    def test_start_menu_and_main_menu_abort_any_flow(self):
        rec = BaleRecorder()
        with rec.patch():
            for trigger in (msg(ADMIN, "/start"), msg(ADMIN, "/menu"), cb(ADMIN, "main_menu"), cb(ADMIN, "cancel_flow")):
                user_state.set_state(ADMIN, "change_payment_token")
                app.process_update(trigger)
                self.assertIsNone(user_state.get_state(ADMIN)["state"], trigger)
            app.process_update(msg(ADMIN, "SHOULD-NOT-BECOME-TOKEN"))
        self.assertNotEqual(settings_store.get_setting("payment_token"), "SHOULD-NOT-BECOME-TOKEN")

    def test_cancel_flow_shows_main_menu(self):
        rec = BaleRecorder()
        with rec.patch():
            user_state.set_state(USER, "ticket_subject")
            app.process_update(cb(USER, hosting_common.CANCEL_FLOW_CALLBACK))
        self.assertIn("editMessageText", rec.methods())
        self.assertIsNone(user_state.get_state(USER)["state"])

    def test_abort_any_flow_cleans_staging_only_for_managed_flows(self):
        with mock.patch.object(hosting_common, "remove_staging") as rm:
            user_state.set_state(USER, "deploy_confirm", {"staging_id": "S1"})
            self.assertEqual(hosting_common.abort_any_flow(USER), "deploy_confirm")
            rm.assert_called_once_with("S1")
            user_state.set_state(ADMIN, "reject_update_reason", {"staging_id": "OTHER"})
            self.assertEqual(hosting_common.abort_any_flow(ADMIN), "reject_update_reason")
            self.assertEqual(rm.call_count, 1)
        self.assertIsNone(hosting_common.abort_any_flow(USER))

    def test_malformed_callback_gets_answer(self):
        rec = BaleRecorder()
        with rec.patch(), self.assertLogs("KodBot", level="WARNING"):
            app.process_update(msg(USER, "/start"))
            rec.calls.clear()
            app.process_update(cb(USER, "join_lottery:not_a_number"))
        self.assertIn(router.INVALID_CALLBACK_TEXT, rec.texts(USER))

    def test_callback_without_message_is_answered(self):
        rec = BaleRecorder()
        update = {"update_id": 1, "callback_query": {"id": "q", "data": "main_menu", "from": {"id": USER}}}
        with rec.patch():
            app.process_update(update)
        self.assertEqual(rec.methods(), ["answerCallbackQuery"])

    def test_help_lists_only_implemented_commands(self):
        for cmd in ("/stats", "/invite", "/support"):
            self.assertNotIn(cmd, router.HELP_TEXT)

    def test_state_ttl(self):
        user_state.set_state(USER, "ticket_subject")
        user_state.set_state(ADMIN, "admin_send_user_msg", {"target_id": 5})
        three_h = (datetime.now() - timedelta(hours=3)).isoformat()
        with connection.get_db() as conn:
            conn.execute("UPDATE user_states SET updated_at=?", (three_h,))
        self.assertIsNone(user_state.get_state(ADMIN)["state"])           # حساس: ۲ ساعت
        self.assertEqual(user_state.get_state(USER)["state"], "ticket_subject")
        with connection.get_db() as conn:
            conn.execute("UPDATE user_states SET updated_at=?", ((datetime.now() - timedelta(hours=25)).isoformat(),))
        self.assertIsNone(user_state.get_state(USER)["state"])

    def test_pop_state_if_only_once(self):
        user_state.set_state(ADMIN, "broadcast_waiting_msg", {"x": 1})
        self.assertIsNone(user_state.pop_state_if(ADMIN, "other_state"))
        self.assertEqual(user_state.pop_state_if(ADMIN, "broadcast_waiting_msg"), {"x": 1})
        self.assertIsNone(user_state.pop_state_if(ADMIN, "broadcast_waiting_msg"))

    def test_upsert_user_reports_creation(self):
        with connection.get_db() as conn:
            conn.execute("DELETE FROM users WHERE user_id=9990")
        self.assertTrue(users.upsert_user(9990, "u", "n"))
        self.assertFalse(users.upsert_user(9990, "u2", "n2"))
        self.assertEqual(users.get_user(9990)["username"], "u2")

    def test_safe_callback_parsers(self):
        self.assertEqual(routes_base.cb_int("view_request:12"), 12)
        self.assertIsNone(routes_base.cb_int("view_request:x"))
        self.assertIsNone(routes_base.cb_int("view_request"))
        self.assertIsNone(routes_base.cb_int("a:-3"))
        self.assertEqual(routes_base.cb_int("a:-3", allow_negative=True), -3)
        self.assertEqual(routes_base.cb_parts("bot_env_show:5:K:V", 3), ["bot_env_show", "5", "K:V"])
        self.assertIsNone(routes_base.cb_parts("bot_env_show:5", 3))


# ── C-09 / C-06 (بخش مشترک): ابزارهای pip ──
class PipHelperTests(unittest.TestCase):
    def test_validate_requirement_spec_accepts_pep508_names(self):
        v = reqs.validate_requirement_spec
        self.assertEqual(v("requests"), ("requests", None))
        self.assertEqual(v("numpy==1.26.0"), ("numpy==1.26.0", None))
        self.assertEqual(v("Flask[async] >= 2.0, <3"), ("Flask[async]>=2.0,<3", None))
        self.assertEqual(v("pkg~=1.4  # comment"), ("pkg~=1.4", None))
        self.assertEqual(v("# only comment"), (None, None))
        self.assertEqual(v("   "), (None, None))

    def test_validate_requirement_spec_rejects_unsafe(self):
        for bad in ("git+https://github.com/x/y.git", "pkg @ https://evil/x.whl", "https://evil/x.tar.gz",
                    "./local_pkg", "/abs/path", "..\\up", "-r other.txt", "--index-url https://evil",
                    "-e .", 'pkg; python_version < "3"', "pkg --hash=sha256:abc", "bad name", "a" * 300,
                    "file:///etc/passwd"):
            spec, err = reqs.validate_requirement_spec(bad)
            self.assertIsNone(spec, bad)
            self.assertTrue(err, bad)

    def test_pip_env_has_no_secrets(self):
        secret_env = {"BOT_TOKEN": "T1", "PAYMENT_TOKEN": "P1", "ADMIN_IDS": "1", "DATA_DIR": "/app/data",
                      "RAILWAY_X": "r", "OPENAI_API_KEY": "k", "KODBOT_SECRET_X": "s", "PATH": "/usr/bin",
                      "HTTPS_PROXY": "http://user:pass@proxy:8080"}
        with mock.patch.dict(reqs.os.environ, secret_env, clear=False):
            env = reqs.pip_subprocess_env({"BOT_TOKEN": "again", "PIP_NO_CACHE_DIR": "1"})
        for k in ("BOT_TOKEN", "PAYMENT_TOKEN", "ADMIN_IDS", "DATA_DIR", "RAILWAY_X", "OPENAI_API_KEY",
                  "KODBOT_SECRET_X", "HTTPS_PROXY"):
            self.assertNotIn(k, env)
        self.assertEqual(env["PATH"], "/usr/bin")
        self.assertEqual(env["PIP_NO_CACHE_DIR"], "1")
        self.assertFalse(any(v in ("T1", "P1", "again") for v in env.values()))

    def test_allowed_index_urls(self):
        self.assertTrue(reqs.is_allowed_index_url("https://mirror.arvancloud.ir/pypi/simple/"))
        self.assertTrue(reqs.is_allowed_index_url("https://mirror.arvancloud.ir/pypi/simple"))
        self.assertTrue(reqs.is_allowed_index_url("https://pypi.org/simple/"))
        for bad in ("http://mirror.arvancloud.ir/pypi/simple/", "https://evil.example/simple/",
                    "https://user:pw@mirror.arvancloud.ir/pypi/simple/", "https://mirror.arvancloud.ir/other/",
                    "https://mirror.arvancloud.ir/pypi/simple/?x=1", "", None):
            self.assertFalse(reqs.is_allowed_index_url(bad), bad)

    def test_pip_lock_exists(self):
        self.assertTrue(hasattr(reqs.PIP_LOCK, "acquire"))


class BackgroundTests(unittest.TestCase):
    def test_run_async_executes_and_logs_errors(self):
        done = threading.Event()
        background._run_async(done.set)
        self.assertTrue(done.wait(5))

        logged = threading.Event()

        def bad():
            raise RuntimeError("x")
        with mock.patch.object(background, "log") as fake_log:
            fake_log.error.side_effect = lambda *a, **k: logged.set()
            background._run_async(bad)
            self.assertTrue(logged.wait(5))


if __name__ == "__main__":
    unittest.main()
