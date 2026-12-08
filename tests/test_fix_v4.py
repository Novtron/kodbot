"""
تست‌های رگرسیون اصلاحات دامنه‌ی کتابخانه‌ها (V4_libraries):
میرور مجاز و نصب بدون تایید (C-06)، مجوز پلن/فعال‌بودن (M-03)، اعتبارسنجی mapping و انفجار خروجی (M-05)،
شمارش pending و تصاحب اتمی تایید/رد (M-13 / M-10)، ماندگاری mappingها (M-21)، خطای نصب (L-39)، حذف مدیر (H-40).

اجرا:  python -m unittest discover -s tests -v
"""
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap

import json  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime  # noqa: E402
from unittest import mock  # noqa: E402

try:
    from tests._fakes import BaleRecorder, cb, msg
except ImportError:
    from _fakes import BaleRecorder, cb, msg

from kodbot.db import connection, schema, user_state  # noqa: E402
from kodbot.config import paths  # noqa: E402
from kodbot.handlers import libraries as lib_handlers  # noqa: E402
from kodbot.handlers.admin import libraries as admin_libs  # noqa: E402
from kodbot.handlers.routes import libraries as lib_routes  # noqa: E402
from kodbot.services import libraries as lib_service  # noqa: E402

ADMIN = 111
FREE, BASIC, PRO, INACTIVE = 4101, 4102, 4103, 4104
ALL_USERS = (FREE, BASIC, PRO, INACTIVE)
GOOD_MIRROR = "https://mirror.arvancloud.ir/pypi/simple/"
EVIL_MIRROR = "https://attacker.example/simple"


class _PipResult:
    def __init__(self, returncode=0, stdout="Successfully installed", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _FakePip:
    """جایگزین subprocess.run برای pip: فرمان و env را ثبت می‌کند و هیچ چیزی اجرا نمی‌کند."""

    def __init__(self, result=None, exc=None):
        self.calls = []
        self.result = result or _PipResult()
        self.exc = exc

    def __call__(self, cmd, **kw):
        self.calls.append((list(cmd), kw))
        if self.exc:
            raise self.exc
        return self.result


def _sync_install(*args):
    lib_service._do_lib_install(*args)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(_bootstrap.TEST_DATA_DIR)
        schema.init_db()

    def setUp(self):
        self._clean()
        self._user(FREE, "free")
        self._user(BASIC, "basic")
        self._user(PRO, "professional")
        self._user(INACTIVE, "basic", active=0)
        self.rec = BaleRecorder()
        self.pip = _FakePip()
        self._patches = [
            self.rec.patch(),
            mock.patch.object(lib_service.subprocess, "run", self.pip),
            mock.patch.object(lib_handlers, "_start_install", side_effect=_sync_install),
        ]
        self.start_install = None
        for i, p in enumerate(self._patches):
            obj = p.__enter__()
            if i == 2:
                self.start_install = obj

    def tearDown(self):
        for p in reversed(self._patches):
            p.__exit__(None, None, None)
        self._clean()

    def _clean(self):
        with connection.get_db() as c:
            marks = ",".join("?" * len(ALL_USERS))
            for table in ("library_installs", "pending_requests", "custom_libraries", "user_states", "users"):
                c.execute(f"DELETE FROM {table} WHERE user_id IN ({marks})", ALL_USERS)
            c.execute("DELETE FROM user_states WHERE user_id=?", (ADMIN,))
            c.execute("DELETE FROM approved_libraries WHERE name IN ('requests', 'flask')")

    def _user(self, uid, plan, active=1):
        with connection.get_db() as c:
            c.execute("INSERT INTO users (user_id, username, full_name, plan, is_active, is_blocked, channel_joined) "
                      "VALUES (?,?,?,?,?,0,1)", (uid, f"u{uid}", "Na_me*", plan, active))

    def _approve(self, name):
        with connection.get_db() as c:
            c.execute("INSERT OR IGNORE INTO approved_libraries (name, approved_by, approved_at, is_active) "
                      "VALUES (?,?,?,1)", (name, ADMIN, datetime.now().isoformat()))

    def callback(self, uid, data):
        q = cb(uid, data)["callback_query"]
        return lib_routes.route_callback(q, uid, data, uid, q["message"]["message_id"], None)

    def text(self, uid, text):
        m = msg(uid, text)["message"]
        state = user_state.get_state(uid)
        return lib_routes.route_state(m, m["from"], uid, uid, text, f"u{uid}", "F L", None, state, state["state"])

    def rows(self, sql, *args):
        with connection.get_db() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def state_of(self, uid):
        return user_state.get_state(uid)

    def pip_specs(self):
        return [cmd[cmd.index("--") + 1:] for cmd, _kw in self.pip.calls]


# ── C-06: میرور دلخواه / نصب بدون تایید ──
class MirrorSecurityTests(_Base):
    def test_free_or_inactive_user_cannot_open_custom_mirror(self):
        for uid in (FREE, INACTIVE):
            self.callback(uid, "custom_mirror")
            self.assertNotEqual(self.state_of(uid)["state"], "set_mirror")
            self.callback(uid, "select_mirror:ArvanCloud")
            self.assertNotEqual(self.state_of(uid)["state"], "install_lib_name")

    def test_custom_mirror_rejects_unknown_index_and_accepts_allowed(self):
        self.callback(BASIC, "custom_mirror")
        self.assertEqual(self.state_of(BASIC)["state"], "set_mirror")
        for bad in (EVIL_MIRROR, "http://mirror.arvancloud.ir/pypi/simple/", "https://user:pw@pypi.org/simple/",
                    "https://169.254.169.254/latest/"):
            self.text(BASIC, bad)
            st = self.state_of(BASIC)
            self.assertEqual(st["state"], "set_mirror")
            self.assertNotIn("mirror", st["data"])
        self.text(BASIC, GOOD_MIRROR)
        st = self.state_of(BASIC)
        self.assertEqual(st["state"], "install_lib_name")
        self.assertEqual(st["data"]["mirror"], GOOD_MIRROR)

    def test_injected_evil_mirror_never_reaches_pip_even_for_approved_lib(self):
        self._approve("requests")
        user_state.set_state(BASIC, "install_lib_name", {"mirror": EVIL_MIRROR})
        self.text(BASIC, "requests")
        self.assertEqual(self.pip.calls, [])
        self.assertEqual(self.rows("SELECT * FROM library_installs WHERE user_id=?", BASIC), [])
        # کاربر free حتی با میرور مجاز هم نمی‌تواند میرور شخصی استفاده کند.
        user_state.set_state(FREE, "install_lib_name", {"mirror": GOOD_MIRROR})
        self.text(FREE, "requests")
        self.assertEqual(self.pip.calls, [])

    def test_auto_install_of_approved_lib_uses_safe_pip_invocation(self):
        self._approve("requests")
        user_state.set_state(BASIC, "install_lib_name", {"mirror": GOOD_MIRROR})
        self.text(BASIC, "requests")
        self.assertEqual(len(self.pip.calls), 1)
        cmd, kw = self.pip.calls[0]
        self.assertEqual(cmd[cmd.index("--") + 1:], ["requests"])
        self.assertIn(GOOD_MIRROR, cmd)
        self.assertNotIn("BOT_TOKEN", kw.get("env") or {})
        self.assertIsNotNone(kw.get("env"))
        li = self.rows("SELECT * FROM library_installs WHERE user_id=?", BASIC)
        self.assertEqual(len(li), 1)
        self.assertEqual(li[0]["status"], "installed")
        self.assertIsNone(li[0]["approved_by"])
        pr = self.rows("SELECT * FROM pending_requests WHERE user_id=?", BASIC)
        self.assertEqual(pr[0]["status"], "installed")

    def test_pip_option_url_and_file_specs_are_rejected(self):
        user_state.set_state(PRO, "install_lib_name")
        for bad in ("--index-url=https://attacker.example/simple", "-r requirements.txt",
                    "git+https://github.com/x/y", "evil @ https://attacker.example/x.whl",
                    "pkg.whl", "../x", "requests; os_name=='nt'"):
            self.text(PRO, bad)
        self.assertEqual(self.pip.calls, [])
        self.assertEqual(self.rows("SELECT * FROM library_installs WHERE user_id=?", PRO), [])
        self.assertEqual(self.rows("SELECT * FROM pending_requests WHERE user_id=?", PRO), [])

    def test_defence_in_depth_in_service(self):
        lib_service._do_lib_install("--index-url=x", None, 0, 0, ADMIN, ADMIN, 0, PRO)
        lib_service._do_lib_install("requests", EVIL_MIRROR, 0, 0, ADMIN, ADMIN, 0, PRO)
        self.assertEqual(self.pip.calls, [])


# ── M-03: بررسی پلن و فعال‌بودن در نقطه‌ی اجرا ──
class PlanAccessTests(_Base):
    def test_free_user_cannot_create_or_save_custom_library(self):
        self.callback(FREE, "new_custom_lib")
        self.assertNotEqual(self.state_of(FREE)["state"], "custom_lib_name")
        user_state.set_state(FREE, "custom_lib_mappings", {"lib_name": "x", "lib_key": "KEY-FREE", "mappings": {}})
        self.text(FREE, "ذخیره")
        self.assertEqual(self.rows("SELECT * FROM custom_libraries WHERE user_id=?", FREE), [])
        self.callback(FREE, "use_lib_key")
        self.assertNotEqual(self.state_of(FREE)["state"], "use_lib_key")

    def test_inactive_user_cannot_request_install(self):
        self.callback(INACTIVE, "install_lib")
        self.assertNotEqual(self.state_of(INACTIVE)["state"], "install_lib_name")
        user_state.set_state(INACTIVE, "install_lib_name")
        self.text(INACTIVE, "flask")
        self.assertEqual(self.rows("SELECT * FROM pending_requests WHERE user_id=?", INACTIVE), [])

    def test_active_user_can_request_install_and_admins_get_buttons(self):
        self.callback(PRO, "install_lib")
        self.assertEqual(self.state_of(PRO)["state"], "install_lib_name")
        self.text(PRO, "Flask >= 2.0")
        pr = self.rows("SELECT * FROM pending_requests WHERE user_id=?", PRO)
        self.assertEqual(len(pr), 1)
        self.assertEqual(pr[0]["status"], "pending")
        self.assertEqual(json.loads(pr[0]["data"])["lib_name"], "Flask>=2.0")
        admin_markups = [p.get("reply_markup") for p in self.rec.payloads("sendMessage") if p.get("chat_id") == ADMIN]
        self.assertTrue(any(f"admin_approve_lib:{pr[0]['id']}" in json.dumps(m) for m in admin_markups if m))
        self.assertEqual(self.pip.calls, [])


# ── M-21 + M-05: ماندگاری و اعتبارسنجی mapping ──
class CustomLibraryTests(_Base):
    def test_mappings_persist_across_messages_and_are_saved(self):
        self.callback(BASIC, "new_custom_lib")
        self.assertEqual(self.state_of(BASIC)["state"], "custom_lib_name")
        self.text(BASIC, "کتابخانه_من")
        self.text(BASIC, "درخواست=requests\nدریافت=get")
        self.text(BASIC, "ارسال=post")
        self.text(BASIC, "ذخیره")
        rows = self.rows("SELECT * FROM custom_libraries WHERE user_id=?", BASIC)
        self.assertEqual(len(rows), 1)
        self.assertEqual(json.loads(rows[0]["mappings"]),
                         {"درخواست": "requests", "دریافت": "get", "ارسال": "post"})
        self.assertIsNone(self.state_of(BASIC)["state"])

    def test_invalid_mappings_are_rejected(self):
        new, added, errors = lib_service.add_mappings_from_text(
            "=X\na=b\nok_key=" + "v" * 500 + "\nbad key=x\nkey2=import os;os.system('x')\ngood=requests.get", {})
        self.assertEqual(new, {"good": "requests.get"})
        self.assertEqual(added, 1)
        self.assertEqual(len(errors), 5)

    def test_mapping_count_is_capped(self):
        text = "\n".join(f"k{i:04d}=v" for i in range(lib_service.MAX_MAPPINGS + 10))
        new, added, errors = lib_service.add_mappings_from_text(text, {})
        self.assertEqual(len(new), lib_service.MAX_MAPPINGS)
        self.assertTrue(errors)

    def test_process_custom_lib_code_word_boundaries_and_single_pass(self):
        code = "import درخواست\nr = درخواست.دریافت('x')\nxدرخواست = 1\n"
        out = lib_service.process_custom_lib_code(code, {"درخواست": "requests", "دریافت": "get"})
        self.assertEqual(out, "import requests\nr = requests.get('x')\nxدرخواست = 1\n")
        self.assertEqual(lib_service.process_custom_lib_code("aa bb", {"aa": "bb", "bb": "cc"}), "bb cc")
        # mapping نامعتبر (کلید خالی/یک‌حرفی) نادیده گرفته می‌شود.
        self.assertEqual(lib_service.process_custom_lib_code("a b", {"": "X" * 100, "a": "zz"}), "a b")

    def test_process_custom_lib_code_output_blowup_is_refused(self):
        code = "ab " * 20000
        with self.assertRaises(ValueError):
            lib_service.process_custom_lib_code(code, {"ab": "v" * lib_service.MAX_MAPPING_VALUE_LEN})


# ── M-13 / M-10: سقف با pending و تصاحب اتمی ──
class RequestLifecycleTests(_Base):
    def _request(self, uid, name):
        user_state.set_state(uid, "install_lib_name")
        self.text(uid, name)
        return self.rows("SELECT * FROM pending_requests WHERE user_id=? ORDER BY id DESC", uid)

    def test_pending_requests_count_toward_plan_limit(self):
        self.assertEqual(len(self._request(FREE, "flask")), 1)
        self.assertEqual(len(self._request(FREE, "numpy")), 1)
        self.assertEqual(len(self.rows("SELECT * FROM library_installs WHERE user_id=?", FREE)), 1)

    def test_open_request_cap(self):
        for name in ("a1lib", "a2lib", "a3lib", "a4lib"):
            self._request(PRO, name)
        self.assertEqual(len(self.rows("SELECT * FROM pending_requests WHERE user_id=?", PRO)),
                         lib_handlers.MAX_PENDING_LIB_REQUESTS)

    def test_double_approve_runs_pip_once(self):
        req = self._request(PRO, "flask")[0]
        q = cb(ADMIN, f"admin_approve_lib:{req['id']}")["callback_query"]
        lib_handlers.handle_admin_approve_lib(q, req["id"])
        lib_handlers.handle_admin_approve_lib(q, req["id"])
        self.assertEqual(self.start_install.call_count, 1)
        self.assertEqual(len(self.pip.calls), 1)
        li = self.rows("SELECT * FROM library_installs WHERE user_id=?", PRO)[0]
        self.assertEqual(li["status"], "installed")
        self.assertEqual(li["approved_by"], ADMIN)
        self.assertEqual(len(self.rows("SELECT * FROM approved_libraries WHERE name='flask'")), 1)

    def test_non_admin_cannot_approve(self):
        req = self._request(PRO, "flask")[0]
        q = cb(BASIC, f"admin_approve_lib:{req['id']}")["callback_query"]
        lib_handlers.handle_admin_approve_lib(q, req["id"])
        self.assertEqual(self.rows("SELECT status FROM pending_requests WHERE id=?", req["id"])[0]["status"], "pending")
        self.assertEqual(self.pip.calls, [])

    def test_reject_after_approve_does_not_override(self):
        req = self._request(PRO, "flask")[0]
        q = cb(ADMIN, f"admin_reject_lib:{req['id']}")["callback_query"]
        lib_handlers.handle_admin_reject_lib(q, req["id"])
        state = user_state.get_state(ADMIN)
        self.assertEqual(state["state"], "reject_lib_reason")
        lib_handlers.handle_admin_approve_lib(cb(ADMIN, "x")["callback_query"], req["id"])
        lib_handlers.finish_reject_lib(ADMIN, state, "late")
        self.assertEqual(self.rows("SELECT status FROM library_installs WHERE user_id=?", PRO)[0]["status"], "installed")
        self.assertNotIn("late", " ".join(self.rec.texts(PRO)))

    def test_reject_pending_request_notifies_owner(self):
        req = self._request(PRO, "flask")[0]
        state = {"state": "reject_lib_reason", "data": {"req_id": req["id"]}}
        lib_handlers.finish_reject_lib(ADMIN, state, "نامعتبر_*")
        self.assertEqual(self.rows("SELECT status FROM pending_requests WHERE id=?", req["id"])[0]["status"], "rejected")
        self.assertEqual(self.rows("SELECT status FROM library_installs WHERE user_id=?", PRO)[0]["status"], "rejected")
        self.assertTrue(any("رد شد" in t for t in self.rec.texts(PRO)))
        # دومین رد هیچ کاری نمی‌کند.
        before = len(self.rec.texts(PRO))
        lib_handlers.finish_reject_lib(ADMIN, state, "again")
        self.assertEqual(len(self.rec.texts(PRO)), before)
        # مدیرنبودن: هیچ اثری ندارد.
        req2 = self._request(PRO, "numpy")[0]
        lib_handlers.finish_reject_lib(BASIC, {"data": {"req_id": req2["id"]}}, "x")
        self.assertEqual(self.rows("SELECT status FROM pending_requests WHERE id=?", req2["id"])[0]["status"], "pending")


# ── L-39: خطای پیش‌بینی‌نشده در نصب ──
class InstallErrorTests(_Base):
    def test_unexpected_error_marks_failed_and_notifies(self):
        self.pip.exc = OSError("boom")
        req = RequestLifecycleTests._request(self, PRO, "flask")[0]
        lib_handlers.handle_admin_approve_lib(cb(ADMIN, "x")["callback_query"], req["id"])
        self.assertEqual(self.rows("SELECT status FROM pending_requests WHERE id=?", req["id"])[0]["status"], "failed")
        self.assertEqual(self.rows("SELECT status FROM library_installs WHERE user_id=?", PRO)[0]["status"], "failed")
        self.assertTrue(any("خطا" in t for t in self.rec.texts(PRO)))
        self.assertFalse(any("boom" in t for t in self.rec.texts(PRO)))


# ── H-40 / پاک‌سازی: حذف رکورد کتابخانه توسط مدیر ──
class AdminLibraryTests(_Base):
    def test_global_uninstall_handler_removed(self):
        self.assertFalse(hasattr(admin_libs, "handle_admin_library_delete"))

    def test_delete_reports_missing_and_never_runs_pip(self):
        with connection.get_db() as c:
            lib_id = c.execute("INSERT INTO library_installs (user_id, library_name, status, tracking_code) "
                               "VALUES (?,?,?,?)", (PRO, "flask", "installed", "LIB-TESTDEL1")).lastrowid
        q = cb(ADMIN, f"admin_delete_library:{lib_id}")["callback_query"]
        admin_libs.handle_admin_delete_library(q, lib_id)
        self.assertEqual(self.rows("SELECT * FROM library_installs WHERE id=?", lib_id), [])
        admin_libs.handle_admin_delete_library(q, lib_id)
        alerts = [p.get("text") for p in self.rec.payloads("answerCallbackQuery")]
        self.assertTrue(any("یافت نشد" in (a or "") for a in alerts))
        self.assertEqual(self.pip.calls, [])


if __name__ == "__main__":
    unittest.main()
