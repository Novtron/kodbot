"""
تست‌های دود (smoke) و یکپارچه‌ی سبک: کل برنامه import می‌شود و چند آپدیت واقعی بله
(با شبیه‌سازی HTTP، بدون اتصال به اینترنت) پردازش می‌شود.

- دیتابیس در یک پوشه‌ی موقت ساخته می‌شود (هرگز DATA_DIR واقعی/Volume استفاده نمی‌شود).
- درخواست‌های HTTP به Bot API بله با unittest.mock ضبط می‌شوند.

اجرا:  python -m unittest discover -s tests -v
"""
import unittest
from unittest import mock

# ── باید پیش از import کردن kodbot اجرا شود (DATA_DIR موقت + محافظ مسیر دیتابیس) ──
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap
TEST_DATA_DIR = _bootstrap.TEST_DATA_DIR

from kodbot import app  # noqa: E402
from kodbot.access import membership  # noqa: E402
from kodbot.bale import client as bale_client  # noqa: E402
from kodbot.config import paths, settings  # noqa: E402
from kodbot.db.connection import get_db  # noqa: E402
from kodbot.db.schema import init_db  # noqa: E402
from kodbot.db.user_state import get_state, set_state  # noqa: E402
from kodbot.handlers.routes import hosting as hosting_routes  # noqa: E402

ADMIN, USER, OTHER, NEW_MANAGER = 111, 222, 333, 444


class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class BaleRecorder:
    """جایگزین requests.post / requests.get برای Bot API؛ همه‌ی فراخوانی‌ها را ثبت می‌کند."""

    def __init__(self):
        self.calls = []

    def post(self, url, json=None, data=None, files=None, timeout=None, **kw):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, json if json is not None else data))
        if method == "getChatMember":
            return FakeResponse({"ok": True, "result": {"status": "member"}})
        return FakeResponse({"ok": True, "result": {"message_id": 1, "chat": {"id": 0}}})

    def get(self, url, params=None, timeout=None, **kw):
        method = url.rsplit("/", 1)[-1]
        self.calls.append((method, params))
        return FakeResponse({"ok": True, "result": []})

    def methods(self):
        return [m for m, _ in self.calls]

    def payloads(self, method):
        return [p for m, p in self.calls if m == method]


def msg(uid, text):
    return {"update_id": 1, "message": {
        "message_id": 1, "text": text, "chat": {"id": uid, "type": "private"},
        "from": {"id": uid, "username": "u%d" % uid, "first_name": "F", "last_name": "L"}}}


def cb(uid, data):
    return {"update_id": 1, "callback_query": {
        "id": "cb", "data": data, "from": {"id": uid, "username": "u%d" % uid},
        "message": {"message_id": 7, "chat": {"id": uid}}}}


def callback_datas(markup):
    out = []
    for row in (markup or {}).get("inline_keyboard", []):
        for btn in row:
            out.append(btn.get("callback_data"))
    return out


class SmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(TEST_DATA_DIR), "test DB is not isolated"
        init_db()

    def setUp(self):
        self.rec = BaleRecorder()
        self._p1 = mock.patch.object(bale_client.requests, "post", self.rec.post)
        self._p2 = mock.patch.object(bale_client.requests, "get", self.rec.get)
        self._p1.start()
        self._p2.start()
        self._saved = {k: getattr(settings, k) for k in
                       ("ADMIN_IDS", "PAYMENT_TOKEN", "CHANNEL_USERNAME", "INVITE_BASE", "REQUIRED_INVITES")}

    def tearDown(self):
        self._p1.stop()
        self._p2.stop()
        for k, v in self._saved.items():
            setattr(settings, k, v)
        # تنظیمات پایدار بین تست‌ها نشت نکنند (مثلاً مدیر اضافه‌ی 444).
        with get_db() as conn:
            conn.execute("DELETE FROM admin_settings WHERE key='extra_admin_ids'")

    # ── پایه ──
    def test_data_dir_is_isolated(self):
        self.assertTrue(paths.DB_PATH.startswith(TEST_DATA_DIR))

    def test_init_db_is_idempotent(self):
        init_db()
        init_db()
        with get_db() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for t in ("users", "admin_settings", "user_states", "deployed_bots", "pending_requests"):
            self.assertIn(t, tables)

    # ── /start و منوها ──
    def test_admin_start_shows_admin_panel_button(self):
        app.process_update(msg(ADMIN, "/start"))
        sends = self.rec.payloads("sendMessage")
        self.assertTrue(sends)
        self.assertIn("admin_panel", callback_datas(sends[-1].get("reply_markup")))

    def test_new_user_start_asks_for_invites(self):
        app.process_update(msg(USER, "/start"))
        sends = [p for p in self.rec.payloads("sendMessage") if p.get("chat_id") == USER]
        self.assertTrue(sends)
        self.assertIn("my_invite", callback_datas(sends[-1].get("reply_markup")))

    def test_main_menu_callback_edits_message(self):
        app.process_update(msg(USER, "/start"))
        app.process_update(cb(USER, "main_menu"))
        self.assertIn("answerCallbackQuery", self.rec.methods())
        self.assertIn("editMessageText", self.rec.methods())

    def test_unknown_callback_is_logged_not_raised(self):
        with self.assertLogs("KodBot", level="WARNING") as logs:
            app.process_update(cb(ADMIN, "zz_unknown_callback"))
        self.assertTrue(any("Unhandled callback" in line for line in logs.output))

    def test_blocked_user_is_rejected(self):
        app.process_update(msg(OTHER, "/start"))
        with get_db() as conn:
            conn.execute("UPDATE users SET is_blocked=1, block_reason='test' WHERE user_id=?", (OTHER,))
            conn.commit()
        try:
            self.rec.calls.clear()
            app.process_update(cb(OTHER, "main_menu"))
            texts = [p.get("text", "") for p in self.rec.payloads("sendMessage")]
            self.assertTrue(any("مسدود" in t for t in texts))
            self.assertNotIn("editMessageText", self.rec.methods())
        finally:
            with get_db() as conn:
                conn.execute("UPDATE users SET is_blocked=0 WHERE user_id=?", (OTHER,))
                conn.commit()

    # ── ترتیب مسیرها ──
    def test_specific_prefix_wins_over_general_prefix(self):
        with mock.patch.object(hosting_routes, "handle_bot_db_reset_ok") as ok_handler, \
                mock.patch.object(hosting_routes, "handle_bot_db_reset") as reset_handler:
            app.process_update(cb(ADMIN, "bot_db_reset_ok:5"))
        ok_handler.assert_called_once()
        self.assertEqual(ok_handler.call_args[0][1], 5)
        reset_handler.assert_not_called()

    # ── تنظیمات قابل‌تغییر در زمان اجرا (بین ماژول‌ها منتشر می‌شوند) ──
    def test_channel_change_propagates_across_modules(self):
        app.process_update(msg(ADMIN, "/start"))
        set_state(ADMIN, "admin_change_channel")
        app.process_update(msg(ADMIN, "my_new_channel"))
        self.assertEqual(settings.CHANNEL_USERNAME, "@my_new_channel")
        self.assertEqual(membership.get_required_channels(), ["@my_new_channel"])
        self.assertIsNone(get_state(ADMIN)["state"])

    def test_required_invites_change_propagates(self):
        app.process_update(msg(ADMIN, "/start"))
        set_state(ADMIN, "admin_change_required_invites")
        app.process_update(msg(ADMIN, "4"))
        self.assertEqual(settings.REQUIRED_INVITES, 4)

    def test_add_manager_updates_admin_ids_everywhere(self):
        from kodbot.access.admins import is_admin
        app.process_update(msg(ADMIN, "/start"))
        set_state(ADMIN, "admin_add_manager")
        app.process_update(msg(ADMIN, str(NEW_MANAGER)))
        self.assertTrue(is_admin(NEW_MANAGER))
        self.assertIn(NEW_MANAGER, settings.ADMIN_IDS)

    # ── حلقه‌ی اصلی ──
    def test_process_update_never_raises(self):
        for bad in ({}, {"message": {}}, {"callback_query": {"id": "x"}}, {"pre_checkout_query": {}}):
            app.process_update(bad)


if __name__ == "__main__":
    unittest.main()
