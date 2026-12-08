"""
تست‌های واحد سرویس‌ها و ابزارها (توابع خالص یا با وابستگی کم).
رفتار فعلی را «قفل» می‌کنند تا تغییرات بعدی ناخواسته رفتار را عوض نکنند.

اجرا:  python -m unittest discover -s tests -v
"""
import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

# ── باید پیش از import کردن kodbot اجرا شود (DATA_DIR موقت + محافظ مسیر دیتابیس) ──
try:
    from tests import _bootstrap  # noqa: F401
except ImportError:
    import _bootstrap  # noqa: F401

from kodbot.services.hosting.env_vars import (  # noqa: E402
    is_forbidden_env_key, mask_env_value, normalize_env_key, parse_env_text,
)
from kodbot.services.hosting.errors import DeployError  # noqa: E402
from kodbot.services.hosting.staging import extract_zip_safely  # noqa: E402
from kodbot.services.hosting.db_files import is_db_file_name, is_db_related_name  # noqa: E402
from kodbot.utils.files import fmt_size, sanitize_filename, _is_within  # noqa: E402
from kodbot.utils.jalali import gregorian_to_jalali, format_persian_date  # noqa: E402
from kodbot.bale.keyboards import inline_keyboard  # noqa: E402


class EnvVarTests(unittest.TestCase):
    def test_parse_env_text(self):
        pairs, errors = parse_env_text("A=1\nexport B='x y'\n# comment\nBAD KEY=2\nnoequals\n")
        self.assertEqual(pairs, {"A": "1", "B": "x y"})
        self.assertEqual(len(errors), 2)

    def test_normalize_and_forbidden_keys(self):
        self.assertEqual(normalize_env_key("api_key"), "API_KEY")
        self.assertIsNone(normalize_env_key("1BAD"))
        self.assertTrue(is_forbidden_env_key("PATH"))
        self.assertTrue(is_forbidden_env_key("kodbot_anything"))
        self.assertFalse(is_forbidden_env_key("MY_TOKEN"))

    def test_mask_env_value(self):
        self.assertEqual(mask_env_value("abcd"), "•••")
        self.assertEqual(mask_env_value("secret123"), "se•••")


class FileUtilsTests(unittest.TestCase):
    def test_sanitize_filename(self):
        self.assertEqual(sanitize_filename("../a b?.py"), "a_b_.py")
        self.assertEqual(sanitize_filename(".."), "file")
        self.assertEqual(sanitize_filename("x\\y\\main.py"), "main.py")

    def test_is_within(self):
        base = Path(tempfile.mkdtemp())
        self.assertTrue(_is_within(base / "a" / "b", base))
        self.assertFalse(_is_within(base / ".." / "x", base))

    def test_fmt_size_and_db_names(self):
        self.assertTrue(fmt_size(123456789).endswith("MB"))
        self.assertTrue(is_db_file_name("data.sqlite3"))
        self.assertTrue(is_db_related_name("data.db-wal"))
        self.assertFalse(is_db_file_name("main.py"))


class ZipSafetyTests(unittest.TestCase):
    def _zip(self, members):
        d = Path(tempfile.mkdtemp())
        p = d / "p.zip"
        with zipfile.ZipFile(p, "w") as z:
            for name, data in members.items():
                z.writestr(name, data)
        return p, d / "out"

    def test_extracts_normal_project_and_drops_junk(self):
        p, out = self._zip({"proj/main.py": "print(1)\n", "proj/__pycache__/x.pyc": b"x", "proj/.DS_Store": b""})
        out.mkdir()
        written = extract_zip_safely(p, out)
        self.assertTrue(any(w.endswith("main.py") for w in written))
        self.assertFalse(any("__pycache__" in w or ".DS_Store" in w for w in written))

    def test_rejects_path_traversal(self):
        p, out = self._zip({"../evil.py": "x"})
        out.mkdir()
        with self.assertRaises(DeployError):
            extract_zip_safely(p, out)


class KeyboardTests(unittest.TestCase):
    def test_inline_keyboard_shape(self):
        kb = inline_keyboard([[("A", "a"), ("B", "b")], [("Site", "url", "https://x")]])
        self.assertEqual(kb["inline_keyboard"][0][0], {"text": "A", "callback_data": "a"})
        self.assertEqual(kb["inline_keyboard"][1][0].get("url"), "https://x")


class JalaliTests(unittest.TestCase):
    """تبدیل تاریخ خورشیدی (M-31): تاریخ‌های مرجع تقویم رسمی، پیوستگی روزبه‌روز، کبیسه‌ها و نام روز هفته."""

    KNOWN = {
        (2026, 3, 21): (1405, 1, 1),
        (2000, 1, 1): (1378, 10, 11),
        (2024, 3, 20): (1403, 1, 1),
        (2026, 11, 26): (1405, 9, 5),
        (2020, 3, 20): (1399, 1, 1),
        (2021, 3, 20): (1399, 12, 30),
        (2021, 3, 21): (1400, 1, 1),
        (2025, 3, 20): (1403, 12, 30),
        (2025, 3, 21): (1404, 1, 1),
        (1979, 2, 11): (1357, 11, 22),
    }

    def test_known_dates(self):
        for g, j in self.KNOWN.items():
            self.assertEqual(gregorian_to_jalali(*g), j, g)

    def test_day_by_day_continuity_and_leap_years(self):
        day = datetime(1990, 1, 1)
        end = datetime(2040, 12, 31)
        prev = gregorian_to_jalali(day.year, day.month, day.day)
        esfand30 = set()
        while day < end:
            day = datetime.fromordinal(day.toordinal() + 1)
            cur = gregorian_to_jalali(day.year, day.month, day.day)
            jy, jm, jd = prev
            month_len = 31 if jm <= 6 else 30
            if jm == 12:
                ok = cur in ((jy, 12, jd + 1), (jy + 1, 1, 1)) and jd <= 30
            elif jd < month_len:
                ok = cur == (jy, jm, jd + 1)
            else:
                ok = cur == (jy, jm + 1, 1)
            self.assertTrue(ok, f"{prev} -> {cur} ({day.date()})")
            if cur[1:] == (1, 1):
                self.assertIn((day.month, day.day), ((3, 20), (3, 21)), day.date())
            if cur[1:] == (12, 30):
                esfand30.add(cur[0])
            prev = cur
        self.assertTrue({1399, 1403, 1408}.issubset(esfand30))
        self.assertFalse({1400, 1401, 1402, 1404, 1405}.intersection(esfand30))

    def test_formatting_and_weekday(self):
        from kodbot.utils.jalali import format_persian_datetime
        self.assertEqual(format_persian_date(datetime(2026, 3, 21)), "1 فروردین 1405")
        self.assertEqual(format_persian_datetime(datetime(2026, 11, 26, 15, 10, 0)),
                         "\u067e\u0646\u062c\u200c\u0634\u0646\u0628\u0647 5 آذر 1405 - 15:10:00")
        self.assertTrue(format_persian_datetime(datetime(2026, 3, 21)).startswith("شنبه "))
        self.assertTrue(format_persian_datetime(datetime(2026, 11, 27)).startswith("جمعه "))


if __name__ == "__main__":
    unittest.main()
