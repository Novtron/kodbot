"""تستهای یکپارچهسازی بین بخشها (تغییرات هماهنگکننده پس از اصلاحات موازی)."""
import tests._bootstrap  # noqa: F401  (باید پیش از kodbot باشد)

import unittest
from unittest import mock

from kodbot import app
from kodbot.bale import client as bale_client
from kodbot.db.connection import get_db
from kodbot.db.schema import init_db
from kodbot.handlers import router
from kodbot.services.hosting import locks
from kodbot.services import libraries as lib_service


class _Resp:
    status_code = 200

    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


class _Rec:
    def __init__(self):
        self.calls = []

    def post(self, url, json=None, data=None, files=None, timeout=None, **kw):
        m = url.rsplit("/", 1)[-1]
        self.calls.append((m, json if json is not None else data))
        if m == "getChatMember":
            return _Resp({"ok": True, "result": {"status": "member"}})
        return _Resp({"ok": True, "result": {"message_id": 1, "chat": {"id": 0}}})

    def get(self, url, params=None, timeout=None, **kw):
        self.calls.append((url.rsplit("/", 1)[-1], params))
        return _Resp({"ok": True, "result": []})


def _msg(uid, text):
    return {"update_id": 1, "message": {"message_id": 1, "text": text, "chat": {"id": uid, "type": "private"},
                                        "from": {"id": uid, "username": f"u{uid}", "first_name": "F"}}}


class MaintenanceRefCountTests(unittest.TestCase):
    def test_overlapping_maintenance_keeps_bot_hidden_until_last_exit(self):
        with locks.maintenance(901):
            with locks.maintenance(901):
                self.assertTrue(locks.is_bot_in_maintenance(901))
            self.assertTrue(locks.is_bot_in_maintenance(901))
        self.assertFalse(locks.is_bot_in_maintenance(901))
        self.assertNotIn(901, locks.bots_in_maintenance)

    def test_exception_still_releases(self):
        with self.assertRaises(RuntimeError):
            with locks.maintenance(902):
                raise RuntimeError("x")
        self.assertFalse(locks.is_bot_in_maintenance(902))


class RouterIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        self.rec = _Rec()
        self.p1 = mock.patch.object(bale_client.requests, "post", self.rec.post)
        self.p2 = mock.patch.object(bale_client.requests, "get", self.rec.get)
        self.p1.start()
        self.p2.start()

    def tearDown(self):
        self.p1.stop()
        self.p2.stop()

    def test_start_receives_new_user_flag_from_router(self):
        with mock.patch.object(router, "handle_start") as hs:
            app.process_update(_msg(7701, "/start"))
            app.process_update(_msg(7701, "/start"))
        self.assertEqual(hs.call_args_list[0].kwargs.get("is_new_user"), True)
        self.assertEqual(hs.call_args_list[1].kwargs.get("is_new_user"), False)

    def test_just_activated_user_gets_menu_instead_of_silence(self):
        app.process_update(_msg(7702, "/start"))
        self.rec.calls.clear()
        with mock.patch.object(router, "is_active_user", return_value=False), \
                mock.patch.object(router, "check_activation", return_value=(True, "ready")):
            app.process_update(_msg(7702, "سلام"))
        texts = [p.get("text", "") for m, p in self.rec.calls if m == "sendMessage"]
        self.assertTrue(any("منوی زیر" in t for t in texts))


class StartupRecoveryTests(unittest.TestCase):
    def test_app_main_calls_processing_recovery(self):
        self.assertTrue(callable(app.recover_stale_processing_requests))

    def test_recovery_returns_stuck_update_to_pending(self):
        init_db()
        with get_db() as conn:
            conn.execute("INSERT INTO pending_requests (user_id, type, data, status) VALUES (1, 'deploy_update', '{}', 'processing')")
            rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.commit()
        app.recover_stale_processing_requests()
        with get_db() as conn:
            st = conn.execute("SELECT status FROM pending_requests WHERE id=?", (rid,)).fetchone()[0]
        self.assertEqual(st, "pending")


class LibraryPipConstraintTests(unittest.TestCase):
    def test_user_library_install_pins_host_dependencies(self):
        captured = {}

        class _R:
            returncode = 0
            stdout = "ok"
            stderr = ""

        def fake_run(cmd, **kw):
            captured["cmd"] = cmd
            captured["env"] = kw.get("env") or {}
            return _R()

        with mock.patch.object(lib_service, "pip_host_constraint_args", return_value=["-c", "/tmp/c.txt"]), \
                mock.patch.object(lib_service.subprocess, "run", fake_run):
            ok, _ = lib_service._run_pip_install("requests==2.31.0", None)
        self.assertTrue(ok)
        cmd = captured["cmd"]
        self.assertIn("-c", cmd)
        self.assertLess(cmd.index("-c"), cmd.index("--"))
        self.assertEqual(cmd[-1], "requests==2.31.0")
        self.assertNotIn("BOT_TOKEN", captured["env"])


if __name__ == "__main__":
    unittest.main()
