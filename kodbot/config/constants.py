"""
ثابت‌های ثابت برنامه (بدون وابستگی به محیط اجرا).
"""

import re


MAX_RESTART_ATTEMPTS = 5
RESTART_COOLDOWN = 300  # ۵ دقیقه بین تلاش‌های راه‌اندازی مجدد
DEFAULT_HELP_GUIDE = (
    "❓ *راهنمای کدبات*\n\n"
    "با کدبات می‌توانید ربات پایتونی خود را روی سرور مستقر (دیپلوی) کنید،\n"
    "کتابخانه نصب کنید، و از دستیار کد و ابزارهای هوش مصنوعی استفاده کنید.\n\n"
    "برای شروع، از منوی *دستیار کد* گزینه *استقرار جدید* را انتخاب کنید.\n"
    "در صورت هرگونه سوال، از دکمه *ارتباط با ادمین* استفاده کنید."
)
IRAN_MIRRORS = [
    {"name": "ArvanCloud", "url": "https://mirror.arvancloud.ir/pypi/simple/"},
    {"name": "MobinHost", "url": "https://mirror.mobinhost.com/pypi/simple/"},
    {"name": "Shatel", "url": "https://mirror.shatel.ir/pypi/"},
    {"name": "CDN.ir", "url": "https://mirror.cdn.ir/repository/pypi/simple/"},
    {"name": "Liara", "url": "https://liara.ir/mirrors/pypi/simple/"},
    {"name": "IranServer", "url": "https://mirror.iranserver.com/pypi/simple/"},
    {"name": "Chabokan", "url": "https://mirror.chabokan.net/pypi/simple/"},
    {"name": "Chabokan2", "url": "https://mirror2.chabokan.net/pypi/simple/"},
    {"name": "Parsdev", "url": "https://mirror.parsdev.com/pypi/simple/"},
    {"name": "Abrha", "url": "https://repo.abrha.net/pypi/simple/"},
    {"name": "AtlantisCloud", "url": "https://mirror.atlantiscloud.ir/pypi/simple/"},
    {"name": "Faraso", "url": "https://mirror.faraso.org/pypi/simple/"},
    {"name": "Rasanegaar", "url": "https://mirror.rasanegaar.com/pypi/simple/"},
    {"name": "KubarCloud", "url": "https://mirrors.kubarcloud.com/pypi/simple/"},
    {"name": "Pardisco", "url": "https://mirrors.pardisco.co/pypi/simple/"},
    {"name": "HyperClouds", "url": "https://mirrors.hyperclouds.ir/pypi/simple/"},
    {"name": "AminiDC", "url": "https://mirror.aminidc.com/pypi/simple/"},
    {"name": "ITO", "url": "https://repo.ito.gov.ir/pypi/simple/"},
    {"name": "IUT", "url": "https://repo.iut.ac.ir/pypi/simple/"},
    {"name": "HamDocker", "url": "https://hub.hamdocker.ir/pypi/simple/"},
]
# ایندکس رسمی PyPI؛ همراه IRAN_MIRRORS تنها ایندکس‌های مجاز pip (services.hosting.requirements.is_allowed_index_url).
PYPI_INDEX_URL = "https://pypi.org/simple/"

# نام import → نام توزیع pip برای ماژول‌هایی که این دو متفاوت‌اند (اسکن import ربات‌ها).
# فقط نگاشت‌های قطعی؛ نام‌های بیرون از این جدول همان نام ماژول فرض می‌شوند.
IMPORT_TO_DISTRIBUTION = {
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "yaml": "PyYAML",
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "bs4": "beautifulsoup4",
    "telegram": "python-telegram-bot",
    "telebot": "pyTelegramBotAPI",
    "dotenv": "python-dotenv",
    "dateutil": "python-dateutil",
    "jwt": "PyJWT",
    "Crypto": "pycryptodome",
    "OpenSSL": "pyOpenSSL",
    "serial": "pyserial",
    "docx": "python-docx",
    "pptx": "python-pptx",
    "fitz": "PyMuPDF",
    "socks": "PySocks",
    "nacl": "PyNaCl",
    "attr": "attrs",
    "MySQLdb": "mysqlclient",
    "magic": "python-magic",
    "slugify": "python-slugify",
    "multipart": "python-multipart",
    "jose": "python-jose",
    "decouple": "python-decouple",
    "Levenshtein": "python-Levenshtein",
    "discord": "discord.py",
}
STDLIB_MODULES = {
    'abc', 'aifc', 'argparse', 'array', 'ast', 'asynchat', 'asyncio', 'asyncore',
    'atexit', 'audioop', 'base64', 'bdb', 'binascii', 'bisect', 'builtins',
    'bz2', 'calendar', 'cgi', 'cgitb', 'chunk', 'cmath', 'cmd', 'code', 'codecs',
    'codeop', 'collections', 'colorsys', 'compileall', 'concurrent', 'configparser',
    'contextlib', 'contextvars', 'copy', 'copyreg', 'cProfile', 'csv', 'ctypes',
    'curses', 'dataclasses', 'datetime', 'dbm', 'decimal', 'difflib', 'dis',
    'distutils', 'doctest', 'email', 'encodings', 'enum', 'errno', 'faulthandler',
    'fcntl', 'filecmp', 'fileinput', 'fnmatch', 'fractions', 'ftplib', 'functools',
    'gc', 'getopt', 'getpass', 'gettext', 'glob', 'grp', 'gzip', 'hashlib',
    'heapq', 'hmac', 'html', 'http', 'idlelib', 'imaplib', 'imghdr', 'imp',
    'importlib', 'inspect', 'io', 'ipaddress', 'itertools', 'json', 'keyword',
    'linecache', 'locale', 'logging', 'lzma', 'mailbox', 'marshal',
    'math', 'mimetypes', 'mmap', 'modulefinder', 'multiprocessing', 'netrc',
    'nntplib', 'numbers', 'operator', 'optparse', 'os', 'pathlib', 'pdb',
    'pickle', 'pickletools', 'pipes', 'pkgutil', 'platform', 'plistlib',
    'poplib', 'posix', 'posixpath', 'pprint', 'profile', 'pstats', 'pty',
    'pwd', 'py_compile', 'pydoc', 'queue', 'quopri', 'random', 're',
    'readline', 'reprlib', 'resource', 'rlcompleter', 'runpy', 'sched',
    'secrets', 'select', 'selectors', 'shelve', 'shlex', 'shutil', 'signal',
    'site', 'smtpd', 'smtplib', 'sndhdr', 'socket', 'socketserver',
    'sqlite3', 'ssl', 'stat', 'statistics', 'string', 'stringprep', 'struct',
    'subprocess', 'sunau', 'symtable', 'sys', 'sysconfig', 'syslog',
    'tabnanny', 'tarfile', 'telnetlib', 'tempfile', 'termios', 'textwrap',
    'threading', 'time', 'timeit', 'token', 'tokenize', 'trace', 'traceback',
    'tracemalloc', 'tty', 'types', 'typing', 'unicodedata', 'unittest',
    'urllib', 'uuid', 'venv', 'warnings', 'wave', 'weakref', 'webbrowser',
    'wsgiref', 'xml', 'xmlrpc', 'zipapp', 'zipfile', 'zipimport', 'zlib',
    '_thread', '__future__', 'zoneinfo', 'tomllib',
}
MB = 1024 * 1024
STAGING_MAX_AGE_HOURS = 24
BOT_BACKUPS_KEEP = 5

# فایل‌های دیتابیس: پسوندها و فایل‌های جانبی SQLite (WAL / SHM / journal)
DB_EXTENSIONS = (".db", ".sqlite", ".sqlite3")
DB_SIDE_SUFFIXES = ("-wal", "-shm", "-journal")
DB_SCAN_MAX_DEPTH = 3     # حداکثر عمق پوشه‌ها (زیر پوشه‌ی ربات) برای جست‌وجوی فایل دیتابیس

# موارد دورریختنی هنگام استخراج zip
ZIP_JUNK_DIRS = {"__MACOSX", "__pycache__", ".git", ".venv", "venv", "node_modules"}
ZIP_JUNK_FILES = {".DS_Store"}
ZIP_JUNK_SUFFIXES = (".pyc",)

# اولویت نقطه‌ی ورود پروژه
ENTRY_PRIORITY = ("main.py", "bot.py", "app.py", "run.py", "__main__.py")

# متغیرهای محیطی ربات
ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,31}$")
MAX_ENV_VARS_PER_BOT = 50
MAX_ENV_VALUE_BYTES = 4096
MAX_ENV_FILE_BYTES = 64 * 1024
FORBIDDEN_ENV_KEYS = {"PATH", "LD_PRELOAD", "LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONSTARTUP"}
FORBIDDEN_ENV_PREFIXES = ("KODBOT_",)

# اسرار خود کدبات که نباید به پروسه‌ی ربات کاربر برسد
KODBOT_SECRET_KEYS = {"BOT_TOKEN", "PAYMENT_TOKEN", "ADMIN_IDS"}
KODBOT_SECRET_PREFIXES = ("RAILWAY_",)
KODBOT_SECRET_WORDS = ("TOKEN", "SECRET", "PASSWORD", "API_KEY", "PRIVATE", "CREDENTIAL")

# متغیرهای زیرساختی که مثل قبل باید به ربات برسند (حتی اگر الگوی اسرار را داشته باشند)
INFRA_ENV_KEYS = {"PATH", "HOME", "LANG", "LANGUAGE", "LC_ALL", "LD_LIBRARY_PATH", "PORT",
                  "PUBLIC_BASE_URL", "PYTHONPATH", "TZ", "TERM", "USER", "LOGNAME", "SHELL", "TMPDIR"}
INFRA_ENV_PREFIXES = ("SSL_CERT_", "LC_")

# وضعیت‌هایی که اجازه‌ی آپدیت / استقرار دوباره / ری‌استارت دارند
MANAGEABLE_STATUSES = ("running", "stopped", "error")
