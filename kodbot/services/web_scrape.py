"""
منطق ابزار «دریافت سایت»: سهمیه‌ی روزانه، دامنه، اعتبارسنجی مقصد (ضد SSRF) و ساخت zip.

امنیت شبکه: هر اتصال (صفحه‌ی اصلی، هر redirect و هر asset) فقط به IP عمومیِ اعتبارسنجی‌شده
برقرار می‌شود؛ resolve و اتصال در یک جا (_GuardedConnectionMixin) انجام می‌شود تا DNS rebinding
بین بررسی و اتصال ممکن نباشد. redirect خودکار و proxy محیطی غیرفعال است و حجم/زمان/تعداد
درخواست‌ها سقف دارد تا یک کاربر نتواند پروسه یا workerها را از کار بیندازد.
"""

import io
import ipaddress
import re
import socket
import time
import urllib.parse
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NewConnectionError
from urllib3.util import connection as urllib3_connection

from kodbot.access.plans import get_effective_plan_key
from kodbot.core.logger import log
from kodbot.db.connection import get_db


SCRAPE_LIMITS = {
    "free":         {"daily": 1,   "max_kb": 100},
    "basic":        {"daily": 5,   "max_kb": 500},
    "professional": {"daily": 20,  "max_kb": 2048},
    "enterprise":   {"daily": 500, "max_kb": 51200},
}

MAX_URL_LENGTH = 2048
MAX_PAGE_REDIRECTS = 5
MAX_ASSET_REDIRECTS = 3
MAX_ASSETS = 50                      # سقف تعداد درخواست asset (موفق یا ناموفق)
MAX_PARSE_BYTES = 5 * 1024 * 1024    # HTML بزرگ‌تر parse نمی‌شود (CPU)؛ فقط خود صفحه ذخیره می‌شود
SCRAPE_DEADLINE_SECONDS = 60         # مهلت کل یک استخراج (timeout در requests فقط برای هر read است)
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 10
CHUNK_SIZE = 16 * 1024
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"

# وضعیت‌های scrape_requests که در سهمیه‌ی روزانه شمرده نمی‌شوند: مقصد غیرمجاز و خطای داخلی خود کدبات.
UNCOUNTED_STATUSES = ("blocked", "error")
REVIEW_TTL = timedelta(days=7)           # درخواست بازبینی بی‌پاسخ پس از این مدت منقضی و zip آن حذف می‌شود
STALE_RUNNING_TTL = timedelta(minutes=30)

_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}
_BLOCKED_SUFFIXES = (".localhost", ".internal", ".local", ".localdomain", ".home.arpa")
_NAT64_NET = ipaddress.ip_network("64:ff9b::/96")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*://")
_ZIP_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ZIP_DOTS_RE = re.compile(r"\.{2,}")


class ScrapeBlocked(Exception):
    """مقصد مجاز نیست (آدرس داخلی/خصوصی، scheme یا قالب نامعتبر). str(e) پیام امن فارسی است."""


class ScrapeError(Exception):
    """دریافت از سایت ناموفق بود (HTTP غیر 200، redirect زیاد، مهلت، DNS). str(e) پیام امن فارسی است."""


# ─── اعتبارسنجی مقصد ───

def _ip_is_public(ip) -> bool:
    """فقط آدرس‌های قابل مسیریابی عمومی؛ IPv4 جاسازی‌شده در IPv6 (mapped/6to4/NAT64) هم بررسی می‌شود."""
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            return _ip_is_public(ip.ipv4_mapped)
        if ip.sixtofour is not None:
            return _ip_is_public(ip.sixtofour)
        if ip.teredo is not None:
            return False
        if ip in _NAT64_NET:
            return _ip_is_public(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
            or ip.is_multicast or ip.is_unspecified):
        return False
    return ip.is_global


def _parse_ip(value: str):
    try:
        return ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return None


def _normalize_host(host: str) -> str:
    return (host or "").strip().strip("[]").rstrip(".").lower()


def resolve_public_ips(host: str, port: int) -> list:
    """IPهای host؛ اگر حتی یکی از آن‌ها عمومی نباشد ScrapeBlocked (نام دوگانه‌ی عمومی/داخلی هم رد می‌شود)."""
    host = _normalize_host(host)
    literal = _parse_ip(host)
    if literal is not None:
        if not _ip_is_public(literal):
            raise ScrapeBlocked("این آدرس مجاز نیست.")
        return [str(literal)]
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        raise ScrapeError("نام دامنه پیدا نشد.") from None
    ips = []
    for info in infos:
        ip = _parse_ip(str(info[4][0]))
        if ip is None or not _ip_is_public(ip):
            raise ScrapeBlocked("این آدرس مجاز نیست.")
        if str(ip) not in ips:
            ips.append(str(ip))
    if not ips:
        raise ScrapeError("نام دامنه پیدا نشد.")
    return ips


def check_destination(url: str, resolve: bool = True) -> urllib.parse.SplitResult:
    """اعتبارسنجی مقصد هر درخواست: فقط http/https، بدون userinfo، نام میزبان عمومی و (با resolve=True)
    همه‌ی IPهای آن عمومی. در صورت رد: ScrapeBlocked."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LENGTH:
        raise ScrapeBlocked("آدرس نامعتبر است.")
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in url):
        raise ScrapeBlocked("آدرس نامعتبر است.")
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        raise ScrapeBlocked("آدرس نامعتبر است.") from None
    if parts.scheme.lower() not in ("http", "https"):
        raise ScrapeBlocked("فقط آدرس‌های http و https پشتیبانی می‌شوند.")
    if "@" in parts.netloc or parts.username is not None or parts.password is not None:
        raise ScrapeBlocked("آدرس دارای نام کاربری/رمز مجاز نیست.")
    host = _normalize_host(parts.hostname)
    if not host:
        raise ScrapeBlocked("آدرس نامعتبر است.")
    literal = _parse_ip(host)
    if literal is not None:
        if not _ip_is_public(literal):
            raise ScrapeBlocked("این آدرس مجاز نیست.")
    else:
        # نام تک‌بخشی (postgres، 2130706433، 0) هرگز سایت عمومی نیست و در کانتینر به سرویس داخلی resolve می‌شود.
        if host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_SUFFIXES) or "." not in host:
            raise ScrapeBlocked("این آدرس مجاز نیست.")
        try:
            host.encode("idna")
        except UnicodeError:
            raise ScrapeBlocked("آدرس نامعتبر است.") from None
    if resolve:
        default_port = 443 if parts.scheme.lower() == "https" else 80
        resolve_public_ips(host, port or default_port)
    return parts


class _GuardedConnectionMixin:
    """resolve + اعتبارسنجی + اتصال به همان IP؛ urllib3 خودش resolve نمی‌کند (ضد DNS rebinding).
    host اتصال دست نمی‌خورد، پس Host header و SNI/گواهی TLS همان نام دامنه می‌ماند."""

    def _new_conn(self):
        ips = resolve_public_ips(self.host, self.port)
        last_error = None
        for ip in ips:
            try:
                return urllib3_connection.create_connection(
                    (ip, self.port), self.timeout,
                    source_address=self.source_address, socket_options=self.socket_options,
                )
            except socket.timeout:
                last_error = ConnectTimeoutError(self, f"Connection to {self.host} timed out.")
            except OSError as e:
                last_error = NewConnectionError(self, f"Failed to establish a new connection: {type(e).__name__}")
        raise last_error


class _GuardedHTTPConnection(_GuardedConnectionMixin, HTTPConnection):
    pass


class _GuardedHTTPSConnection(_GuardedConnectionMixin, HTTPSConnection):
    pass


class _GuardedHTTPPool(HTTPConnectionPool):
    ConnectionCls = _GuardedHTTPConnection


class _GuardedHTTPSPool(HTTPSConnectionPool):
    ConnectionCls = _GuardedHTTPSConnection


class _GuardedAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"http": _GuardedHTTPPool, "https": _GuardedHTTPSPool}

    def proxy_manager_for(self, *args, **kwargs):
        # proxy اتصال را از دید ما پنهان می‌کند (مقصد واقعی را proxy باز می‌کند).
        raise ScrapeBlocked("اتصال از طریق proxy مجاز نیست.")


def _new_session() -> requests.Session:
    # cloudscraper عمداً استفاده نمی‌شود: JS صفحه‌ی مهاجم را اجرا و redirectها را خودش دنبال می‌کند.
    session = requests.Session()
    session.trust_env = False          # بدون proxy/netrc محیطی
    adapter = _GuardedAdapter()
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


# ─── دریافت با سقف حجم و زمان ───

def _deadline_left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise ScrapeError("مهلت دریافت سایت تمام شد.")
    return left


def _read_capped(resp, limit: int, deadline: float, partial_ok: bool) -> tuple:
    """(bytes, truncated). partial_ok=False: اگر بدنه از limit بزرگ‌تر باشد (b"", True)."""
    declared = resp.headers.get("Content-Length")
    if declared and declared.isdigit() and int(declared) > limit and not partial_ok:
        return b"", True
    buf = bytearray()
    for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
        _deadline_left(deadline)
        if not chunk:
            continue
        buf.extend(chunk)
        if len(buf) > limit:
            if not partial_ok:
                return b"", True
            return bytes(buf[:limit]), True
    return bytes(buf), False


def _fetch(session, url: str, limit: int, deadline: float, max_redirects: int, partial_ok: bool) -> tuple:
    """GET با redirect دستی (هر hop دوباره اعتبارسنجی می‌شود). خروجی: (final_url, body, truncated)."""
    current = url
    for _hop in range(max_redirects + 1):
        # قالب/scheme/نام هر hop اینجا؛ IPها هنگام اتصال در _GuardedConnectionMixin بررسی می‌شوند.
        check_destination(current, resolve=False)
        left = _deadline_left(deadline)
        resp = session.get(current, stream=True, allow_redirects=False,
                           timeout=(min(CONNECT_TIMEOUT, left), min(READ_TIMEOUT, left)))
        try:
            if resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("Location")
                if not location:
                    raise ScrapeError("پاسخ redirect نامعتبر بود.")
                current = urllib.parse.urljoin(current, location)
                continue
            if resp.status_code != 200:
                raise ScrapeError(f"سایت پاسخ {int(resp.status_code)} داد.")
            body, truncated = _read_capped(resp, limit, deadline, partial_ok)
            return current, body, truncated
        finally:
            resp.close()
    raise ScrapeError("تعداد redirectها بیش از حد مجاز است.")


def _asset_refs(soup) -> list:
    refs = []
    for tag in soup.find_all("link", rel="stylesheet"):
        refs.append(tag.get("href", ""))
    for tag in soup.find_all("script", src=True):
        refs.append(tag.get("src", ""))
    for tag in soup.find_all("img", src=True):
        refs.append(tag.get("src", ""))
    return [r.strip() for r in refs if isinstance(r, str) and r.strip()]


def _zip_entry_name(asset_url: str, used: set) -> str:
    """نام امن داخل zip (بدون مسیر/..)، کوتاه و یکتا."""
    path = urllib.parse.urlsplit(asset_url).path
    name = _ZIP_DOTS_RE.sub("_", _ZIP_NAME_RE.sub("_", path.strip("/"))).strip("._")[:100] or "asset"
    candidate, n = name, 1
    while candidate in used:
        candidate = f"{n}_{name}"
        n += 1
    used.add(candidate)
    return candidate


def _extract_site_zip(url: str, max_bytes: int) -> tuple:
    """استخراج HTML/CSS/JS/تصاویر یک صفحه با سقف حجم کل max_bytes، مهلت کل و سقف تعداد asset.
    خروجی: (zip_bytes, file_count, truncated). ScrapeBlocked برای مقصد غیرمجاز، ScrapeError/requests
    exceptions برای شکست دریافت."""
    deadline = time.monotonic() + SCRAPE_DEADLINE_SECONDS
    downloaded = {}
    with _new_session() as session:
        base_url, page, truncated = _fetch(session, url, max_bytes, deadline, MAX_PAGE_REDIRECTS, partial_ok=True)
        total_size = len(page)

        refs = []
        if not truncated and len(page) <= MAX_PARSE_BYTES:
            from bs4 import BeautifulSoup
            refs = _asset_refs(BeautifulSoup(page, "html.parser"))

        seen = set()
        attempts = 0
        for ref in refs:
            full_url = urllib.parse.urldefrag(urllib.parse.urljoin(base_url, ref))[0]
            if full_url in seen or urllib.parse.urlsplit(full_url).scheme.lower() not in ("http", "https"):
                continue
            seen.add(full_url)
            remaining = max_bytes - total_size
            if attempts >= MAX_ASSETS or remaining <= 0 or time.monotonic() >= deadline:
                truncated = True
                break
            attempts += 1
            try:
                _final, content, too_big = _fetch(session, full_url, remaining, deadline,
                                                  MAX_ASSET_REDIRECTS, partial_ok=False)
            except ScrapeBlocked:
                log.warning(f"scrape: asset داخلی/غیرمجاز نادیده گرفته شد ({urllib.parse.urlsplit(full_url).hostname!r})")
                continue
            except (ScrapeError, requests.RequestException):
                continue
            if too_big:
                truncated = True
                continue
            downloaded[full_url] = content
            total_size += len(content)

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("index.html", page)
        used_names = {"index.html"}
        for asset_url, content in downloaded.items():
            zf.writestr(_zip_entry_name(asset_url, used_names), content)
    return zip_buffer.getvalue(), len(downloaded) + 1, truncated


# ─── دامنه، پلن و سهمیه ───

def _get_domain(url: str) -> str:
    # فقط پیشوند دقیق «www.» حذف می‌شود (نه lstrip که هر w و . ابتدای نام را می‌برد).
    try:
        netloc = urllib.parse.urlparse(url).netloc.lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        return netloc
    except Exception:
        return ""


def _today_bounds(now: datetime = None) -> tuple:
    start = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    return start.isoformat(), (start + timedelta(days=1)).isoformat()


def _count_today(conn, user_id: int) -> int:
    start, end = _today_bounds()
    marks = ",".join("?" * len(UNCOUNTED_STATUSES))
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM scrape_requests WHERE user_id=? AND created_at>=? AND created_at<? "
        f"AND COALESCE(status,'pending') NOT IN ({marks})",
        (user_id, start, end, *UNCOUNTED_STATUSES)
    ).fetchone()
    return row["c"] if row else 0


def _today_scrape_count(user_id: int) -> int:
    """تعداد استخراج‌های امروز کاربر: همه‌ی درخواست‌ها (در حال اجرا، منتظر بازبینی، تحویل‌شده، ردشده،
    ناموفق) به‌جز مقصد غیرمجاز و خطای داخلی."""
    with get_db() as conn:
        return _count_today(conn, user_id)


def _get_scrape_limit(user_id: int) -> dict:
    """سقف استخراج بر اساس پلن مؤثر (انقضای گذشته → free؛ انقضای NULL = بدون انقضا)."""
    plan = get_effective_plan_key(user_id)
    limit = SCRAPE_LIMITS.get(plan, SCRAPE_LIMITS["free"]).copy()
    limit["plan"] = plan
    return limit


def reserve_scrape_request(user_id: int, url: str, domain: str, daily_limit: int, max_pending_reviews: int) -> tuple:
    """ثبت اتمی درخواست (status='running') پیش از هر دسترسی شبکه، تا پیام‌های هم‌زمان از سهمیه عبور نکنند.
    خروجی: (req_id, verified, None) یا (None, False, 'daily_limit' | 'pending_limit')."""
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if _count_today(conn, user_id) >= daily_limit:
            return None, False, "daily_limit"
        site = conn.execute(
            "SELECT verified FROM approved_sites WHERE domain=? AND is_active=1", (domain,)
        ).fetchone()
        verified = bool(site and site["verified"])
        if not verified:
            pending = conn.execute(
                "SELECT COUNT(*) AS c FROM scrape_requests WHERE user_id=? AND status='pending'", (user_id,)
            ).fetchone()["c"]
            if pending >= max_pending_reviews:
                return None, False, "pending_limit"
        cur = conn.execute(
            "INSERT INTO scrape_requests (user_id, url, domain, status, result_size, created_at) "
            "VALUES (?,?,?,'running',0,?)",
            (user_id, url, domain, now)
        )
        return cur.lastrowid, verified, None


def finish_scrape_request(req_id: int, status: str, result_size: int = 0, zip_path: str = None) -> bool:
    """پایان درخواست running: done / pending (بازبینی) / failed / blocked / error."""
    now = datetime.now().isoformat()
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE scrape_requests SET status=?, result_size=?, zip_path=?, "
            "approved_at=CASE WHEN ?='done' THEN ? ELSE approved_at END "
            "WHERE id=? AND status='running'",
            (status, int(result_size or 0), zip_path, status, now, req_id)
        )
    return cur.rowcount == 1


def normalize_scrape_url(text) -> str:
    """متن کاربر → URL (بدون scheme یعنی https://)."""
    url = (text or "").strip()
    if url and not _SCHEME_RE.match(url):
        url = "https://" + url
    return url


def get_scrape_request(req_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM scrape_requests WHERE id=?", (req_id,)).fetchone()
    return dict(row) if row else None


def update_scrape_status(req_id: int, from_status: str, to_status: str) -> bool:
    """تغییر وضعیت فقط اگر وضعیت فعلی from_status باشد."""
    with get_db() as conn:
        cur = conn.execute("UPDATE scrape_requests SET status=? WHERE id=? AND status=?",
                           (to_status, req_id, from_status))
    return cur.rowcount == 1


def approve_scrape_request(req_id: int, admin_id: int) -> bool:
    """پایان تأیید: approving → done و تأیید دائمی دامنه، در یک تراکنش."""
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT domain FROM scrape_requests WHERE id=? AND status='approving'", (req_id,)).fetchone()
        if not row:
            return False
        conn.execute(
            "INSERT INTO approved_sites (domain, approved_by, approved_at, is_active, verified) VALUES (?,?,?,1,1) "
            "ON CONFLICT(domain) DO UPDATE SET is_active=1, verified=1, approved_by=excluded.approved_by, "
            "approved_at=excluded.approved_at",
            (row["domain"], admin_id, now)
        )
        conn.execute("UPDATE scrape_requests SET status='done', approved_by=?, approved_at=? WHERE id=?",
                     (admin_id, now, req_id))
    return True


def reject_scrape_request(req_id: int):
    """رد اتمی (فقط pending). خروجی: ردیف درخواست یا None اگر قبلاً پردازش شده باشد."""
    return claim_scrape_review(req_id, "pending", "rejected")


def claim_scrape_review(req_id: int, from_status: str = "pending", to_status: str = "approving"):
    """تصاحب اتمی یک درخواست بازبینی (دو مدیر/دو کلیک فقط یک بار پردازش می‌کنند). خروجی: ردیف یا None."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM scrape_requests WHERE id=? AND status=?", (req_id, from_status)).fetchone()
        if not row:
            return None
        conn.execute("UPDATE scrape_requests SET status=? WHERE id=?", (to_status, req_id))
        return dict(row)


def remove_review_file(zip_path) -> None:
    """حذف فایل zip بازبینی (نبودن فایل خطا نیست)."""
    if not zip_path:
        return
    try:
        Path(zip_path).unlink(missing_ok=True)
    except OSError as e:
        log.warning(f"حذف فایل بازبینی scrape ناموفق: {type(e).__name__}")


def expire_stale_scrape_requests(now: datetime = None) -> int:
    """درخواست‌های بازبینی قدیمی‌تر از REVIEW_TTL → 'expired' (و حذف zip)؛ running رهاشده (کرش) → 'error'.
    خروجی: تعداد ردیف‌های تغییرکرده."""
    now = now or datetime.now()
    review_cutoff = (now - REVIEW_TTL).isoformat()
    running_cutoff = (now - STALE_RUNNING_TTL).isoformat()
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        stale = conn.execute(
            "SELECT id, zip_path FROM scrape_requests WHERE status='pending' AND created_at<?", (review_cutoff,)
        ).fetchall()
        conn.execute("UPDATE scrape_requests SET status='expired' WHERE status='pending' AND created_at<?",
                     (review_cutoff,))
        cur = conn.execute("UPDATE scrape_requests SET status='error' WHERE status='running' AND created_at<?",
                           (running_cutoff,))
        changed = len(stale) + cur.rowcount
    for row in stale:
        remove_review_file(row["zip_path"])
    return changed
