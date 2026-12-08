"""
تست‌های رگرسیون اصلاحات V2_hosting_runtime: توقف امن پروسه (pid کهنه)، stream محدود لاگ،
پروسه‌ی تکراری، سقف حافظه‌ی مؤثر، شمارنده‌ی watchdog، نشت fd، لاگ append/چرخش، بکاپ/بازگردانی امن،
ایزوله‌سازی اختیاری با uid و مجوزهای ذخیره‌سازی.

هیچ پروسه‌ای اجرا و هیچ سیگنالی واقعاً ارسال نمی‌شود: Popen، ارسال سیگنال و خواندن /proc جایگزین می‌شوند.
اجرا:  python -m unittest discover -s tests -v
"""
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap

import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import sqlite3  # noqa: E402
import stat  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
import zipfile  # noqa: E402
from contextlib import ExitStack, contextmanager  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

try:
    from tests._fakes import BaleRecorder
except ImportError:
    from _fakes import BaleRecorder

from kodbot.config import paths  # noqa: E402
from kodbot.config.constants import MAX_RESTART_ATTEMPTS, RESTART_COOLDOWN  # noqa: E402
from kodbot.core import runtime  # noqa: E402
from kodbot.db import connection, schema  # noqa: E402
from kodbot.services.hosting import backups, code_analysis, control, lifecycle, logs, process, project  # noqa: E402
from kodbot.services.hosting.errors import DeployError  # noqa: E402
from kodbot.tasks import watchdog  # noqa: E402

OWNER = 7001
SIGTERM, SIGKILL = process.signal.SIGTERM, process.signal.SIGKILL
REAL_SEND_SIGNAL = process._send_signal  # پیش از patch در setUp (بدون دسترسی dunder)


class _AttrProxy:
    """نسخه‌ی ماژول (os/shutil) با چند صفت جایگزین؛ بقیه به ماژول اصلی واگذار می‌شود. به‌جای
    mock.patch.object(os, "geteuid") استفاده می‌شود چون آن ابتدا صفت اصلی را می‌خواند (در محیط‌های
    محدود مثل sandbox تحلیل، خواندن geteuid/chown/copyfileobj خودش خطا می‌دهد)."""

    def __init__(self, real, **overrides):
        self._real = real
        self._overrides = overrides

    def __getattr__(self, name):
        if name in self._overrides:
            return self._overrides[name]
        return getattr(self._real, name)


def _copyfileobj(src, dst, length=64 * 1024):
    while True:
        chunk = src.read(length)
        if not chunk:
            return
        dst.write(chunk)


def _patch_os(**overrides):
    return mock.patch.object(process, "os", _AttrProxy(process.os, **overrides))


class FakePopen:
    """جایگزین subprocess.Popen: هیچ چیزی اجرا نمی‌کند، آرگومان‌ها را نگه می‌دارد."""
    instances = []
    next_pid = 50000

    def __init__(self, args, **kw):
        self.args, self.kw = args, kw
        FakePopen.next_pid += 1
        self.pid = FakePopen.next_pid
        self.returncode = None
        self.stdout_closed_after_init = None
        FakePopen.instances.append(self)

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def terminate(self):
        self.returncode = -15

    def kill(self):
        self.returncode = -9


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(_bootstrap.TEST_DATA_DIR)
        schema.init_db()

    def setUp(self):
        FakePopen.instances = []
        self.signals = []
        self.rec = BaleRecorder()
        self.proc_files = {}  # (pid, name) -> bytes
        self.marker_pids = []
        self._patches = [
            mock.patch.object(process.subprocess, "Popen", FakePopen),
            mock.patch.object(process, "_send_signal", self._fake_signal),
            mock.patch.object(process, "_find_bot_pids", lambda bot_id: list(self.marker_pids)),
            mock.patch.object(process, "_read_proc_file", lambda pid, name: self.proc_files.get((pid, name))),
            mock.patch.object(process, "_pid_alive", lambda pid: (pid, "stat") in self.proc_files),
            mock.patch.object(process, "_is_own_group_leader", lambda pid: True),
            mock.patch.object(process, "_run_async", lambda fn, *a, **k: fn(*a, **k)),
            mock.patch.object(process, "TERMINATE_GRACE_SECONDS", 0.05),
        ]
        for p in self._patches:
            p.start()
        self._bale = ExitStack()
        self._bale.enter_context(self.rec.patch())
        for d in (runtime.bot_processes, runtime.bot_restart_count, runtime.bot_last_restart, runtime.bot_log_offsets):
            d.clear()
        with connection.get_db() as conn:
            conn.execute("INSERT OR REPLACE INTO users (user_id, full_name, plan, plan_expires_at, extra_memory_mb, "
                         "extra_bots) VALUES (?, 'Owner', 'free', NULL, 0, 0)", (OWNER,))

    def tearDown(self):
        self._bale.close()
        for p in reversed(self._patches):
            p.stop()
        with connection.get_db() as conn:
            conn.execute("DELETE FROM deployed_bots WHERE user_id=?", (OWNER,))
            conn.execute("DELETE FROM pending_requests WHERE user_id=?", (OWNER,))
            conn.execute("DELETE FROM bot_backups")
            conn.execute("DELETE FROM users WHERE user_id=?", (OWNER,))
        for d in (runtime.bot_processes, runtime.bot_restart_count, runtime.bot_last_restart, runtime.bot_log_offsets):
            d.clear()

    def _fake_signal(self, pid, sig, group=False):
        self.signals.append((pid, sig, group))
        self.proc_files.pop((pid, "stat"), None)  # «مرد»
        return True

    def make_bot(self, status="running", pid=None, name="mybot", files=None):
        with connection.get_db() as conn:
            conn.execute("INSERT INTO deployed_bots (user_id, bot_name, status, pid) VALUES (?,?,?,?)",
                         (OWNER, name, status, pid))
            bot_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        bot_dir = paths.BOTS_DIR / f"{OWNER}_{name}_{bot_id}"
        bot_dir.mkdir(parents=True, exist_ok=True)
        for rel, content in (files or {"main.py": "print('hi')\n"}).items():
            (bot_dir / rel).parent.mkdir(parents=True, exist_ok=True)
            (bot_dir / rel).write_text(content)
        fp = str(bot_dir / "main.py")
        manifest = [{"path": rel, "sha256": "x"} for rel in (files or {"main.py": ""})]
        with connection.get_db() as conn:
            conn.execute("UPDATE deployed_bots SET file_path=?, deployed_manifest=? WHERE id=?",
                         (fp, json.dumps(manifest), bot_id))
        self.addCleanup(shutil.rmtree, bot_dir, True)
        self.addCleanup(lambda: [p.unlink() for p in paths.LOGS_DIR.glob(f"bot_{bot_id}.log*")])
        return bot_id, bot_dir, fp

    def row(self, bot_id):
        with connection.get_db() as conn:
            return conn.execute("SELECT * FROM deployed_bots WHERE id=?", (bot_id,)).fetchone()


# ── C-18 / L-28: هرگز kill کورکورانه‌ی pid دیتابیس ──
class TerminateTests(_Base):
    def test_stale_db_pid_of_unrelated_process_is_never_signalled(self):
        bot_id, _d, _fp = self.make_bot(status="error", pid=4242)
        # pid 4242 زنده است ولی پروسه‌ی دیگری است (بدون نشانگر، argv متفاوت)
        self.proc_files[(4242, "stat")] = b"4242 (python) S 1"
        self.proc_files[(4242, "environ")] = b"PATH=/usr/bin\0HOME=/root\0"
        self.proc_files[(4242, "cmdline")] = b"/usr/bin/python3\0/app/kodbot_poro_max.py\0"
        res = lifecycle.stop_bot_service(bot_id, owner_id=OWNER)
        self.assertTrue(res["ok"])
        self.assertEqual(self.signals, [])
        self.assertIsNone(self.row(bot_id)["pid"])

    def test_process_of_other_bot_is_not_signalled(self):
        bot_id, _d, fp = self.make_bot(status="error", pid=4300)
        self.proc_files[(4300, "stat")] = b"4300 (python) S 1"
        self.proc_files[(4300, "environ")] = f"{process.BOT_ID_ENV}={bot_id + 1}\0".encode()
        self.proc_files[(4300, "cmdline")] = f"/usr/bin/python3\0{fp}\0".encode()
        process._terminate_bot_process(bot_id)
        self.assertEqual(self.signals, [])

    def test_verified_marker_processes_and_orphans_are_stopped(self):
        bot_id, _d, _fp = self.make_bot(status="running", pid=None)
        self.marker_pids = [5001, 5002]  # پروسه‌ی ربات و فرزندش با نشانگر همین ربات
        for p in self.marker_pids:
            self.proc_files[(p, "stat")] = b"x (python) S 1"
        process._terminate_bot_process(bot_id)
        self.assertEqual(sorted(p for p, s, _g in self.signals if s == SIGTERM), [5001, 5002])

    def test_survivor_gets_sigkill(self):
        bot_id, _d, _fp = self.make_bot()
        self.marker_pids = [5003]
        self.proc_files[(5003, "stat")] = b"x (python) S 1"
        with mock.patch.object(process, "_send_signal", lambda pid, sig, group=False: self.signals.append((pid, sig)) or True):
            process._terminate_bot_process(bot_id)  # پروسه به SIGTERM پاسخ نمی‌دهد
        self.assertEqual(self.signals, [(5003, SIGTERM), (5003, SIGKILL)])

    def test_legacy_process_with_exact_argv_is_stopped(self):
        bot_id, _d, fp = self.make_bot(status="running", pid=4400)
        self.proc_files[(4400, "stat")] = b"4400 (python) S 1"
        self.proc_files[(4400, "environ")] = b"PATH=/usr/bin\0"
        self.proc_files[(4400, "cmdline")] = f"/usr/bin/python3\0{fp}\0".encode()
        process._terminate_bot_process(bot_id)
        self.assertIn((4400, SIGTERM, False), self.signals)
        self.assertIsNone(self.row(bot_id)["pid"])

    def test_in_memory_process_group_is_terminated_and_pid_not_killed_again(self):
        bot_id, _d, fp = self.make_bot()
        proc = FakePopen(["python", fp])
        runtime.bot_processes[bot_id] = proc
        with connection.get_db() as conn:
            conn.execute("UPDATE deployed_bots SET pid=? WHERE id=?", (proc.pid, bot_id))
        lifecycle.stop_bot_service(bot_id, owner_id=OWNER)
        self.assertEqual(self.signals, [(proc.pid, SIGTERM, True)])  # فقط یک بار، به گروه
        self.assertNotIn(bot_id, runtime.bot_processes)
        self.assertEqual(self.row(bot_id)["status"], "stopped")

    def test_bot_marker_parsing(self):
        self.proc_files[(1, "environ")] = f"A=1\0{process.BOT_ID_ENV}=12\0".encode()
        self.proc_files[(2, "environ")] = f"{process.BOT_ID_ENV}=x\0".encode()
        self.assertEqual(process._bot_marker(1), 12)
        self.assertIsNone(process._bot_marker(2))
        self.assertIsNone(process._bot_marker(3))

    def test_send_signal_reports_gone_process(self):
        sent = []

        class _FakeOS:
            def kill(self, pid, sig):
                if pid == 404:
                    raise ProcessLookupError()
                if pid == 403:
                    raise PermissionError()
                sent.append(("kill", pid, sig))

            def killpg(self, pid, sig):
                sent.append(("killpg", pid, sig))

        with mock.patch.object(process, "os", _FakeOS()):
            self.assertFalse(REAL_SEND_SIGNAL(404, SIGTERM))           # پروسه‌ی ناموجود
            self.assertFalse(REAL_SEND_SIGNAL(403, SIGTERM))           # خطای مجوز → False + لاگ
            self.assertTrue(REAL_SEND_SIGNAL(10, SIGTERM))
            self.assertTrue(REAL_SEND_SIGNAL(11, SIGKILL, group=True))
        self.assertEqual(sent, [("kill", 10, SIGTERM), ("killpg", 11, SIGKILL)])


# ── C-18 + M-14 + M-34 + L-23 + C-08: اجرای پروسه ──
class StartProcessTests(_Base):
    def test_child_env_marker_session_umask_and_closed_parent_fd(self):
        bot_id, bot_dir, fp = self.make_bot()
        log_file = process.start_bot_process(bot_id, fp, "my_bot", OWNER)
        self.assertTrue(log_file)
        p = FakePopen.instances[-1]
        self.assertEqual(p.kw["env"][process.BOT_ID_ENV], str(bot_id))
        self.assertTrue(p.kw["start_new_session"])
        self.assertEqual(p.kw["umask"], 0o077)
        self.assertEqual(p.kw["stdin"], process.subprocess.DEVNULL)
        self.assertEqual(p.kw["cwd"], str(bot_dir))
        self.assertTrue(p.kw["stdout"].closed)  # M-34: نسخه‌ی والد بسته شد
        self.assertNotIn("user", p.kw)  # بدون پیکربندی sandbox رفتار قبلی
        self.assertEqual(self.row(bot_id)["pid"], p.pid)
        self.assertIs(runtime.bot_processes[bot_id], p)
        # S-05: نام ربات در Markdown escape شده
        self.assertTrue(any("my\\_bot" in t for t in self.rec.texts(OWNER)))

    def test_second_start_stops_previous_instance(self):
        bot_id, _d, fp = self.make_bot()
        process.start_bot_process(bot_id, fp, "b", OWNER)
        first = FakePopen.instances[-1]
        process.start_bot_process(bot_id, fp, "b", OWNER)
        second = FakePopen.instances[-1]
        self.assertIsNot(first, second)
        self.assertIn((first.pid, SIGTERM, True), self.signals)
        self.assertIs(runtime.bot_processes[bot_id], second)
        self.assertEqual(self.row(bot_id)["pid"], second.pid)

    def test_log_is_appended_and_previous_crash_kept(self):
        bot_id, _d, fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        lf.write_text("Traceback (most recent call last):\ncrash reason XYZ\n")
        process.start_bot_process(bot_id, fp, "b", OWNER)
        content = lf.read_text()
        self.assertIn("crash reason XYZ", content)
        self.assertIn("KodBot: شروع اجرا", content)
        self.assertEqual(runtime.bot_log_offsets[bot_id], lf.stat().st_size)

    def test_big_log_is_rotated_on_start(self):
        bot_id, _d, fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        with mock.patch.object(logs, "LOG_ROTATE_BYTES", 10):
            lf.write_text("old output that is long\n")
            process.start_bot_process(bot_id, fp, "b", OWNER)
        self.assertIn("old output", logs.previous_bot_log_path(bot_id).read_text())
        self.assertNotIn("old output", lf.read_text())

    def test_db_failure_after_popen_stops_process_and_returns_none(self):
        bot_id, _d, fp = self.make_bot()
        real_get_db = connection.get_db

        class _Conn:
            def __init__(self, c):
                self.c = c

            def execute(self, sql, *a):
                if sql.startswith("UPDATE deployed_bots SET pid=?"):
                    raise sqlite3.OperationalError("database is locked")
                return self.c.execute(sql, *a)

        @contextmanager
        def flaky_db():
            with real_get_db() as c:
                yield _Conn(c)

        with mock.patch.object(process, "get_db", flaky_db):
            self.assertIsNone(process.start_bot_process(bot_id, fp, "b", OWNER))
        p = FakePopen.instances[-1]
        self.assertIsNotNone(p.returncode)  # L-38: پروسه زنده رها نشد
        self.assertNotIn(bot_id, runtime.bot_processes)
        texts = " ".join(self.rec.texts(OWNER))
        self.assertIn("OperationalError", texts)
        self.assertNotIn("database is locked", texts)  # H-28: متن خام استثنا به کاربر نمی‌رسد

    def test_missing_file_sets_error_and_clears_pid(self):
        bot_id, _d, fp = self.make_bot(pid=4500)
        self.assertIsNone(process.start_bot_process(bot_id, fp + ".missing", "b", OWNER))
        r = self.row(bot_id)
        self.assertEqual((r["status"], r["pid"]), ("error", None))
        self.assertEqual(FakePopen.instances, [])


# ── M-24 + C-14: سقف حافظه ──
class MemoryLimitTests(_Base):
    def _start_and_capture_limits(self, bot_id, fp):
        calls = []
        fake_res = mock.Mock(RLIMIT_AS=9, RLIMIT_CPU=0, RLIMIT_NPROC=6, RLIMIT_FSIZE=1,
                             setrlimit=lambda which, value: calls.append((which, value)))
        del fake_res.prlimit
        with mock.patch.object(process, "resource", fake_res):
            process.start_bot_process(bot_id, fp, "b", OWNER)
            FakePopen.instances[-1].kw["preexec_fn"]()
        return dict(calls)

    def test_extra_memory_is_added_to_plan_limit(self):
        bot_id, _d, fp = self.make_bot()
        with connection.get_db() as conn:
            conn.execute("UPDATE users SET extra_memory_mb=500 WHERE user_id=?", (OWNER,))
        limits = self._start_and_capture_limits(bot_id, fp)
        mem = int((50 + 500) * 1.5) * 1024 * 1024
        self.assertEqual(limits[9], (mem, mem))
        self.assertIn(6, limits)  # NPROC بدون sandbox مثل قبل

    def test_expired_paid_plan_falls_back_to_free_limit(self):
        bot_id, _d, fp = self.make_bot()
        past = (datetime.now() - timedelta(days=1)).isoformat()
        with connection.get_db() as conn:
            conn.execute("UPDATE users SET plan='professional', plan_expires_at=? WHERE user_id=?", (past, OWNER))
        limits = self._start_and_capture_limits(bot_id, fp)
        self.assertEqual(limits[9][0], int(50 * 1.5) * 1024 * 1024)

    def test_active_paid_plan_limit_kept(self):
        bot_id, _d, fp = self.make_bot()
        with connection.get_db() as conn:
            conn.execute("UPDATE users SET plan='professional', plan_expires_at=NULL WHERE user_id=?", (OWNER,))
        limits = self._start_and_capture_limits(bot_id, fp)
        self.assertEqual(limits[9][0], int(500 * 1.5) * 1024 * 1024)

    def test_code_line_limit_uses_effective_plan(self):
        d = Path(_bootstrap.TEST_DATA_DIR) / "ca_proj"
        d.mkdir(exist_ok=True)
        (d / "main.py").write_text("x = 1\n" * 600)
        self.addCleanup(shutil.rmtree, d, True)
        past = (datetime.now() - timedelta(days=1)).isoformat()
        with connection.get_db() as conn:
            conn.execute("UPDATE users SET plan='professional', plan_expires_at=? WHERE user_id=?", (past, OWNER))
        free_max = code_analysis.get_effective_plan("free_user_dummy" and OWNER)["max_code_lines"]
        if free_max != -1 and free_max < 600:
            with self.assertRaises(DeployError):
                code_analysis.validate_project_code(d, OWNER)
        with connection.get_db() as conn:
            conn.execute("UPDATE users SET plan_expires_at=NULL WHERE user_id=?", (OWNER,))
        self.assertEqual(code_analysis.validate_project_code(d, OWNER)["total_lines"], 600)


# ── M-30 + C-18 (watchdog) + H-30 ──
class WatchdogTests(_Base):
    def _crash(self, bot_id):
        p = runtime.bot_processes.get(bot_id)
        if p is not None:
            p.returncode = 1

    def test_sporadic_crashes_never_reach_error(self):
        bot_id, _d, fp = self.make_bot()
        process.start_bot_process(bot_id, fp, "b", OWNER)
        clock = [time.time()]
        with mock.patch.object(process.time, "time", lambda: clock[0]):
            for _ in range(MAX_RESTART_ATTEMPTS + 3):
                clock[0] += RESTART_COOLDOWN + 60  # هر کرش پس از یک اجرای سالم طولانی
                self._crash(bot_id)
                watchdog._watchdog_cycle()
        self.assertEqual(self.row(bot_id)["status"], "running")
        self.assertLessEqual(runtime.bot_restart_count[bot_id], 1)

    def test_crash_loop_marks_error_clears_pid_and_notifies(self):
        bot_id, _d, fp = self.make_bot()
        process.start_bot_process(bot_id, fp, "b", OWNER)
        for _ in range(MAX_RESTART_ATTEMPTS + 1):
            self._crash(bot_id)
            watchdog._watchdog_cycle()
        r = self.row(bot_id)
        self.assertEqual((r["status"], r["pid"]), ("error", None))
        self.assertTrue(any("به‌طور مکرر کرش" in t for t in self.rec.texts(OWNER)))
        # بعد از error، watchdog دیگر ری‌استارت نمی‌کند
        n = len(FakePopen.instances)
        watchdog._watchdog_cycle()
        self.assertEqual(len(FakePopen.instances), n)

    def test_running_bot_without_process_after_server_restart_is_started_once(self):
        bot_id, _d, fp = self.make_bot(pid=4600)  # pid کهنه‌ی اجرای قبلی، پروسه‌ی نامرتبط
        self.proc_files[(4600, "stat")] = b"x (sh) S 1"
        self.proc_files[(4600, "environ")] = b"PATH=/bin\0"
        watchdog._watchdog_cycle()
        self.assertEqual(len(FakePopen.instances), 1)
        self.assertEqual(self.signals, [])
        self.assertEqual(self.row(bot_id)["pid"], FakePopen.instances[0].pid)

    def test_maintenance_bot_is_skipped(self):
        bot_id, _d, fp = self.make_bot()
        from kodbot.services.hosting.locks import maintenance
        with maintenance(bot_id):
            watchdog._watchdog_cycle()
        self.assertEqual(FakePopen.instances, [])


# ── C-19: stream محدود لاگ ──
class _FakeTime:
    def __init__(self, on_sleep=None):
        self.now = 1000.0
        self.on_sleep = on_sleep

    def sleep(self, s):
        self.now += s
        if self.on_sleep:
            self.on_sleep()

    def monotonic(self):
        return self.now

    def time(self):
        return self.now


class StreamLogsTests(_Base):
    def setUp(self):
        super().setUp()
        self.docs = []
        self._p = mock.patch.object(logs, "send_document", lambda chat, path, cap="": self.docs.append(
            Path(path).read_text(encoding="utf-8")) or {"ok": True})
        self._p.start()

    def tearDown(self):
        self._p.stop()
        super().tearDown()

    def test_chatty_bot_stream_is_bounded(self):
        bot_id, _d, _fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        lf.write_text("")
        counter = [0]

        def write_line():
            counter[0] += 1
            with open(lf, "a") as f:
                for i in range(50):
                    f.write(f"line {counter[0]}-{i}\n")
        ft = _FakeTime(write_line)
        with mock.patch.object(logs, "time", ft):
            logs.stream_logs(bot_id, OWNER, "chatty")
        self.assertLessEqual(len(self.docs), logs.STREAM_MAX_SENDS)
        self.assertLessEqual(ft.now - 1000.0, logs.STREAM_MAX_SECONDS + 3 + logs.STREAM_CHECK_INTERVAL)
        self.assertLessEqual(self.docs[-1].count('<td class="msg">'), logs.STREAM_MAX_LINES)
        self.assertFalse(hasattr(runtime, "bot_log_msgs"))
        self.assertNotIn(bot_id, logs._active_streams)

    def test_duration_cap_without_send_cap(self):
        bot_id, _d, _fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        lf.write_text("")
        ft = _FakeTime(lambda: open(lf, "a").write(f"t{ft.now}\n"))
        with mock.patch.object(logs, "time", ft), mock.patch.object(logs, "STREAM_MAX_SENDS", 10 ** 6):
            logs.stream_logs(bot_id, OWNER, "chatty")
        self.assertLessEqual(ft.now - 1000.0, logs.STREAM_MAX_SECONDS + 3 + logs.STREAM_CHECK_INTERVAL)

    def test_only_one_stream_per_bot(self):
        bot_id, _d, _fp = self.make_bot()
        logs._active_streams.add(bot_id)
        try:
            with mock.patch.object(logs, "time", _FakeTime()):
                logs.stream_logs(bot_id, OWNER, "b")
        finally:
            logs._active_streams.discard(bot_id)
        self.assertEqual(self.docs, [])

    def test_normal_stream_sends_new_lines_from_current_run_then_stops_when_idle(self):
        bot_id, _d, _fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        lf.write_text("OLD RUN OUTPUT\n")
        runtime.bot_log_offsets[bot_id] = lf.stat().st_size
        state = {"n": 0}

        def once():
            state["n"] += 1
            if state["n"] == 2:
                with open(lf, "a") as f:
                    f.write("hello from bot\nERROR something\n")
        with mock.patch.object(logs, "time", _FakeTime(once)):
            logs.stream_logs(bot_id, OWNER, "b")
        self.assertEqual(len(self.docs), 2)
        self.assertIn("hello from bot", self.docs[1])
        self.assertNotIn("OLD RUN OUTPUT", self.docs[1])


# ── L-26 / L-30 / L-27 / H-27: فایل‌های لاگ ──
class LogFileTests(_Base):
    def test_render_file_removed_after_send(self):
        bot_id, _d, _fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        lf.write_text("a\nb\n")
        sent = []
        with mock.patch.object(logs, "send_document", lambda c, p, cap="": sent.append(Path(p).read_text()) or {"ok": True}):
            logs._send_bot_log_html(111, "b", str(lf), "cap")
        self.assertEqual(len(sent), 1)
        self.assertEqual(list(paths.LOGS_DIR.glob("render_*.html")), [])

    def test_tail_reads_only_end_of_big_file(self):
        bot_id, _d, _fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        with open(lf, "w") as f:
            for i in range(40000):
                f.write(f"line number {i}\n")
        data = logs._read_tail_bytes(lf)
        self.assertLessEqual(len(data), logs.LOG_TAIL_BYTES)
        self.assertTrue(data.decode().startswith("line number"))
        self.assertTrue(logs.read_bot_log_tail(bot_id).endswith("line number 39999"))

    def test_live_log_copy_truncate(self):
        bot_id, _d, _fp = self.make_bot()
        lf = logs.bot_log_path(bot_id)
        lf.write_text("x" * 500 + "\nlast line\n")
        runtime.bot_log_offsets[bot_id] = 100
        self.assertTrue(logs.enforce_bot_log_size(bot_id, max_bytes=100))
        self.assertEqual(lf.stat().st_size, 0)
        self.assertIn("last line", logs.previous_bot_log_path(bot_id).read_text())
        self.assertEqual(runtime.bot_log_offsets[bot_id], 0)
        self.assertFalse(logs.enforce_bot_log_size(bot_id, max_bytes=100))

    def test_html_log_is_escaped(self):
        out = logs.generate_html_log("<b>x</b>", [{"ts": "<t>", "msg": "a & <script>", "level": "<L>"}])
        self.assertNotIn("<script>", out)
        self.assertNotIn("<b>x</b>", out)
        self.assertIn("a &amp; &lt;script&gt;", out)

    def test_symlinked_log_is_not_followed_on_read(self):
        bot_id, _d, _fp = self.make_bot()
        secret = Path(_bootstrap.TEST_DATA_DIR) / "secret.txt"
        secret.write_text("TOP SECRET")
        self.addCleanup(secret.unlink)
        lf = logs.bot_log_path(bot_id)
        os.symlink(str(secret), str(lf))
        self.assertEqual(logs.read_bot_log_tail(bot_id), "")
        logs.prepare_bot_log_file(bot_id)  # symlink حذف می‌شود
        self.assertFalse(lf.is_symlink())
        self.assertEqual(secret.read_text(), "TOP SECRET")


# ── resources (L-24) ──
class ResourcesTests(_Base):
    def test_stale_pid_reported_as_stopped(self):
        bot_id, _d, _fp = self.make_bot(status="error", pid=4700)
        self.proc_files[(4700, "stat")] = b"x (other) S 1"
        self.proc_files[(4700, "environ")] = b"PATH=/bin\0"
        self.proc_files[(4700, "status")] = b"VmRSS:\t 2048 kB\n"
        self.assertEqual(process.get_bot_resources(bot_id)["status"], "متوقف")

    def test_verified_pid_reports_memory(self):
        bot_id, _d, _fp = self.make_bot(pid=4701)
        self.proc_files[(4701, "stat")] = b"x (python) S 1"
        self.proc_files[(4701, "environ")] = f"{process.BOT_ID_ENV}={bot_id}\0".encode()
        self.proc_files[(4701, "status")] = b"Name:\tpython\nVmRSS:\t 2048 kB\n"
        res = process.get_bot_resources(bot_id)
        self.assertEqual(res["status"], "فعال")
        self.assertAlmostEqual(res["memory"], 2.0)


# ── lifecycle: L-04 / L-05 ──
class LifecycleTests(_Base):
    def test_delete_pending_bot_cancels_its_deploy_request(self):
        bot_id, _d, _fp = self.make_bot(status="pending")
        with connection.get_db() as conn:
            conn.execute("INSERT INTO pending_requests (type, user_id, data) VALUES ('deploy', ?, ?)",
                         (OWNER, json.dumps({"bot_id": bot_id})))
            other = conn.execute("INSERT INTO pending_requests (type, user_id, data) VALUES ('deploy', ?, ?)",
                                 (OWNER, json.dumps({"bot_id": bot_id + 1000}))).lastrowid
        self.assertTrue(lifecycle.delete_bot_service(bot_id, owner_id=OWNER)["ok"])
        with connection.get_db() as conn:
            rows = {r["id"]: r["status"] for r in conn.execute(
                "SELECT id, status FROM pending_requests WHERE user_id=?", (OWNER,))}
        self.assertEqual(rows[other], "pending")
        self.assertIn("cancelled", rows.values())
        self.assertIsNone(self.row(bot_id))

    def test_restart_stopped_bot_respects_plan_limit_under_user_lock(self):
        b1, _d1, _f1 = self.make_bot(status="running", name="a")
        b2, _d2, _f2 = self.make_bot(status="stopped", name="b")
        entered = []
        real_lock = lifecycle.plan_resource_lock

        @contextmanager
        def spy(uid):
            entered.append(uid)
            with real_lock(uid):
                yield
        with mock.patch.object(lifecycle, "plan_resource_lock", spy):
            res = lifecycle.restart_bot_service(b2, owner_id=OWNER)  # پلن free: ۱ ربات
        self.assertFalse(res["ok"])
        self.assertIn(OWNER, entered)
        self.assertEqual(FakePopen.instances, [])
        lifecycle.stop_bot_service(b1, owner_id=OWNER)
        self.assertTrue(lifecycle.restart_bot_service(b2, owner_id=OWNER)["ok"])
        self.assertEqual(self.row(b2)["status"], "running")


# ── L-20 / H-12: بکاپ ──
class BackupTests(_Base):
    def setUp(self):
        super().setUp()
        # رفتار یکسان با shutil.copyfileobj؛ فقط برای محیطی که خواندن آن را مسدود می‌کند.
        for mod in (backups, project):
            p = mock.patch.object(mod, "shutil", _AttrProxy(mod.shutil, copyfileobj=_copyfileobj))
            p.start()
            self.addCleanup(p.stop)

    def test_prune_keeps_newest_code_backup(self):
        bot_id, _d, _fp = self.make_bot()
        code = backups.create_bot_backup(bot_id, "deploy", code=True)
        for _ in range(7):
            backups.create_bot_backup(bot_id, "db op", db=True)
        with connection.get_db() as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM bot_backups WHERE bot_id=?", (bot_id,))]
        self.assertIn(code["id"], ids)
        self.assertLessEqual(len(ids), 5 + 1)
        self.assertEqual(backups._latest_code_backup(bot_id), code["path"])

    def test_backup_skips_symlink_to_outside_file(self):
        secret = Path(_bootstrap.TEST_DATA_DIR) / "secret_b.txt"
        secret.write_text("TOP SECRET")
        self.addCleanup(secret.unlink)
        bot_id, bot_dir, _fp = self.make_bot(files={"main.py": "print(1)\n", "conf.py": "A=1\n"})
        (bot_dir / "conf.py").unlink()
        os.symlink(str(secret), str(bot_dir / "conf.py"))
        b = backups.create_bot_backup(bot_id, "deploy", code=True)
        with zipfile.ZipFile(Path(b["path"]) / "code.zip") as zf:
            names = zf.namelist()
            self.assertIn("files/main.py", names)
            self.assertNotIn("files/conf.py", names)

    def test_restore_replaces_symlink_instead_of_writing_through_it(self):
        secret = Path(_bootstrap.TEST_DATA_DIR) / "secret_c.txt"
        secret.write_text("TOP SECRET")
        self.addCleanup(secret.unlink)
        bot_id, bot_dir, _fp = self.make_bot(files={"main.py": "print('v1')\n"})
        b = backups.create_bot_backup(bot_id, "deploy", code=True)
        (bot_dir / "main.py").unlink()
        os.symlink(str(secret), str(bot_dir / "main.py"))
        backups.restore_code_backup(bot_id, b["path"], [])
        self.assertEqual(secret.read_text(), "TOP SECRET")
        self.assertFalse((bot_dir / "main.py").is_symlink())
        self.assertEqual((bot_dir / "main.py").read_text(), "print('v1')\n")

    def test_redeploy_restores_missing_file_from_code_backup(self):
        bot_id, bot_dir, _fp = self.make_bot(files={"main.py": "print(1)\n", "helper.py": "H=1\n"})
        backups.create_bot_backup(bot_id, "deploy", code=True)
        for _ in range(6):
            backups.create_bot_backup(bot_id, "db op", db=True)
        (bot_dir / "helper.py").unlink()
        manifest = [{"path": "main.py"}, {"path": "helper.py"}]
        self.assertEqual(lifecycle._restore_missing_manifest_files(bot_id, bot_dir, manifest), 1)
        self.assertEqual((bot_dir / "helper.py").read_text(), "H=1\n")


# ── H-29 ──
class ControlTests(_Base):
    def test_set_bot_fields_rejects_unknown_column(self):
        bot_id, _d, _fp = self.make_bot()
        with self.assertRaises(ValueError):
            control._set_bot_fields(bot_id, **{"status='x' --": 1})
        control._set_bot_fields(bot_id, status="stopped", pid=None)
        self.assertEqual(self.row(bot_id)["status"], "stopped")


# ── C-08: ایزوله‌سازی اختیاری و مجوزها ──
class SandboxTests(_Base):
    def setUp(self):
        super().setUp()
        self.env = process.os.environ
        self._saved = {k: self.env.get(k) for k in ("KODBOT_BOT_UID_BASE", "KODBOT_BOT_UID", "KODBOT_BOT_GID")}

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                self.env.pop(k, None)
            else:
                self.env[k] = v
        process._storage_hardened.clear()
        super().tearDown()

    def test_identity_not_configured(self):
        for k in self._saved:
            self.env.pop(k, None)
        self.assertIsNone(process._sandbox_identity(5))

    def test_configured_but_not_root_refuses_to_start(self):
        self.env["KODBOT_BOT_UID_BASE"] = "200000"
        bot_id, _d, fp = self.make_bot()
        with _patch_os(geteuid=lambda: 1000):
            self.assertIsNone(process.start_bot_process(bot_id, fp, "b", OWNER))
        self.assertEqual(FakePopen.instances, [])
        self.assertTrue(any("ایزوله‌سازی" in t for t in self.rec.texts(OWNER)))

    def test_invalid_config_is_rejected(self):
        self.env["KODBOT_BOT_UID"] = "0"
        with _patch_os(geteuid=lambda: 0):
            with self.assertRaises(process._SandboxConfigError):
                process._sandbox_identity(1)
        self.env["KODBOT_BOT_UID"] = "abc"
        with self.assertRaises(process._SandboxConfigError):
            process._sandbox_identity(1)

    def test_per_bot_uid_as_root(self):
        self.env.pop("KODBOT_BOT_UID", None)
        self.env["KODBOT_BOT_UID_BASE"] = "200000"
        bot_id, bot_dir, fp = self.make_bot()
        prepared = []
        with _patch_os(geteuid=lambda: 0), \
                mock.patch.object(process, "_prepare_sandbox_dir", lambda d, u, g: prepared.append((Path(d), u, g))):
            self.assertTrue(process.start_bot_process(bot_id, fp, "b", OWNER))
        kw = FakePopen.instances[-1].kw
        self.assertEqual((kw["user"], kw["group"], kw["extra_groups"]), (200000 + bot_id, 200000 + bot_id, []))
        self.assertEqual(kw["env"]["HOME"], str(bot_dir))
        self.assertEqual(prepared, [(bot_dir, 200000 + bot_id, 200000 + bot_id)])

    def test_prepare_sandbox_dir_skips_symlinks_and_hardlinks(self):
        bot_id, bot_dir, _fp = self.make_bot(files={"main.py": "x\n", "data.db": ""})
        outside = Path(_bootstrap.TEST_DATA_DIR) / "outside.txt"
        outside.write_text("o")
        self.addCleanup(outside.unlink)
        os.symlink(str(outside), str(bot_dir / "link"))
        chowned = []
        with _patch_os(chown=lambda p, u, g, follow_symlinks=True: chowned.append(
                (os.path.basename(str(p)), follow_symlinks))):
            process._prepare_sandbox_dir(bot_dir, 300001, 300001)
        names = {n for n, _f in chowned}
        self.assertIn("main.py", names)
        self.assertIn(bot_dir.name, names)
        self.assertNotIn("link", names)
        self.assertTrue(all(f is False for _n, f in chowned))
        with self.assertRaises(process._SandboxConfigError):
            process._prepare_sandbox_dir(Path(_bootstrap.TEST_DATA_DIR), 300001, 300001)

    def test_storage_permissions_hardened(self):
        process._storage_hardened.clear()
        process._harden_storage(sandboxed=True)
        mode = lambda p: stat.S_IMODE(os.lstat(p).st_mode)  # noqa: E731
        self.assertEqual(mode(paths.DATA_DIR), 0o711)
        self.assertEqual(mode(paths.LOGS_DIR), 0o700)
        self.assertEqual(mode(paths.BACKUPS_DIR), 0o700)
        self.assertEqual(mode(paths.DB_PATH), 0o600)
        self.assertEqual(mode(paths.MEDIA_DIR), 0o1733)
        os.chmod(paths.MEDIA_DIR, 0o755)
        os.chmod(paths.DATA_DIR, 0o755)


if __name__ == "__main__":
    unittest.main()
