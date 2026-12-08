"""
تست‌های رگرسیون اصلاحات V7_community: دانلود امن کد چالش، اقتصاد امتیاز و قرعه‌کشی، دعوت،
تیکت/بازو استور، پروفایل (پلن مؤثر)، escape متن کاربر و محدودیت درخواست‌های ایموجی.

اجرا:  python -m unittest tests.test_fix_v7 -v
"""
try:
    from tests import _bootstrap
except ImportError:
    import _bootstrap

import json  # noqa: E402
import sqlite3  # noqa: E402
import threading  # noqa: E402
import unittest  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest import mock  # noqa: E402

try:
    from tests._fakes import BaleRecorder, FakeResponse, callback_datas, cb, doc_msg, msg
except ImportError:
    from _fakes import BaleRecorder, FakeResponse, callback_datas, cb, doc_msg, msg

from kodbot import app  # noqa: E402
from kodbot.bale import client as bale_client  # noqa: E402
from kodbot.bale.client import BaleDownloadError  # noqa: E402
from kodbot.config import paths, settings  # noqa: E402
from kodbot.config.plans import PLANS  # noqa: E402
from kodbot.db import connection, schema, user_state, users  # noqa: E402
from kodbot.handlers import fun  # noqa: E402
from kodbot.handlers.community import challenges  # noqa: E402
from kodbot.handlers.routes import community as community_routes  # noqa: E402
from kodbot.services import emoji, invites, lottery, points  # noqa: E402

ADMIN = 111


def _db(sql, params=()):
    with connection.get_db() as conn:
        cur = conn.execute(sql, params)
        if sql.lstrip().upper().startswith("SELECT"):
            return [dict(r) for r in cur.fetchall()]
        return cur.lastrowid


def _make_user(uid, name="Test User", points_=0, **cols):
    users.upsert_user(uid, f"u{uid}", name)
    _db("UPDATE users SET points=?, invited_by=NULL, invite_count=0, is_blocked=0 WHERE user_id=?", (points_, uid))
    for k, v in cols.items():
        _db(f"UPDATE users SET {k}=? WHERE user_id=?", (v, uid))


def _points(uid):
    return _db("SELECT points FROM users WHERE user_id=?", (uid,))[0]["points"]


def _new_lottery(min_points=0, status="active", max_winners=1, title="L_1"):
    return _db(
        "INSERT INTO lotteries (title, prize, min_points, max_winners, status, created_at) VALUES (?,?,?,?,?,?)",
        (title, "prize", min_points, max_winners, status, datetime.now().isoformat()))


def _entries(lottery_id, uid=None):
    if uid is None:
        return _db("SELECT * FROM lottery_entries WHERE lottery_id=?", (lottery_id,))
    return _db("SELECT * FROM lottery_entries WHERE lottery_id=? AND user_id=?", (lottery_id, uid))


def _new_challenge(deadline=None, status="active"):
    return _db(
        "INSERT INTO code_challenges (title, description, deadline, status, created_by, created_at) VALUES (?,?,?,?,?,?)",
        ("Ch", "desc", deadline, status, ADMIN, datetime.now().isoformat()))


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert paths.DB_PATH.startswith(_bootstrap.TEST_DATA_DIR)
        schema.init_db()

    def setUp(self):
        self._saved = {k: getattr(settings, k) for k in ("REQUIRED_INVITES", "INVITE_BASE")}

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(settings, k, v)


# ── C-05: امتیاز منفی / گزینه‌های مجاز / حداقل امتیاز / اتمی بودن ──
class PointsAndLotterySpendTests(_Base):
    def test_points_helpers_reject_non_positive_amounts(self):
        _make_user(7001, points_=10)
        self.assertFalse(points.spend_points(7001, -1000))
        self.assertFalse(points.spend_points(7001, 0))
        self.assertFalse(points.add_points(7001, -5))
        self.assertFalse(points.spend_points(7001, True))
        self.assertEqual(_points(7001), 10)
        # مسیر مجاز همچنان کار می‌کند
        self.assertTrue(points.spend_points(7001, 4))
        self.assertTrue(points.add_points(7001, 2))
        self.assertEqual(_points(7001), 8)
        self.assertFalse(points.spend_points(7001, 9))
        self.assertEqual(_points(7001), 8)

    def test_negative_spend_lottery_callback_does_not_mint_points(self):
        _make_user(7002, points_=10)
        lid = _new_lottery()
        rec = BaleRecorder()
        with rec.patch(), self.assertLogs("KodBot", level="WARNING"):
            app.process_update(cb(7002, f"spend_lottery:{lid}:-1000000"))
        self.assertEqual(_points(7002), 10)
        self.assertEqual(_entries(lid, 7002), [])
        self.assertIn(community_routes.INVALID_CALLBACK_TEXT, rec.texts(7002))

    def test_amount_outside_allowed_options_rejected(self):
        _make_user(7003, points_=100)
        lid = _new_lottery()
        rec = BaleRecorder()
        with rec.patch():
            app.process_update(cb(7003, f"spend_lottery:{lid}:7"))
        self.assertEqual(_points(7003), 100)
        self.assertEqual(_entries(lid, 7003), [])
        self.assertEqual(challenges.spend_points_on_lottery(7003, lid, -5)[0], "bad_amount")

    def test_min_points_and_inactive_lottery_enforced(self):
        _make_user(7004, points_=5)
        lid = _new_lottery(min_points=100)
        self.assertEqual(challenges.spend_points_on_lottery(7004, lid, 5)[0], "min_points")
        drawn = _new_lottery(status="drawn")
        self.assertEqual(challenges.spend_points_on_lottery(7004, drawn, 5)[0], "not_found")
        self.assertEqual(_points(7004), 5)
        self.assertEqual(_entries(lid, 7004) + _entries(drawn, 7004), [])

    def test_legit_spend_deducts_and_adds_entries(self):
        _make_user(7005, points_=30)
        lid = _new_lottery(min_points=10)
        rec = BaleRecorder()
        with rec.patch():
            app.process_update(cb(7005, f"spend_lottery:{lid}:25"))
        self.assertEqual(_points(7005), 5)
        self.assertEqual(len(_entries(lid, 7005)), 25)
        # ۵ امتیاز باقی‌مانده کمتر از min_points=10 است؛ در قرعه‌کشی بدون حداقل، کمبود موجودی گزارش می‌شود.
        self.assertEqual(challenges.spend_points_on_lottery(7005, lid, 10)[0], "min_points")
        self.assertEqual(challenges.spend_points_on_lottery(7005, _new_lottery(), 10)[0], "insufficient")
        self.assertEqual(_points(7005), 5)

    def test_spend_rolls_back_when_entry_insert_fails(self):
        _make_user(7006, points_=20)
        lid = _new_lottery()
        _db("CREATE TRIGGER v7_fail BEFORE INSERT ON lottery_entries WHEN NEW.user_id=7006 "
            "BEGIN SELECT RAISE(ABORT, 'boom'); END;")
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                challenges.spend_points_on_lottery(7006, lid, 10)
        finally:
            _db("DROP TRIGGER IF EXISTS v7_fail")
        self.assertEqual(_points(7006), 20)
        self.assertEqual(_entries(lid, 7006), [])


# ── M-27: قرعه‌کشی دوباره انجام نمی‌شود ──
class LotteryDrawTests(_Base):
    def test_draw_twice_awards_once_and_records_winners(self):
        _make_user(7010, name="win_ner*")
        lid = _new_lottery()
        _db("INSERT INTO lottery_entries (lottery_id, user_id, entered_at) VALUES (?,?,?)", (lid, 7010, "x"))
        rec = BaleRecorder()
        with rec.patch():
            self.assertEqual(lottery.draw_lottery(lid, ADMIN), "drawn")
            self.assertEqual(lottery.draw_lottery(lid, ADMIN), "already_drawn")
        self.assertEqual(_points(7010), lottery.WINNER_POINTS)
        row = _db("SELECT status, winners, drawn_at FROM lotteries WHERE id=?", (lid,))[0]
        self.assertEqual(row["status"], "drawn")
        self.assertEqual(json.loads(row["winners"]), [7010])
        self.assertTrue(row["drawn_at"])
        self.assertTrue(any("win\\_ner\\*" in t for t in rec.texts(ADMIN)))

    def test_concurrent_draws_award_once(self):
        _make_user(7011)
        lid = _new_lottery()
        _db("INSERT INTO lottery_entries (lottery_id, user_id, entered_at) VALUES (?,?,?)", (lid, 7011, "x"))
        results = []
        rec = BaleRecorder()
        with rec.patch():
            threads = [threading.Thread(target=lambda: results.append(lottery.draw_lottery(lid, ADMIN)))
                       for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(sorted(results).count("drawn"), 1)
        self.assertEqual(_points(7011), lottery.WINNER_POINTS)

    def test_no_entries_keeps_lottery_active(self):
        lid = _new_lottery()
        with BaleRecorder().patch():
            self.assertEqual(lottery.draw_lottery(lid, ADMIN), "no_entries")
            self.assertEqual(lottery.draw_lottery(987654, ADMIN), "not_found")
        self.assertEqual(_db("SELECT status FROM lotteries WHERE id=?", (lid,))[0]["status"], "active")


# ── M-22 / H-53: دعوت فقط برای کاربر جدید و دعوت‌کننده‌ی موجود ──
class InviteTests(_Base):
    def test_existing_user_cannot_be_counted_as_invite(self):
        _make_user(7020)
        _make_user(7021, joined_at=(datetime.now() - timedelta(days=30)).isoformat())
        with BaleRecorder().patch():
            app.process_update(msg(7021, "/start 7020"))
        self.assertEqual(_db("SELECT invite_count FROM users WHERE user_id=7020")[0]["invite_count"], 0)
        self.assertIsNone(_db("SELECT invited_by FROM users WHERE user_id=7021")[0]["invited_by"])
        self.assertEqual(_points(7020), 0)

    def test_new_user_invite_is_counted_once(self):
        _make_user(7022)
        _db("DELETE FROM users WHERE user_id=7023")
        with BaleRecorder().patch():
            app.process_update(msg(7023, "/start 7022"))
            app.process_update(msg(7023, "/start 7022"))
        self.assertEqual(_db("SELECT invite_count FROM users WHERE user_id=7022")[0]["invite_count"], 1)
        self.assertEqual(_db("SELECT invited_by FROM users WHERE user_id=7023")[0]["invited_by"], 7022)
        self.assertEqual(_points(7022), invites.INVITE_POINTS)
        self.assertFalse(invites.process_invite(7023, 7022))

    def test_explicit_is_new_user_flag(self):
        from kodbot.handlers.start import handle_start
        _make_user(7024)
        _make_user(7025)
        m = msg(7025, "/start 7024")["message"]
        with BaleRecorder().patch():
            handle_start(m, "7024", is_new_user=False)
            self.assertIsNone(_db("SELECT invited_by FROM users WHERE user_id=7025")[0]["invited_by"])
            handle_start(m, "7024", is_new_user=True)
        self.assertEqual(_db("SELECT invited_by FROM users WHERE user_id=7025")[0]["invited_by"], 7024)

    def test_missing_or_blocked_inviter_and_bad_payloads(self):
        _make_user(7026)
        _make_user(7027, is_blocked=1)
        self.assertFalse(invites.process_invite(7026, 99999999))
        self.assertFalse(invites.process_invite(7026, 7027))
        self.assertFalse(invites.process_invite(7026, 10 ** 30))
        self.assertIsNone(_db("SELECT invited_by FROM users WHERE user_id=7026")[0]["invited_by"])
        from kodbot.handlers.start import handle_start
        with BaleRecorder().patch():
            handle_start(msg(7026, "/start ²")["message"], "²", is_new_user=True)  # نباید خطا دهد

    def test_inviter_activation_message_sent_after_commit(self):
        settings.REQUIRED_INVITES = 1
        _make_user(7028, is_active=0, channel_joined=1)
        _make_user(7029)
        rec = BaleRecorder()
        with rec.patch():
            self.assertTrue(invites.process_invite(7029, 7028))
        self.assertEqual(_db("SELECT is_active FROM users WHERE user_id=7028")[0]["is_active"], 1)
        self.assertTrue(rec.texts(7028))


# ── C-04 / M-45: دانلود کد چالش ──
def _as(update, full_name):
    """روتر full_name را از first/last_name پیام به‌روزرسانی می‌کند؛ نام دلخواه تست را در خود پیام بگذار."""
    update["message"]["from"].update(first_name=full_name, last_name="")
    return update


class ChallengeSubmissionTests(_Base):
    def setUp(self):
        super().setUp()
        _make_user(7040, name="sub_mitter")

    def test_download_error_never_leaks_token(self):
        cid = _new_challenge()
        boom = bale_client.requests.ConnectionError(
            "Max retries exceeded with url: /file/botTEST_TOKEN/documents/file_1.py")
        rec = BaleRecorder(responses={"getFile": {"ok": True, "result": {"file_path": "documents/file_1.py", "file_size": 10}}})
        with rec.patch():
            app.process_update(cb(7040, f"submit_challenge:{cid}"))
            self.assertEqual(user_state.get_state(7040)["state"], "submit_challenge")
            with mock.patch.object(bale_client.requests, "get", side_effect=boom):
                app.process_update(doc_msg(7040, file_name="sol.py"))
        texts = rec.texts(7040)
        self.assertFalse(any("TEST_TOKEN" in t or "tapi.bale.ai" in t for t in texts), texts)
        self.assertTrue(any(t.startswith("❌") for t in texts))
        self.assertIsNone(user_state.get_state(7040)["state"])
        self.assertEqual(_db("SELECT * FROM challenge_submissions WHERE user_id=7040 AND challenge_id=?", (cid,)), [])

    def test_success_uses_generated_name_in_private_dir(self):
        cid = _new_challenge(deadline=(datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d"))
        calls = []

        def fake_download(file_id, dest, max_bytes, timeout=120.0, **kw):
            calls.append((file_id, Path(dest), max_bytes))
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            Path(dest).write_bytes(b"print(1)\n")
            return 9

        rec = BaleRecorder()
        with rec.patch(), mock.patch.object(community_routes, "download_bale_file", fake_download):
            app.process_update(cb(7040, f"submit_challenge:{cid}"))
            app.process_update(_as(doc_msg(7040, file_name="../../e_vil*.py"), "sub_mitter"))
        self.assertEqual(len(calls), 1)
        dest = calls[0][1]
        self.assertEqual(calls[0][2], community_routes.CHALLENGE_MAX_BYTES)
        self.assertEqual(dest.parent.resolve(), community_routes.CHALLENGE_SUBMISSIONS_DIR.resolve())
        self.assertTrue(dest.name.startswith(f"challenge_{cid}_7040_") and dest.name.endswith(".py"))
        self.assertNotIn("vil", dest.name)
        row = _db("SELECT code_file FROM challenge_submissions WHERE user_id=7040 AND challenge_id=?", (cid,))
        self.assertEqual(row[0]["code_file"], str(dest))
        self.assertIn("sendDocument", rec.methods())
        self.assertTrue(any("sub\\_mitter" in t for t in rec.texts(ADMIN)))
        self.assertIn("✅ کد شما به مدیر ارسال شد!", rec.texts(7040))
        self.assertIsNone(user_state.get_state(7040)["state"])

    def test_missing_closed_or_expired_challenge_rejected(self):
        expired = _new_challenge(deadline=(datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d"))
        closed = _new_challenge(status="closed")
        with BaleRecorder().patch():
            for cid in (999999, expired, closed):
                app.process_update(cb(7040, f"submit_challenge:{cid}"))
                self.assertIsNone(user_state.get_state(7040)["state"], cid)

    def test_wrong_type_or_oversize_not_downloaded(self):
        cid = _new_challenge()
        fake = mock.Mock(return_value=1)
        with BaleRecorder().patch(), mock.patch.object(community_routes, "download_bale_file", fake):
            app.process_update(cb(7040, f"submit_challenge:{cid}"))
            app.process_update(doc_msg(7040, file_name="notes.txt"))
            app.process_update(doc_msg(7040, file_name="big.py", file_size=community_routes.CHALLENGE_MAX_BYTES + 1))
            self.assertEqual(user_state.get_state(7040)["state"], "submit_challenge")
        fake.assert_not_called()

    def test_challenge_closed_between_click_and_upload(self):
        cid = _new_challenge()
        fake = mock.Mock(return_value=1)
        with BaleRecorder().patch(), mock.patch.object(community_routes, "download_bale_file", fake):
            app.process_update(cb(7040, f"submit_challenge:{cid}"))
            _db("UPDATE code_challenges SET status='closed' WHERE id=?", (cid,))
            app.process_update(doc_msg(7040, file_name="sol.py"))
        fake.assert_not_called()
        self.assertIsNone(user_state.get_state(7040)["state"])

    def test_safe_download_error_message_is_forwarded(self):
        cid = _new_challenge()
        err = BaleDownloadError("too_big", "حجم فایل بیشتر از سقف مجاز است.")
        rec = BaleRecorder()
        with rec.patch(), mock.patch.object(community_routes, "download_bale_file", side_effect=err):
            app.process_update(cb(7040, f"submit_challenge:{cid}"))
            app.process_update(doc_msg(7040, file_name="sol.py"))
        self.assertIn("❌ حجم فایل بیشتر از سقف مجاز است.", rec.texts(7040))


# ── L-42 / M-42 / H-37: تیکت ──
class TicketTests(_Base):
    def setUp(self):
        super().setUp()
        _db("DELETE FROM tickets WHERE user_id IN (7050, 7051)")
        _make_user(7050, name="ali_reza*", plan="free")
        user_state.clear_state(7050)

    def test_ticket_flow_escapes_user_text_and_uses_cancel_flow(self):
        rec = BaleRecorder()
        with rec.patch():
            app.process_update(cb(7050, "new_ticket"))
            edits = rec.payloads("editMessageText")
            self.assertIn("cancel_flow", callback_datas(edits[-1].get("reply_markup")))
            app.process_update(_as(msg(7050, "a_b [x"), "ali_reza*"))
            app.process_update(_as(msg(7050, "body *bold"), "ali_reza*"))
        rows = _db("SELECT * FROM tickets WHERE user_id=7050")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["subject"], "a_b [x")
        admin_texts = [t for t in rec.texts(ADMIN) if "تیکت جدید" in t]
        self.assertTrue(admin_texts)
        self.assertIn("ali\\_reza\\*", admin_texts[-1])
        self.assertIn("a\\_b \\[x", admin_texts[-1])
        self.assertIsNone(user_state.get_state(7050)["state"])

    def test_open_ticket_limit_from_plan(self):
        limit = PLANS["free"]["max_support_tickets"]
        for i in range(limit):
            _db("INSERT INTO tickets (user_id, subject, message, status, created_at) VALUES (?,?,?,?,?)",
                (7050, f"s{i}", "m", "open", "x"))
        with BaleRecorder().patch():
            app.process_update(cb(7050, "new_ticket"))
            self.assertIsNone(user_state.get_state(7050)["state"])
            user_state.set_state(7050, "ticket_message", {"subject": "late"})
            app.process_update(msg(7050, "body"))
        self.assertEqual(len(_db("SELECT * FROM tickets WHERE user_id=7050")), limit)

    def test_overlong_or_empty_subject_rejected(self):
        with BaleRecorder().patch():
            app.process_update(cb(7050, "new_ticket"))
            app.process_update(msg(7050, "x" * 500))
            self.assertEqual(user_state.get_state(7050)["state"], "ticket_subject")


# ── L-42: بازو استور تکراری ──
class BotStoreTests(_Base):
    def test_duplicate_pending_submission_rejected(self):
        _make_user(7060)
        bot_id = _db("INSERT INTO deployed_bots (user_id, bot_name, file_path, status) VALUES (?,?,?,?)",
                     (7060, "my_bot", "/x", "running"))
        _db("DELETE FROM bot_store_submissions WHERE user_id=7060")
        data = {"bot_id": bot_id, "bot_name": "my_bot", "display_name": "D", "promo_text": "p_*", "description": "d"}
        rec = BaleRecorder()
        with rec.patch():
            for _ in range(2):
                user_state.set_state(7060, "bot_store_confirm", data)
                app.process_update(cb(7060, "bot_store_submit"))
            app.process_update(cb(7060, "bot_store_submit"))  # بدون state
        self.assertEqual(len(_db("SELECT * FROM bot_store_submissions WHERE user_id=7060")), 1)
        self.assertTrue(any("p\\_\\*" in t for t in rec.texts(ADMIN)))


# ── M-18 (سهم V7): ادعای «عضو شدم» بدون بررسی عضویت ثبت نمی‌شود ──
class ActivationCallbackTests(_Base):
    def test_joined_channel_does_not_trust_the_client(self):
        _make_user(7060)
        _db("UPDATE users SET is_active=0, channel_joined=0, invite_count=99 WHERE user_id=7060")
        from kodbot.access import membership
        membership._membership_cache_clear()
        rec = BaleRecorder(responses={"getChatMember": {"ok": True, "result": {"status": "left"}}})
        with rec.patch():
            app.process_update(cb(7060, "joined_channel"))
        row = _db("SELECT is_active, channel_joined FROM users WHERE user_id=7060")[0]
        self.assertEqual((row["is_active"], row["channel_joined"]), (0, 0))
        answers = [p.get("text") or "" for p in rec.payloads("answerCallbackQuery")]
        self.assertTrue(any("کانال" in a for a in answers))
        self.assertFalse(any("need_" in a for a in answers))
        membership._membership_cache_clear()
        with BaleRecorder().patch() as rec2:
            app.process_update(cb(7060, "joined_channel"))
        self.assertEqual(_db("SELECT is_active FROM users WHERE user_id=7060")[0]["is_active"], 1)
        self.assertTrue(any("تبریک" in t for t in rec2.texts(7060)))


# ── C-14 (سهم V7): پروفایل پلن مؤثر را نشان می‌دهد ──
class ProfileTests(_Base):
    def test_expired_paid_plan_is_shown_as_free(self):
        _make_user(7070, name="x_y", plan="professional",
                   plan_expires_at=(datetime.now() - timedelta(days=1)).isoformat())
        rec = BaleRecorder()
        with rec.patch():
            app.process_update(cb(7070, "my_profile"))
        text = rec.texts(7070)[-1]
        self.assertIn(PLANS["free"]["name"], text)
        self.assertIn("منقضی", text)
        self.assertIn("x\\_y", text)

    def test_active_paid_plan_is_shown(self):
        _make_user(7071, plan="professional",
                   plan_expires_at=(datetime.now() + timedelta(days=10)).isoformat())
        rec = BaleRecorder()
        with rec.patch():
            app.process_update(cb(7071, "about_me_menu"))
        text = rec.texts(7071)[-1]
        self.assertIn(PLANS["professional"]["name"], text)
        self.assertNotIn("منقضی", text)


# ── M-42: نام کاربر در خوش‌آمد ──
class StartEscapeTests(_Base):
    def test_welcome_escapes_full_name(self):
        settings.REQUIRED_INVITES = 0
        update = {"update_id": 1, "message": {
            "message_id": 1, "text": "/start", "chat": {"id": 7080, "type": "private"},
            "from": {"id": 7080, "username": "u", "first_name": "x_y", "last_name": "*z"}}}
        rec = BaleRecorder()
        with rec.patch():
            app.process_update(update)
        self.assertTrue(any("x\\_y \\*z" in t for t in rec.texts(7080)), rec.texts(7080))


# ── M-40 / L-12 / L-19 / H-51: ایموجی ──
class EmojiTests(_Base):
    def setUp(self):
        super().setUp()
        emoji._kitchen_cache.clear()
        fun._emoji_last_request.clear()
        fun._emoji_busy_users.clear()

    def test_kitchen_lookup_is_bounded_and_cached(self):
        head = mock.Mock(return_value=FakeResponse({}, status_code=404))
        with mock.patch.object(emoji.requests, "head", head):
            self.assertEqual(emoji._find_kitchen_url("😀", "🔥"), "")
            first = head.call_count
            self.assertLessEqual(first, 18)
            self.assertEqual(emoji._find_kitchen_url("🔥", "😀"), "")
            self.assertEqual(head.call_count, first)
            self.assertEqual(emoji._find_kitchen_url("😂", "💀", deadline=0.0), "")
            self.assertEqual(head.call_count, first)
        for call in head.call_args_list:
            self.assertLessEqual(call.kwargs["timeout"], emoji._HEAD_TIMEOUT)

    def test_network_errors_are_not_cached(self):
        head = mock.Mock(side_effect=emoji.requests.ConnectionError("x"))
        with mock.patch.object(emoji.requests, "head", head):
            emoji._find_kitchen_url("😀", "🔥")
        ok = mock.Mock(return_value=FakeResponse({}, status_code=200))
        with mock.patch.object(emoji.requests, "head", ok):
            self.assertTrue(emoji._find_kitchen_url("😀", "🔥").endswith(".png"))

    def test_per_user_cooldown_and_global_cap(self):
        finder = mock.Mock(return_value="")
        rec = BaleRecorder()
        with rec.patch(), mock.patch.object(fun, "_find_kitchen_url", finder):
            fun.handle_emoji_mix_input(msg(7090, "😀🔥")["message"])
            fun.handle_emoji_mix_input(msg(7090, "😂💀")["message"])
        self.assertEqual(finder.call_count, 1)
        self.assertIn(fun._WAIT_TEXT, rec.texts(7090))
        held = [9001, 9002, 9003]
        for uid in held:
            self.assertTrue(fun._acquire_emoji_slot(uid))
        try:
            self.assertFalse(fun._acquire_emoji_slot(9004))
        finally:
            for uid in held:
                fun._release_emoji_slot(uid)
        self.assertTrue(fun._acquire_emoji_slot(9005))
        fun._release_emoji_slot(9005)

    def test_successful_mix_keeps_state_and_sends_bytes(self):
        user_state.set_state(7091, "emoji_mix_waiting")
        rec = BaleRecorder()
        with rec.patch(), \
                mock.patch.object(fun, "_find_kitchen_url", return_value="https://www.gstatic.com/x.png"), \
                mock.patch.object(fun, "_fetch_image", return_value=b"\x89PNG" + b"0" * 200):
            fun.handle_emoji_mix_input(msg(7091, "😀🔥")["message"])
        self.assertIn("sendSticker", rec.methods())
        self.assertEqual(user_state.get_state(7091)["state"], "emoji_mix_waiting")
        self.assertEqual(list(Path(paths.LOGS_DIR).glob("emoji_7091_*")), [])

    def test_fetch_image_size_cap(self):
        class Big:
            status_code = 200
            headers = {"Content-Length": str(emoji.MAX_IMAGE_BYTES + 1)}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def iter_content(self, chunk_size=1):
                yield b"x" * 10

        with mock.patch.object(emoji.requests, "get", return_value=Big()):
            self.assertIsNone(emoji._fetch_image("https://fonts.gstatic.com/x.gif"))

    def test_extract_emojis_zwj_and_keycap(self):
        family = "👨\u200d👩\u200d👧"
        keycap = "1\ufe0f\u20e3"
        self.assertEqual(emoji._extract_emojis(f"{family} {keycap} ❤️"), [family, keycap, "❤️"])
        self.assertEqual(emoji._emoji_codepoint(keycap), "31")
        self.assertEqual(emoji._extract_emojis("😀🔥"), ["😀", "🔥"])


if __name__ == "__main__":
    unittest.main()
