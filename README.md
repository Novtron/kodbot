<div align="center">

# 🤖 KodBot

**Host, deploy and manage Python bots — directly from a chat.**
One self-hosted platform for **Bale** and **Telegram**.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Bale](https://img.shields.io/badge/Bale-Bot%20API-2BB673?style=for-the-badge)](https://ble.ir/kodbot)
[![Telegram](https://img.shields.io/badge/Telegram-Bot%20API-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://core.telegram.org/bots)
[![Tests](https://img.shields.io/badge/Tests-370%20passing-brightgreen?style=for-the-badge)](tests)
[![Architecture](https://img.shields.io/badge/Architecture-Modular-blue?style=for-the-badge)](ARCHITECTURE.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](#-license)

<br/>

> **KodBot** is an open-source chat bot that works as a tiny hosting platform. Users send a Python bot
> (a `.py` file or a `.zip` project) in a conversation, and KodBot installs its dependencies, runs it as an
> isolated process, keeps it alive, and lets the owner manage it — logs, environment variables, database,
> backups, updates — without ever touching a server.

<br/>

[🚀 Features](#-features) · [🏛️ Architecture](#-architecture) · [⚙️ Installation](#-installation) · [🔧 Configuration](#-configuration) · [🧪 Testing](#-testing) · [🤝 Contributing](#-contributing)

</div>

---

## 📌 Table of Contents

- [About](#-about)
- [Platform Support](#-platform-support)
- [Features](#-features)
- [How It Works](#-how-it-works)
- [Architecture](#-architecture)
- [Project Structure](#-project-structure)
- [Installation](#-installation)
- [Configuration](#-configuration)
- [Security Model](#-security-model)
- [Usage](#-usage)
- [Testing](#-testing)
- [Project Facts](#-project-facts)
- [Documentation](#-documentation)
- [Contributing](#-contributing)
- [License](#-license)
- [Maintainer](#-maintainer)

---

## 🧩 About

Running a small Python bot 24/7 normally means renting a VPS, setting up SSH, installing packages, writing a
service file and watching logs by hand. KodBot removes all of that. The whole workflow — upload, install,
run, monitor, update, back up — happens inside a chat conversation.

It is built for students, hobbyists and small communities who want their bots online without any DevOps
knowledge, and for operators who want to run such a service for others with plans, payments and an admin
panel included.

---

## 🌐 Platform Support

KodBot talks to a **Bot API** over HTTPS using long polling (`getUpdates`). Bale's Bot API follows the same
shape as Telegram's, so one codebase and one set of documentation covers both.

| Platform | Status | Notes |
|---|---|---|
| **Bale** | ✅ Native target | Used in production. API host: `tapi.bale.ai`. Public bot: [ble.ir/kodbot](https://ble.ir/kodbot), channel: [ble.ir/koddan](https://ble.ir/koddan). |
| **Telegram** | 🔄 API-compatible | Same method names and update format. Point `BASE_URL` / `FILE_BASE_URL` in [`kodbot/config/settings.py`](kodbot/config/settings.py) to `api.telegram.org` and use a [@BotFather](https://t.me/BotFather) token. The automated tests run against a recorded fake client, not against Telegram itself. |

All platform-specific code lives in the `kodbot/bale/` package (HTTP client, safe messaging, keyboards) and in
the URL constants of `settings.py`, so switching platforms never touches business logic.

---

## ✨ Features

### 🚀 Bot Hosting
- **Deploy from a chat** — upload a single `.py` file or a `.zip` project; KodBot detects the entry point.
- **Automatic dependency handling** — detects imports and installs requirements, with PyPI mirror fallback.
- **Process lifecycle** — start, stop, restart, redeploy and delete from inline buttons.
- **Safe updates** — new code is applied with an automatic backup and rollback on failure.
- **Watchdog** — crashed bots are restarted automatically with a bounded retry policy.
- **Logs** — view the tail of stdout/stderr or export a styled HTML log.
- **Environment variables** — per-bot variables managed from the chat, injected into a sanitized process environment.
- **Database tools** — list, export, reset, replace and back up the SQLite files of a hosted bot.
- **Backups** — code and database snapshots with restore.
- **Admin approval flow** — deployments and updates can require review by an administrator.

### 💳 Plans, Payments & Growth
- **Plan tiers** — Free, Basic, Professional and Enterprise, each with limits on bots, code size, memory,
  libraries, log retention, support tickets and bandwidth. Prices and limits are editable from the admin panel.
- **In-chat payments** — server-side invoices (valid for one hour), idempotent payment handling and
  automatic subscription activation. Unmatched or duplicate payments are stored for review and reported to admins.
- **Discount codes** — validated and applied at checkout.
- **Points & invites** — referral links, invite tracking and a points shop.
- **Mandatory channel membership** — optional gate with cached verification.

### 🧰 Developer Tools
- **Library installer** — install packages or submit a custom library for the user's bots.
- **Web assistant** — build, preview and download small HTML/CSS/JS projects with ready-made templates.
- **Website fetcher** — download a site as a zip, with SSRF protection and daily limits.
- **Fun tools** — emoji mixing, Unicode styling and emoji-to-GIF.

### 🏪 Community
- **Bot Store** — browse and install community-shared bots.
- **Challenges & lottery** — gamified weekly activities with winners announced automatically.
- **Support tickets** — user-side tickets with an admin response flow.
- **Broadcast** — platform-wide announcements (text and media) with delivery tracking.

### 🛠️ Administration
- **Role-based admin panel** — users, bots, finance, requests, settings, statistics, content and communication.
- **Reports** — weekly statistics and winners, terminal output as PDF, Jalali (Persian) calendar dates.
- **Internal media server** — serves public media files and exposes `GET /health` for health checks.

---

## 🔄 How It Works

```
 User uploads bot.zip
        │
        ▼
 ┌───────────────┐   validate    ┌────────────────┐   install    ┌─────────────────┐
 │ Bot API       │──────────────▶│ Staging area   │─────────────▶│ Requirements    │
 │ (getUpdates)  │   plan limits │ safe zip unpack│   packages   │ detection       │
 └───────────────┘               └────────────────┘              └────────┬────────┘
                                                                          │
        ┌─────────────────────────────────────────────────────────────────┘
        ▼
 ┌───────────────┐   approve     ┌────────────────┐   spawn      ┌─────────────────┐
 │ Admin review  │──────────────▶│ Project folder │─────────────▶│ Isolated process│
 │ (optional)    │               │ + manifest     │   limits     │ (own uid, env)  │
 └───────────────┘               └────────────────┘              └────────┬────────┘
                                                                          │
                                  logs · env · DB · backups · watchdog ◀──┘
```

**Update pipeline.** Every update from `getUpdates` is submitted to a thread pool and handled by
`process_update`:

1. **Message** → user registration → block check → `/start`, `/menu`, `/help` → conversation state
   lookup → domain routing (hosting → libraries → commerce → community → admin → web → fun) → fallback menu.
2. **Callback query** → answered immediately → block check → domain callback tables.
3. **Payment events** (`pre_checkout_query`, `successful_payment`) → commerce handlers.

Each domain owns a routing table; a route returns `NOT_HANDLED` when it does not recognise the input, and the
router moves on to the next domain. Routes never overlap, which is verified by the test suite.

---

## 🏛️ Architecture

KodBot is a layered, single-process application. **A module may only import from its own layer or lower
ones** — this rule, and the absence of circular imports, is enforced automatically by
[`tests/test_architecture.py`](tests/test_architecture.py).

```
 ┌───────────────────────────────────────────────────────────────┐
 │ kodbot_poro_max.py   entry point (banner + main())            │
 ├───────────────────────────────────────────────────────────────┤
 │ app        update loop, watchdog / scheduler / media startup  │  L10
 │ tasks      watchdog, weekly scheduler                         │  L9
 │ handlers   router + routes/<domain> + domain handlers         │  L8
 │ services   domain logic (hosting/*, payments, points, ...)    │  L7
 │ ui         shared menus                                       │  L6
 │ access     admins, membership/activation, plan limits         │  L5
 │ bale·media Bot API client, keyboards · media HTTP server      │  L4
 │ db         connection, schema/migrations, users/settings/state│  L3
 │ core       runtime registries, background execution           │  L2
 │ config·utils  env settings, constants, paths, plans · helpers │  L1
 │ core.logger  logging setup (secrets are masked)               │  L0
 └───────────────────────────────────────────────────────────────┘
```

**Design principles**

- **Handlers are thin, services hold the logic.** Handlers parse chat input and render replies; services are
  independent of the chat layer and easy to test.
- **Fail closed.** Missing admins, missing payment tokens or a missing uid configuration never silently fall
  back to something permissive.
- **Everything persistent lives under one directory** (`DATA_DIR`): database, hosted bots, logs, backups, media.
- **Per-bot locks and maintenance mode** prevent concurrent operations on the same hosted bot.
- **SQLite with WAL-friendly settings**, a connection helper with timeouts, and idempotent schema migrations.
- **Secrets are registered with the logger** so tokens never appear in log output.

---

## 🗂️ Project Structure

```
kodbot_poro_max.py          # entry point — `python kodbot_poro_max.py`
requirements.txt            # requests, beautifulsoup4
ARCHITECTURE.md             # full architecture & developer guide
REFACTORING_REPORT.md       # modularization report
docs/LEGACY_MAP.md          # old single-file → new module map
tests/                      # unit, integration and architecture tests
tools/parity_check.py       # behavioral comparison with the legacy version
kodbot/
├── app.py                  # composition root: update loop, background services
├── config/                 # settings (env), constants, paths, plans
├── core/                   # logger, runtime registries, background executor
├── db/                     # connection, schema & migrations, users, settings, FSM state
├── bale/                   # Bot API client, safe messaging, keyboards
├── media/                  # internal HTTP media server + /health
├── access/                 # admins, mandatory-channel membership, plan limits
├── ui/                     # shared menus
├── utils/                  # file helpers, Jalali calendar
├── services/               # domain logic
│   ├── hosting/            #   deploy, process, requirements, env vars, databases, backups, logs, updates
│   └── …                   #   payments, points, invites, lottery, discounts, broadcast, reports, web_scrape
├── handlers/               # user & admin interfaces
│   ├── router.py           #   main update router
│   ├── routes/             #   per-domain routing tables
│   ├── hosting/ admin/ commerce/ community/ web/
│   └── …                   #   start, libraries, fun
└── tasks/                  # watchdog and weekly scheduler
```

---

## ⚙️ Installation

### Prerequisites

- Python **3.10 or newer**
- A bot token — from [Bale](https://ble.ir/) (via the bot-creation bot) or from [@BotFather](https://t.me/BotFather) on Telegram
- Your numeric user ID, to become the main administrator

### 1. Clone

```bash
git clone https://github.com/Novtron/kodbot.git
cd kodbot
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Set environment variables

```bash
export BOT_TOKEN="your_bot_token"
export ADMIN_IDS="123456789"        # comma / space / semicolon separated
export DATA_DIR="./data"            # persistent storage (default: /app/data)
```

### 4. Run

```bash
python kodbot_poro_max.py
```

The database is created and migrated automatically on first start — there is no separate init step.

### Deploy on Railway

1. Create a service from this repository. No Dockerfile or Procfile is needed; set the start command to
   `python kodbot_poro_max.py`.
2. Add the variables `BOT_TOKEN` and `ADMIN_IDS`.
3. Attach a **Volume** and mount it at `/app/data` (or set `DATA_DIR` to the mount path). Without a volume,
   all data is lost on every deploy — KodBot logs a warning when it starts with a fresh database.
4. Run **exactly one replica**: polling, locks and the background job queue live inside a single process.
5. Use `GET /health` as the health-check path.

---

## 🔧 Configuration

| Variable | Required | Purpose |
|---|---|---|
| `BOT_TOKEN` | ✅ | Bot token. The app exits with a critical error if it is missing. |
| `ADMIN_IDS` | ✅ | Numeric IDs of main administrators. There is **no built-in default admin**. Admins added from the panel are stored in the database. |
| `PAYMENT_TOKEN` | – | Payment provider token. A value saved in the admin panel takes priority. With no token, a built-in test token is used and admins are warned at every start. |
| `DATA_DIR` | – | Persistent directory. Default `/app/data`. |
| `PORT` | – | Media server port. Default `8080` (set automatically on Railway). |
| `PUBLIC_BASE_URL` | – | Public service URL, used to build absolute media links. |
| `KODBOT_BOT_UID_BASE` | – | Run every hosted bot under its own uid (`base + bot_id`). Requires running KodBot as root. |
| `KODBOT_BOT_UID` / `KODBOT_BOT_GID` | – | Use one shared uid/gid for all hosted bots. |
| `MEDIA_RETENTION_HOURS` | – | Delete media files older than N hours. Default `0` (keep forever). |
| `MAX_ZIP_MB`, `MAX_ZIP_FILES`, `MAX_UNZIPPED_MB`, `MAX_ZIP_RATIO`, `BALE_UPLOAD_LIMIT_MB`, `MAX_DB_UPLOAD_MB` | – | Upload and deployment limits (positive integers; invalid values fall back to defaults). |

Runtime settings — required channels, invite link and count, prices, payment token — are stored in the
database through the admin panel and survive restarts.

---

## 🛡️ Security Model

Hosting other people's code is the riskiest thing a bot can do, so KodBot is defensive by default.

- **Process isolation** — set `KODBOT_BOT_UID_BASE` (run as root) so each hosted bot gets its own uid and cannot
  read `kodbot.db`. If isolation variables are set but KodBot is not root, bots refuse to start (fail closed).
- **Resource limits** — memory, process-count and plan-based limits are applied to every hosted process.
- **Sanitized environment** — hosted bots receive only an allow-listed environment, never KodBot's own secrets.
- **Safe archive extraction** — zip-slip protection, file-count, size and compression-ratio limits.
- **SSRF protection** — the website fetcher validates every redirect target manually.
- **Payments** — server-side invoices, one-hour expiry, idempotent charge IDs, review queue for mismatches.
- **No dynamic evaluation** — the code base contains no `eval`, `exec` or `shell=True`.
- **Media server** — public by design; connections are capped and sockets time out. Anything in
  `DATA_DIR/media` is reachable by its file name, so never store private files there.

> Run KodBot as a separate service from other sensitive systems and keep the volume private.

---

## 🖥️ Usage

### For users

| Action | Description |
|---|---|
| `/start` | Register and open the main menu |
| `/menu` | Return to the main menu |
| `/help` | Show the help guide |
| **Code assistant → New deployment** | Upload a `.py` / `.zip` project and follow the prompts |
| **My bots** | Start, stop, restart, update, view logs, edit variables, manage the database |
| **Libraries** | Install a package or submit a custom library |
| **Subscription** | Compare plans, pay, apply discount codes |
| **Bot Store · Challenges · Points** | Community features |
| **Support** | Open and follow tickets |

### For administrators

The admin panel provides user and subscription management, approval of deployments and updates, finance and
discount tools, global settings, broadcast messages, challenge and lottery management, store moderation,
statistics and ticket handling.

---

## 🧪 Testing

```bash
python -m unittest discover -s tests -v
```

The suite contains **370 tests** (smoke, services, architecture rules and regression tests for every fixed
defect). Tests never touch real data or the real API: `tests/_bootstrap.py` points `DATA_DIR` to a fresh
temporary directory, sets test credentials, and `tests/_fakes.py` records all HTTP calls instead of sending them.
Import `tests/_bootstrap.py` first in any new test file.

---

## 📊 Project Facts

| Metric | Value |
|---|---|
| 🐍 Language | Python 3.10+ |
| 📝 Package size | ~19,000 lines in 100 modules |
| 🧪 Automated tests | 370 |
| 🧱 Architecture | 11 layers, enforced by tests |
| 📦 External dependencies | `requests`, `beautifulsoup4` |
| 🗄️ Storage | SQLite |
| 🌐 Platforms | Bale, Telegram (API-compatible) |

---

## 📚 Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — layers, routing, shared state, developer guide
- [`REFACTORING_REPORT.md`](REFACTORING_REPORT.md) — how the single-file bot was modularized
- [`docs/LEGACY_MAP.md`](docs/LEGACY_MAP.md) — definition-by-definition map from the old file to the new modules

---

## 🤝 Contributing

Contributions are welcome — bug reports, fixes and ideas alike.

1. **Fork** the repository
2. Create a branch: `git checkout -b feature/your-feature`
3. Make your change and **add a test** for it
4. Run `python -m unittest discover -s tests`
5. Commit with a clear message, push, and open a **Pull Request** against `main`

Guidelines: follow [PEP 8](https://peps.python.org/pep-0008/), respect the layer rule (import only from the
same or lower layers), keep handlers thin, and update the docs when behaviour changes.

Found a bug? Open an [issue](https://github.com/Novtron/kodbot/issues) with steps to reproduce, expected and
actual behaviour, and your Python version and OS.

---

## 📄 License

Released under the **MIT License**. You may use, copy, modify, merge, publish, distribute, sublicense and sell
copies of the software, provided the copyright and permission notice is included in all copies or substantial
portions of it.

---

## 👤 Maintainer

<div align="center">

**KodBot** is designed and maintained by

### [@Novtron](https://github.com/Novtron)

*Architect and project lead*

If KodBot is useful to you, a ⭐ on [GitHub](https://github.com/Novtron/kodbot) helps others find it.

<br/>

**Made with ❤️ for developers who just want their code to run.**

</div>
