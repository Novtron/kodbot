"""
تست‌های رگرسیون اصلاحات V5_admin: دروازه‌ی deny-by-default دامنه‌ی مدیر (C-03/H-16)، حذف/افزودن مدیر
(C-01/H-18)، تصمیم اتمی بازو استور و قفل درخواست (M-07/M-15)، تصاحب یک‌باره‌ی stateهای همگانی (M-08)،
درخواست سازمانی (M-09)، زمان‌بند هفتگی (M-36/H-24)، retry همگانی (M-39/L-18) و چند مورد low/hardening.

اجرا:  python -m unittest discover -s tests -v
"""
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap

import ast  # noqa: E402
import os  # noqa: E402
from contextlib import ExitStack  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402
from unittest import mock  # noqa: E402

try:
    from tests._fakes import BaleRecorder, cb, msg
except ImportError:
    from _fakes import BaleRecorder, cb, msg

from kodbot import app  # noqa: E402
from kodbot.access import admins  # noqa: E402
from kodbot.config import paths, settings  # noqa: E402
from kodbot.db import connection, schema, user_state, users  # noqa: E402
from kodbot.handlers import admin as admin_pkg  # noqa: E402
from kodbot.handlers.admin import bot_store, bots, communication, content, finance, requests  # noqa: E402
from kodbot.handlers.admin import users as admin_users  # noqa: E402
from kodbot.handlers.routes import admin as admin_routes  # noqa: E402
from kodbot.services import broadcast, request_locks  # noqa: E402
from kodbot.tasks import weekly  # noqa: E402

ADMIN, ATTACKER, VICTIM, MANAGER, MANAGER2 = 111, 5222, 5333, 5444, 5555
ROUTES_FILE = os.path.join(_bootstrap.ROOT, "kodbot", "handlers", "routes", "admin.py")


def _db(sql, args=()):
    with connection.get_db() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _exec(sql, args=()):
    with connection.get_db() as conn:
        cur = conn.execute(sql, args)
    return cur.lastrowid


def _q(uid, data="x"):
    return cb(uid, data)["callback_query"]


def _snapshot(skip_user=None):
    """همه‌ی ردیف‌های همه‌ی جدول‌ها (برای «هیچ چیز تغییر نکرد»)."""
    out = {}
    with connection.get_db() as conn:
        tables = [r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        for t in tables:
            rows = [tuple(r) for r in conn.execute(f"SELECT * FROM {t}").fetchall()]
            if t == "users" and skip_user is not None:
                rows = [r for r in rows if r[0] != skip_user]
            if t == "user_states" and skip_user is not None:
                rows = [r for r in rows if r[0] != skip_user]
            out[t] = sorted(rows, key=repr)
    return out


def _route_keys():
    """کلیدهای شاخه‌های route_callback / route_state (از متن منبع، مستقل از فهرست‌های دروازه)."""
    with open(ROUTES_FILE, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    eq, prefixes, states = set(), set(), set()
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or fn.name not in ("route_callback", "route_state"):
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name):
                name = node.left.id
                for comp in node.comparators:
                    vals = []
                    if isinstance(comp, ast.Constant) and isinstance(comp.value, str):
                        vals = [comp.value]
                    elif isinstance(comp, ast.Tuple):
                        vals = [e.value for e in comp.elts if isinstance(e, ast.Constant)]
                    if name == "data":
                        eq.update(vals)
                    elif name == "st":
                        states.update(vals)
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "startswith" and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "data" and node.args and isinstance(node.args[0], ast.Constant)):
                prefixes.add(node.args[0].value)
    return eq, prefixes, states


class _AdminBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(_bootstrap.TEST_DATA_DIR)
        schema.init_db()

    def setUp(self):
        for uid, name in ((ADMIN, "admin"), (ATTACKER, "attacker"), (VICTIM, "victim"),
                          (MANAGER, "mgr"), (MANAGER2, "mgr2")):
            users.upsert_user(uid, name, f"Name {uid}")
            _exec("UPDATE users SET is_active=1, is_blocked=0, points=100, plan='free', plan_expires_at=NULL "
                  "WHERE user_id=?", (uid,))
        _exec("DELETE FROM user_states")
        _exec("DELETE FROM admin_settings WHERE key='extra_admin_ids'")
        admins.sync_admin_globals()
        self.rec = BaleRecorder()
        stack = ExitStack()
        stack.enter_context(self.rec.patch())
        self.addCleanup(stack.close)

    def tearDown(self):
        _exec("DELETE FROM admin_settings WHERE key='extra_admin_ids'")
        admins.sync_admin_globals()

    def callback(self, uid, data):
        app.process_update(cb(uid, data))

    def message(self, uid, text):
        app.process_update(msg(uid, text))


# ───────────────────────── C-03 / H-16 ─────────────────────────
class AdminGateTests(_AdminBase):
    def _seed_targets(self):
        _exec("UPDATE users SET is_blocked=1, block_reason='x' WHERE user_id=?", (VICTIM,))
        tid = _exec("INSERT INTO tickets (user_id, subject, message, status, created_at) VALUES (?,?,?,?,?)",
                    (VICTIM, "s", "m", "open", datetime.now().isoformat()))
        rid = _exec("INSERT INTO pending_requests (user_id, type, data, status, created_at) VALUES (?,?,?,?,?)",
                    (VICTIM, "enterprise", "{}", "pending", datetime.now().isoformat()))
        return tid, rid

    def test_gate_lists_cover_every_branch(self):
        eq, prefixes, states = _route_keys()
        self.assertTrue(eq and prefixes and states)
        self.assertEqual(eq - admin_routes._ADMIN_CALLBACKS, set())
        self.assertEqual(set(prefixes) - set(admin_routes._ADMIN_CALLBACK_PREFIXES), set())
        self.assertEqual(states - admin_routes._ADMIN_STATES, set())

    def test_non_admin_every_admin_callback_is_denied_and_changes_nothing(self):
        tid, rid = self._seed_targets()
        before = _snapshot()
        datas = sorted(admin_routes._ADMIN_CALLBACKS) + [
            p + (f"{VICTIM}:malicious_code" if p in ("block_confirm:",) else
                 f"{VICTIM}:enterprise" if p == "set_user_plan:" else
                 "special" if p == "create_discount:" else
                 "basic:monthly" if p == "edit_price:" else
                 "basic:0" if p == "plan_subscribers:" else
                 "basic" if p == "change_plan_price:" else
                 str(tid) if "ticket" in p else str(rid) if ("request" in p or "enterprise" in p) else str(VICTIM))
            for p in admin_routes._ADMIN_CALLBACK_PREFIXES]
        for data in datas:
            with self.subTest(data=data):
                n = len(self.rec.calls)
                self.callback(ATTACKER, data)
                new = self.rec.calls[n:]
                answers = [p for m, p in new if m == "answerCallbackQuery"]
                self.assertTrue(any("دسترسی ندارید" in (p.get("text") or "") for p in answers), data)
                self.assertFalse([p for m, p in new if m in ("sendMessage", "editMessageText", "sendDocument")
                                  and p.get("chat_id") != ATTACKER], data)
                self.assertFalse([p for m, p in new if m in ("editMessageText", "sendDocument")], data)
        self.assertEqual(_snapshot(), before)
        self.assertEqual(user_state.get_state(ATTACKER)["state"], None)

    def test_non_admin_with_any_admin_state_is_denied_and_changes_nothing(self):
        self._seed_targets()
        for st in sorted(admin_routes._ADMIN_STATES):
            with self.subTest(state=st):
                user_state.set_state(ATTACKER, st, {"target_id": VICTIM, "req_id": 1, "ticket_id": 1,
                                                    "user_id": VICTIM, "value": 50, "bot_id": 1,
                                                    "plan_key": "basic", "duration": "monthly",
                                                    "title": "t", "prize": "p", "desc": "d"})
                before = _snapshot(skip_user=ATTACKER)
                n = len(self.rec.calls)
                with mock.patch.object(admin_routes, "finish_reject_update") as fin_u, \
                        mock.patch.object(admin_routes, "finish_reject_lib") as fin_l, \
                        mock.patch.object(admin_routes, "finish_reject_deploy") as fin_d:
                    self.message(ATTACKER, "50")
                self.assertFalse(fin_u.called or fin_l.called or fin_d.called)
                self.assertEqual(_snapshot(skip_user=ATTACKER), before)
                self.assertIsNone(user_state.get_state(ATTACKER)["state"])
                self.assertFalse([p for m, p in self.rec.calls[n:] if m == "sendMessage" and p.get("chat_id") != ATTACKER])

    def test_admin_still_can_unblock_and_close_ticket(self):
        tid, _ = self._seed_targets()
        self.callback(ADMIN, f"admin_unblock_user:{VICTIM}")
        self.assertEqual(users.get_user(VICTIM)["is_blocked"], 0)
        self.assertTrue(any("رفع مسدودی" in t for t in self.rec.texts(VICTIM)))
        self.callback(ADMIN, f"admin_close_ticket:{tid}")
        self.assertEqual(_db("SELECT status FROM tickets WHERE id=?", (tid,))[0]["status"], "closed")

    def test_weekly_stats_only_for_admin(self):
        self.callback(ATTACKER, "weekly_stats")
        self.assertFalse(any("آمار هفتگی" in t for t in self.rec.texts()))
        self.callback(ADMIN, "weekly_stats")
        self.assertTrue(any("آمار هفتگی" in t for t in self.rec.texts(ADMIN)))

    def test_malformed_admin_callback_is_rejected(self):
        self.callback(ADMIN, "admin_unblock_user:abc")
        self.assertTrue(any("نامعتبر" in t for t in self.rec.texts(ADMIN)))


# ───────────────────────── C-01 / H-18 ─────────────────────────
class ManagerTests(_AdminBase):
    def _add(self, actor, target):
        self.callback(actor, "admin_add_manager")
        self.message(actor, str(target))

    def _remove(self, actor, target):
        self.callback(actor, "admin_remove_manager")
        self.message(actor, str(target))

    def test_removed_manager_loses_access_immediately_and_is_not_readded(self):
        self._add(ADMIN, MANAGER)
        self.assertTrue(admins.is_admin(MANAGER))
        self._remove(ADMIN, MANAGER)
        self.assertFalse(admins.is_admin(MANAGER))
        self.assertNotIn(MANAGER, settings.ADMIN_IDS)
        n = len(self.rec.calls)
        self.callback(MANAGER, "admin_panel")
        self.assertTrue(any("دسترسی ندارید" in (p.get("text") or "")
                            for m, p in self.rec.calls[n:] if m == "answerCallbackQuery"))
        self._add(ADMIN, MANAGER2)
        self.assertEqual(admins.get_extra_admin_ids(), [MANAGER2])
        self.assertFalse(admins.is_admin(MANAGER))

    def test_base_admin_cannot_be_removed(self):
        self._remove(ADMIN, ADMIN)
        self.assertTrue(admins.is_admin(ADMIN))

    def test_extra_admin_cannot_add_or_remove_managers(self):
        admins.add_extra_admin(MANAGER, actor_id=ADMIN)
        admins.add_extra_admin(MANAGER2, actor_id=ADMIN)
        self.callback(MANAGER, "admin_add_manager")
        self.assertNotEqual(user_state.get_state(MANAGER)["state"], "admin_add_manager")
        user_state.set_state(MANAGER, "admin_remove_manager")
        self.message(MANAGER, str(MANAGER2))
        self.assertTrue(admins.is_admin(MANAGER2))
        self.callback(MANAGER, f"admin_make_manager_ok:{VICTIM}")
        self.assertFalse(admins.is_admin(VICTIM))

    def test_make_manager_requires_confirmation(self):
        self.callback(ADMIN, f"admin_make_manager:{VICTIM}")
        self.assertFalse(admins.is_admin(VICTIM))
        self.callback(ADMIN, f"admin_make_manager_ok:{VICTIM}")
        self.assertTrue(admins.is_admin(VICTIM))

    def test_invalid_manager_id_keeps_state(self):
        self.callback(ADMIN, "admin_add_manager")
        self.message(ADMIN, "abc")
        self.assertEqual(user_state.get_state(ADMIN)["state"], "admin_add_manager")


# ───────────────────────── M-07 / M-15 ─────────────────────────
class BotStoreAndLockTests(_AdminBase):
    def _submission(self):
        return _exec(
            "INSERT INTO bot_store_submissions (user_id, bot_id, bot_name, display_name, promo_text, description, status,"
            " created_at) VALUES (?,?,?,?,?,?,?,?)",
            (VICTIM, 1, "my_bot", "My_Bot", "promo *x", "desc", "pending", datetime.now().isoformat()))

    def test_approve_then_reject_only_first_decision_counts(self):
        sid = self._submission()
        with mock.patch.object(bot_store, "start_broadcast") as bc:
            bot_store.handle_botstore_approve(_q(ADMIN), sid)
            bot_store.handle_botstore_reject(_q(ADMIN), sid)
            bot_store.handle_botstore_approve(_q(ADMIN), sid)
        self.assertEqual(_db("SELECT status FROM bot_store_submissions WHERE id=?", (sid,))[0]["status"], "approved")
        self.assertEqual(len(_db("SELECT * FROM featured_bots WHERE submission_id=?", (sid,))), 1)
        self.assertEqual(bc.call_count, 1)
        self.assertEqual(_db("SELECT decision FROM admin_request_locks WHERE scope='botstore' AND ref_id=?",
                             (sid,))[0]["decision"], "approved")

    def test_stale_lock_does_not_block_pending_submission(self):
        sid = self._submission()
        request_locks._mark_locked("botstore", sid, "rejected", ADMIN)
        bot_store.handle_botstore_reject(_q(ADMIN), sid)
        self.assertEqual(_db("SELECT status FROM bot_store_submissions WHERE id=?", (sid,))[0]["status"], "rejected")

    def test_mark_locked_is_first_wins_and_never_overwritten(self):
        self.assertTrue(request_locks._mark_locked("test", 77, "approved", ADMIN))
        self.assertFalse(request_locks._mark_locked("test", 77, "rejected", MANAGER))
        row = _db("SELECT * FROM admin_request_locks WHERE scope='test' AND ref_id=77")[0]
        self.assertEqual((row["decision"], row["handled_by"]), ("approved", ADMIN))


# ───────────────────────── M-08 / L-40 / L-07 ─────────────────────────
class OneShotStateTests(_AdminBase):
    def test_broadcast_state_is_consumed_once(self):
        user_state.set_state(ADMIN, "broadcast_waiting_msg")
        with mock.patch.object(communication, "start_broadcast") as bc:
            self.message(ADMIN, "hello all")
            self.message(ADMIN, "hello all")
        self.assertEqual(bc.call_count, 1)
        self.assertIsNone(user_state.get_state(ADMIN)["state"])

    def test_unsupported_broadcast_message_keeps_state(self):
        user_state.set_state(ADMIN, "broadcast_waiting_msg")
        upd = msg(ADMIN, "")
        upd["message"].pop("text")
        upd["message"]["location"] = {"latitude": 1, "longitude": 2}
        with mock.patch.object(communication, "start_broadcast") as bc:
            app.process_update(upd)
        self.assertFalse(bc.called)
        self.assertEqual(user_state.get_state(ADMIN)["state"], "broadcast_waiting_msg")

    def test_promote_bot_once(self):
        _exec("DELETE FROM featured_bots")
        bid = _exec("INSERT INTO deployed_bots (user_id, bot_name, status) VALUES (?,?,?)", (VICTIM, "pb", "running"))
        user_state.set_state(ADMIN, "admin_promote_bot", {"bot_id": bid})
        with mock.patch.object(bots, "start_broadcast") as bc:
            self.message(ADMIN, "great bot")
            self.message(ADMIN, "great bot")
        self.assertEqual(bc.call_count, 1)
        self.assertEqual(len(_db("SELECT * FROM featured_bots WHERE bot_id=?", (bid,))), 1)

    def test_news_broadcast_once_and_empty_input_rejected(self):
        user_state.set_state(ADMIN, "admin_broadcast_news")
        with mock.patch.object(content, "start_broadcast") as bc:
            self.message(ADMIN, "   ")
            self.assertEqual(user_state.get_state(ADMIN)["state"], "admin_broadcast_news")
            self.message(ADMIN, "news!")
            self.message(ADMIN, "news!")
        self.assertEqual(bc.call_count, 1)

    def test_edit_about_empty_input_keeps_content(self):
        from kodbot.db.settings_store import get_setting, set_setting
        set_setting("about_us_content", "OLD")
        user_state.set_state(ADMIN, "admin_edit_about")
        upd = msg(ADMIN, "")
        upd["message"].pop("text")
        upd["message"]["sticker"] = {"file_id": "S"}
        app.process_update(upd)
        self.assertEqual(get_setting("about_us_content"), "OLD")

    def test_reject_reason_is_finished_once(self):
        user_state.set_state(ADMIN, "reject_update_reason", {"req_id": 1})
        with mock.patch.object(admin_routes, "finish_reject_update") as fin:
            self.message(ADMIN, "bad code")
            self.message(ADMIN, "bad code")
        self.assertEqual(fin.call_count, 1)
        self.assertEqual(fin.call_args[0][2], "bad code")


# ───────────────────────── M-09 ─────────────────────────
class EnterpriseRequestTests(_AdminBase):
    def _req(self, rtype="enterprise"):
        return _exec("INSERT INTO pending_requests (user_id, type, data, status, created_at) VALUES (?,?,?,?,?)",
                     (VICTIM, rtype, "{}", "pending", datetime.now().isoformat()))

    def test_approve_once_sets_no_expiry(self):
        _exec("UPDATE users SET plan='basic', plan_expires_at=? WHERE user_id=?",
              ((datetime.now() - timedelta(days=3)).isoformat(), VICTIM))
        rid = self._req()
        requests.handle_admin_approve_enterprise(_q(ADMIN), rid)
        requests.handle_admin_reject_enterprise(_q(ADMIN), rid)
        u = users.get_user(VICTIM)
        self.assertEqual((u["plan"], u["plan_expires_at"]), ("enterprise", None))
        self.assertEqual(_db("SELECT status FROM pending_requests WHERE id=?", (rid,))[0]["status"], "approved")
        self.assertEqual(sum("سازمانی" in t for t in self.rec.texts(VICTIM)), 1)

    def test_other_request_type_is_untouched(self):
        rid = self._req("deploy")
        requests.handle_admin_approve_enterprise(_q(ADMIN), rid)
        requests.handle_admin_reject_enterprise(_q(ADMIN), rid)
        self.assertEqual(_db("SELECT status FROM pending_requests WHERE id=?", (rid,))[0]["status"], "pending")
        self.assertEqual(users.get_user(VICTIM)["plan"], "free")

    def test_manual_plan_change_clears_expiry(self):
        _exec("UPDATE users SET plan='basic', plan_expires_at=? WHERE user_id=?",
              ((datetime.now() - timedelta(days=3)).isoformat(), VICTIM))
        admin_users.handle_set_user_plan(_q(ADMIN), VICTIM, "professional")
        u = users.get_user(VICTIM)
        self.assertEqual((u["plan"], u["plan_expires_at"]), ("professional", None))


# ───────────────────────── M-36 / H-24 ─────────────────────────
class WeeklySchedulerTests(_AdminBase):
    def setUp(self):
        super().setUp()
        _exec("DELETE FROM admin_settings WHERE key=?", (weekly.LAST_RUN_KEY,))

    def _due(self):
        d = datetime(2026, 12, 5, weekly.RUN_HOUR, 17)
        self.assertEqual(d.weekday(), weekly.RUN_WEEKDAY)
        return d

    def test_failure_of_one_job_does_not_stop_the_other(self):
        with mock.patch.object(weekly, "handle_weekly_stats_send", side_effect=RuntimeError("db locked")), \
                mock.patch.object(weekly, "announce_weekly_winners") as winners:
            self.assertTrue(weekly.run_weekly_jobs_if_due(self._due()))
        self.assertEqual(winners.call_count, 1)

    def test_runs_once_per_week_even_after_restart(self):
        with mock.patch.object(weekly, "handle_weekly_stats_send") as stats, \
                mock.patch.object(weekly, "announce_weekly_winners") as winners:
            self.assertTrue(weekly.run_weekly_jobs_if_due(self._due()))
            self.assertFalse(weekly.run_weekly_jobs_if_due(self._due() + timedelta(minutes=5)))
            self.assertFalse(weekly.run_weekly_jobs_if_due(self._due() + timedelta(days=1)))
        self.assertEqual((stats.call_count, winners.call_count), (1, 1))

    def test_announce_winners_without_admins_does_not_crash(self):
        from kodbot.services import reports
        with mock.patch.object(reports, "get_admin_ids", return_value=[]):
            reports.announce_weekly_winners()


# ───────────────────────── M-39 / L-18 ─────────────────────────
class BroadcastTests(_AdminBase):
    def _deliver(self, results):
        calls = []

        def fake(uid, text, parse_mode, media):
            calls.append(parse_mode)
            return results[min(len(calls) - 1, len(results) - 1)]
        with mock.patch.object(broadcast, "_send_one", fake), mock.patch.object(broadcast.time, "sleep") as sl:
            ok = broadcast._deliver(VICTIM, "*t*", "Markdown", None, retries=3)
        return ok, calls, sl

    def test_permanent_error_is_not_retried(self):
        ok, calls, _ = self._deliver([{"ok": False, "error_code": 403}])
        self.assertFalse(ok)
        self.assertEqual(len(calls), 1)

    def test_rate_limit_respects_retry_after(self):
        ok, calls, sl = self._deliver([{"ok": False, "error_code": 429, "parameters": {"retry_after": 2}}, {"ok": True}])
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        sl.assert_any_call(2)

    def test_markdown_rejection_falls_back_to_plain_once(self):
        ok, calls, _ = self._deliver([{"ok": False, "error_code": 400}, {"ok": True}])
        self.assertTrue(ok)
        self.assertEqual(calls, ["Markdown", None])

    def test_transient_errors_bounded_by_retries(self):
        ok, calls, _ = self._deliver([{"ok": False, "network_error": True}])
        self.assertFalse(ok)
        self.assertEqual(len(calls), 4)

    def test_send_broadcast_skips_blocked_users(self):
        _exec("UPDATE users SET is_blocked=1 WHERE user_id=?", (VICTIM,))
        sent = []
        with mock.patch.object(broadcast, "_deliver", lambda uid, *a: sent.append(uid) or True), \
                mock.patch.object(broadcast.time, "sleep"):
            broadcast.send_broadcast("hi")
        self.assertIn(ADMIN, sent)
        self.assertNotIn(VICTIM, sent)


# ───────────────────────── low / hardening ─────────────────────────
class LowAndHardeningTests(_AdminBase):
    def test_parse_int_input(self):
        p = admin_pkg.parse_int_input
        self.assertIsNone(p("²"))
        self.assertEqual(p("۱۲"), 12)
        self.assertEqual(p("1,000"), 1000)
        self.assertIsNone(p("500", 1, 100))
        self.assertIsNone(p("0", 1, 100))
        self.assertIsNone(p("-5"))
        self.assertIsNone(p(None))

    def test_discount_percent_bounds(self):
        user_state.set_state(ADMIN, "create_discount_special")
        self.message(ADMIN, "500")
        self.assertEqual(user_state.get_state(ADMIN)["state"], "create_discount_special")
        self.assertEqual(_db("SELECT COUNT(*) AS c FROM discount_codes WHERE value=500")[0]["c"], 0)
        self.message(ADMIN, "20")
        self.assertIsNone(user_state.get_state(ADMIN)["state"])

    def test_hourly_discount_reaches_second_step(self):
        user_state.set_state(ADMIN, "create_discount_hourly")
        self.message(ADMIN, "15")
        self.assertEqual(user_state.get_state(ADMIN)["state"], "create_discount_hourly_hours")
        self.message(ADMIN, "99999999")
        self.assertEqual(user_state.get_state(ADMIN)["state"], "create_discount_hourly_hours")
        self.message(ADMIN, "24")
        self.assertIsNone(user_state.get_state(ADMIN)["state"])

    def test_revenue_month_starts_at_midnight(self):
        _exec("DELETE FROM payments")
        start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        _exec("INSERT INTO payments (user_id, amount, plan, status, created_at) VALUES (?,?,?,?,?)",
              (VICTIM, 777, "basic", "paid", (start + timedelta(seconds=1)).isoformat()))
        finance.handle_revenue_panel(_q(ADMIN))
        self.assertTrue(any("درآمد این ماه: *777*" in t for t in self.rec.texts(ADMIN)))

    def test_pending_requests_pagination_and_real_count(self):
        _exec("DELETE FROM pending_requests")
        for _ in range(25):
            _exec("INSERT INTO pending_requests (user_id, type, data, status, created_at) VALUES (?,?,?,?,?)",
                  (VICTIM, "enterprise", "{}", "pending", datetime.now().isoformat()))
        requests.handle_pending_requests(_q(ADMIN))
        payload = self.rec.payloads("editMessageText")[-1]
        self.assertIn("(25 درخواست)", payload["text"])
        self.assertIn("pending_requests:1", str(payload.get("reply_markup")))

    def test_reply_to_missing_ticket_sets_no_state(self):
        self.callback(ADMIN, "admin_reply_ticket:987654")
        self.assertIsNone(user_state.get_state(ADMIN)["state"])

    def test_search_user_empty_and_not_found_keep_state(self):
        user_state.set_state(ADMIN, "admin_search_user")
        upd = msg(ADMIN, "")
        upd["message"].pop("text")
        upd["message"]["sticker"] = {"file_id": "S"}
        app.process_update(upd)
        self.assertEqual(user_state.get_state(ADMIN)["state"], "admin_search_user")
        self.message(ADMIN, "no_such_user_xyz")
        self.assertEqual(user_state.get_state(ADMIN)["state"], "admin_search_user")
        self.message(ADMIN, str(VICTIM))
        self.assertIsNone(user_state.get_state(ADMIN)["state"])

    def test_payment_token_masked_and_base_admin_only(self):
        from kodbot.db.settings_store import get_setting, set_setting
        set_setting("payment_token", "SECRET-TOKEN-1234567890-ABCD")
        finance.handle_payment_token_panel(_q(ADMIN))
        text = self.rec.payloads("editMessageText")[-1]["text"]
        self.assertNotIn("SECRET-TOKEN", text)
        self.assertIn("ABCD", text)
        admins.add_extra_admin(MANAGER, actor_id=ADMIN)
        user_state.set_state(MANAGER, "change_payment_token")
        self.message(MANAGER, "EVIL-TOKEN-0000000000")
        self.assertEqual(get_setting("payment_token"), "SECRET-TOKEN-1234567890-ABCD")
        user_state.set_state(ADMIN, "change_payment_token")
        self.message(ADMIN, "NEW-TOKEN-0000000000-WXYZ")
        self.assertEqual(get_setting("payment_token"), "NEW-TOKEN-0000000000-WXYZ")
        self.assertIn("deleteMessage", self.rec.methods())
        set_setting("payment_token", "")

    def test_block_malicious_stops_running_bots_and_admin_cannot_be_blocked(self):
        _exec("DELETE FROM deployed_bots WHERE user_id=?", (VICTIM,))
        bid = _exec("INSERT INTO deployed_bots (user_id, bot_name, status) VALUES (?,?,?)", (VICTIM, "b", "running"))
        stopped = []
        with mock.patch.object(admin_users, "stop_bot_service", lambda b: stopped.append(b) or {"ok": True}), \
                mock.patch.object(admin_users, "_run_async", lambda fn, *a, **k: fn(*a, **k)):
            self.callback(ADMIN, f"block_confirm:{VICTIM}:malicious_code")
            self.callback(ADMIN, f"block_confirm:{ADMIN}:temp_block")
            self.callback(ADMIN, f"block_confirm:{MANAGER}:not_a_reason")
        self.assertEqual(users.get_user(VICTIM)["is_blocked"], 1)
        self.assertEqual(stopped, [bid])
        self.assertEqual(users.get_user(ADMIN)["is_blocked"], 0)
        self.assertEqual(users.get_user(MANAGER)["is_blocked"], 0)

    def test_channel_add_validates_and_requires_bot_access(self):
        from kodbot.access import membership
        membership.set_required_channels(["@main_channel"])
        user_state.set_state(ADMIN, "admin_add_channel")
        self.message(ADMIN, "bad name!")
        self.assertEqual(membership.get_required_channels(), ["@main_channel"])
        self.rec.responses["getChat"] = {"ok": False, "error_code": 400, "description": "chat not found"}
        self.message(ADMIN, "@ghost_channel")
        self.assertEqual(membership.get_required_channels(), ["@main_channel"])
        self.rec.responses.pop("getChat")
        self.message(ADMIN, "@second_channel")
        self.assertEqual(membership.get_required_channels(), ["@main_channel", "@second_channel"])
        user_state.set_state(ADMIN, "admin_remove_channel")
        self.message(ADMIN, "@nope_channel")
        self.assertEqual(user_state.get_state(ADMIN)["state"], "admin_remove_channel")
        self.message(ADMIN, "@SECOND_channel")
        self.assertEqual(membership.get_required_channels(), ["@main_channel"])

    def test_edit_price_rejects_unpurchasable(self):
        from kodbot.config.plans import PLANS
        user_state.set_state(ADMIN, "admin_edit_price", {"plan_key": "free", "duration": "monthly"})
        self.message(ADMIN, "1000")
        self.assertIsNone(user_state.get_state(ADMIN)["state"])
        self.assertTrue(all(s["price"] != 1000 for s in PLANS["free"]["subscriptions"].values()))


if __name__ == "__main__":
    unittest.main()
