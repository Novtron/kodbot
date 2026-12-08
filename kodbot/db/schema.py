"""
ساخت جداول و مهاجرت‌های سازگار رو به عقب دیتابیس.

قواعد: همه‌ی مهاجرت‌ها idempotent و فقط افزایشی‌اند (هیچ ستون/جدول/داده‌ای حذف یا تغییر نام
داده نمی‌شود). هر گام در اتصال و تراکنش خودش اجرا می‌شود؛ شکست یک گام با log.error ثبت و
نامش در خروجی init_db برگردانده می‌شود (استارت متوقف نمی‌شود تا بقیه‌ی امکانات کار کنند).
مهاجرت‌های داده‌ای یک‌بار اجرا و در جدول schema_migrations ثبت می‌شوند؛ گزارش ردیف‌های تغییرکرده
(مقدار قبلی/جدید) در admin_settings با کلید migration_report_<name> نگه داشته می‌شود.
جدول‌ها و ستون‌های اضافه‌شده در tmp/fix/FOUNDATION_API.md مستند شده‌اند.
"""

import json
import sqlite3
from datetime import datetime, timedelta
from typing import Callable, List, Tuple

from kodbot.config.paths import DB_PATH
from kodbot.core.logger import log
from kodbot.db.connection import DB_TIMEOUT_SECONDS, get_db
from kodbot.db.settings_store import get_setting


_BASE_SCHEMA = """
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        plan TEXT DEFAULT 'free',
        points INTEGER DEFAULT 0,
        invite_count INTEGER DEFAULT 0,
        invited_by INTEGER DEFAULT NULL,
        is_active INTEGER DEFAULT 0,
        is_blocked INTEGER DEFAULT 0,
        block_reason TEXT DEFAULT NULL,
        block_until TEXT DEFAULT NULL,
        channel_joined INTEGER DEFAULT 0,
        joined_at TEXT DEFAULT NULL,
        last_active TEXT DEFAULT NULL,
        total_spent INTEGER DEFAULT 0,
        plan_expires_at TEXT DEFAULT NULL,
        extra_bots INTEGER DEFAULT 0,
        extra_memory_mb INTEGER DEFAULT 0,
        extra_log_days INTEGER DEFAULT 0,
        extra_libraries INTEGER DEFAULT 0,
        extra_bandwidth_gb INTEGER DEFAULT 0,
        basic_buy_count INTEGER DEFAULT 0,
        subscription_duration TEXT DEFAULT NULL
    );

    CREATE TABLE IF NOT EXISTS deployed_bots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        bot_name TEXT,
        file_path TEXT,
        extra_files TEXT DEFAULT '[]',
        status TEXT DEFAULT 'pending',
        approved_by INTEGER DEFAULT NULL,
        deployed_at TEXT DEFAULT NULL,
        log_file TEXT DEFAULT NULL,
        pid INTEGER DEFAULT NULL,
        last_started TEXT DEFAULT NULL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS library_installs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        library_name TEXT,
        mirror_url TEXT DEFAULT NULL,
        status TEXT DEFAULT 'pending',
        approved_by INTEGER DEFAULT NULL,
        installed_at TEXT DEFAULT NULL,
        tracking_code TEXT UNIQUE,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS custom_libraries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        lib_name TEXT,
        lib_key TEXT UNIQUE,
        mappings TEXT DEFAULT '{}',
        file_path TEXT DEFAULT NULL,
        created_at TEXT DEFAULT NULL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS web_projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        project_name TEXT NOT NULL,
        description TEXT DEFAULT '',
        html_code TEXT DEFAULT '<html><head><title>پروژه</title></head><body></body></html>',
        css_code TEXT DEFAULT 'body { margin: 0; padding: 20px; font-family: Arial; }',
        js_code TEXT DEFAULT '// کد جاوااسکریپت خود را اینجا وارد کنید',
        created_at TEXT DEFAULT NULL,
        updated_at TEXT DEFAULT NULL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS web_project_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL,
        version_number INTEGER DEFAULT 1,
        html_code TEXT,
        css_code TEXT,
        js_code TEXT,
        created_at TEXT DEFAULT NULL,
        FOREIGN KEY(project_id) REFERENCES web_projects(id)
    );

    CREATE TABLE IF NOT EXISTS web_groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name TEXT NOT NULL,
        owner_id INTEGER NOT NULL,
        description TEXT DEFAULT '',
        is_public INTEGER DEFAULT 0,
        created_at TEXT DEFAULT NULL,
        updated_at TEXT DEFAULT NULL,
        FOREIGN KEY(owner_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS web_project_shares (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL,
        group_id INTEGER,
        shared_user_id INTEGER,
        permission TEXT DEFAULT 'view',
        shared_at TEXT DEFAULT NULL,
        FOREIGN KEY(project_id) REFERENCES web_projects(id),
        FOREIGN KEY(group_id) REFERENCES web_groups(id),
        FOREIGN KEY(shared_user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS web_templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        template_name TEXT NOT NULL,
        description TEXT DEFAULT '',
        html_code TEXT,
        css_code TEXT,
        js_code TEXT,
        category TEXT DEFAULT 'general',
        is_public INTEGER DEFAULT 1,
        created_at TEXT DEFAULT NULL
    );

    CREATE TABLE IF NOT EXISTS bot_resource_usage (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bot_id INTEGER NOT NULL,
        cpu_percent REAL DEFAULT 0,
        memory_mb REAL DEFAULT 0,
        timestamp TEXT DEFAULT NULL,
        FOREIGN KEY(bot_id) REFERENCES deployed_bots(id)
    );

    CREATE TABLE IF NOT EXISTS enterprise_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        company_name TEXT NOT NULL,
        description TEXT DEFAULT '',
        user_count INTEGER DEFAULT 1,
        status TEXT DEFAULT 'pending',
        payment_status TEXT DEFAULT 'pending',
        payment_amount INTEGER DEFAULT 0,
        created_at TEXT DEFAULT NULL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        plan TEXT,
        duration TEXT,
        amount INTEGER,
        status TEXT DEFAULT 'pending',
        transaction_id TEXT,
        provider_id TEXT,
        payload TEXT,
        created_at TEXT DEFAULT NULL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS discount_codes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        type TEXT,
        value INTEGER,
        is_percent INTEGER DEFAULT 1,
        max_uses INTEGER DEFAULT 1,
        used_count INTEGER DEFAULT 0,
        expires_at TEXT DEFAULT NULL,
        created_by INTEGER,
        plan_target TEXT DEFAULT NULL,
        is_active INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS discount_uses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code_id INTEGER,
        user_id INTEGER,
        used_at TEXT,
        UNIQUE(code_id, user_id)
    );

    CREATE TABLE IF NOT EXISTS weekly_stats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        week_start TEXT,
        week_end TEXT,
        active_users INTEGER DEFAULT 0,
        new_users INTEGER DEFAULT 0,
        active_bots INTEGER DEFAULT 0,
        stopped_bots INTEGER DEFAULT 0,
        lib_installs INTEGER DEFAULT 0,
        revenue INTEGER DEFAULT 0,
        data TEXT DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        subject TEXT,
        message TEXT,
        status TEXT DEFAULT 'open',
        reply TEXT DEFAULT NULL,
        replied_by INTEGER DEFAULT NULL,
        created_at TEXT DEFAULT NULL,
        replied_at TEXT DEFAULT NULL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS code_challenges (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        description TEXT,
        deadline TEXT,
        status TEXT DEFAULT 'active',
        created_by INTEGER,
        created_at TEXT DEFAULT NULL,
        winner_user_id INTEGER DEFAULT NULL,
        prize_desc TEXT DEFAULT NULL
    );

    CREATE TABLE IF NOT EXISTS challenge_submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        challenge_id INTEGER,
        user_id INTEGER,
        code_file TEXT,
        submitted_at TEXT DEFAULT NULL,
        FOREIGN KEY(challenge_id) REFERENCES code_challenges(id),
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS lotteries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        prize TEXT,
        min_points INTEGER DEFAULT 0,
        max_winners INTEGER DEFAULT 1,
        status TEXT DEFAULT 'active',
        created_by INTEGER,
        created_at TEXT DEFAULT NULL,
        drawn_at TEXT DEFAULT NULL
    );

    CREATE TABLE IF NOT EXISTS lottery_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lottery_id INTEGER,
        user_id INTEGER,
        entered_at TEXT DEFAULT NULL
    );

    CREATE TABLE IF NOT EXISTS admin_settings (
        key TEXT PRIMARY KEY,
        value TEXT
    );

    CREATE TABLE IF NOT EXISTS pending_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT,
        user_id INTEGER,
        data TEXT DEFAULT '{}',
        status TEXT DEFAULT 'pending',
        admin_msg_id INTEGER DEFAULT NULL,
        created_at TEXT DEFAULT NULL
    );

    CREATE TABLE IF NOT EXISTS user_states (
        user_id INTEGER PRIMARY KEY,
        state TEXT,
        data TEXT DEFAULT '{}',
        updated_at TEXT
    );

    CREATE TABLE IF NOT EXISTS ads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        content TEXT,
        media_file_id TEXT DEFAULT NULL,
        media_type TEXT DEFAULT NULL,
        status TEXT DEFAULT 'draft',
        sent_count INTEGER DEFAULT 0,
        created_by INTEGER,
        created_at TEXT DEFAULT NULL,
        sent_at TEXT DEFAULT NULL
    );

    CREATE TABLE IF NOT EXISTS code_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        order_type TEXT,
        title TEXT,
        description TEXT,
        budget INTEGER DEFAULT 0,
        status TEXT DEFAULT 'pending',
        admin_reply TEXT DEFAULT NULL,
        replied_by INTEGER DEFAULT NULL,
        file_path TEXT DEFAULT NULL,
        created_at TEXT DEFAULT NULL,
        replied_at TEXT DEFAULT NULL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    );

    CREATE TABLE IF NOT EXISTS schema_migrations (
        name TEXT PRIMARY KEY,
        applied_at TEXT NOT NULL
    );
"""


def _columns(conn, table: str) -> set:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _add_columns(conn, table: str, columns: List[Tuple[str, str]]) -> None:
    """افزودن ستون‌های غایب (نام و تعریف از ثابت‌های همین فایل، نه ورودی کاربر)."""
    existing = _columns(conn, table)
    for name, decl in columns:
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
            log.info(f"migration: ستون {table}.{name} اضافه شد.")


def _m_extra_tables(conn):
    about_default = "این بخش درباره تیم کدبات است."
    about_content = get_setting("about_us_content", about_default) or about_default
    about_updated = get_setting("about_updated_at", datetime.now().isoformat())
    conn.execute("CREATE TABLE IF NOT EXISTS about_pages (id INTEGER PRIMARY KEY CHECK(id=1), content TEXT DEFAULT '', updated_at TEXT DEFAULT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS news_items (id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT, broadcasted INTEGER DEFAULT 0, created_at TEXT DEFAULT NULL, broadcasted_at TEXT DEFAULT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS bot_store_submissions (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, bot_id INTEGER, bot_name TEXT, display_name TEXT, promo_text TEXT, description TEXT, status TEXT DEFAULT 'pending', reviewed_by INTEGER DEFAULT NULL, reviewed_at TEXT DEFAULT NULL, created_at TEXT DEFAULT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS featured_bots (id INTEGER PRIMARY KEY AUTOINCREMENT, submission_id INTEGER UNIQUE, user_id INTEGER, bot_id INTEGER, bot_name TEXT, display_name TEXT, promo_text TEXT, description TEXT, approved_by INTEGER, approved_at TEXT, created_at TEXT DEFAULT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS library_catalog (id INTEGER PRIMARY KEY AUTOINCREMENT, library_name TEXT, user_id INTEGER, installed_at TEXT DEFAULT NULL, status TEXT DEFAULT 'installed')")
    conn.execute("CREATE TABLE IF NOT EXISTS admin_request_locks (scope TEXT NOT NULL, ref_id INTEGER NOT NULL, decision TEXT DEFAULT NULL, handled_by INTEGER DEFAULT NULL, handled_at TEXT DEFAULT NULL, PRIMARY KEY (scope, ref_id))")
    conn.execute("INSERT OR IGNORE INTO about_pages (id, content, updated_at) VALUES (1, ?, ?)",
                 (about_content, about_updated))


def _m_web_tables(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS approved_sites (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            domain      TEXT    NOT NULL UNIQUE,
            title       TEXT    DEFAULT '',
            approved_by INTEGER NOT NULL,
            approved_at TEXT    NOT NULL,
            is_active   INTEGER DEFAULT 1,
            verified    INTEGER DEFAULT 0,
            note        TEXT    DEFAULT ''
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS scrape_requests (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL,
            url         TEXT    NOT NULL,
            domain      TEXT    NOT NULL,
            status      TEXT    DEFAULT 'pending',
            result_size INTEGER DEFAULT 0,
            created_at  TEXT    NOT NULL,
            approved_by INTEGER,
            approved_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS approved_libraries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL UNIQUE,
            version     TEXT    DEFAULT '',
            approved_by INTEGER NOT NULL,
            approved_at TEXT    NOT NULL,
            is_active   INTEGER DEFAULT 1,
            description TEXT    DEFAULT ''
        )
    """)


def _m_legacy_columns(conn):
    # ستون‌هایی که در نسخه‌های قدیمی‌تر بعداً اضافه شده‌اند (DBهای ساخته‌شده پیش از آن‌ها).
    _add_columns(conn, "users", [
        ("plan_expires_at", "TEXT DEFAULT NULL"),
        ("extra_bots", "INTEGER DEFAULT 0"),
        ("extra_memory_mb", "INTEGER DEFAULT 0"),
        ("extra_log_days", "INTEGER DEFAULT 0"),
        ("extra_libraries", "INTEGER DEFAULT 0"),
        ("extra_bandwidth_gb", "INTEGER DEFAULT 0"),
        ("basic_buy_count", "INTEGER DEFAULT 0"),
        ("subscription_duration", "TEXT DEFAULT NULL"),
    ])
    _add_columns(conn, "approved_sites", [("verified", "INTEGER DEFAULT 0")])
    _add_columns(conn, "scrape_requests", [("zip_path", "TEXT")])
    # ستون‌های name/html/css/js نسخه‌ی جدید ویرایشگر وب (کنار project_name/html_code/css_code/js_code قدیمی).
    _add_columns(conn, "web_projects", [
        ("html", "TEXT DEFAULT ''"), ("css", "TEXT DEFAULT ''"),
        ("js", "TEXT DEFAULT ''"), ("name", "TEXT DEFAULT ''"),
    ])
    _add_columns(conn, "deployed_bots", [
        ("last_started", "TEXT DEFAULT NULL"),
        ("deployed_manifest", "TEXT DEFAULT '[]'"),
        ("deploy_version", "INTEGER DEFAULT 1"),
    ])


def _m_bot_management(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS bot_env_vars (
            bot_id     INTEGER NOT NULL,
            key        TEXT    NOT NULL,
            value      TEXT    DEFAULT '',
            created_at TEXT    DEFAULT NULL,
            updated_at TEXT    DEFAULT NULL,
            PRIMARY KEY (bot_id, key)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS bot_backups (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            bot_id     INTEGER NOT NULL,
            kind       TEXT,
            path       TEXT,
            size       INTEGER DEFAULT 0,
            reason     TEXT,
            created_at TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bot_backups_bot ON bot_backups(bot_id)")


def _m_payments(conn):
    # فاکتورهای سمت سرور (C-12): nonce همان payload فاکتور بله است.
    # status: pending | paid | cancelled | expired. amount به تومان، total_amount همان مبلغ ارسالی به بله (ریال).
    conn.execute("""
        CREATE TABLE IF NOT EXISTS invoices (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            nonce              TEXT    NOT NULL UNIQUE,
            user_id            INTEGER NOT NULL,
            plan               TEXT    NOT NULL,
            duration           TEXT    NOT NULL,
            amount             INTEGER NOT NULL,
            total_amount       INTEGER NOT NULL,
            currency           TEXT    NOT NULL DEFAULT 'IRR',
            discount_code_id   INTEGER DEFAULT NULL,
            amount_off         INTEGER DEFAULT 0,
            status             TEXT    NOT NULL DEFAULT 'pending',
            created_at         TEXT    NOT NULL,
            expires_at         TEXT    DEFAULT NULL,
            paid_at            TEXT    DEFAULT NULL,
            updated_at         TEXT    DEFAULT NULL,
            telegram_charge_id TEXT    DEFAULT NULL,
            provider_charge_id TEXT    DEFAULT NULL,
            payment_id         INTEGER DEFAULT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_invoices_user_status ON invoices(user_id, status)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_invoices_charge ON invoices(telegram_charge_id) "
                 "WHERE telegram_charge_id IS NOT NULL")
    # idempotency پرداخت (C-13/M-28): ستون‌های تازه تا ردیف‌های قدیمی (NULL، یا transaction_id
    # تکراری/خالی) مانع ساخت ایندکس یکتا نشوند. هیچ ردیف قدیمی dedupe نمی‌شود.
    _add_columns(conn, "payments", [("charge_id", "TEXT DEFAULT NULL"), ("invoice_id", "INTEGER DEFAULT NULL")])
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_payments_charge_id ON payments(charge_id) "
                 "WHERE charge_id IS NOT NULL")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_payments_invoice_id ON payments(invoice_id) "
                 "WHERE invoice_id IS NOT NULL")


def _m_lotteries(conn):
    # claim اتمی قرعه‌کشی (M-27) با status/drawn_at؛ winners = JSON فهرست user_id برندگان برای ممیزی.
    _add_columns(conn, "lotteries", [
        ("status", "TEXT DEFAULT 'active'"),
        ("drawn_at", "TEXT DEFAULT NULL"),
        ("winners", "TEXT DEFAULT NULL"),
    ])


def _m_indexes(conn):
    conn.execute("CREATE INDEX IF NOT EXISTS idx_deployed_bots_user_status ON deployed_bots(user_id, status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_library_installs_user_status ON library_installs(user_id, status)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_user ON payments(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_created ON payments(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pending_requests_status ON pending_requests(status, type)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_scrape_requests_user_created ON scrape_requests(user_id, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_lottery_entries_lottery ON lottery_entries(lottery_id)")


def _parse_ts(value):
    try:
        return datetime.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def _d_yearly_duration_fix(conn) -> list:
    """C-17: خریدهای yearly به‌اشتباه ۳۰ روز اعتبار گرفتند. فقط وقتی آخرین پرداخت موفق کاربر yearly است،
    پلن فعلی همان پلن پرداخت است و انقضا ≈ زمان پرداخت + ۳۰ روز است، انقضا ۳۳۵ روز تمدید می‌شود
    (= زمان پرداخت + ۳۶۵). انقضا هرگز کوتاه نمی‌شود."""
    rows = conn.execute("""
        SELECT p.id AS payment_id, p.user_id, p.plan, p.created_at, u.plan AS user_plan, u.plan_expires_at
        FROM payments p JOIN users u ON u.user_id = p.user_id
        WHERE p.status = 'paid' AND p.duration = 'yearly'
          AND p.id = (SELECT MAX(p2.id) FROM payments p2 WHERE p2.user_id = p.user_id AND p2.status = 'paid')
    """).fetchall()
    changed = []
    for r in rows:
        created, expires = _parse_ts(r["created_at"]), _parse_ts(r["plan_expires_at"])
        if r["user_plan"] != r["plan"] or created is None or expires is None:
            continue
        if abs((expires - created) - timedelta(days=30)) > timedelta(hours=1):
            continue
        new_expires = (expires + timedelta(days=335)).isoformat()
        conn.execute("UPDATE users SET plan_expires_at=? WHERE user_id=? AND plan_expires_at=?",
                     (new_expires, r["user_id"], r["plan_expires_at"]))
        changed.append({"user_id": r["user_id"], "payment_id": r["payment_id"],
                        "old": r["plan_expires_at"], "new": new_expires})
    return changed


def _d_admin_granted_plan_no_expiry(conn) -> list:
    """C-14: انقضا تا پیش از این اصلاح اعمال نمی‌شد و تعیین دستی پلن (مدیر/سازمانی) plan_expires_at قبلی را
    پاک نمی‌کرد. اگر پلن فعلی با پلن آخرین پرداخت موفق فرق دارد، پلن را مدیر داده است → بدون انقضا (NULL)،
    همان رفتار قبلی. کاربرانی که پرداختی ندارند یا پلنشان همان پلن پرداختی است دست نمی‌خورند."""
    rows = conn.execute("""
        SELECT u.user_id, u.plan, u.plan_expires_at,
               (SELECT p.plan FROM payments p WHERE p.user_id = u.user_id AND p.status = 'paid'
                ORDER BY p.id DESC LIMIT 1) AS last_paid_plan
        FROM users u
        WHERE u.plan IS NOT NULL AND u.plan != 'free' AND u.plan_expires_at IS NOT NULL
    """).fetchall()
    changed = []
    for r in rows:
        if r["last_paid_plan"] is None or r["last_paid_plan"] == r["plan"]:
            continue
        conn.execute("UPDATE users SET plan_expires_at=NULL WHERE user_id=? AND plan=?", (r["user_id"], r["plan"]))
        changed.append({"user_id": r["user_id"], "plan": r["plan"], "last_paid_plan": r["last_paid_plan"],
                        "old": r["plan_expires_at"], "new": None})
    return changed


_SCHEMA_STEPS: List[Tuple[str, Callable]] = [
    ("extra_tables", _m_extra_tables),
    ("web_tables", _m_web_tables),
    ("legacy_columns", _m_legacy_columns),
    ("bot_management", _m_bot_management),
    ("payments_invoices", _m_payments),
    ("lotteries", _m_lotteries),
    ("indexes", _m_indexes),
]

# ترتیب مهم است: اصلاح yearly پیش از تشخیص پلن‌های دستی.
_DATA_MIGRATIONS: List[Tuple[str, Callable]] = [
    ("2026_11_yearly_duration_fix", _d_yearly_duration_fix),
    ("2026_11_admin_granted_plan_no_expiry", _d_admin_granted_plan_no_expiry),
]


def _run_data_migration(conn, name: str, fn: Callable) -> None:
    conn.execute("BEGIN IMMEDIATE")
    if conn.execute("SELECT 1 FROM schema_migrations WHERE name=?", (name,)).fetchone():
        return
    changed = fn(conn)
    conn.execute("INSERT INTO admin_settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (f"migration_report_{name}", json.dumps(changed, ensure_ascii=False)))
    conn.execute("INSERT INTO schema_migrations (name, applied_at) VALUES (?, ?)",
                 (name, datetime.now().isoformat()))
    log.info(f"migration داده‌ای {name}: {len(changed)} ردیف اصلاح شد.")


def init_db() -> List[str]:
    """ساخت/مهاجرت دیتابیس (idempotent). خروجی: نام گام‌های ناموفق (خالی یعنی همه موفق)."""
    raw = sqlite3.connect(DB_PATH, timeout=DB_TIMEOUT_SECONDS)
    try:
        # WAL در خود فایل دیتابیس ماندگار است؛ یک بار اینجا کافی است.
        raw.execute("PRAGMA journal_mode=WAL")
        raw.executescript(_BASE_SCHEMA)
        raw.commit()
    finally:
        raw.close()
    log.info("✅ دیتابیس آماده شد.")

    failures = []
    for name, step in _SCHEMA_STEPS:
        try:
            with get_db() as conn:
                step(conn)
        except Exception as e:
            failures.append(name)
            log.error(f"⛔ migration «{name}» ناموفق: {type(e).__name__}: {e}")
    for name, fn in _DATA_MIGRATIONS:
        try:
            with get_db() as conn:
                _run_data_migration(conn, name, fn)
        except Exception as e:
            failures.append(name)
            log.error(f"⛔ migration داده‌ای «{name}» ناموفق (بدون تغییر، تلاش دوباره در استارت بعد): "
                      f"{type(e).__name__}: {e}")
    if failures:
        log.error(f"⛔ {len(failures)} گام مهاجرت دیتابیس ناموفق بود: {failures} — امکانات وابسته ممکن است خطا بدهند.")
    return failures
