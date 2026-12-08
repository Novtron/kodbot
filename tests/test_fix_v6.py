"""
تست‌های رگرسیون اصلاحات V6_web: ضد SSRF و سقف‌های scraper، سهمیه‌ی روزانه، پلن مؤثر،
مجوز ساخت پروژه‌ی وب، «افزودن متن»، ورودی کد خام، حذف/پیش‌نمایش/دانلود، اشتراک و بازبینی مدیر.

مسیرها مستقیم با همان امضای روتر (route_callback / route_state) فراخوانی می‌شوند؛ هیچ درخواست
شبکه‌ای واقعی ارسال نمی‌شود (Session، DNS و Bot API جعلی‌اند).

اجرا:  python -m unittest discover -s tests -v
"""
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap

import io  # noqa: E402
import itertools  # noqa: E402
import socket  # noqa: E402
import threading  # noqa: E402
import unittest  # noqa: E402
import zipfile  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

try:
    from tests._fakes import BaleRecorder, cb, msg
except ImportError:
    from _fakes import BaleRecorder, cb, msg

from kodbot.config import paths  # noqa: E402
from kodbot.db import connection, schema, user_state, users  # noqa: E402
from kodbot.handlers.routes import web as web_routes  # noqa: E402
from kodbot.handlers.web import tools  # noqa: E402
from kodbot.services import web_scrape  # noqa: E402

try:
    import bs4  # noqa: F401
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

ADMIN = 111
_uid_counter = itertools.count(6000)

PUBLIC_IP = "93.184.216.34"
DNS = {
    "example.com": [PUBLIC_IP],
    "www.example.com": [PUBLIC_IP],
    "cdn.example.com": [PUBLIC_IP],
    "evil.test": ["127.0.0.1"],
    "mixed.test": [PUBLIC_IP, "10.0.0.5"],
    "meta.test": ["::ffff:169.254.169.254"],
}


def fake_getaddrinfo(host, port, *args, **kwargs):
    if host not in DNS:
        raise socket.gaierror(-2, "Name or service not known")
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in DNS[host]]


class FakeResp:
    def __init__(self, status=200, body=b"", headers=None, chunks=None):
        self.status_code = status
        self.headers = headers or {}
        self._body = body
        self._chunks = chunks
        self.closed = False

    def iter_content(self, chunk_size=1):
        if self._chunks is not None:
            yield from self._chunks
            return
        for i in range(0, len(self._body), chunk_size):
            yield self._body[i:i + chunk_size]

    def close(self):
        self.closed = True


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        r = self.routes.get(url)
        if r is None:
            return FakeResp(404)
        return r() if callable(r) else r

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FileRecorder(BaleRecorder):
    """BaleRecorder + محتوای فایل‌های ارسالی (sendDocument)."""

    def __init__(self, responses=None):
        super().__init__(responses)
        self.files = []

    def post(self, url, json=None, data=None, files=None, timeout=None, **kw):
        if files:
            for value in files.values():
                if isinstance(value, tuple):
                    name, content = value[0], value[1]
                else:
                    name, content = getattr(value, "name", ""), value.read()
                self.files.append((url.rsplit("/", 1)[-1], (data or {}).get("chat_id"), name, content))
        return super().post(url, json=json, data=data, files=files, timeout=timeout, **kw)


def run_inline(fn, *args):
    fn(*args)


def new_user(plan="free", expires=None, uid=None):
    uid = uid or next(_uid_counter)
    users.upsert_user(uid, "u%d" % uid, "F L")
    with connection.get_db() as conn:
        conn.execute("UPDATE users SET plan=?, plan_expires_at=?, is_active=1 WHERE user_id=?", (plan, expires, uid))
    return uid


def route_cb(uid, data):
    query = cb(uid, data)["callback_query"]
    return web_routes.route_callback(query, uid, data, uid, 7, users.get_user(uid))


def route_msg(uid, text):
    message = msg(uid, text)["message"]
    if text is None:
        message.pop("text")
        message["photo"] = [{"file_id": "P"}]
    st = user_state.get_state(uid)
    return web_routes.route_state(message, message["from"], uid, uid, message.get("text", ""), "u", "F L",
                                  users.get_user(uid), st, st["state"])


def scrape_rows(uid):
    with connection.get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM scrape_requests WHERE user_id=? ORDER BY id", (uid,))]


def projects_of(uid):
    with connection.get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM web_projects WHERE user_id=? ORDER BY id", (uid,))]


def make_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(_bootstrap.TEST_DATA_DIR)
        schema.init_db()

    def setUp(self):
        tools._active_scrape_users.clear()
        self.rec = FileRecorder()
        self._patch = self.rec.patch()
        self._patch.__enter__()

    def tearDown(self):
        self._patch.__exit__(None, None, None)
        tools._active_scrape_users.clear()


# ── C-10: SSRF ──
class SsrfDestinationTests(_Base):
    BLOCKED = [
        "http://[::1]:8080/", "http://2130706433/", "http://0/", "http://user@127.0.0.1/",
        "http://user:pw@example.com/", "http://172.17.0.1/", "http://postgres.railway.internal:5432/",
        "http://[::ffff:127.0.0.1]/", "http://localhost/", "http://printer.local/", "http://169.254.169.254/latest/",
        "file:///etc/passwd", "gopher://example.com/", "http://evil.test/", "http://mixed.test/",
        "http://meta.test/", "http://[64:ff9b::a9fe:a9fe]/", "http://224.0.0.1/", "http://100.64.0.1/",
    ]

    def test_internal_destinations_are_blocked(self):
        with mock.patch.object(web_scrape.socket, "getaddrinfo", fake_getaddrinfo):
            for url in self.BLOCKED:
                with self.subTest(url=url):
                    with self.assertRaises(web_scrape.ScrapeBlocked):
                        web_scrape.check_destination(url)

    def test_public_destinations_are_allowed(self):
        with mock.patch.object(web_scrape.socket, "getaddrinfo", fake_getaddrinfo):
            for url in ("http://example.com/", "https://www.example.com:8443/a?b=1", "https://93.184.216.34/"):
                with self.subTest(url=url):
                    web_scrape.check_destination(url)

    def test_connection_guard_pins_validated_ip_and_blocks_rebinding(self):
        connects = []

        def fake_create_connection(address, *args, **kwargs):
            connects.append(address)
            return object()

        with mock.patch.object(web_scrape.socket, "getaddrinfo", fake_getaddrinfo), \
                mock.patch.object(web_scrape.urllib3_connection, "create_connection", fake_create_connection):
            conn = web_scrape._GuardedHTTPSConnection("example.com", 443)
            conn._new_conn()
            self.assertEqual(connects, [(PUBLIC_IP, 443)])
            self.assertEqual(conn.host, "example.com")      # SNI / Host header unchanged
            # نامی که (پس از بررسی اولیه) به IP داخلی resolve شود هرگز وصل نمی‌شود.
            with self.assertRaises(web_scrape.ScrapeBlocked):
                web_scrape._GuardedHTTPConnection("evil.test", 80)._new_conn()
            with self.assertRaises(web_scrape.ScrapeBlocked):
                web_scrape._new_session().get("http://mixed.test/", timeout=1)
        self.assertEqual(connects, [(PUBLIC_IP, 443)])

    def test_session_ignores_environment_proxies(self):
        session = web_scrape._new_session()
        self.assertFalse(session.trust_env)
        pool = session.get_adapter("https://example.com/").poolmanager.connection_from_url("https://example.com/")
        self.assertIs(pool.ConnectionCls, web_scrape._GuardedHTTPSConnection)

    def test_redirect_to_internal_address_is_not_followed(self):
        fake = FakeSession({"http://example.com/": FakeResp(302, headers={"Location": "http://127.0.0.1:8080/secret"})})
        with mock.patch.object(web_scrape, "_new_session", lambda: fake):
            with self.assertRaises(web_scrape.ScrapeBlocked):
                web_scrape._extract_site_zip("http://example.com/", 100_000)
        self.assertEqual([u for u, _ in fake.calls], ["http://example.com/"])
        self.assertIs(fake.calls[0][1]["allow_redirects"], False)
        self.assertTrue(fake.calls[0][1]["stream"])

    def test_public_redirect_is_followed_and_capped(self):
        fake = FakeSession({
            "http://example.com/": FakeResp(301, headers={"Location": "https://www.example.com/home"}),
            "https://www.example.com/home": FakeResp(200, b"<html><body>ok</body></html>"),
        })
        with mock.patch.object(web_scrape, "_new_session", lambda: fake):
            data, count, truncated = web_scrape._extract_site_zip("http://example.com/", 100_000)
        self.assertEqual(count, 1)
        self.assertFalse(truncated)
        self.assertIn(b"ok", zipfile.ZipFile(io.BytesIO(data)).read("index.html"))
        loop = FakeSession({"http://example.com/": FakeResp(302, headers={"Location": "/"})})
        with mock.patch.object(web_scrape, "_new_session", lambda: loop):
            with self.assertRaises(web_scrape.ScrapeError):
                web_scrape._extract_site_zip("http://example.com/", 100_000)
        self.assertEqual(len(loop.calls), web_scrape.MAX_PAGE_REDIRECTS + 1)

    @unittest.skipUnless(HAS_BS4, "beautifulsoup4 not installed")
    def test_internal_assets_are_not_fetched(self):
        page = (b'<html><head><link rel="stylesheet" href="/style.css"></head><body>'
                b'<img src="http://169.254.169.254/latest/meta-data/">'
                b'<img src="http://[::1]:9000/x.png"><script src="file:///etc/passwd"></script></body></html>')
        fake = FakeSession({"http://example.com/": FakeResp(200, page),
                            "http://example.com/style.css": FakeResp(200, b"body{}")})
        with mock.patch.object(web_scrape, "_new_session", lambda: fake):
            data, count, _ = web_scrape._extract_site_zip("http://example.com/", 100_000)
        fetched = [u for u, _ in fake.calls]
        self.assertEqual(fetched, ["http://example.com/", "http://example.com/style.css"])
        self.assertEqual(count, 2)
        self.assertEqual(zipfile.ZipFile(io.BytesIO(data)).read("style.css"), b"body{}")

    def test_handler_rejects_internal_url_without_any_request(self):
        uid = new_user("basic")
        user_state.set_state(uid, "web_scrape_url")
        submitted = []
        with mock.patch.object(tools, "_submit_scrape", lambda fn, *a: submitted.append(a)):
            route_msg(uid, "http://[::1]:8080/")
        self.assertEqual(submitted, [])
        self.assertEqual(scrape_rows(uid), [])
        self.assertTrue(any("مجاز نیست" in t for t in self.rec.texts(uid)))


# ── C-20: DoS caps ──
class ScrapeLimitsTests(_Base):
    def test_main_page_is_streamed_with_byte_cap(self):
        produced = []

        def endless():
            for _ in itertools.count():
                produced.append(1)
                yield b"a" * 16384

        fake = FakeSession({"http://example.com/": lambda: FakeResp(200, chunks=endless())})
        with mock.patch.object(web_scrape, "_new_session", lambda: fake):
            data, count, truncated = web_scrape._extract_site_zip("http://example.com/", 50_000)
        self.assertTrue(truncated)
        self.assertEqual(len(zipfile.ZipFile(io.BytesIO(data)).read("index.html")), 50_000)
        self.assertLessEqual(len(produced), 5)

    def test_oversized_asset_is_skipped_by_content_length(self):
        page = b'<html><img src="/big.png"><img src="/small.png"></html>'
        big = FakeResp(200, chunks=iter([b"x" * 10]), headers={"Content-Length": "999999999"})
        fake = FakeSession({"http://example.com/": FakeResp(200, page), "http://example.com/big.png": big,
                            "http://example.com/small.png": FakeResp(200, b"png")})
        if not HAS_BS4:
            self.skipTest("beautifulsoup4 not installed")
        with mock.patch.object(web_scrape, "_new_session", lambda: fake):
            data, count, truncated = web_scrape._extract_site_zip("http://example.com/", 10_000)
        self.assertTrue(truncated)
        self.assertEqual(zipfile.ZipFile(io.BytesIO(data)).namelist(), ["index.html", "small.png"])

    @unittest.skipUnless(HAS_BS4, "beautifulsoup4 not installed")
    def test_asset_requests_are_capped(self):
        page = ("<html>" + "".join(f'<img src="/i{i}.png">' for i in range(500)) + "</html>").encode()
        fake = FakeSession({"http://example.com/": FakeResp(200, page)})
        with mock.patch.object(web_scrape, "_new_session", lambda: fake):
            _data, _count, truncated = web_scrape._extract_site_zip("http://example.com/", 10_000_000)
        self.assertEqual(len(fake.calls), 1 + web_scrape.MAX_ASSETS)
        self.assertTrue(truncated)

    def test_total_deadline_stops_trickling_response(self):
        clock = {"t": 1000.0}

        class FakeTime:
            @staticmethod
            def monotonic():
                return clock["t"]

        def trickle():
            while True:
                clock["t"] += 9      # هر chunk ۹ ثانیه (زیر read timeout)
                yield b"x"

        fake = FakeSession({"http://example.com/": lambda: FakeResp(200, chunks=trickle())})
        with mock.patch.object(web_scrape, "_new_session", lambda: fake), \
                mock.patch.object(web_scrape, "time", FakeTime):
            with self.assertRaises(web_scrape.ScrapeError):
                web_scrape._extract_site_zip("http://example.com/", 10_000_000)
        self.assertLessEqual(clock["t"] - 1000.0, web_scrape.SCRAPE_DEADLINE_SECONDS + 9)

    def test_dedicated_executor_and_one_scrape_per_user(self):
        self.assertEqual(tools.SCRAPE_WORKERS, 2)
        uid = new_user("enterprise")
        submitted = []
        with mock.patch.object(tools, "_submit_scrape", lambda fn, *a: submitted.append(a)):
            user_state.set_state(uid, "web_scrape_url")
            route_msg(uid, "example.com")
            user_state.set_state(uid, "web_scrape_url")
            route_msg(uid, "https://example.com/other")
        self.assertEqual(len(submitted), 1)
        self.assertEqual(len(scrape_rows(uid)), 1)
        self.assertTrue(any("در حال انجام" in t for t in self.rec.texts(uid)))
        tools._release_slot(uid)

    def test_zip_entry_names_are_sanitized(self):
        used = {"index.html"}
        names = [web_scrape._zip_entry_name(u, used) for u in
                 ("http://e.com/..", "http://e.com/a/../../b\\c.js", "http://e.com/", "http://e.com/x.css",
                  "http://e.com/x.css")]
        for n in names:
            self.assertNotIn("/", n)
            self.assertNotIn("\\", n)
            self.assertNotIn("..", n)
            self.assertTrue(n)
        self.assertEqual(len(set(names)), len(names))


# ── M-46 / M-29 / L-25 / H-41: سهمیه، پلن مؤثر، بازبینی ──
class ScrapeQuotaAndReviewTests(_Base):
    ZIP = make_zip({"index.html": "<html>ok</html>"})

    def _scrape(self, uid, url):
        user_state.set_state(uid, "web_scrape_url")
        with mock.patch.object(tools, "_submit_scrape", run_inline), \
                mock.patch.object(tools, "_extract_site_zip", lambda u, m: (self.ZIP, 1, False)):
            route_msg(uid, url)

    def test_pending_requests_count_toward_daily_quota(self):
        uid = new_user("free")
        self._scrape(uid, "https://example.com/a")
        self._scrape(uid, "https://example.com/b")
        rows = scrape_rows(uid)
        self.assertEqual([r["status"] for r in rows], ["pending"])
        self.assertEqual(web_scrape._today_scrape_count(uid), 1)
        self.assertTrue(any("محدودیت روزانه" in t for t in self.rec.texts(uid)))
        self.assertTrue(Path(rows[0]["zip_path"]).exists())
        # review was sent to the admin
        self.assertTrue(any(chat == ADMIN for _m, chat, _n, _c in self.rec.files))

    def test_verified_domain_is_delivered_and_counted(self):
        uid = new_user("basic")
        with connection.get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO approved_sites (domain, approved_by, approved_at, is_active, verified) "
                         "VALUES ('verified.example.com', 111, ?, 1, 1)", (datetime.now().isoformat(),))
        self._scrape(uid, "https://verified.example.com/")
        rows = scrape_rows(uid)
        self.assertEqual([r["status"] for r in rows], ["done"])
        self.assertTrue(any(chat == uid and content == self.ZIP for _m, chat, _n, content in self.rec.files))
        self.assertEqual(web_scrape._today_scrape_count(uid), 1)

    def test_blocked_and_internal_errors_do_not_consume_quota(self):
        uid = new_user("free")

        def boom(u, m):
            raise web_scrape.ScrapeBlocked("این آدرس مجاز نیست.")
        user_state.set_state(uid, "web_scrape_url")
        with mock.patch.object(tools, "_submit_scrape", run_inline), mock.patch.object(tools, "_extract_site_zip", boom):
            route_msg(uid, "https://example.com/")
        self.assertEqual([r["status"] for r in scrape_rows(uid)], ["blocked"])
        self.assertEqual(web_scrape._today_scrape_count(uid), 0)
        self.assertNotIn(uid, tools._active_scrape_users)

    def test_concurrent_reservations_respect_quota(self):
        uid = new_user("free")
        results = []
        barrier = threading.Barrier(6)

        def worker():
            barrier.wait()
            results.append(web_scrape.reserve_scrape_request(uid, "https://x.example.com/", "x.example.com", 1, 10))

        threads = [threading.Thread(target=worker) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(sum(1 for r in results if r[0] is not None), 1)
        self.assertEqual(len(scrape_rows(uid)), 1)

    def test_scrape_limit_uses_effective_plan(self):
        future = (datetime.now() + timedelta(days=5)).isoformat()
        past = (datetime.now() - timedelta(days=5)).isoformat()
        self.assertEqual(web_scrape._get_scrape_limit(new_user("enterprise", None))["plan"], "enterprise")
        self.assertEqual(web_scrape._get_scrape_limit(new_user("professional", None))["daily"], 20)
        self.assertEqual(web_scrape._get_scrape_limit(new_user("basic", future))["plan"], "basic")
        self.assertEqual(web_scrape._get_scrape_limit(new_user("professional", past))["plan"], "free")
        self.assertEqual(web_scrape._get_scrape_limit(987654321)["plan"], "free")

    def _pending_request(self):
        uid = new_user("basic")
        self._scrape(uid, f"https://review{uid}.example.com/")   # دامنه‌ی تازه → بازبینی
        return uid, scrape_rows(uid)[0]

    def test_approve_is_processed_once(self):
        uid, req = self._pending_request()
        before = len([f for f in self.rec.files if f[1] == uid])
        route_cb(ADMIN, f"scrape_approve:{req['id']}")
        route_cb(ADMIN, f"scrape_approve:{req['id']}")
        sent = [f for f in self.rec.files if f[1] == uid]
        self.assertEqual(len(sent) - before, 1)
        self.assertEqual(scrape_rows(uid)[0]["status"], "done")
        self.assertFalse(Path(req["zip_path"]).exists())

    def test_non_admin_cannot_approve_or_reject(self):
        uid, req = self._pending_request()
        attacker = new_user("free")
        route_cb(attacker, f"scrape_approve:{req['id']}")
        route_cb(attacker, f"scrape_reject:{req['id']}")
        self.assertEqual(scrape_rows(uid)[0]["status"], "pending")
        self.assertIsNone(user_state.get_state(attacker)["state"])

    def test_reject_deletes_file_and_is_atomic(self):
        uid, req = self._pending_request()
        route_cb(ADMIN, f"scrape_reject:{req['id']}")
        self.assertEqual(user_state.get_state(ADMIN)["state"], "scrape_reject_reason")
        route_msg(ADMIN, None)      # photo instead of a reason → asked again
        self.assertEqual(user_state.get_state(ADMIN)["state"], "scrape_reject_reason")
        route_msg(ADMIN, "spam_site *x*")
        self.assertEqual(scrape_rows(uid)[0]["status"], "rejected")
        self.assertFalse(Path(req["zip_path"]).exists())
        self.assertTrue(any("spam\\_site" in t for t in self.rec.texts(uid)))
        # rejecting an already processed request changes nothing
        route_cb(ADMIN, f"scrape_reject:{req['id']}")
        self.assertIsNone(user_state.get_state(ADMIN)["state"])
        user_state.clear_state(ADMIN)

    def test_stale_reviews_expire_and_files_are_removed(self):
        uid, req = self._pending_request()
        old = (datetime.now() - timedelta(days=8)).isoformat()
        with connection.get_db() as conn:
            conn.execute("UPDATE scrape_requests SET created_at=? WHERE id=?", (old, req["id"]))
        self.assertGreaterEqual(web_scrape.expire_stale_scrape_requests(), 1)
        self.assertEqual(scrape_rows(uid)[0]["status"], "expired")
        self.assertFalse(Path(req["zip_path"]).exists())

    def test_malformed_callback_ids_do_not_raise(self):
        for data in ("scrape_approve:abc", "web_edit_project:", "share_to_group:1", "web_delete_confirm:-1"):
            with self.subTest(data=data):
                route_cb(ADMIN, data)
        self.assertTrue(all("نامعتبر" in t for t in self.rec.texts(ADMIN)[-4:]))


# ── M-04 / M-23 / L-xx: پروژه‌های وب ──
class WebProjectTests(_Base):
    def _create(self, uid, name="site1", template="simple"):
        route_cb(uid, f"web_template:{template}")
        route_msg(uid, name)
        return projects_of(uid)

    def test_free_user_cannot_create_projects_via_crafted_callbacks(self):
        uid = new_user("free")
        route_cb(uid, "use_template:blog")
        self.assertIsNone(user_state.get_state(uid)["state"])
        route_cb(uid, "web_template:simple")
        self.assertIsNone(user_state.get_state(uid)["state"])
        user_state.set_state(uid, "web_project_name", {"template": "blog"})   # forged / stale state
        route_msg(uid, "proj1")
        self.assertEqual(projects_of(uid), [])

    def test_expired_paid_plan_cannot_create_projects(self):
        uid = new_user("basic", (datetime.now() - timedelta(days=1)).isoformat())
        self.assertEqual(self._create(uid), [])

    def test_basic_plan_limit_enforced_at_insert(self):
        uid = new_user("basic")
        for i in range(3):
            self._create(uid, f"site{i}")
        self.assertEqual(len(projects_of(uid)), 3)
        user_state.set_state(uid, "web_project_name", {"template": "simple"})
        route_msg(uid, "site4")
        self.assertEqual(len(projects_of(uid)), 3)

    def test_legitimate_creation_fills_both_column_sets(self):
        uid = new_user("professional")
        proj = self._create(uid, "my_site", "styled")[0]
        self.assertEqual(proj["name"], "my_site")
        self.assertEqual(proj["project_name"], "my_site")
        self.assertTrue(proj["css"] and proj["css"] == proj["css_code"])
        self.assertEqual(user_state.get_state(uid), {"state": "web_editing", "data": {"project_id": proj["id"]}})
        self.assertTrue(any("my\\_site" in t for t in self.rec.texts(uid)))

    def test_add_text_feature_works(self):
        uid = new_user("basic")
        pid = self._create(uid)[0]["id"]
        route_cb(uid, f"web_edit_project:{pid}")
        route_cb(uid, "web_add_text")
        self.assertEqual(user_state.get_state(uid), {"state": "web_add_text", "data": {"project_id": pid}})
        route_msg(uid, "hello text")
        proj = projects_of(uid)[0]
        self.assertIn("<p>hello text</p>", proj["html"])
        self.assertEqual(proj["html"], proj["html_code"])
        self.assertEqual(user_state.get_state(uid), {"state": "web_editing", "data": {"project_id": pid}})

    def test_add_text_without_open_project_sets_no_state(self):
        uid = new_user("basic")
        route_cb(uid, "web_add_text")
        self.assertIsNone(user_state.get_state(uid)["state"])

    def test_raw_code_rejects_non_text_and_keeps_version(self):
        uid = new_user("basic")
        pid = self._create(uid)[0]["id"]
        route_cb(uid, f"web_edit_project:{pid}")
        route_cb(uid, "web_edit_html_code")
        before = projects_of(uid)[0]["html"]
        route_msg(uid, None)     # photo → nothing replaced
        self.assertEqual(projects_of(uid)[0]["html"], before)
        self.assertEqual(user_state.get_state(uid)["state"], "web_raw_html_input")
        route_msg(uid, "<h1>new</h1>")
        proj = projects_of(uid)[0]
        self.assertEqual((proj["html"], proj["html_code"]), ("<h1>new</h1>", "<h1>new</h1>"))
        with connection.get_db() as conn:
            versions = conn.execute("SELECT html_code FROM web_project_versions WHERE project_id=?", (pid,)).fetchall()
        self.assertEqual([v["html_code"] for v in versions], [before])

    def test_legacy_columns_are_used_for_downloads_and_kept_on_edit(self):
        uid = new_user("basic")
        with connection.get_db() as conn:
            pid = conn.execute(
                "INSERT INTO web_projects (user_id, project_name, html_code, css_code, js_code, html, css, js, name, "
                "created_at, updated_at) VALUES (?, 'legacy', '<b>old</b>', 'b{}', 'x=1', '', '', '', '', ?, ?)",
                (uid, datetime.now().isoformat(), datetime.now().isoformat())).lastrowid
        route_cb(uid, f"web_download_zip:{pid}")
        content = [c for _m, chat, n, c in self.rec.files if chat == uid and n.endswith(".zip")][-1]
        z = zipfile.ZipFile(io.BytesIO(content))
        self.assertEqual(z.read("index.html"), b"<b>old</b>")
        self.assertEqual(z.read("style.css"), b"b{}")
        route_cb(uid, f"web_edit_project:{pid}")
        route_cb(uid, "web_add_heading")
        self.assertTrue(projects_of(uid)[0]["html"].startswith("<b>old</b>\n<h2>"))

    def test_preview_sends_file_and_leaves_nothing_on_disk(self):
        uid = new_user("basic")
        pid = self._create(uid, "pv")[0]["id"]
        route_cb(uid, f"web_edit_project:{pid}")
        route_cb(uid, "web_preview")
        html_files = [c for m, chat, n, c in self.rec.files if chat == uid and n.endswith(".html")]
        self.assertEqual(len(html_files), 1)
        self.assertIn(b"<title>pv</title>", html_files[0])
        self.assertFalse((paths.LOGS_DIR / f"web_preview_{pid}.html").exists())

    def test_delete_clears_state_dependents_and_stale_buttons(self):
        uid = new_user("basic")
        pid = self._create(uid)[0]["id"]
        route_cb(uid, f"web_edit_project:{pid}")
        route_cb(uid, "web_edit_html_code")
        route_msg(uid, "<p>v2</p>")             # creates a version row
        route_cb(uid, f"web_delete_confirm:{pid}")
        self.assertEqual(projects_of(uid), [])
        self.assertIsNone(user_state.get_state(uid)["state"])
        with connection.get_db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM web_project_versions WHERE project_id=?",
                                          (pid,)).fetchone()[0], 0)
        user_state.set_state(uid, "web_editing", {"project_id": pid})
        route_cb(uid, "web_preview")
        route_cb(uid, "web_download")
        self.assertTrue(all("یافت نشد" in t for t in self.rec.texts(uid)[-2:]))

    def test_share_requires_ownership_and_is_not_duplicated(self):
        owner = new_user("basic")
        attacker = new_user("basic")
        pid = self._create(owner)[0]["id"]
        with connection.get_db() as conn:
            gid = conn.execute("INSERT INTO web_groups (owner_id, group_name) VALUES (?, 'g')", (owner,)).lastrowid
            agid = conn.execute("INSERT INTO web_groups (owner_id, group_name) VALUES (?, 'a')", (attacker,)).lastrowid
        route_cb(attacker, f"share_to_group:{pid}:{agid}")
        route_cb(owner, f"share_to_group:{pid}:{agid}")
        route_cb(owner, f"share_to_group:{pid}:{gid}")
        route_cb(owner, f"share_to_group:{pid}:{gid}")
        with connection.get_db() as conn:
            rows = conn.execute("SELECT project_id, group_id FROM web_project_shares WHERE project_id=?",
                                (pid,)).fetchall()
        self.assertEqual([tuple(r) for r in rows], [(pid, gid)])

    def test_other_users_project_is_not_accessible(self):
        owner = new_user("basic")
        attacker = new_user("basic")
        pid = self._create(owner, "secret")[0]["id"]
        self.rec.files.clear()
        for data in (f"web_download_zip:{pid}", f"web_download_html:{pid}", f"web_download_preview:{pid}",
                     f"web_delete_confirm:{pid}"):
            route_cb(attacker, data)
        self.assertEqual(self.rec.files, [])
        self.assertEqual(len(projects_of(owner)), 1)


if __name__ == "__main__":
    unittest.main()
