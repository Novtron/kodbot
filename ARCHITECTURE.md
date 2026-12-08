# معماری کدبات (نسخه‌ی ماژولار)

> اصل طلایی این بازطراحی: **معماری تغییر کرد، رفتار نه.**
> بدنه‌ی همه‌ی ۵۰۶ تعریف سطح بالای نسخه‌ی قبلی (توابع، کلاس‌ها، ثابت‌ها) بدون تغییر منتقل شده است؛
> جزئیات و شواهد در `REFACTORING_REPORT.md`.

## ۱. نمای کلی

کدبات یک ربات Bale است که با long-polling (`getUpdates`) کار می‌کند و این قابلیت‌ها را دارد:
میزبانی ربات‌های پایتونی کاربران (استقرار، اجرا، آپدیت، دیتابیس، متغیرهای محیطی، بکاپ، watchdog)،
نصب کتابخانه، پلن و پرداخت، امتیاز/دعوت، چالش و قرعه‌کشی، تیکت، فروشگاه ربات، دستیار وب، سرگرمی، پنل مدیریت
و یک Media Server داخلی (HTTP) برای فایل‌های عمومی و health check.

فناوری‌ها همان قبلی هستند: Python 3.10+، `requests`، SQLite (`sqlite3`)، `threading`، `http.server`.
هیچ فریمورک یا کتابخانه‌ی تازه‌ای اضافه نشده است.

## ۲. لایه‌ها

```
 ┌─────────────────────────────────────────────────────────────┐
 │ kodbot_poro_max.py  (نقطه‌ی ورود؛ بنر + main())              │
 ├─────────────────────────────────────────────────────────────┤
 │ app            حلقه‌ی getUpdates، راه‌اندازی watchdog/scheduler/media │  لایه ۱۰
 │ tasks          کارهای پس‌زمینه: watchdog، زمان‌بند هفتگی        │  لایه ۹
 │ handlers       router + routes/<domain> + هندلرهای هر دامنه    │  لایه ۸
 │ services       منطق دامنه (hosting/*، پرداخت، امتیاز، ...)      │  لایه ۷
 │ ui             منوهای مشترک (منوی اصلی، پیام عضویت)            │  لایه ۶
 │ access         مدیران، عضویت/فعال‌سازی، محدودیت پلن            │  لایه ۵
 │ bale · media   کلاینت Bot API، کیبوردها · سرور رسانه          │  لایه ۴
 │ db             اتصال، schema/migration، users/settings/state   │  لایه ۳
 │ core           runtime registries، اجرای پس‌زمینه             │  لایه ۲
 │ config · utils تنظیمات env، ثابت‌ها، مسیرها، پلن‌ها · ابزارها    │  لایه ۱
 │ core.logger    پیکربندی logging                               │  لایه ۰
 └─────────────────────────────────────────────────────────────┘
```

**قانون وابستگی:** هر ماژول فقط از لایه‌ی هم‌سطح یا پایین‌تر import می‌کند. این قانون و نبود import دوری
در `tests/test_architecture.py` به‌صورت خودکار بررسی می‌شود.

## ۳. ساختار پوشه‌ها

عدد داخل پرانتز تعداد خطوط فایل است.

```
kodbot_poro_max.py                      # نقطه‌ی ورود (همان نام و دستور اجرای قبلی)
requirements.txt                        # وابستگی‌های خارجی (requests، beautifulsoup4)
ARCHITECTURE.md · REFACTORING_REPORT.md · README.md
docs/LEGACY_MAP.md                      # نقشه‌ی تعریف به تعریف: نسخه‌ی قدیمی → ماژول جدید
tests/                                  # تست‌های معماری، سرویس‌ها و smoke
tools/parity_check.py                   # مقایسه‌ی رفتاری نسخه‌ی قدیمی و جدید
kodbot/                                 # کدبات — ربات مدیریت کامل بله (نسخه‌ی ماژولار).
  access/                               # کنترل دسترسی: مدیران، عضویت/فعال‌سازی و محدودیت پلن.
    admins.py                           # (28) مدیریت فهرست مدیران و بررسی دسترسی مدیر.
    membership.py                       # (87) کانال‌های اجباری، بررسی عضویت و شرایط فعال‌سازی کاربر.
    plans.py                            # (50) بررسی محدودیت‌های پلن کاربر.
  app.py                                # (115) Composition root: حلقه‌ی اصلی دریافت آپدیت و راه‌اندازی سرویس‌های پس‌زمینه.
  bale/                                 # ارتباط با Bot API بله.
    client.py                           # (82) کلاینت HTTP برای Bot API بله (ارسال/ویرایش پیام، فایل، دریافت آپدیت).
    keyboards.py                        # (34) ساخت کیبوردهای inline و شیشه‌ای.
    messaging.py                        # (46) ارسال امن پیام (fallback بدون Markdown) و ارسال فایل‌های بزرگ.
  config/                               # پیکربندی: متغیرهای محیطی، ثابت‌ها، مسیرها و پلن‌ها.
    constants.py                        # (105) ثابت‌های ثابت برنامه (بدون وابستگی به محیط اجرا).
    paths.py                            # (71) مسیرهای ذخیره‌سازی روی دیسک پایدار (Volume ریلوای) و ساخت پوشه‌ها در زمان import.
    plans.py                            # (149) تعریف پلن‌ها و آیتم‌های فروشگاه. PLANS در زمان اجرا با قیمت‌های ذخیره‌شده به‌روز می‌شود
    settings.py                         # (38) تنظیمات خوانده‌شده از متغیرهای محیطی و تنظیمات قابل‌تغییر در زمان اجرا.
  core/                                 # زیرساخت مشترک: logger، وضعیت پروسه‌ها و اجرای پس‌زمینه.
    background.py                       # (18) اجرای عملیات طولانی در Thread پس‌زمینه با ثبت خطا.
    logger.py                           # (14) پیکربندی logging و logger مشترک کل برنامه (`log`).
    runtime.py                          # (12) رجیستری‌های در حافظه‌ی پروسه‌های ربات‌های کاربران (مشترک بین سرویس‌ها و watchdog).
  db/                                   # لایه‌ی دسترسی به دیتابیس اصلی کدبات.
    connection.py                       # (15) ساخت اتصال SQLite به دیتابیس اصلی کدبات.
    schema.py                           # (458) ساخت جداول و مهاجرت‌های سازگار رو به عقب دیتابیس (بدون تغییر نسبت به نسخه‌ی قبلی).
    settings_store.py                   # (42) خواندن/نوشتن تنظیمات key-value در جدول admin_settings.
    user_state.py                       # (33) ذخیره‌ی وضعیت FSM هر کاربر در دیتابیس.
    users.py                            # (29) دسترسی به جدول users.
  handlers/                             # هندلرهای آپدیت بله (لایه‌ی ارائه).
    admin/                              # پنل مدیریت.
      bot_store.py                      # (133) بررسی و تأیید/رد فروشگاه ربات.
      bots.py                           # (159) مدیریت ربات‌ها از پنل مدیر.
      communication.py                  # (52) پیام همگانی.
      content.py                        # (103) ویرایش اخبار، درباره ما و راهنما.
      engagement.py                     # (70) مدیریت چالش‌ها و قرعه‌کشی.
      finance.py                        # (186) اشتراک‌ها، درآمد، توکن پرداخت و تخفیف‌ها.
      libraries.py                      # (97) مدیریت کتابخانه‌ها از پنل مدیر.
      managers.py                       # (185) مدیریت مدیران و کانال‌های اجباری.
      panel.py                          # (92) پنل مدیریت و زیرمنوهای آن.
      requests.py                       # (158) درخواست‌های در انتظار و تأیید/رد درخواست سازمانی.
      settings.py                       # (128) تنظیمات ربات: کانال، لینک دعوت، تعداد دعوت و قیمت‌ها.
      stats.py                          # (141) آمار لحظه‌ای و داشبورد آمار.
      tickets.py                        # (74) مدیریت تیکت‌ها.
      users.py                          # (284) مدیریت کاربران.
    commerce/                           # رابط فروشگاه و اشتراک.
      shop.py                           # (90) فروشگاه آیتم با امتیاز.
      subscription.py                   # (219) اشتراک، پرداخت و ارتقای پلن.
    community/                          # امکانات سمت کاربر.
      bot_store.py                      # (185) فروشگاه ربات سمت کاربر.
      challenges.py                     # (225) چالش‌ها و قرعه‌کشی‌های سمت کاربر.
      enterprise.py                     # (17) شروع درخواست پنل سازمانی.
      info.py                           # (62) اخبار، درباره ما، راهنما و منوهای اطلاعاتی.
      profile.py                        # (146) امتیازها، پروفایل، کاربران برتر و «درباره من».
      tickets.py                        # (51) تیکت پشتیبانی سمت کاربر.
    fun.py                              # (247) سرگرمی: ترکیب ایموجی، یونیکد و ایموجی به GIF.
    hosting/                            # رابط کاربری مدیریت ربات‌ها.
      bots.py                           # (430) منوی ربات‌ها، اطلاعات ربات، توقف/ری‌استارت/استقرار دوباره/حذف.
      common.py                         # (75) ثابت‌ها و توابع مشترک هندلرهای مدیریت ربات.
      database.py                       # (442) رابط مدیریت دیتابیس ربات (کاربر و مدیر).
      deploy.py                         # (325) جریان استقرار ربات جدید و تأیید/رد آن توسط مدیر.
      env.py                            # (245) رابط مدیریت متغیرهای محیطی ربات.
      update.py                         # (410) جریان آپدیت ربات موجود و تأیید/رد آن توسط مدیر.
      upload.py                         # (262) آپلود پروژه (.py / .zip / فایل جانبی) — مشترک بین استقرار جدید و آپدیت.
    libraries.py                        # (245) هندلرهای نصب کتابخانه و کتابخانه‌ی اختصاصی.
    router.py                           # (154) روتر اصلی آپدیت‌ها: پیش‌پردازش مشترک (ثبت کاربر، بررسی مسدودی، دستورات)،
    routes/                             # جداول مسیریابی هر دامنه.
      admin.py                          # (645) جدول مسیر پنل مدیریت (شاخه‌ها عیناً از روتر قبلی).
      base.py                           # (8) نشانگر مشترک مسیرهای دامنه.
      commerce.py                       # (94) جدول مسیر دامنه‌ی فروشگاه/اشتراک (شاخه‌ها عیناً از روتر قبلی).
      community.py                      # (332) جدول مسیر امکانات کاربر (شاخه‌ها عیناً از روتر قبلی).
      fun.py                            # (45) جدول مسیر سرگرمی (شاخه‌ها عیناً از روتر قبلی).
      hosting.py                        # (174) جدول مسیر دامنه‌ی میزبانی ربات (شاخه‌ها عیناً از روتر قبلی).
      libraries.py                      # (144) جدول مسیر دامنه‌ی کتابخانه‌ها (شاخه‌ها عیناً از روتر قبلی).
      web.py                            # (366) جدول مسیر دستیار وب (شاخه‌ها عیناً از روتر قبلی).
    start.py                            # (51) هندلر /start.
    web/                                # دستیار وب.
      editor.py                         # (167) ویرایش HTML/CSS/JS پروژه‌ی وب.
      helpers.py                        # (211) ابزارهای کمکی افزودن المان، CSS، JS، آموزش و مثال‌ها.
      projects.py                       # (481) پروژه‌های دستیار وب: ساخت، پیش‌نمایش، دانلود، حذف، قالب و اشتراک‌گذاری.
      tools.py                          # (289) دستیار سایت و ابزار دریافت سایت.
  media/                                # سرور رسانه‌ی داخلی.
    server.py                           # (210) Public Media Server داخلی (HTTP) برای در دسترس قرار دادن فایل‌های رسانه و health check.
  services/                             # منطق دامنه (مستقل از هندلرها).
    broadcast.py                        # (145) ارسال همگانی پیام/رسانه به کاربران.
    content.py                          # (20) متن‌های قابل‌ویرایش اخبار و درباره‌ی ما.
    discounts.py                        # (76) اعتبارسنجی، اعمال و ساخت کد تخفیف.
    emoji.py                            # (82) منطق ترکیب ایموجی (Emoji Kitchen) و تبدیل ایموجی به GIF.
    hosting/                            # میزبانی ربات‌های کاربران: استقرار، اجرا، آپدیت، دیتابیس، بکاپ و متغیرهای محیطی.
      backups.py                        # (166) بکاپ و بازگردانی کد/دیتابیس ربات‌ها.
      code_analysis.py                  # (158) اعتبارسنجی کد پروژه، یافتن فایل ورودی و خلاصه‌ی پروژه.
      control.py                        # (65) عملیات پایه‌ی کنترل ربات: به‌روزرسانی فیلدها، توقف برای نگه‌داری، ازسرگیری و نگهبان وضعیت.
      databases.py                      # (342) عملیات دیتابیس ربات‌ها: فهرست، خروجی، ریست، حذف و جایگزینی (با بکاپ و بازگردانی).
      db_files.py                       # (145) ابزارهای پایه‌ی فایل‌های SQLite ربات: تشخیص نام، جست‌وجو، snapshot و اعتبارسنجی.
      env_vars.py                       # (163) متغیرهای محیطی ربات‌ها و ساخت محیط امن پروسه.
      errors.py                         # (22) استثناهای اختصاصی لایه‌ی میزبانی ربات.
      lifecycle.py                      # (203) چرخه‌ی عمر ربات: توقف، ری‌استارت، استقرار دوباره و حذف.
      locks.py                          # (63) قفل عملیات هر ربات و حالت نگه‌داری (maintenance).
      logs.py                           # (197) لاگ ربات‌ها: ساخت HTML، ارسال و خواندن انتهای لاگ.
      process.py                        # (225) اجرا/توقف پروسه‌ی ربات و منابع مصرفی.
      project.py                        # (145) فایل‌های پروژه‌ی ربات، manifest و پوشه‌ی ربات.
      requirements.py                   # (233) تشخیص و نصب وابستگی‌های پروژه‌ی ربات.
      staging.py                        # (247) پوشه‌ی staging، دانلود فایل از بله، استخراج امن zip و نهایی‌سازی پروژه.
      updates.py                        # (224) اعمال آپدیت کد ربات با بکاپ و بازگردانی خودکار.
    invites.py                          # (54) لینک دعوت، ثبت دعوت و فعال‌سازی کاربر.
    libraries.py                        # (68) نصب کتابخانه و پردازش کد کتابخانه‌ی اختصاصی.
    lottery.py                          # (58) قرعه‌کشی.
    notifications.py                    # (18) اطلاع‌رسانی به مدیران.
    payments.py                         # (94) صدور فاکتور پرداخت و فعال‌سازی اشتراک پس از پرداخت.
    points.py                           # (32) سیستم امتیاز کاربران.
    pricing.py                          # (38) اعمال قیمت‌های ذخیره‌شده در دیتابیس روی PLANS.
    reports.py                          # (242) گزارش‌ها: آمار هفتگی، اعلام برندگان هفته و خروجی PDF ترمینال.
    request_locks.py                    # (49) قفل درخواست‌های در انتظار مدیر برای جلوگیری از رسیدگی تکراری.
    web_scrape.py                       # (132) منطق ابزار دریافت سایت: محدودیت روزانه، دامنه و ساخت zip.
    web_templates.py                    # (54) داده‌ی قالب‌های آماده‌ی دستیار وب.
  tasks/                                # پردازش‌های پس‌زمینه‌ی دوره‌ای.
    watchdog.py                         # (105) Watchdog پس‌زمینه برای راه‌اندازی مجدد ربات‌های کرش‌کرده.
    weekly.py                           # (20) زمان‌بند هفتگی (آمار و برندگان).
  ui/                                   # اجزای مشترک رابط کاربری.
    menus.py                            # (50) منوهای مشترک رابط کاربری: منوی اصلی و پیام/کیبورد عضویت در کانال.
  utils/                                # ابزارهای عمومی بدون وابستگی به دامنه.
    files.py                            # (66) ابزارهای عمومی فایل و متن: بررسی مسیر امن، هش، نام امن، اندازه و escape مارک‌داون.
    jalali.py                           # (88) تبدیل تاریخ میلادی به خورشیدی و قالب‌بندی فارسی تاریخ/زمان.
```

## ۴. مسیر پردازش یک آپدیت

```
getUpdates (app.main)
   └─ ThreadPoolExecutor(16).submit(process_update)          # app.process_update
        ├─ message + successful_payment → handlers.commerce.subscription.handle_successful_payment
        ├─ message                     → handlers.router.handle_message
        │     ثبت کاربر → بررسی مسدودی → /start, /help, /menu
        │     → state = get_state(user)
        │     → STATE_ROUTES: hosting → libraries → commerce → community → admin → web → fun
        │     → fallback (منوی اصلی / پیام دعوت / عضویت کانال)
        ├─ callback_query              → handlers.router.handle_callback_query
        │     answerCallback → بررسی مسدودی
        │     → CALLBACK_ROUTES: hosting → libraries → commerce → community → admin → web → fun
        │     → "noop" / ثبت هشدار Unhandled callback
        └─ pre_checkout_query          → handlers.commerce.subscription.handle_pre_checkout
```

### مسیریابی دامنه‌ای

- هر فایل `handlers/routes/<domain>.py` تابع‌های `route_callback(...)` و/یا `route_state(...)` دارد.
  اگر callback/state به آن دامنه تعلق نداشته باشد، `NOT_HANDLED` برمی‌گرداند و روتر سراغ دامنه‌ی بعدی می‌رود.
- شاخه‌ها **عیناً** از روترهای قبلی آمده‌اند و ترتیب نسبی آن‌ها داخل هر دامنه حفظ شده است
  (مثلاً `bot_db_reset_ok:` همچنان پیش از `bot_db_reset:` بررسی می‌شود).
- ثابت شده که هیچ شرطی در یک دامنه با شرطی در دامنه‌ی دیگر هم‌پوشانی ندارد، پس ترتیب دامنه‌ها
  روی رفتار اثری ندارد. این ویژگی با `tests/test_architecture.py::RouteTableTests` پایش می‌شود.

## ۵. تنظیمات و وضعیت مشترک

| موضوع | محل | نکته |
|---|---|---|
| متغیرهای محیطی | `config/settings.py` | `BOT_TOKEN`، `ADMIN_IDS`، `PAYMENT_TOKEN`، `PORT`، `PUBLIC_BASE_URL`، `MAX_ZIP_MB`، `MAX_ZIP_FILES`، `MAX_UNZIPPED_MB`، `MAX_ZIP_RATIO`، `BALE_UPLOAD_LIMIT_MB`، `MAX_DB_UPLOAD_MB` |
| مسیرها / Volume | `config/paths.py` | `DATA_DIR` (پیش‌فرض `/app/data`)، دیتابیس `DATA_DIR/kodbot.db`، پوشه‌های ربات‌ها/لاگ/بکاپ/staging/media |
| تنظیمات قابل‌تغییر در زمان اجرا | `config/settings.py` | `ADMIN_IDS`، `PAYMENT_TOKEN`، `CHANNEL_USERNAME`، `INVITE_BASE`، `REQUIRED_INVITES` همیشه با `settings.NAME` خوانده/نوشته می‌شوند تا تغییر از پنل مدیریت در همه‌ی ماژول‌ها دیده شود. **هرگز** آن‌ها را from-import نکنید (تست معماری جلوی آن را می‌گیرد). |
| پلن‌ها | `config/plans.py` | `PLANS` در شروع با `services.pricing.load_saved_prices_into_plans()` درجا به‌روز می‌شود |
| پروسه‌های ربات کاربران | `core/runtime.py` | `bot_processes`، `bot_log_msgs`، `bot_restart_count`، `bot_last_restart` |
| قفل‌ها | `services/hosting/locks.py`، `services/invites.py`، `handlers/community/challenges.py` | قفل هر ربات + حالت maintenance؛ قفل دعوت؛ قفل قرعه‌کشی |

## ۶. دیتابیس

- یک فایل SQLite: `DATA_DIR/kodbot.db` (حالت WAL، `busy_timeout=5000`).
- `db/schema.py::init_db` همه‌ی جداول و مهاجرت‌های افزایشی (ALTER TABLE ... در صورت نبود ستون) را
  اجرا می‌کند؛ این تابع بدون تغییر منتقل شده و روی دیتابیس موجود idempotent است.
- دسترسی‌های پرکاربرد (`users`، `admin_settings`، `user_states`) در `db/` متمرکز شده‌اند؛
  کوئری‌های اختصاصی هر دامنه فعلاً داخل همان سرویس/هندلر مانده‌اند (رجوع کنید به بخش «کار باقی‌مانده» در گزارش).

## ۷. همزمانی

- هر آپدیت در یک ترد از `ThreadPoolExecutor(max_workers=16)` پردازش می‌شود (مثل قبل).
- کارهای طولانی (آپدیت، دیتابیس، استقرار دوباره) با `core.background._run_async` در ترد جدا اجرا می‌شوند.
- ترد daemon‌های ثابت: watchdog، زمان‌بند هفتگی، Media Server؛ ترتیب راه‌اندازی در `app.main` همان قبلی است.

## ۸. راهنمای توسعه: هر چیز کجا برود؟

| می‌خواهید... | کجا |
|---|---|
| متغیر محیطی جدید | `config/settings.py` (اگر در زمان اجرا تغییر می‌کند، همیشه با `settings.X` استفاده شود) |
| ثابت جدید | `config/constants.py` (یا ثابت‌های اختصاصی یک دامنه کنار همان سرویس) |
| جدول/ستون جدید | `db/schema.py::init_db` — فقط به‌صورت افزایشی (`CREATE TABLE IF NOT EXISTS`، `ALTER TABLE ADD COLUMN` با بررسی وجود) |
| فراخوانی جدید Bot API | `bale/client.py` |
| کیبورد/منوی مشترک | `bale/keyboards.py` (ابزار پایه) یا `ui/menus.py` (منوی مشترک) |
| منطق دامنه (بدون query/message) | `services/<domain>.py` یا `services/hosting/<topic>.py` |
| هندلر دکمه یا state جدید | تابع هندلر در `handlers/<domain>/...`، سپس یک شاخه در `handlers/routes/<domain>.py` |
| دامنه‌ی کاملاً جدید | پکیج `handlers/<new>/` + فایل `handlers/routes/<new>.py` و افزودن آن به `CALLBACK_ROUTES`/`STATE_ROUTES` در `handlers/router.py` |
| کار دوره‌ای/پس‌زمینه | `tasks/<name>.py` و راه‌اندازی در `app.main` |
| ابزار عمومی بدون وابستگی دامنه | `utils/` |

**افزودن یک callback جدید — مثال:**
1. هندلر: `def handle_my_feature(query): ...` در ماژول دامنه (مثلاً `handlers/community/profile.py`).
2. مسیر: در `handlers/routes/community.py` یک شاخه‌ی `elif data == "my_feature": handle_my_feature(query)` اضافه کنید
   (پیش از `else: return NOT_HANDLED`). اگر از `startswith` استفاده می‌کنید، پیشوند خاص‌تر را بالاتر بگذارید.
3. `python -m unittest discover -s tests` را اجرا کنید؛ اگر پیشوند جدید با دامنه‌ی دیگری هم‌پوشانی داشته باشد تست شکست می‌خورد.

## ۹. وابستگی بین بخش‌ها (سطح پکیج)

| پکیج | وابسته به |
|---|---|
| `kodbot.access` | `kodbot.bale`، `kodbot.config`، `kodbot.db` |
| `kodbot.app` | `kodbot.bale`، `kodbot.config`، `kodbot.core`، `kodbot.db`، `kodbot.handlers`، `kodbot.handlers.commerce`، `kodbot.media`، `kodbot.services`، `kodbot.services.hosting`، `kodbot.tasks` |
| `kodbot.bale` | `kodbot.config`، `kodbot.core` |
| `kodbot.config` | `kodbot.core` |
| `kodbot.db` | `kodbot.config`، `kodbot.core` |
| `kodbot.handlers` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.core`، `kodbot.db`، `kodbot.handlers.hosting`، `kodbot.handlers.routes`، `kodbot.services`، `kodbot.ui` |
| `kodbot.handlers.admin` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.db`، `kodbot.handlers.hosting`، `kodbot.services`، `kodbot.services.hosting`، `kodbot.ui`، `kodbot.utils` |
| `kodbot.handlers.commerce` | `kodbot.bale`، `kodbot.config`، `kodbot.db`، `kodbot.services` |
| `kodbot.handlers.community` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.db`، `kodbot.services` |
| `kodbot.handlers.hosting` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.core`، `kodbot.db`، `kodbot.handlers.admin`، `kodbot.services.hosting`، `kodbot.ui`، `kodbot.utils` |
| `kodbot.handlers.routes` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.db`، `kodbot.handlers`، `kodbot.handlers.admin`، `kodbot.handlers.commerce`، `kodbot.handlers.community`، `kodbot.handlers.hosting`، `kodbot.handlers.web`، `kodbot.services`، `kodbot.services.hosting`، `kodbot.ui` |
| `kodbot.handlers.web` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.core`، `kodbot.db`، `kodbot.services` |
| `kodbot.media` | `kodbot.config`، `kodbot.core`، `kodbot.utils` |
| `kodbot.services` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.core`، `kodbot.db`، `kodbot.ui`، `kodbot.utils` |
| `kodbot.services.hosting` | `kodbot.access`، `kodbot.bale`، `kodbot.config`، `kodbot.core`، `kodbot.db`، `kodbot.services`، `kodbot.utils` |
| `kodbot.tasks` | `kodbot.bale`، `kodbot.config`، `kodbot.core`، `kodbot.db`، `kodbot.services`، `kodbot.services.hosting` |
| `kodbot.ui` | `kodbot.access`، `kodbot.bale` |

ارجاع متقابل در سطح پکیج بین `handlers.hosting` و `handlers.admin` وجود دارد (دکمه‌های مشترک مدیر/صاحب ربات)،
اما در سطح ماژول دوری وجود ندارد: `handlers.hosting.bots` و `handlers.hosting.upload` از
`handlers.admin.bots` استفاده می‌کنند و `handlers.admin.bots` فقط از `handlers.hosting.common` (که به هیچ هندلری
وابسته نیست) — پس زنجیره یک‌طرفه است (در `tests/test_architecture.py` بررسی می‌شود).

## ۱۰. تست‌ها

```
python -m unittest discover -s tests -v                 # تست‌های معماری + سرویس‌ها + smoke
python tools/parity_check.py /path/to/legacy_kodbot.py   # مقایسه‌ی رفتاری با نسخه‌ی قدیمی
```
