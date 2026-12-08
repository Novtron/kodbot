"""
تست‌های رفع V8_infra_rest: کانال‌های اجباری (M-17)، فعال‌سازی در حالت ready (M-18)،
بررسی عضویت کاربر فعال (L-06)، کش عضویت (H-23)، Media Server (M-33/H-49) و escape نام در پیام عضویت.
تاریخ خورشیدی (M-31) در tests/test_services.py::JalaliTests است.

اجرا:  python -m unittest discover -s tests -v
"""
try:
    from tests import _bootstrap  # noqa: F401
except ImportError:
    import _bootstrap  # noqa: F401
try:
    from tests._fakes import BaleRecorder, msg  # noqa: E402
except ImportError:
    from _fakes import BaleRecorder, msg  # noqa: E402

import io  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

from kodbot import app  # noqa: E402
from kodbot.access import membership  # noqa: E402
from kodbot.bale.messaging import md_escape  # noqa: E402
from kodbot.config import paths, settings  # noqa: E402
from kodbot.db.connection import get_db  # noqa: E402
from kodbot.db.schema import init_db  # noqa: E402
from kodbot.db.settings_store import set_setting  # noqa: E402
from kodbot.db.users import get_user, upsert_user  # noqa: E402
from kodbot.media import server as media_server  # noqa: E402

def _blocked_here(module, name) -> bool:
    """True فقط در محیطی (مثل sandbox تحلیل) که خواندن این صفت خطای مجوز می‌دهد."""
    try:
        getattr(module, name)
        return False
    except PermissionError:
        return True


class _AttrProxy:
    def __init__(self, real, **overrides):
        self._real = real
        self._overrides = overrides

    def __getattr__(self, name):
        if name in self._overrides:
            return self._overrides[name]
        return getattr(self._real, name)


def _fstat_compat(path):
    """در محیطی که os.fstat مسدود است، fstat همان os.stat فایل باز‌شده‌ی تست است (همان اندازه)."""
    if not _blocked_here(os, "fstat"):
        return mock.patch.object(media_server, "os", media_server.os)
    return mock.patch.object(media_server, "os", _AttrProxy(media_server.os, fstat=lambda fd: os.stat(str(path))))


LEFT = {"ok": True, "result": {"status": "left"}}
MEMBER = {"ok": True, "result": {"status": "member"}}
API_ERROR = {"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}


def _make_user(uid, is_active=0, invite_count=0, is_blocked=0, channel_joined=0):
    upsert_user(uid, "u%d" % uid, "F L")
    with get_db() as conn:
        conn.execute("UPDATE users SET is_active=?, invite_count=?, is_blocked=?, channel_joined=? WHERE user_id=?",
                     (is_active, invite_count, is_blocked, channel_joined, uid))


class _MembershipBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        self._saved = {k: getattr(settings, k) for k in ("CHANNEL_USERNAME", "REQUIRED_INVITES")}
        settings.REQUIRED_INVITES = 1
        membership._membership_cache_clear()
        with get_db() as conn:
            conn.execute("DELETE FROM admin_settings WHERE key IN ('required_channels','channel_username')")

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(settings, k, v)
        membership._membership_cache_clear()
        with get_db() as conn:
            conn.execute("DELETE FROM admin_settings WHERE key IN ('required_channels','channel_username')")


class RequiredChannelsTests(_MembershipBase):
    """M-17: حذف آخرین کانال، عضویت اجباری را واقعاً خاموش می‌کند؛ نصب قدیمی بدون کلید همچنان fallback دارد."""

    def test_legacy_install_without_key_falls_back_to_channel_username(self):
        self.assertEqual(membership.get_required_channels(), [settings.CHANNEL_USERNAME])
        set_setting("channel_username", "legacy_chan")
        self.assertEqual(membership.get_required_channels(), ["@legacy_chan"])

    def test_removing_last_channel_disables_requirement(self):
        membership.set_required_channels(["@chanA"])
        self.assertEqual(membership.remove_required_channel("@chanA"), ("removed", "@chanA"))
        self.assertEqual(membership.get_required_channels(), [])
        _make_user(8701, is_active=1, channel_joined=1)
        rec = BaleRecorder(responses={"getChatMember": LEFT})
        with rec.patch():
            self.assertTrue(membership.verify_required_channels(8701))
            self.assertEqual(membership.check_activation(8701), (True, "active"))
        self.assertNotIn("getChatMember", rec.methods())

    def test_old_bug_scenario_no_silent_fallback_to_default(self):
        membership.set_required_channels(["@koddan", "@chanA"])
        membership.remove_required_channel("koddan")
        membership.remove_required_channel("@chanA")
        self.assertEqual(membership.get_required_channels(), [])

    def test_invalid_and_missing_removals_are_reported(self):
        membership.set_required_channels(["@chanA"])
        self.assertEqual(membership.remove_required_channel(""), ("invalid", None))
        self.assertEqual(membership.remove_required_channel("@"), ("invalid", None))
        self.assertEqual(membership.remove_required_channel("@nochan"), ("not_found", "@nochan"))
        self.assertEqual(membership.get_required_channels(), ["@chanA"])

    def test_add_validates_and_deduplicates(self):
        membership.set_required_channels([])
        self.assertEqual(membership.add_required_channel("my_channel"), ("added", "@my_channel"))
        self.assertEqual(membership.add_required_channel("@MY_channel"), ("exists", "@my_channel"))
        self.assertEqual(membership.add_required_channel("bad name!"), ("invalid", None))
        self.assertEqual(membership.get_required_channels(), ["@my_channel"])

    def test_set_primary_channel(self):
        self.assertEqual(membership.set_primary_channel("newchan"), ["@newchan"])
        membership.set_required_channels(["@a_one", "@b_two"])
        self.assertEqual(membership.set_primary_channel("@c_three"), ["@c_three", "@b_two"])
        self.assertIsNone(membership.set_primary_channel(""))


class ActivationTests(_MembershipBase):
    """M-18 و L-06."""

    def test_ready_user_is_activated(self):
        _make_user(8711, invite_count=1)
        rec = BaleRecorder(responses={"getChatMember": MEMBER})
        with rec.patch():
            self.assertEqual(membership.check_activation(8711), (True, "ready"))
            self.assertTrue(membership.is_active_user(8711))
        u = get_user(8711)
        self.assertEqual((u["is_active"], u["channel_joined"]), (1, 1))

    def test_start_activates_eligible_user_and_menu_works(self):
        _make_user(8712, invite_count=1)
        rec = BaleRecorder()
        with rec.patch():
            app.process_update(msg(8712, "/start"))
            self.assertEqual(get_user(8712)["is_active"], 1)
            rec.calls.clear()
            app.process_update(msg(8712, "hello"))
        self.assertTrue(rec.texts(8712), "an active user gets the main menu instead of silence")

    def test_not_eligible_user_is_not_activated(self):
        _make_user(8713, invite_count=0)
        rec = BaleRecorder()
        with rec.patch():
            self.assertEqual(membership.check_activation(8713), (False, "need_invites:1"))
        _make_user(8714, invite_count=1)
        rec = BaleRecorder(responses={"getChatMember": LEFT})
        with rec.patch():
            self.assertEqual(membership.check_activation(8714), (False, "need_channel"))
        self.assertEqual(get_user(8714)["is_active"], 0)

    def test_blocked_user_is_never_activated(self):
        _make_user(8715, invite_count=5, is_blocked=1)
        with BaleRecorder().patch():
            self.assertEqual(membership.check_activation(8715), (False, "blocked"))
        self.assertEqual(get_user(8715)["is_active"], 0)

    def test_active_user_leaving_channel_gets_need_channel_with_one_check(self):
        settings.REQUIRED_INVITES = 3
        membership.set_required_channels(["@chanA"])
        _make_user(8716, is_active=1, invite_count=0, channel_joined=1)
        rec = BaleRecorder(responses={"getChatMember": LEFT})
        with rec.patch():
            self.assertEqual(membership.check_activation(8716), (False, "need_channel"))
        self.assertEqual(rec.methods().count("getChatMember"), 1)

    def test_api_error_is_logged_and_fails_closed(self):
        membership.set_required_channels(["@err_chan"])
        membership._last_api_error_log.clear()
        _make_user(8717, is_active=1, channel_joined=1)
        rec = BaleRecorder(responses={"getChatMember": API_ERROR})
        with rec.patch(), self.assertLogs("KodBot", level="WARNING") as logs:
            self.assertEqual(membership.check_activation(8717), (False, "need_channel"))
        self.assertTrue(any("getChatMember" in line and "@err_chan" in line for line in logs.output))


class MembershipCacheTests(_MembershipBase):
    """H-23: نتیجه‌ی مثبت در مسیر پرتکرار کش می‌شود؛ نتیجه‌ی منفی کش نمی‌شود."""

    def test_positive_result_cached_negative_not(self):
        membership.set_required_channels(["@chanA"])
        _make_user(8721, is_active=1, channel_joined=1)
        rec = BaleRecorder(responses={"getChatMember": MEMBER})
        with rec.patch():
            self.assertTrue(membership.is_active_user(8721))
            self.assertTrue(membership.is_active_user(8721))
        self.assertEqual(rec.methods().count("getChatMember"), 1)

        _make_user(8722, is_active=1, channel_joined=1)
        replies = [LEFT, MEMBER]
        rec2 = BaleRecorder(responses={"getChatMember": lambda payload: replies.pop(0)})
        with rec2.patch():
            self.assertFalse(membership.is_active_user(8722))
            self.assertTrue(membership.is_active_user(8722))

    def test_cache_invalidated_when_channels_change(self):
        membership.set_required_channels(["@chanA"])
        _make_user(8723, is_active=1, channel_joined=1)
        with BaleRecorder().patch():
            self.assertTrue(membership.is_active_user(8723))
        membership.set_required_channels(["@chanA", "@chanB"])
        rec = BaleRecorder(responses={"getChatMember": LEFT})
        with rec.patch():
            self.assertFalse(membership.is_active_user(8723))

    def test_cache_expires(self):
        membership.set_required_channels(["@chanA"])
        _make_user(8724, is_active=1, channel_joined=1)
        with BaleRecorder().patch():
            self.assertTrue(membership.is_active_user(8724))
        rec = BaleRecorder(responses={"getChatMember": LEFT})
        later = time.monotonic() + membership.MEMBERSHIP_CACHE_TTL + 1
        with rec.patch(), mock.patch.object(membership.time, "monotonic", return_value=later):
            self.assertFalse(membership.is_active_user(8724))


class MembershipPromptTests(_MembershipBase):
    def test_user_name_is_escaped_in_membership_prompt(self):
        membership.set_required_channels(["@chanA"])
        _make_user(8731, invite_count=1)
        update = msg(8731, "/start")
        update["message"]["from"]["first_name"] = "a_b*c"
        update["message"]["from"]["last_name"] = "[x]"
        rec = BaleRecorder(responses={"getChatMember": LEFT})
        with rec.patch():
            app.process_update(update)
        texts = rec.texts(8731)
        self.assertTrue(texts)
        self.assertIn(md_escape("a_b*c [x]"), texts[-1])
        self.assertIn("@chanA", texts[-1])


class _FakeHandler(media_server._MediaRequestHandler):
    """هندلر بدون سوکت: پاسخ را در حافظه ثبت می‌کند."""

    def __init__(self, path):
        self.path = path
        self.status = None
        self.sent_headers = {}
        self.writes = []
        handler = self

        class _W(io.BytesIO):
            def write(self, b):
                handler.writes.append(len(b))
                return super().write(b)

        self.wfile = _W()

    def send_response(self, code, message=None):
        self.status = code

    def send_header(self, key, value):
        self.sent_headers[key] = value

    def end_headers(self):
        pass


class MediaServerTests(unittest.TestCase):
    """M-33 و H-49."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="media_"))
        self.media = self.base / "media"
        self.media.mkdir()
        (self.base / "secret.db").write_bytes(b"SECRET")
        self._p = mock.patch.object(media_server, "MEDIA_DIR", self.media)
        self._p.start()

    def tearDown(self):
        self._p.stop()

    def _get(self, path, head=False):
        h = _FakeHandler(path)
        if head:
            h.do_HEAD()
        else:
            h.do_GET()
        return h

    def test_socket_timeout_and_connection_cap_are_configured(self):
        self.assertGreater(media_server._MediaRequestHandler.timeout or 0, 0)
        self.assertLessEqual(media_server._MediaRequestHandler.timeout, 60)
        self.assertGreater(media_server.MEDIA_MAX_CONNECTIONS, 0)

    def test_large_file_is_streamed_in_chunks(self):
        data = os.urandom(300 * 1024)
        (self.media / "abc123.bin").write_bytes(data)
        with mock.patch.object(Path, "read_bytes", side_effect=AssertionError("whole-file read")), \
                _fstat_compat(self.media / "abc123.bin"):
            h = self._get("/media/abc123.bin")
        self.assertEqual(h.status, 200)
        self.assertEqual(h.wfile.getvalue(), data)
        self.assertEqual(h.sent_headers.get("Content-Length"), str(len(data)))
        self.assertGreater(len(h.writes), 1)
        self.assertTrue(all(n <= media_server.MEDIA_CHUNK_SIZE for n in h.writes))
        self.assertEqual(h.sent_headers.get("X-Content-Type-Options"), "nosniff")

    def test_head_sends_headers_without_body(self):
        (self.media / "pic.jpg").write_bytes(b"x" * 10)
        with _fstat_compat(self.media / "pic.jpg"):
            h = self._get("/media/pic.jpg", head=True)
        self.assertEqual(h.status, 200)
        self.assertEqual(h.sent_headers.get("Content-Length"), "10")
        self.assertEqual(h.wfile.getvalue(), b"")

    def test_health(self):
        h = self._get("/health")
        self.assertEqual((h.status, h.wfile.getvalue()), (200, b"ok"))

    def test_path_traversal_and_hidden_names_rejected(self):
        (self.media / ".hidden").write_bytes(b"h")
        (self.media / "sub").mkdir()
        (self.media / "sub" / "x.txt").write_bytes(b"x")
        for p in ("/media/../secret.db", "/media/%2e%2e%2fsecret.db", "/media/..%2fsecret.db",
                  "/media/sub/x.txt", "/media/sub%2fx.txt", "/media/.hidden", "/media/a%00b",
                  "/media/", "/media/%5c..%5csecret.db", "/other"):
            h = self._get(p)
            self.assertEqual(h.status, 404, p)
            self.assertNotIn(b"SECRET", h.wfile.getvalue(), p)

    def test_symlink_pointing_outside_is_rejected(self):
        link = self.media / "link.db"
        try:
            os.symlink(str(self.base / "secret.db"), str(link))
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("symlink not available")
        h = self._get("/media/link.db")
        self.assertEqual(h.status, 404)

    def test_extra_connections_get_503(self):
        try:
            srv = media_server._BoundedThreadingHTTPServer(("127.0.0.1", 0), media_server._MediaRequestHandler,
                                                           max_connections=1, bind_and_activate=False)
        except OSError:
            self.skipTest("sockets not available")
        try:
            sent = []

            class _Req:
                def settimeout(self, t):
                    pass

                def sendall(self, b):
                    sent.append(b)

            started = threading.Event()
            release = threading.Event()

            def _slow_thread(request, client_address):
                started.set()
                release.wait(5)

            with mock.patch.object(srv, "shutdown_request") as shut, \
                    mock.patch.object(media_server.ThreadingHTTPServer, "process_request_thread",
                                      lambda self, r, a: _slow_thread(r, a)):
                srv.process_request(_Req(), ("1.2.3.4", 1))
                self.assertTrue(started.wait(5))
                srv.process_request(_Req(), ("1.2.3.4", 2))
                self.assertTrue(sent and sent[0].startswith(b"HTTP/1.0 503"))
                shut.assert_called_once()
                release.set()
            deadline = time.time() + 5
            while time.time() < deadline and not srv._slots.acquire(blocking=False):
                time.sleep(0.01)
        finally:
            srv.server_close()

    def test_cleanup_is_off_by_default_and_respects_age(self):
        self.assertEqual(paths.MEDIA_RETENTION_HOURS, 0)
        old = self.media / "old.jpg"
        new = self.media / "new.jpg"
        old.write_bytes(b"o")
        if _blocked_here(os, "utime"):
            # بدون utime: فاصله‌ی واقعی mtime و ساعت «now» ساختگی (همان قاعده‌ی سن).
            time.sleep(1.1)
            new.write_bytes(b"n")
            hours, now = 0.5 / 3600, new.stat().st_mtime + 0.4
        else:
            new.write_bytes(b"n")
            past = time.time() - 10 * 3600
            os.utime(str(old), (past, past))
            hours, now = 5, None
        (self.media / "keepdir").mkdir()
        self.assertEqual(media_server.cleanup_media_dir(0), 0)
        self.assertTrue(old.exists())
        self.assertEqual(media_server.cleanup_media_dir(hours, now=now), 1)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        self.assertTrue((self.media / "keepdir").is_dir())
        self.assertTrue((self.base / "secret.db").exists())


if __name__ == "__main__":
    unittest.main()
