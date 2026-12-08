# گزارش نهایی پاکسازی، ممیزی و اصلاح کدبات — FINAL_REFACTORING_AND_AUDIT_REPORT

> مبنا: نسخهی ماژولار تحویلی (`kodbot_modular.zip`) که دستنخورده نگه داشته شد. گزارش اولیه: `AUDIT_REPORT.md` (شناسههای C/M/L/H/S همانجا تعریف شدهاند). همهی تستها در محیطی ایزوله (دیتابیس موقت، شبیهسازی Bot API بله، بدون هیچ اتصال واقعی و بدون دست زدن به دادهی واقعی) اجرا شدند.

## ۱. نتیجهی پاکسازی

| مورد | تعداد |
|---|---|
| کامنتهای غیرضروری حذفشده (توضیح واضحات، تکراری، قدیمی/گمراهکننده، دیباگ، کامنتهای «FIX:/رفع باگ #N») | 337 |
| کامنتهای ضروری خلاصهشده | 25 |
| توابع بلااستفادهی حذفشده | 10 |
| کلاسهای بلااستفادهی حذفشده | 0 |
| متغیرها/ثابتها/پارامترهای بلااستفادهی حذفشده | 15 |
| Importهای بلااستفادهی حذفشده | 136 |
| شاخههای مرده/شرطهای غیرقابلدسترس حذفشده | 10 |
| فایلهای مردهی حذفشده | 0 (هیچ فایلی شواهد کافی برای حذف نداشت) |

**توابع حذفشده:** `do_auto_install (تابع داخلی auto_install_bot_requirements؛ با install_bot_requirements_sync یکی شد) @ services/hosting/requirements.py`، `handle_admin_library_delete @ kodbot/handlers/admin/libraries.py`، `colorize_line @ kodbot/services/reports.py`، `generate_colored_terminal_pdf @ kodbot/services/reports.py`، `_send_media_broadcast @ kodbot/services/broadcast.py`، `send_to_user @ kodbot/services/broadcast.py`، `_admin_reply_and_lock @ kodbot/services/request_locks.py`، `_ensure_request_lock_table @ kodbot/services/request_locks.py`، `fetch_asset @ kodbot/services/web_scrape.py`، `_bot_store_rows @ kodbot/handlers/community/bot_store.py`

**متغیرها/ثابتهای حذفشده:** `پارامتر owner_only در _load_bot_for_actor @ kodbot/handlers/hosting/common.py`، `migration بی‌اثر extra_admin_ids (if ... pass) @ kodbot/db/schema.py`، `migration تکراری approved_sites.verified @ kodbot/db/schema.py`، `PRAGMA busy_timeout=5000 و PRAGMA journal_mode هر اتصال @ kodbot/db/connection.py`، `bot_log_msgs @ kodbot/core/runtime.py`، `reason @ requirements.do_auto_install`، `kind (پارامتر بی‌استفاده) @ upload._show_entry_pick`، `pick = None @ database.handle_bot_db_file`، `PIP_CACHE (متغیر محلی) @ kodbot/services/libraries.py`، `شیء ساختگی type('obj', ...) برای timeout @ kodbot/services/libraries.py`، `CHANNEL_RE @ kodbot/handlers/admin/settings.py (جایگزین با membership.set_primary_channel)`، `CHANNEL_RE / _normalize_channel @ kodbot/handlers/admin/managers.py (جایگزین با membership helpers)`، `_invite_lock @ kodbot/services/invites.py`، `MAIN_MENU_TEXT @ kodbot/ui/menus.py`، `LIBS_DIR @ kodbot/config/paths.py`

**موارد مشکوکی که برای جلوگیری از حذف اشتباه باقی ماندند:**
- send_photo @ kodbot/bale/client.py: wrapper عمومی Bot API بدون فراخوان؛ هزینه‌ی نگهداری ناچیز
- CREATE TABLE IF NOT EXISTS admin_settings در set_setting @ kodbot/db/settings_store.py: برای ابزارهایی که پیش از init_db می‌نویسند؛ با کامنت WHY نگه داشته شد
- get_effective_plan @ kodbot/access/plans.py: دیگر مشکوک نیست — به‌عنوان resolver فعال شد
- موارد cleanup فایل services/hosting/requirements.py (فرمان pip تکراری، متغیر reason، کامنت تاریخچه‌ای) @ V3: طبق دستور، توابع موجود آن فایل تغییر نکرد
- handle_bot_monitor @ kodbot/handlers/hosting/bots.py: از UI در دسترس نیست ولی route فعال bot_monitor دارد؛ حذف تصمیم محصول است
- except DeployError: raise @ kodbot/services/hosting/staging.py copy_zip_member: نیت را صریح می‌کند؛ اگر DeployError روزی زیرکلاس ValueError شود محافظ است
- نوشتن admin_msg_id @ deploy.py/update.py: ستون schema و داده‌ی موجود؛ برای ویرایش پیام مدیران مفید است
- try/except deploy_version @ bots.handle_bot_info: دفاعی برای DB قدیمی migrate‌نشده
- پذیرش state deploy_file در handle_deploy_submit @ deploy.py: پیام راهنمای «ابتدا فایل پایتون ارسال کنید» برای callback قدیمی
- S-20 handle_admin_delete_library @ kodbot/handlers/admin/libraries.py: فقط رکورد library_installs حذف می‌شود و approved_libraries دست نمی‌خورد؛ نیت محصول نامشخص، رفتار حفظ و پیام شفاف شد
- process_custom_lib_code @ kodbot/services/libraries.py: keep_used (services/hosting/code_analysis)
- `register_media_file` / `secrets_token` / `build_media_public_url` (media/server.py): قرارداد مستند برای رباتهای زیرمجموعه؛ مصرفکنندهی خارجی قابل ردکردن نیست.

## ۲. نتیجهی ممیزی

| سطح | تعداد کشفشده | تعداد رفعشده | تعداد باقیمانده (رفع جزئی/رفعنشده) |
|---|---|---|---|
| ضروری | 20 | 19 | 1 |
| متوسط | 47 | 45 | 2 |
| عادی | 48 | 47 | 1 |
| تقویتی (باگ محسوب نمیشود) | 54 | 46 | 8 |

موارد مشکوک (S-01…S-35) باگ قطعی گزارش نشدند؛ آنهایی که در جریان اصلاح بررسی و برطرف شدند در گزارش هر بخش آمدهاند و بقیه در بخش ۷.

### وضعیت تکتک مشکلات

| شناسه | سطح | عنوان | وضعیت | خلاصهی اقدام |
|---|---|---|---|---|
| C-01 | ضروری | حذف مدیر دسترسی او را لغو نمی‌کند و افزودن مدیر بعدی، مدیر حذف‌شده را دوباره در دیتابیس ذخیره می‌کند | ✅ رفعشده | ریشه در access/admins (V0) اصلاح شد (BASE_ADMIN_IDS ثابت، get_admin_ids = پایه ∪ extras از DB). در managers.py سه محاسبه‌ی os.getenv('ADMIN_IDS','2063033830') و نوشتن «get_admin_ids() − پایه» حذف شد؛ افزودن/حذف فقط با add_extra_admin/remove_extra_admin (اتمی)  |
| C-02 | ضروری | دور زدن سقف پلن با درخواست‌های استقرار pending نامحدود؛ پرشدن دیسک Volume و سیل فایل به مدیران | ✅ رفعشده | ریشه: سقف ربات فقط در deploy_new و فقط با شمارش running بررسی می‌شد؛ handle_deploy_submit هیچ بررسی نداشت، رد درخواست پوشه را پاک نمی‌کرد و تأیید سقف را چک نمی‌کرد. اصلاح: _deploy_quota_error سقف پلن را با include_pending=True (running+pending) و سقف درخواست‌ه |
| C-03 | ضروری | رفع مسدودی هر کاربر و بستن هر تیکت توسط کاربر عادی (شاخه‌های inline بدون is_admin) | ✅ رفعشده | همه‌ی منطق inline جدول مسیر (unblock، close_ticket، reply_ticket، gift/deduct/send، create_discount، weekly_stats، lottery/challenge، search_bot، تنظیمات، قیمت، توکن، reject_*) به هندلرهای handlers/admin/* منتقل شد و هرکدام is_admin سمت سرور دارند. در ابتدای r |
| C-04 | ضروری | افشای توکن ربات (BOT_TOKEN) به کاربر در پیام خطای دانلود فایل چالش | ✅ رفعشده | شاخه‌ی submit_challenge دیگر URL حاوی توکن نمی‌سازد و متن استثنای requests را نشان نمی‌دهد؛ از bale.client.download_bale_file (V0: stream، سقف حجم، deadline، پیام امن BaleDownloadError) استفاده می‌کند؛ import توکن و requests حذف شد. |
| C-05 | ضروری | ساخت امتیاز نامحدود با مقدار منفی در callback spend_lottery | ✅ رفعشده | ریشه: spend_points/add_points مقدار ≤ ۰ را می‌پذیرفت. _credit/_debit با اعتبارسنجی؛ LOTTERY_SPEND_OPTIONS مشترک؛ spend_points_on_lottery در یک تراکنش BEGIN IMMEDIATE: فعال بودن قرعه‌کشی + min_points + کسر شرطی + درج ورودی‌ها (rollback کامل در خطا)؛ callback با |
| C-06 | ضروری | میرور سفارشی بدون اعتبارسنجی: نصب بسته از ایندکس دلخواه مهاجم روی مفسر اصلی کدبات (RCE/زنجیره‌ی تأمین و SSRF)، | ✅ رفعشده | ریشه: متن دلخواه کاربر به‌عنوان میرور بدون هیچ بررسی در state ذخیره و با -i به pip روی مفسر خود کدبات داده می‌شد و برای کتابخانه‌ی از پیش تاییدشده بدون دخالت مدیر نصب می‌شد؛ بررسی پلن personal_mirror هم فقط در نمایش دکمه بود. اصلاح: (۱) منطق set_mirror/custom_ |
| C-07 | ضروری | دور زدن سقف max_uses کد تخفیف (حتی کد یک‌بارمصرف/۱۰۰٪) با اعتبارسنجی در لحظه‌ی ورود و مصرف بی‌شرط در لحظه‌ی پر | ✅ رفعشده | مصرف کد در لحظه‌ی پرداخت با consume_discount_in_tx شرطی (UPDATE ... WHERE is_active=1 AND used_count<max_uses AND انقضا) + INSERT discount_uses در تراکنش فعال‌سازی؛ رزرو: discount_problem فاکتورهای pending دیگران را هم حساب می‌کند؛ اعتبارسنجی مجدد در create_in |
| C-08 | ضروری | اجرای کد ربات کاربر بدون هیچ ایزوله‌سازی؛ دسترسی کامل به دیتابیس اصلی، اسرار و ربات‌های دیگر | 🟡 رفع جزئی | ریشه: پروسه‌ی ربات با همان uid کدبات و بدون محدودیت اجرا می‌شد. اصلاح: (۱) ایزوله‌سازی uid اختیاری: با KODBOT_BOT_UID_BASE (uid=base+bot_id برای هر ربات) یا KODBOT_BOT_UID/GID، Popen(user, group, extra_groups=[]) و chown امن پوشه‌ی ربات (_prepare_sandbox_dir ب |
| C-09 | ضروری | اجرای مشخصه‌های دلخواه pip از requirements.txt با محیط کامل اسرار کدبات و بدون محدودیت منابع | ✅ رفعشده | ریشه: هر خط requirements.txt فقط با re.split بریده و بدون اعتبارسنجی (URL، @، git+، مسیر، گزینه‌ی pip) به pip داده می‌شد و pip با کل os.environ میزبان (BOT_TOKEN، PAYMENT_TOKEN، ...) اجرا می‌شد؛ مسیر auto_install فرمان pip جداگانه‌ی خودش را داشت. اصلاح: collec |
| C-10 | ضروری | SSRF در ابزار استخراج سایت: بلاک‌لیست رشته‌ای قابل دور زدن، دنبال کردن redirect و واکشی assetهای دلخواه | ✅ رفعشده | check_destination: فقط http/https، رد userinfo/پسوندهای داخلی، resolve با getaddrinfo و رد هر IP غیرسراسری (شامل IPv4-mapped/6to4/NAT64)؛ کلاس‌های اتصال urllib3 که خودشان resolve+اعتبارسنجی و به همان IP وصل می‌شوند (ضد DNS rebinding، SNI/Host حفظ)؛ trust_env=F |
| C-11 | ضروری | اجرای تست‌ها با دستور مستند README، دیتابیس واقعی DATA_DIR را تغییر می‌دهد و شناسه‌ی 444 را مدیر دائمی می‌کند؛ | ✅ رفعشده | ریشه: test_services با setdefault مقدار DATA_DIR محیطی (Volume واقعی) را نگه می‌داشت و paths قبل از test_smoke با همان مسیر بارگذاری می‌شد. tests/_bootstrap.py ساخته شد که همیشه (نه setdefault) DATA_DIR را روی یک tempdir تازه‌ی همان پروسه، و BOT_TOKEN/ADMIN_ID |
| C-12 | ضروری | چرخه‌ی فاکتور بدون رکورد سمت سرور: pre_checkout همه را تأیید می‌کند، pay_now فاکتورهای متعدد با یک کد تخفیف می | ✅ رفعشده | جدول invoices (V0): create_invoice با nonce تصادفی و لغو فاکتور pending قبلی، pop_state_if در pay_now، validate_pre_checkout (وضعیت، انقضای ۱ ساعت، پرداخت‌کننده، مبلغ/ارز، قیمت فعلی، کد تخفیف)، process_successful_payment با تطبیق فاکتور و ثبت پرداخت‌های تطبیق‌ |
| C-13 | ضروری | پرداخت موفق با کد تخفیفِ قبلاً مصرف‌شده توسط همان کاربر، به‌خاطر IntegrityError اشتراک را فعال نمی‌کند و پرداخ | ✅ رفعشده | _activate_subscription همه‌چیز را در یک تراکنش انجام می‌دهد؛ شکست مصرف کد در مسیر پولی مانع فعال‌سازی نمی‌شود (هشدار به مدیر). |
| C-14 | ضروری | انقضای اشتراک (plan_expires_at) هیچ‌جا جز web_scrape اعمال نمی‌شود؛ پلن پولی برای همیشه می‌ماند | ✅ رفعشده | ریشه: هیچ resolver واحدی برای انقضا نبود. در access/plans.py قاعده‌ی واحد resolve_plan_key (پولی با plan_expires_at گذشته→free؛ NULL=بدون انقضا؛ کلید ناشناخته→free؛ تاریخ خراب→منقضی‌نشده+هشدار) و get_effective_plan_key/get_effective_plan (ورودی user_id یا ردیف |
| C-15 | ضروری | هنگام راه‌اندازی همه‌ی آپدیت‌های در صف، از جمله successful_payment، دور ریخته می‌شوند | ✅ رفعشده | _drain_pending_updates صف را با offset صعودی تا انتها می‌خواند، successful_payment را پردازش و بقیه را دور می‌ریزد؛ در خطا به رفتار قبلی (offset آخرین) برمی‌گردد. |
| C-16 | ضروری | state ماشین FSM با /start، /menu، main_menu و دکمه‌های «انصراف» پاک نمی‌شود؛ پیام بعدی ادمین به عملیات حساس قب | ✅ رفعشده | ریشه: تنها راه خروج از FSM، _abort_managed_flow بود که فقط stateهای میزبانی را پاک می‌کرد. abort_any_flow(uid) در hosting/common اضافه شد (staging فقط برای MANAGED_FLOW_STATES پاک می‌شود، سپس هر state حذف می‌شود) و start_managed_flow برای نقاط شروع جریان. rout |
| C-17 | ضروری | اشتراک سالانه (yearly) فقط ۳۰ روز اعتبار می‌گیرد — ناسازگاری کلید مدت بین PLANS و payments | ✅ رفعشده | duration_days از config.plans (yearly=365)؛ مدت ناشناخته رد و لاگ می‌شود؛ مهاجرت داده‌ی V0 خریداران قبلی را اصلاح کرد. |
| C-18 | ضروری | ارسال SIGKILL به pid کهنه‌ی ذخیره‌شده در دیتابیس؛ کشتن پروسه‌ی نامرتبط (حتی خود کدبات یا ربات کاربر دیگر) | ✅ رفعشده | _terminate_bot_process فقط از شیء Popen (کل گروه با killpg اگر رهبر گروه خودش باشد) یا pidهایی استفاده می‌کند که هویتشان تأیید شده (نشانگر KODBOT_BOT_ID در /proc/<pid>/environ یا argv دقیق ربات قدیمی)؛ بعد از wait هرگز kill روی pid نمی‌زند؛ همه‌ی مسیرهای error |
| C-19 | ضروری | حلقه‌ی بی‌پایان stream_logs برای ربات پرلاگ: ارسال سند هر ۵ ثانیه و رشد نامحدود حافظه | ✅ رفعشده | stream_logs: سقف کل مدت و تعداد ارسال، deque(maxlen)، خواندن تکه‌ی جدید با سقف بایت از offset اجرای فعلی، یک stream در هر لحظه برای هر ربات؛ bot_log_msgs (فقط‌نوشتنی) حذف و bot_log_offsets اضافه شد. |
| C-20 | ضروری | DoS در scraper: دانلود بدون سقف حجم، بدون مهلت کل و تعداد asset نامحدود در thread‌های پردازش آپدیت | ✅ رفعشده | stream با سقف بایت برای صفحه و assetها (Content-Length + شمارنده)، deadline کل ۶۰ ثانیه، حداکثر ۵۰ تلاش asset، سقف parse ۵MB، executor اختصاصی ۲ worker، یک scrape فعال برای هر کاربر و سقف صف سراسری. |
| M-01 | متوسط | توکن ربات در لاگ‌ها ثبت می‌شود (خطاهای شبکه‌ی api و حلقه‌ی اصلی) | ✅ رفعشده | ریشه: متن استثنای requests شامل URL توکن‌دار بود و در api() و حلقه‌ی اصلی لاگ/برگردانده می‌شد. api و _send_document_big و حلقه‌ی اصلی فقط type(e).__name__ ثبت/برمی‌گردانند؛ SecretRedactingFilter روی logger KodBot و همه‌ی handlerهای root نصب شد که توکن ثبت‌شده  |
| M-02 | متوسط | پیش‌فرض‌های fail-open برای ADMIN_IDS و PAYMENT_TOKEN، parse شکننده و تکرار parse در managers | ✅ رفعشده | ریشه: پیش‌فرض‌های hard-coded و parse شکننده. یک parser واحد _parse_admin_ids (جداکننده‌های , ; فاصله، حذف خالی/غیرعددی با هشدار) و BASE_ADMIN_IDS تغییرناپذیر؛ پیش‌فرض 2063033830 حذف شد (fail-closed با log.error؛ README هیچ پیش‌فرضی مستند نکرده بود). توکن تستی  |
| M-03 | متوسط | دور زدن محدودیت پلن و فعال‌سازی در مسیرهای کتابخانه (میرور شخصی و کتابخانه‌ی اختصاصی) | ✅ رفعشده | ریشه: فقط شاخه‌ی install_lib فعال‌بودن و فقط هندلرهای نمایشی پلن را بررسی می‌کردند؛ callbackهای مستقیم (select_mirror، custom_mirror، new_custom_lib، use_lib_key) و stateها هیچ بررسی نداشتند. اصلاح: تابع کمکی واحد _feature_denial (کاربر فعال یا مدیر + ویژگی پل |
| M-04 | متوسط | دور زدن محدودیت پلن و سقف تعداد پروژه‌ی وب با callback دست‌ساز (web_template:/use_template:) | ✅ رفعشده | create_web_project: بررسی ویژگی web_assistant و max_web_projects پلن مؤثر + شمارش + INSERT زیر plan_resource_lock و BEGIN IMMEDIATE در نقطه‌ی درج؛ ورودی‌های web_template/use_template هم بررسی می‌کنند. |
| M-05 | متوسط | process_custom_lib_code با mappingهای اعتبارسنجی‌نشده (کلید خالی/کوتاه و مقدار طولانی) خروجی را منفجر می‌کند ( | ✅ رفعشده | ریشه: process_custom_lib_code برای هر mapping یک str.replace بدون مرز توکن اجرا می‌کرد و ورودی mapping اعتبارسنجی نمی‌شد (کلید خالی بین همه‌ی کاراکترها درج می‌شد، کلید کوتاه + مقدار طولانی کد را منفجر می‌کرد). اصلاح: validate_lib_mapping (کلید ۲ تا ۶۴ کاراکتر  |
| M-06 | متوسط | اتصال‌های SQLite هرگز صریحاً بسته نمی‌شوند و init_db به استفاده از اتصال پس از خروج از with وابسته است | ✅ رفعشده | ریشه: context manager خود sqlite3.Connection اتصال را نمی‌بست و init_db از conn بعد از with استفاده می‌کرد. get_db اکنون با factory=_ClosingConnection اتصالی می‌سازد که __exit__ آن commit/rollback و سپس close می‌کند (الگوی with بدون تغییر). init_db بازنویسی شد |
| M-07 | متوسط | رقابت در تأیید/رد بازو استور: قفل غیراتمی و UPDATE بدون شرط وضعیت باعث ثبت هم تأیید و هم رد می‌شود | ✅ رفعشده | تصمیم در _decide_submission: BEGIN IMMEDIATE + UPDATE شرطی (WHERE status='pending') به‌عنوان مرجع تصاحب، ثبت قفل و درج featured_bots در همان تراکنش؛ همگانی/پیام‌ها فقط برای برنده‌ی رقابت و بعد از commit؛ همگانی در پس‌زمینه. |
| M-08 | متوسط | state پیام همگانی بعد از اتمام ارسال پاک می‌شود و پیام‌های هم‌زمان (آلبوم یا ارسال دوباره) چند ارسال همگانی کا | ✅ رفعشده | stateهای یک‌باره (broadcast_waiting_msg، admin_broadcast_news، admin_promote_bot، new_lottery_min_points، new_challenge_deadline، reject_*_reason) پیش از کار سنگین با pop_state_if (V0) اتمی تصاحب می‌شوند؛ ارسال همگانی با start_broadcast در thread پس‌زمینه. |
| M-09 | متوسط | تأیید/رد درخواست سازمانی بدون قفل، بدون UPDATE شرطی و بدون بررسی نوع درخواست | ✅ رفعشده | claim_pending_request: UPDATE ... WHERE id=? AND type='enterprise' AND status='pending' (rowcount==1)؛ در approve ارتقای پلن (plan='enterprise', plan_expires_at=NULL) در همان تراکنش BEGIN IMMEDIATE؛ پیام‌ها بعد از commit. |
| M-10 | متوسط | پایان رد استقرار بدون بررسی مجدد وضعیت؛ رد کردن رباتی که در همین فاصله تأیید و اجرا شده | ✅ رفعشده | تابع قرارداد finish_reject_deploy(admin_id, state, reason) اضافه شد: داخل BEGIN IMMEDIATE فقط اگر درخواست هنوز pending و از نوع deploy باشد آن را rejected می‌کند و فقط ربات pending را rejected می‌کند. پوشه پاک می‌شود و به صاحب با md_escape دلیل اطلاع داده می‌ش |
| M-11 | متوسط | تأیید استقرار اتمیک نیست و نوع درخواست را بررسی نمی‌کند؛ اجرای دو پروسه‌ی هم‌زمان و پروسه‌ی یتیم | ✅ رفعشده | ریشه: SELECT و سپس UPDATE بدون شرط، بدون بررسی نوع و با maintenance غیرانحصاری. اصلاح: helper مشترک claim_pending_request(req_id, type) در updates.py (UPDATE ... SET status='processing' WHERE id=? AND type=? AND status='pending' با rowcount==1) و finish_reques |
| M-12 | متوسط | شرط مسابقه در آپلود هم‌زمان چند فایل: ساخت چند staging و گم شدن فایل‌ها یا نقطه‌ی ورود | ✅ رفعشده | قفل per-user (upload_lock، RLock در یک dict با guard) کل _handle_project_upload (از get_state تا set_state، شامل دانلود و استخراج)، handle_deploy_entry_pick، handle_deploy_submit و handle_bot_update_submit را دربر می‌گیرد. علاوه بر آن، آپلودی که پس از پایان/لغ |
| M-13 | متوسط | دور زدن سقف کتابخانه‌ی پلن با درخواست‌های pending و تایید تکراری → اجرای همزمان نامحدود pip و اسپم مدیران | ✅ رفعشده | ریشه: سقف فقط installed را می‌شمرد و تایید/رد قبل از کار، درخواست را اتمی از pending خارج نمی‌کرد. اصلاح: در ثبت درخواست check_plan_limit(uid, 'libraries', include_pending=True) و ثبت ردیف‌ها داخل plan_resource_lock(uid)؛ سقف ۳ درخواست باز (pending/processing) |
| M-14 | متوسط | start_bot_process پروسه‌ی زنده‌ی قبلی را بدون توقف بازنویسی می‌کند؛ پروسه‌ی تکراری یتیم و غیرقابل‌کنترل | ✅ رفعشده | start_bot_process زیر قفل spawn هر ربات اجرا می‌شود و پیش از Popen نمونه‌ی قبلی (حافظه یا pid تأییدشده) را متوقف می‌کند. |
| M-15 | متوسط | _mark_locked اتمیک نیست (SELECT سپس UPSERT) و قفل رسیدگی تکراری را تضمین نمی‌کند | ✅ رفعشده | _mark_locked یک دستور اتمی INSERT ... ON CONFLICT DO UPDATE ... WHERE decision IS NULL با rowcount==1؛ پارامتر conn برای اجرا در تراکنش فراخوان؛ SELECT جدا و _ensure_request_lock_table (جدول را init_db می‌سازد) حذف شدند. |
| M-16 | متوسط | بعد از ری‌استارت، مدیران افزوده‌شده (extra) در settings.ADMIN_IDS نیستند و اعلان‌های تأیید را دریافت نمی‌کنند | ✅ رفعشده | ریشه: settings.ADMIN_IDS فقط از env پر می‌شد و sync فقط در /start مدیر اجرا می‌شد. get_admin_ids = BASE ∪ extras از DB؛ sync_admin_globals در app.main بلافاصله بعد از init_db صدا زده می‌شود و add/remove helperها هم آن را صدا می‌زنند؛ اعلان‌ها (_notify_admins)  |
| M-17 | متوسط | حذف آخرین کانال اجباری ممکن نیست؛ کانال پیش‌فرض @koddan دوباره اعمال می‌شود | ✅ رفعشده | ریشه: get_required_channels لیست خالی را falsy می‌گرفت و به channel_username برمی‌گشت. اکنون کلید ناموجود (None) → fallback قدیمی، لیست ذخیره‌شده (حتی []) → همان لیست. helperهای add/remove/set_primary_channel با اعتبارسنجی ^@[A-Za-z0-9_]{3,64}$، بدون حساسیت به |
| M-18 | متوسط | check_activation در حالت 'ready' کاربر را فعال نمی‌کند؛ کاربر واجد شرایط با /start منو می‌بیند ولی گیر می‌کند | ✅ رفعشده | check_activation در حالت ready خودش is_active=1 (UPDATE ... WHERE is_blocked=0) و channel_joined=1 را اتمی ثبت می‌کند؛ start.py و callbackها (V7) از همین استفاده می‌کنند. / یکپارچهسازی: هماهنگکننده: روتر برای کاربر تازه فعالشده (ok=True) منو را میفرستد؛ تست یک |
| M-19 | متوسط | تنظیمات REQUIRED_INVITES، INVITE_BASE و CHANNEL_USERNAME بعد از ری‌استارت به پیش‌فرض کد برمی‌گردند | ✅ رفعشده | ریشه: هیچ loaderی در استارت مقادیر ذخیره‌شده را روی settings اعمال نمی‌کرد. load_runtime_settings (channel_username نرمال‌شده با @، invite_base با http(s)://، required_invites عددی؛ مقادیر نامعتبر با هشدار نادیده) اضافه و در app.main بعد از init_db صدا زده شد. |
| M-20 | متوسط | در تأیید استقرار، ربات پیش از نصب کتابخانه‌ها اجرا می‌شود؛ کرش ImportError و رسیدن به سقف ری‌استارت | ✅ رفعشده | تأیید استقرار در پس‌زمینه داخل bot_operation به این ترتیب کار می‌کند: install_bot_requirements_sync (حداکثر ۱۲۰ ثانیه)، بررسی سقف running، _reset_restart_counters، start_bot_process، وضعیت running یا error، بکاپ اولیه، و پیام به مدیر و کاربر با گزارش نصب (form |
| M-21 | متوسط | mappingهای کتابخانه‌ی اختصاصی هرگز ذخیره نمی‌شوند؛ کتابخانه همیشه با mapping خالی ثبت می‌شود | ✅ رفعشده | ریشه: dict mappings از state در حافظه تغییر می‌کرد ولی set_state صدا زده نمی‌شد، پس در «ذخیره» همیشه {} ثبت می‌شد. اصلاح: handle_custom_lib_mappings پس از افزودن mappingها set_state(user_id, 'custom_lib_mappings', {...data, 'mappings': mappings}) را صدا می‌زند |
| M-22 | متوسط | دعوت برای کاربران قدیمی هم شمرده می‌شود (نبود بررسی «کاربر جدید») و inviter بررسی نمی‌شود | ✅ رفعشده | process_invite فقط برای دعوت‌کننده‌ی موجود و غیرمسدود، با UPDATE شرطی invited_by IS NULL و rowcount، امتیاز در همان تراکنش؛ handle_start پارامتر is_new_user دارد و دعوت فقط برای کاربر جدید ثبت می‌شود. |
| M-23 | متوسط | قابلیت «افزودن متن» همیشه شکست می‌خورد و کاربر در state گیر می‌کند | ✅ رفعشده | handle_web_add_text project_id را با بررسی مالکیت در state نگه می‌دارد؛ نبود پروژه → state تنظیم نمی‌شود؛ شاخه‌ی بدون project_id state را پاک می‌کند. |
| M-24 | متوسط | آیتم خریداری‌شده‌ی «حافظه اضافی» (extra_memory_mb) هرگز در سقف حافظه‌ی ربات اعمال نمی‌شود | ✅ رفعشده | سقف حافظه = get_effective_limits(user_id)['max_memory_mb'] (پلن مؤثر با انقضا + extra_memory_mb). |
| M-25 | متوسط | نصب خودکار پس از تأیید استقرار ردیف تکراری library_installs می‌سازد و سهمیه‌ی کتابخانه‌ی کاربر را به‌اشتباه پر | ✅ رفعشده | do_auto_install حذف و auto_install_bot_requirements به wrapper روی install_bot_requirements_sync تبدیل شد (بررسی «قبلاً نصب‌شده» با نام canonical، deadline کل، سقف پلن با include_pending زیر plan_resource_lock). خروجی collect یکتا (canonicalize_name) است. پیام |
| M-26 | متوسط | اسکن import نام ماژول را مستقیم به‌عنوان نام پکیج pip نصب می‌کند (نصب پکیج اشتباه/squatting) | 🟡 رفع جزئی | در اسکن import (وقتی requirements.txt نیست) نام ماژول با جدول IMPORT_TO_DISTRIBUTION (V0: PIL→Pillow، cv2→opencv-python، yaml→PyYAML، bs4→beautifulsoup4، telegram→python-telegram-bot، ...) به نام توزیع درست نگاشت می‌شود و سپس با validate_requirement_spec سنجید |
| M-27 | متوسط | قرعه‌کشی انجام‌شده دوباره قابل اجراست و جوایز تکرار می‌شوند | ✅ رفعشده | draw_lottery در یک تراکنش: claim شرطی active→drawn با rowcount، ثبت winners JSON و امتیاز؛ پیام‌ها بعد از commit؛ خروجی وضعیت؛ SystemRandom. |
| M-28 | متوسط | فعال‌سازی اشتراک idempotent نیست: successful_payment تکراری یا دو کلیک همزمان در مسیر رایگان، اشتراک/امتیاز/رک | ✅ رفعشده | یکتایی payments.charge_id و payments.invoice_id (ایندکس‌های V0) و INSERT پیش از فعال‌سازی در همان تراکنش؛ تحویل دوباره بی‌اثر. |
| M-29 | متوسط | محدودیت scraper برای پلن‌های بدون تاریخ انقضا (اعطای دستی ادمین و Enterprise) به پلن رایگان سقوط می‌کند | ✅ رفعشده | _get_scrape_limit و سقف‌های پروژه با get_effective_plan_key/get_effective_plan (NULL = بدون انقضا). |
| M-30 | متوسط | شمارنده‌ی ری‌استارت watchdog هرگز کاهش/ریست نمی‌شود؛ ربات سالم با کرش‌های پراکنده برای همیشه error می‌شود | ✅ رفعشده | تابع مشترک _restart_allowed: پس از RESTART_COOLDOWN شمارنده صفر می‌شود؛ watchdog و start از همان استفاده می‌کنند. |
| M-31 | متوسط | تبدیل تاریخ خورشیدی و نام روز هفته هر دو نادرست‌اند | ✅ رفعشده | الگوریتم استاندارد jdf (چرخه‌ی ۳۳ساله) و اندیس روز هفته (weekday+2)%7؛ JalaliTests بازنویسی شد (تاریخ‌های مرجع، پیوستگی روزبه‌روز، کبیسه). |
| M-32 | متوسط | staging جریان قبلی هنگام شروع جریان دیگر رها می‌شود؛ مصرف دیسک بدون سقف تا ۲۴ ساعت | ✅ رفعشده | همه‌ی نقاط ورود جریان‌ها با start_managed_flow (V0) شروع می‌شوند، که اول جریان قبلی و staging آن را لغو می‌کند: deploy_new، bot_update، bot_env_add، bot_env_import، bot_db_up، bot_db_pick، bot_db_confirm، bot_db_wait_file (replace)، و stateهای reject_*_reason  |
| M-33 | متوسط | Media Server عمومی بدون timeout سوکت، بدون سقف thread و با خواندن کل فایل در حافظه (DoS روی کل پروسه) | ✅ رفعشده | timeout سوکت handler، سقف اتصال هم‌زمان با BoundedSemaphore و 503 فوری، ارسال تکه‌ای با Content-Length از fstat، nosniff، HEAD بدون body، رد NUL/نام پنهان/جداکننده. |
| M-34 | متوسط | نشت file descriptor فایل لاگ در هر اجرای ربات | ✅ رفعشده | لاگ با with باز و نسخه‌ی والد پس از Popen بسته می‌شود (در مسیر خطا هم). |
| M-35 | متوسط | درخواست آپدیت در وضعیت 'processing' پس از کرش هرگز پاک/لغو نمی‌شود | ✅ رفعشده | recover_stale_processing_requests() درخواست‌های deploy/deploy_update در وضعیت processing را که کار فعالی در این پروسه ندارند (مجموعه‌ی _active_requests) به pending برمی‌گرداند. پیش از هر claim و در _pending_update_for_bot صدا زده می‌شود. _do_apply_update_reque |
| M-36 | متوسط | هر استثنا در زمان‌بند هفتگی thread را برای همیشه متوقف می‌کند | ✅ رفعشده | run_weekly_jobs_if_due: هر کار در try/except جدا با log.exception؛ حلقه‌ی weekly_scheduler هم try/except دارد؛ اجرای هفتگی با کلید weekly_last_run در admin_settings (تصاحب اتمی BEGIN IMMEDIATE) یک‌بار در روز اجرا تضمین می‌شود. announce_weekly_winners دیگر sett |
| M-37 | متوسط | خروجی ZIP کامل ربات: پردازش سنگین هم‌روند در worker، بدون سقف حجم، کپی خام DB در حال نوشتن و بدون گزارش خطا | ✅ رفعشده | خروجی کامل در _run_async و زیر bot_op_lock (بدون انتظار؛ در صورت اشغال پیام BUSY) ساخته می‌شود. مسیر موقت یکتا با tempfile.mkdtemp در TMP_EXPORT_DIR است و پس از کار پاک می‌شود. دیتابیس‌ها با _snapshot_or_copy (snapshot سازگار) کپی می‌شوند و فایل‌های -wal/-shm  |
| M-38 | متوسط | ارسال هم‌روند تک‌تک فایل‌های پروژه به هر مدیر داخل worker؛ اشغال thread pool و سیل پیام | ✅ رفعشده | پاسخ «درخواست ثبت شد» و پاک کردن state ابتدا انجام می‌شود. کل اعلان مدیران (پیام با md_escape، ذخیره‌ی admin_msg_id، فایل بررسی) با _run_async به پس‌زمینه رفت. برای هر مدیر دقیقاً یک فایل فرستاده می‌شود: zip اصلی، فایل تکی، یا یک review.zip از فایل‌های پروژه ( |
| M-39 | متوسط | ارسال همگانی روی خطاهای دائمی هم ۳ بار retry می‌کند، retry_after/429 را نادیده می‌گیرد و در هر تلاش کوئری DB ا | ✅ رفعشده | _deliver: retry فقط برای خطای گذرا (network_error، 429، 5xx) با رعایت parameters.retry_after (سقف 30s) و backoff نمایی؛ 403/400 بی‌تکرار؛ رد Markdown (4xx غیر 403/429) یک بار بدون parse_mode؛ get_user/upsert_user در هر تلاش حذف شد؛ _send_one یکپارچه برای رسانه |
| M-40 | متوسط | ترکیب ایموجی تا ۱۸ درخواست HEAD ترتیبی (تا ۷۲ ثانیه) + GET در ترد آپدیت، بدون محدودیت نرخ؛ قابل استفاده برای ا | ✅ رفعشده | cooldown per-user و سقف هم‌زمانی سراسری، deadline برای جست‌وجو، کش نتایج (خطای شبکه کش نمی‌شود)، دریافت stream با سقف حجم. |
| M-41 | متوسط | get_setting همه‌ی خطاهای DB را می‌بلعد و مقدار پیش‌فرض (از جمله توکن تستی پرداخت) برمی‌گرداند | ✅ رفعشده | ریشه: except Exception: return default. get_setting_strict اضافه شد: فقط نبود کلید/جدول → default؛ هر خطای دیگر log.error و SettingsReadError. get_setting (امضای قبلی) خطا را ثبت و default برمی‌گرداند (فقط برای کلیدهای غیرحساس). get_payment_token از نسخه‌ی str |
| M-42 | متوسط | درج متن کنترل‌شده توسط کاربر در پیام‌های Markdown بدون escape یا fallback؛ پیام‌ها (خوش‌آمد، اعلان تیکت به ادم | ✅ رفعشده | md_escape/_md_code برای نام کاربر، موضوع/متن تیکت، شرکت، عنوان چالش، نام فایل و … در فایل‌های V7. |
| M-43 | متوسط | خطاهای خواندن zip در extract_db_files_from_zip به DeployError تبدیل نمی‌شوند و کاربر بی‌پاسخ می‌ماند | ✅ رفعشده | helperهای مشترک در staging.py: open_zip_safely، check_zip_member (مسیر/رمز/symlink/نوع فایل) و copy_zip_member (شمارنده‌ی بایت، تطابق هدر، نسبت فشرده‌سازی، تبدیل خطاهای zipfile/zlib/OSError/EOFError/NotImplementedError به DeployError). extract_zip_safely و ext |
| M-44 | متوسط | callback enter_discount پلن/مدت را بدون اعتبارسنجی می‌پذیرد: دور زدن گارد قیمت checkout (خرید پلن free با مبلغ | ✅ رفعشده | enter_discount با cb_parts و get_purchasable_subscription؛ route_state بدون KeyError و با clear_state؛ پلن رایگان/ناموجود رد می‌شود. |
| M-45 | متوسط | ارسال کد چالش: نام فایل کاربر بدون پاک‌سازی در مسیر، بدون سقف حجم/نوع، بدون بررسی وجود/مهلت چالش و بدون بازخور | ✅ رفعشده | نام فایل تولیدی (challenge_<id>_<uid>_<ts>_<rand>.py) در DATA_DIR/challenge_submissions، فقط .py و سقف ۱MB، بررسی وجود/وضعیت/deadline چالش در هر دو مرحله، clear_state و پیام در همه‌ی شکست‌ها. |
| M-46 | متوسط | دور زدن سهمیه‌ی روزانه‌ی استخراج: درخواست‌های pending/rejected شمرده نمی‌شوند | ✅ رفعشده | رزرو ردیف scrape_requests با وضعیت running در BEGIN IMMEDIATE؛ سهمیه همه‌ی وضعیت‌ها جز blocked/error را می‌شمارد. |
| M-47 | متوسط | همه‌ی کتابخانه‌های کاربران در site-packages مشترک خود میزبان نصب می‌شوند | 🟡 رفع جزئی | HOST_PROTECTED_DISTRIBUTIONS (pip، setuptools، wheel، requests، urllib3، idna، certifi، charset-normalizer، beautifulsoup4، soupsieve) برای ربات کاربر نصب یا تغییر نسخه داده نمی‌شوند و به نام کاربر ثبت نمی‌شوند (در گزارش به‌عنوان «روی سرور موجود است» می‌آیند). |
| L-01 | عادی | share_to_group بدون بررسی مالکیت پروژه و گروه رکورد اشتراک درج می‌کند | ✅ رفعشده | share_to_group پس از بررسی مالکیت پروژه و گروه با INSERT ... SELECT ... WHERE NOT EXISTS (بدون ایندکس یکتا). |
| L-02 | عادی | ثبت درخواست استقرار در دو تراکنش جدا؛ ربات pending بدون درخواست در صورت خطا | ✅ رفعشده | INSERT ربات و درخواست در یک تراکنش (یک بلوک get_db با commit/rollback خودکار V0) انجام می‌شود. در خطا پوشه‌ی نهایی با _remove_bot_dir پاک می‌شود و به کاربر پیام داده می‌شود. در آپدیت، خطای INSERT پوشه‌ی pending_dir را پاک می‌کند. |
| L-03 | عادی | snapshot دیتابیس در حالت قفل بی‌صدا به کپی خام (احتمالاً ناسازگار) برمی‌گردد | ✅ رفعشده | _snapshot_or_copy فقط وقتی کپی ساده می‌کند که هدر «SQLite format 3\0» نباشد، یا خطا از نوع خرابی/غیرقفل باشد. برای OperationalError قفل یا busy، سه بار با تأخیر تلاش می‌کند و سپس خطا را بالا می‌برد. فایل نیمه‌کاره پاک می‌شود. _sqlite_snapshot روی خطای قفل به ا |
| L-04 | عادی | حذف ربات pending درخواست deploy آن را لغو نمی‌کند؛ تأیید بعدی ادمین کرش می‌کند و درخواست approved ثبت می‌شود | ✅ رفعشده | delete_bot_service درخواست‌های pending نوع deploy همان bot_id را هم cancelled می‌کند. |
| L-05 | عادی | check_plan_limit غیراتمی است (TOCTOU) و درخواست‌های هم‌زمان می‌توانند از سقف پلن عبور کنند | ✅ رفعشده | plan_resource_lock(user_id): قفل per-user reentrant درون‌پروسه‌ای برای اتمی کردن «بررسی سقف + ثبت/تغییر وضعیت»؛ check_plan_limit پارامتر include_pending گرفت تا درخواست‌های pending در لحظه‌ی ثبت درخواست شمرده شوند. / یکپارچهسازی: بررسی و ثبت سقف در deploy/life |
| L-06 | عادی | check_activation برای کاربر فعالی که چک کانال را رد کند (یا هنگام خطای API بله) «نیاز به دعوت» برمی‌گرداند و د | ✅ رفعشده | برای کاربر فعال، شکست بررسی کانال مستقیماً need_channel؛ verify یک بار؛ خطای API بله لاگ و fail-closed. |
| L-07 | عادی | جریان اخبار/درباره ما رسانه را نادیده می‌گیرد و ورودی خالی، محتوا را پاک یا خبر خالی را همگانی می‌کند | ✅ رفعشده | ورودی خالی (رسانه‌ی بدون کپشن/استیکر) برای هر چهار state رد و state حفظ می‌شود؛ متن راهنمای خبر همگانی به «فقط متن» اصلاح شد. |
| L-08 | عادی | «درآمد این ماه» ساعت فعلی روز را نگه می‌دارد و پرداخت‌های اول ماه قبل از آن ساعت را حساب نمی‌کند | ✅ رفعشده | شروع ماه با replace(day=1, hour=0, minute=0, second=0, microsecond=0). |
| L-09 | عادی | لیست درخواست‌ها و تیکت‌ها جدیدترین‌ها را با سقف ثابت نشان می‌دهد و صفحه‌بندی ندارد؛ موارد قدیمی پنهان می‌مانند | ✅ رفعشده | COUNT(*) واقعی، ترتیب قدیمی‌ترین اول و صفحه‌بندی (pending_requests:<page>، tickets_admin:<page>)؛ LEFT JOIN تا ردیف بدون کاربر پنهان نشود. |
| L-10 | عادی | قواعد اعلام‌شده‌ی خرید اشتراک (محدودیت ۳ بار خرید پایه و max_buy) هیچ‌جا اعمال نمی‌شوند | ❌ رفعنشده | قاعده‌ی «۳ بار خرید پایه» و max_buy اعمال نشد؛ رفتار فعلی حفظ شد چون طبق audit تصمیم صاحب محصول لازم است. |
| L-11 | عادی | مدت 'yearly' در نگاشت نام فارسی نیست؛ متن منو و توضیح فاکتور «yearly» خام نمایش داده می‌شود | ✅ رفعشده | duration_label مشترک به‌جای dur_fa؛ V5 هم routes/admin و admin/settings را تبدیل کرد. |
| L-12 | عادی | پس از ترکیب موفق، state پاک می‌شود ولی پیام از کاربر می‌خواهد «دو ایموجی دیگر بفرست» | ✅ رفعشده | پس از ترکیب موفق state حفظ می‌شود (هم‌راستا با emoji_to_gif و متن پیام)؛ کامنت یتیم حذف شد. |
| L-13 | عادی | اعتبارسنجی zip آپدیت با شناسه‌ی مدیر به‌جای صاحب ربات و از دست رفتن owner_id/admin_direct پس از انقضای staging | ✅ رفعشده | owner_id = data.get('owner_id', user_id) یک بار محاسبه و در هر دو مسیر (prepare_project_from_zip و validate_project_code) استفاده می‌شود. فیلتر بازسازی staging منقضی، کلیدهای owner_id و admin_direct را حفظ می‌کند. |
| L-14 | عادی | /help دستورات /stats، /invite و /support را معرفی می‌کند که هیچ‌جا پیاده‌سازی نشده‌اند | ✅ رفعشده | متن /help فقط دستورات پیاده‌شده (/start، /menu، /help) را معرفی می‌کند (HELP_TEXT). |
| L-15 | عادی | پاسخ ادمین به تیکت ناموجود: state با user_id=0 ساخته می‌شود و به ادمین «پاسخ ارسال شد» گفته می‌شود | ✅ رفعشده | prompt پاسخ برای تیکت ناموجود/بسته state نمی‌سازد؛ ورودی پاسخ با UPDATE شرطی (status!='closed') و rowcount و نتیجه‌ی ارسال گزارش می‌شود. |
| L-16 | عادی | پیش‌نمایش پروژه فایل را ارسال نمی‌کند ولی پیام «ارسال شد» می‌دهد و فایل در LOGS_DIR باقی می‌ماند | ✅ رفعشده | پیش‌نمایش فایل HTML را از حافظه ارسال می‌کند و چیزی روی دیسک نمی‌ماند. |
| L-17 | عادی | دانلود ZIP/HTML از fallback ستون‌های اصلی (html_code/css_code/js_code و project_name) استفاده نمی‌کند — ناسازگ | ✅ رفعشده | helper واحد کد/نام پروژه با fallback ستون‌های قدیمی برای همه‌ی مسیرهای preview/download؛ ویرایش هر دو مجموعه ستون را نگه می‌دارد. |
| L-18 | عادی | send_broadcast برخلاف _broadcast_to_all_users به کاربران مسدود هم پیام می‌فرستد | ✅ رفعشده | send_broadcast به _broadcast_to_all_users (فیلتر is_blocked=0) تفویض شد. |
| L-19 | عادی | استخراج ایموجی دنباله‌های ZWJ و keycap را اشتباه تجزیه می‌کند | ✅ رفعشده | دنباله‌های ZWJ و keycap درست استخراج می‌شوند. |
| L-20 | عادی | هرس بکاپ بدون توجه به نوع؛ بکاپ‌های دیتابیس آخرین بکاپ کد را حذف می‌کنند و بازیابی فایل‌های گم‌شده در «استقرار | ✅ رفعشده | هرس بکاپ آخرین بکاپ حاوی code را همیشه نگه می‌دارد. finisher: ساخت پوشه‌ی بکاپ با تلاش مجدد در برخورد نام (چند بکاپ در یک ثانیه با FileExistsError شکست می‌خورد). |
| L-21 | عادی | «ریست دیتابیس» برخی جدول‌های کاربر را خالی نمی‌کند ولی موفق گزارش می‌دهد | ✅ رفعشده | جدول‌های سایه با PRAGMA table_list (type='shadow') تشخیص داده می‌شوند و برای SQLite قدیمی با پسوندهای شناخته‌شده‌ی هر ماژول (fts3/4/5، rtree، geopoly)، نه با پیشوند نام. تریگرها پیش از DELETE داخل همان تراکنش BEGIN IMMEDIATE حذف و پس از آن با همان SQL دوباره س |
| L-22 | عادی | ترتیب نادرست unescape در مقدار دوکوتیشنی .env | ✅ رفعشده | unescape مقدار دوکوتیشنی تک‌گذره شد: re.sub(r'\\([\\"n])', ...) که «\\» را پیش از «\n» مصرف می‌کند. |
| L-23 | عادی | لاگ ربات در هر (ری)استارت با حالت 'w' بازنویسی می‌شود؛ traceback علت کرش از بین می‌رود | ✅ رفعشده | لاگ با append و خط جداکننده‌ی شروع اجرا؛ لاگ بزرگ‌تر از LOG_ROTATE_BYTES هنگام شروع به .log.1 منتقل می‌شود. |
| L-24 | عادی | مانیتور منابع با pid کهنه داده‌ی پروسه‌ی دیگر را «فعال» نشان می‌دهد و CPU همیشه 0 است | ✅ رفعشده | get_bot_resources فقط pid تأییدشده را می‌خواند؛ CPU واقعی از /proc/<pid>/stat؛ except Exception. |
| L-25 | عادی | فایل‌های ZIP بازبینی scraper برای درخواست‌های ردشده/بی‌پاسخ هرگز حذف نمی‌شوند و رد کردن وضعیت را بررسی نمی‌کند | ✅ رفعشده | رد/تأیید اتمی (WHERE status='pending')، حذف zip در رد، انقضای بازبینی‌های pending قدیمی‌تر از ۷ روز و حذف فایل‌ها. |
| L-26 | عادی | فایل‌های render_*.html لاگ ادمین هرگز حذف نمی‌شوند | ✅ رفعشده | فایل render_*.html پس از ارسال در finally حذف می‌شود. |
| L-27 | عادی | نبود چرخش لاگ؛ رسیدن لاگ به RLIMIT_FSIZE=200MB باعث خطای نوشتن در خود ربات می‌شود | ✅ رفعشده | watchdog با enforce_bot_log_size لاگ زنده‌ی بزرگ را copy-truncate می‌کند (امن با O_APPEND). |
| L-28 | عادی | توقف ربات فقط پروسه‌ی اصلی را می‌کشد، نه زیرپروسه‌های آن | ✅ رفعشده | توقف با SIGTERM/SIGKILL به کل گروه پروسه (killpg) وقتی ربات رهبر گروه خودش است. |
| L-29 | عادی | فهرست دیتابیس‌ها سقف ندارد و برای هر فایل به‌صورت همگام اتصال SQLite باز می‌کند | ✅ رفعشده | list_bot_db_files پارامتر table_count_limit گرفت: اتصال SQLite برای شمارش جدول فقط برای ۵۰ فایل اول (منو ۲۰ و انتخاب‌ها ۰) باز می‌شود. منو فقط ۲۰ فایل را نشان می‌دهد و تعداد بقیه را می‌گوید. state انتخاب فقط ۲۰ فایل نمایش‌داده‌شده را ذخیره می‌کند و «همه‌ی فایل |
| L-30 | عادی | خواندن کامل فایل لاگ (تا ۲۰۰MB) در حافظه برای نمایش چند خط آخر | ✅ رفعشده | خواندن tail با seek و سقف بایت در read_bot_log_tail و رندر HTML. |
| L-31 | عادی | حلقه‌ی اصلی پاسخ ok:false از getUpdates (401/409) را بی‌صدا نادیده می‌گیرد و نبود BOT_TOKEN بررسی نمی‌شود | ✅ رفعشده | بررسی BOT_TOKEN در main (V0) و لاگ ok:false getUpdates با backoff (V0)؛ V1 ترتیب و پاک‌سازی کامنت‌ها را نگه داشت. |
| L-32 | عادی | _send_md_safe در هر خطا (حتی timeout شبکه) دوباره ارسال می‌کند و _edit_md_safe نتیجه‌ی تلاش اول را برمی‌گرداند | ✅ رفعشده | ریشه: fallback برای هر ok=False اجرا می‌شد و _edit_md_safe نتیجه‌ی اول را برمی‌گرداند. api برای خطای شبکه network_error=True علامت می‌زند؛ _is_markdown_error فقط ردِ خود بله (4xx غیر از 429) را مبنای ارسال دوباره‌ی متن ساده می‌داند؛ هر دو تابع نتیجه‌ی آخرین تل |
| L-33 | عادی | خطاهای غیر DeployError هنگام استخراج zip دیتابیس بدون پیام به کاربر | ✅ رفعشده | با M-43 همه‌ی خطاهای خواندن zip در extract_db_files_from_zip به DeployError تبدیل می‌شوند که handle_bot_db_file می‌گیرد و به کاربر پیام می‌دهد. |
| L-34 | عادی | تأیید استقرار رباتی که صاحبش حذف کرده یا شکست راه‌اندازی: استثنا یا پیام موفقیت نادرست | ✅ رفعشده | cancel_pending_updates_for_bot (هنگام حذف ربات) درخواست‌های deploy باز را هم cancelled می‌کند. تأیید وجود ربات و status='pending' را بررسی می‌کند و در غیر این صورت درخواست را cancelled می‌کند و به مدیر اطلاع می‌دهد. اگر start_bot_process مقدار None برگرداند، و |
| L-35 | عادی | callback_data ناقص/نامعتبر استثنا می‌دهد (ValueError/IndexError/KeyError) و کاربر بی‌پاسخ می‌ماند | ✅ رفعشده | ریشه: استثناهای parse callback_data فقط در process_update لاگ می‌شد و query['message'] پیش از answer خوانده می‌شد. router اول answer_callback می‌کند، callback بدون message را با لاگ رها می‌کند، و ValueError/IndexError/KeyError حین مسیریابی را با traceback (exc |
| L-36 | عادی | project_id کهنه در state پس از حذف پروژه باعث TypeError در پیش‌نمایش/دانلود می‌شود؛ حذف، رکوردهای وابسته را با | ✅ رفعشده | بررسی None در preview/download، حذف ردیف‌های وابسته و پاک کردن state هنگام حذف پروژه. |
| L-37 | عادی | دسترسی مستقیم به PLANS[plan] و u['plan'] بدون بررسی None/کلید نامعتبر | ✅ رفعشده | پلن مؤثر به‌جای u['plan']/PLANS[plan]. |
| L-38 | عادی | شکست پس از Popen موفق، پروسه را در حال اجرا رها می‌کند ولی None برمی‌گرداند | ✅ رفعشده | شکست پس از Popen: پروسه متوقف، از bot_processes حذف و pid پاک می‌شود؛ None برمی‌گردد. |
| L-39 | عادی | استثنای پیش‌بینی‌نشده در _do_lib_install درخواست را برای همیشه pending می‌گذارد و کاربر/مدیر مطلع نمی‌شوند | ✅ رفعشده | بدنه‌ی _do_lib_install در try/except Exception با log.exception (فقط نام نوع خطا) قرار گرفت؛ هر خطا (OSError از subprocess/mkdir، خطای DB) به status='failed' در library_installs و pending_requests و پیام به کاربر/مدیر ختم می‌شود؛ ثبت نتیجه هم جداگانه محافظت شد |
| L-40 | عادی | پیام همگانی با نوع پیام پشتیبانی‌نشده (مکان، مخاطب و …) متن خالی همگانی می‌کند و پیش از ارسال واقعی «ارسال‌شده | ✅ رفعشده | پیام بدون متن و رسانه رد و state حفظ می‌شود؛ news_items بعد از پایان ارسال با broadcasted بر اساس ok>0 ثبت می‌شود. |
| L-41 | عادی | جستجوی کاربر با پیام بدون متن، یک کاربر تصادفی بدون یوزرنیم را نشان می‌دهد؛ اگر کاربر پیدا نشود، مدیر در state | ✅ رفعشده | ورودی خالی رد می‌شود (state حفظ)؛ «یافت نشد» با دکمه‌ی انصراف (cancel_flow)؛ کارت کاربر مشترک _user_card. |
| L-42 | عادی | جریان‌هایی که به همه‌ی مدیران پیام می‌دهند (تیکت، بازو استور) بدون سقف/ضدتکرار هستند؛ max_support_tickets اعما | ✅ رفعشده | سقف تیکت باز از max_support_tickets پلن مؤثر (شمارش و درج در یک تراکنش)، رد درخواست بازو استور تکراری pending، سقف طول ورودی‌ها. |
| L-43 | عادی | callback دست‌ساز bot_db_pick:<id>:a در جریان جایگزینی باعث TypeError می‌شود؛ اندیس منفی پذیرفته می‌شود | ✅ رفعشده | allow_all در state bot_db_pick ذخیره می‌شود. توکن «a» فقط وقتی allow_all درست است و op جایگزینی نیست پذیرفته می‌شود. اندیس فقط به‌صورت رقم و در بازه‌ی 0 تا len-1 قبول می‌شود. _db_dispatch_op برای replace بدون هدف کاری نمی‌کند. bot_id با cb_parts/cb_int parse م |
| L-44 | عادی | اعتبارسنجی ناقص ورودی‌های عددی ادمین (isdigit با ارقام یونیکد، نبود سقف درصد/ساعت/امتیاز) | ✅ رفعشده | parse_int_input مشترک (ارقام فارسی/عربی، جداکننده، بازه)؛ درصد ۱..۱۰۰، ساعت ۱..۸۷۶۰، امتیاز ۱..۱۰^۹، min_points ≥ ۰، قیمت ۱..۱۰^۱۰، دعوت ۰..۱۰۰۰. |
| L-45 | عادی | در stateهای ورود کد خام، پیام غیرمتنی (عکس/استیکر/فایل) کل HTML/CSS/JS پروژه را با رشته‌ی خالی جایگزین می‌کند | ✅ رفعشده | ورودی غیرمتنی در stateهای کد خام رد می‌شود و پیش از جایگزینی نسخه ذخیره می‌شود. |
| L-46 | عادی | مقدار متغیر محیطی حاوی بایت null پذیرفته می‌شود و اجرای ربات را دائماً شکست می‌دهد | ✅ رفعشده | is_valid_env_value: مقدار دارای کاراکتر کنترلی (بایت null و ‎\x01-\x1f‎ به‌جز tab و newline، و ‎\x7f‎) در set_bot_env_vars با پیام روشن رد می‌شود. build_bot_env ردیف‌های قدیمی نامعتبر را بدون لاگ مقدار کنار می‌گذارد. |
| L-47 | عادی | پارس requirements.txt نسخه‌ها و extras را دور می‌ریزد و `~=` و کامنت انتهای خط را خراب می‌کند | ✅ رفعشده | با C-09: کامنت انتهای خط حذف، مشخصه به نام+extras+نسخه‌ی معتبر نرمال و همان رشته (با نسخه) به pip داده می‌شود. برای ثبت در library_installs و یکتاسازی فقط نام canonical استفاده می‌شود. |
| L-48 | عادی | sanitize_filename با بریدن به ۱۰۰ کاراکتر پسوند فایل را حذف می‌کند | ✅ رفعشده | sanitize_filename هنگام کوتاه‌کردن به ۱۰۰ کاراکتر، پسوند (تا ۱۶ کاراکتر) را حفظ می‌کند و فقط بخش اصلی نام را می‌بُرد. |
| H-01 | تقویتی | پردازش ترتیبی آپدیت‌های هر کاربر در dispatch | ✅ رفعشده | _PerUserDispatcher: آپدیت‌های هر کاربر ترتیبی، کاربران موازی، worker منتظر قفل نمی‌ماند؛ سقف صف per-user که successful_payment را هرگز دور نمی‌ریزد؛ pre_checkout بدون صف. |
| H-02 | تقویتی | escape امن متن کاربر در پیام‌های Markdown مدیر/صاحب | ✅ رفعشده | md_escape/_md_code برای متن‌های کاربر (نام، یوزرنیم، موضوع/متن تیکت، نام ربات، promo، عنوان‌ها) در پیام‌های Markdown مدیر؛ پیام آزاد مدیر به کاربر با _send_md_safe. |
| H-03 | تقویتی | بستن صریح اتصال‌های SQLite در مسیرها | ✅ رفعشده | get_db (V0) اتصال را در پایان with می‌بندد؛ همه‌ی مسیرهای V7 از with get_db() استفاده می‌کنند. |
| H-04 | تقویتی | انقضای خودکار state کاربر بر اساس updated_at | ✅ رفعشده | TTL بر اساس updated_at: stateهای حساس (admin_*، create_discount_*، new_challenge_*، new_lottery_*، reject_*، change_payment_token، broadcast_waiting_msg، scrape_reject_reason) ۲ ساعت و بقیه ۲۴ ساعت؛ حذف شرطی (WHERE updated_at=?) تا state تازه‌ی هم‌زمان پاک نشو |
| H-05 | تقویتی | UNIQUE روی شناسه‌ی تراکنش درگاه و ثبت لاگ تطبیق پرداخت | 🟡 رفع جزئی | ایندکس یکتای charge_id/invoice_id (V0) و درج پرداخت پیش از فعال‌سازی در همان تراکنش؛ لاگ ساختاریافته‌ی هر successful_payment بدون داده‌ی حساس. |
| H-06 | تقویتی | executor محدود برای کارهای پس‌زمینه به‌جای thread خام | 🟡 رفع جزئی | کارهای طولانی این بخش (اعلان مدیران، تأیید استقرار، خروجی ZIP) روی استخر محدود _run_async (V0) اجرا می‌شوند. Timerهای جداگانه‌ی env حذف شدند (H-35). |
| H-07 | تقویتی | سریال‌سازی اجرای pip و نصب با یک قفل سراسری | ✅ رفعشده | هر pip install این بخش زیر PIP_LOCK (با مهلت مطابق deadline) و از یک پیاده‌سازی واحد (_pip_install/_pip_install_cmd) با env امن، timeout و «--» اجرا می‌شود. |
| H-08 | تقویتی | ثبت ممیزی (audit log) برای اقدامات حساس مدیران | 🟡 رفع جزئی | audit_admin_action: یک خط log.info «AUDIT admin=… action=… target=…» برای همه‌ی اقدامات حساس (مدیران، توکن با پسوند ماسک‌شده، پلن، امتیاز، مسدودی، تخفیف، همگانی، کانال، قیمت…). |
| H-09 | تقویتی | بهبود ایزوله‌سازی و پوشش تست‌ها | ✅ رفعشده | bootstrap ایزوله، پاک‌سازی extra_admin_ids در tearDown، ابزار مشترک BaleRecorder در tests/_fakes.py، تست معماری اکنون طولانی‌ترین زنجیره‌ی if/elif را مسیر می‌داند (guard ابتدای تابع مجاز)، و ۴۷ تست رگرسیون پایه. / یکپارچهسازی: تست دروازهی مجوز همهی callback/st |
| H-10 | تقویتی | شمارش ارجاعی برای حالت نگهداری و استفاده‌ی یکسان از bot_operation | ✅ رفعشده | تأیید استقرار به‌جای maintenance() تنها، از bot_operation (قفل عملیات + نگهداری) استفاده می‌کند. / یکپارچهسازی: هماهنگکننده: شمارش ارجاعی bots_in_maintenance در locks.py؛ تست یکپارچهسازی. |
| H-11 | تقویتی | ایمن‌سازی preexec_fn در پروسه‌ی چندنخی | ✅ رفعشده | preexec فقط setrlimit با مقادیر از پیش محاسبه‌شده؛ start_new_session به‌جای os.setsid؛ گزارش محدودیت‌ها در والد با prlimit. |
| H-12 | تقویتی | مقاوم‌سازی بکاپ/بازگردانی در برابر symlink و مسیرهای manifest | ✅ رفعشده | بکاپ فقط فایل‌های عادی بدون دنبال کردن symlink را zip می‌کند؛ بازگردانی با write_file_atomic (فایل موقت + os.replace). finisher: بازگردانی (کد و DB) دیگر فایلی را که کد کاربر با symlink به بیرون جایگزین کرده رد نمی‌کند، بلکه symlink را با فایل بکاپ جایگزین می‌ |
| H-13 | تقویتی | ساخت env ربات با allowlist به‌جای denylist واژه‌ها | ✅ رفعشده | ثابت‌های allowlist (INFRA_ENV_KEYS/INFRA_ENV_PREFIXES) در config/constants از قبل موجودند؛ ساخت env ربات در services/hosting/env_vars.py (مالک V3) است و درخواست تغییر به allowlist ثبت شد. pip_subprocess_env برای pip با allowlist پیاده شد. / یکپارچهسازی: build_ |
| H-14 | تقویتی | باز کردن دفاعی دیتابیس‌های غیرقابل‌اعتماد کاربر در پروسه‌ی میزبان | ✅ رفعشده | harden_untrusted_connection: PRAGMA trusted_schema=OFF، SQLITE_DBCONFIG_DEFENSIVE (در Python≥3.12) و progress handler با بودجه‌ی زمانی. در _count_db_tables (۵ ثانیه)، validate_sqlite_file/integrity_check (۶۰ ثانیه)، _sqlite_snapshot (۱۲۰ ثانیه) و _reset_sqlite |
| H-15 | تقویتی | helper مشترک و اتمیک برای claim درخواست‌های pending_requests | 🟡 رفع جزئی | claim_pending_request(req_id, type, new_status, conn) اتمی اضافه شد و درخواست سازمانی از آن استفاده می‌کند. |
| H-16 | تقویتی | دروازه‌ی deny-by-default برای کل دامنه‌ی admin در جدول مسیر | ✅ رفعشده | دروازه‌ی deny-by-default (جزئیات C-03). |
| H-17 | تقویتی | تابع مشترک parse امن callback_data در routes/base.py | ✅ رفعشده | همه‌ی شاخه‌ها با cb_int/cb_parts (از طریق _id/_parts)؛ ورودی نامعتبر ValueError → پیام «درخواست نامعتبر» روتر. |
| H-18 | تقویتی | سلسله‌مراتب مدیران: فقط مدیران پایه (env) بتوانند مدیر اضافه یا حذف کنند، با تأیید برای «افزودن به عنوان مدیر» | ✅ رفعشده | افزودن/حذف مدیر فقط برای BASE_ADMIN_IDS؛ «افزودن به عنوان مدیر» مرحله‌ی تأیید admin_make_manager_ok دارد؛ آیدی مثبت و محدود؛ به بقیه‌ی مدیران اطلاع داده می‌شود. |
| H-19 | تقویتی | کمتر نشان دادن توکن پرداخت و حذف پیام توکن از چت | ✅ رفعشده | نمایش فقط ۴ کاراکتر آخر، حذف پیام توکن از چت، رد توکن خالی/دارای فاصله، تغییر فقط برای مدیر پایه، register_secret و اطلاع به مدیران. |
| H-20 | تقویتی | بررسی کانال پیش از افزودن به کانال‌های اجباری | ✅ رفعشده | قبل از افزودن کانال getChat؛ اعتبارسنجی/تکرار با add_required_channel و حذف با remove_required_channel (قرارداد V8، تطبیق بدون حساسیت به حروف). |
| H-21 | تقویتی | مسدودسازی کاربر (به‌ویژه «کد مخرب») ربات‌های در حال اجرای او را هم متوقف کند | ✅ رفعشده | مسدودی با دلیل malicious_code ربات‌های running کاربر را با stop_bot_service در پس‌زمینه متوقف می‌کند؛ مسدود کردن مدیر رد می‌شود؛ reason فقط از BLOCK_REASONS. |
| H-22 | تقویتی | فیلتر redaction توکن در logger و helper مشترک برای URLهای حاوی توکن | ✅ رفعشده | فیلتر redaction + register_secret/redact، FILE_BASE_URL و download_bale_file/BaleDownloadError مشترک (stream، سقف حجم، مهلت کل، پیام عمومی، زنجیره‌ی استثنای سرکوب‌شده). |
| H-23 | تقویتی | کش کوتاه‌مدت عضویت کانال و حذف UPDATE در هر بررسی | ✅ رفعشده | کش مثبت ۶۰ ثانیه‌ای عضویت فقط در is_active_user (مسیر داغ)؛ check_activation بدون کش؛ نوشتن channel_joined فقط وقتی ۰ است. |
| H-24 | تقویتی | زمان‌بند هفتگی مقاوم و یک‌بار-اجرا | ✅ رفعشده | ledger آخرین اجرا + try/except (جزئیات M-36). |
| H-25 | تقویتی | ارسال همگانی در پس‌زمینه با گزارش پیشرفت | ✅ رفعشده | start_broadcast: thread پس‌زمینه، یک همگانی در هر لحظه (_BROADCAST_LOCK)، on_done و پیام نتیجه به مدیر. |
| H-26 | تقویتی | محدودیت نرخ برای عملیاتی که به همه‌ی ادمین‌ها پیام می‌دهند | ✅ رفعشده | برای درخواست نصب کتابخانه (که به همه‌ی مدیران پیام می‌دهد) سقف ۳ درخواست باز برای هر کاربر اضافه شد، علاوه بر شمارش pending در سهمیه. / یکپارچهسازی: سقف تیکت بر اساس پلن مؤثر و سقف درخواستها در community (V7). |
| H-27 | تقویتی | escape کامل HTML لاگ | ✅ رفعشده | html.escape برای همه‌ی مقادیر لاگ HTML. |
| H-28 | تقویتی | عدم نمایش متن خام استثنا به کاربر | ✅ رفعشده | به کاربر فقط نوع خطا/پیام عمومی؛ جزئیات فقط در لاگ سرور. |
| H-29 | تقویتی | فهرست مجاز ستون‌ها در _set_bot_fields | ✅ رفعشده | _set_bot_fields فقط ستون‌های allowlist را می‌پذیرد (ValueError). |
| H-30 | تقویتی | کاهش زمان نگه‌داشتن قفل ربات در watchdog هنگام قطعی بله | ✅ رفعشده | اعلان‌های watchdog بعد از آزاد شدن قفل ربات؛ try جدا برای هر ربات. |
| H-31 | تقویتی | رد hard link و فایل‌های خارج از پوشه در عملیات دیتابیس | ✅ رفعشده | find_db_files فایل‌هایی با st_nlink>1 یا (st_dev, st_ino) برابر DB_PATH را رد می‌کند و لاگ می‌کند. |
| H-32 | تقویتی | چک حجم کل پیش از snapshot در db_export_service | ✅ رفعشده | db_export_service و خروجی ZIP کامل پیش از snapshot مجموع حجم خام را با ۴ برابر سقف آپلود بله مقایسه می‌کنند و در صورت عبور زود خطا می‌دهند. |
| H-33 | تقویتی | تراکنش اتمیک و UPSERT در set_bot_env_vars | ✅ رفعشده | set_bot_env_vars با BEGIN IMMEDIATE شروع می‌شود و از INSERT ... ON CONFLICT(bot_id,key) DO UPDATE استفاده می‌کند. |
| H-34 | تقویتی | مهلت کلی برای دانلود فایل از بله | ✅ رفعشده | staging.download_bale_file یک wrapper نازک روی bale.client.download_bale_file (V0) شد که مهلت کل دارد (پیش‌فرض ۱۲۰ ثانیه)، و خروجی dict قبلی را حفظ می‌کند. import توکن (TOKEN) و ساخت URL حاوی توکن از این فایل حذف شد (درخواست V0 برای C-04/H-22). |
| H-35 | تقویتی | حذف thread مستقل threading.Timer برای هر نمایش مقدار متغیر | ✅ رفعشده | به‌جای یک threading.Timer برای هر کلیک «نمایش مقدار»، یک ترد واحد با heap زمان‌بندی پیام‌ها را ۳۰ ثانیه بعد حذف می‌کند. |
| H-36 | تقویتی | استفاده از secrets برای کلید کتابخانه‌ی اختصاصی | ✅ رفعشده | lib_key کتابخانه‌ی اختصاصی با secrets.choice ساخته می‌شود (قالب KEY-XXXXXXXXXXXX حفظ شد). |
| H-37 | تقویتی | سقف طول/تعداد برای ورودی‌های آزاد ذخیره‌شونده | ✅ رفعشده | سقف طول برای موضوع/متن تیکت، نام شرکت/توضیح/تعداد کاربر سازمانی، فیلدهای بازو استور. |
| H-38 | تقویتی | پاک‌سازی داده‌ی کاربر در لاگ «Unhandled callback» | ✅ رفعشده | لاگ «Unhandled callback» و callback نامعتبر با شناسه‌ی کاربر و repr(data[:64]) (بدون newline خام). |
| H-39 | تقویتی | داشبورد آمار با سه کوئری GROUP BY به‌جای ۴۲ کوئری | ✅ رفعشده | داشبورد با سه کوئری GROUP BY substr(date,1,10) به‌جای ۴۲ کوئری. |
| H-40 | تقویتی | مرحله‌ی تأیید و پیام شفاف برای حذف کتابخانه | 🟡 رفع جزئی | handle_admin_delete_library rowcount را بررسی می‌کند (رکورد ناموجود → «یافت نشد!») و پیام موفقیت صریحاً می‌گوید فقط رکورد حذف شد و بسته‌ی نصب‌شده روی سرور حذف نمی‌شود؛ docstring دلیل عدم uninstall را توضیح می‌دهد. |
| H-41 | تقویتی | تأیید/رد atomic درخواست scrape و بازبینی | ✅ رفعشده | claim اتمی pending→processing پیش از تأیید/رد. |
| H-42 | تقویتی | ارسال دانلودهای پروژه‌ی وب از حافظه به‌جای فایل موقت در LOGS_DIR | ✅ رفعشده | دانلودها از حافظه ارسال می‌شوند. |
| H-43 | تقویتی | پاک‌سازی نام فایل‌های داخل ZIP خروجی scraper | ✅ رفعشده | نام فایل‌های داخل ZIP خروجی پاک‌سازی و محدود می‌شوند. |
| H-44 | تقویتی | نسخه‌گیری پیش از جایگزینی کامل کد پروژه | ✅ رفعشده | نسخه‌گیری در web_project_versions پیش از جایگزینی کامل کد (با سقف). |
| H-45 | تقویتی | پرهیز از f-string در نام ستون و تجمیع نگاشت آیتم‌ها | ✅ رفعشده | column و amount به هر آیتم SHOP_ITEMS اضافه شد و SHOP_ITEM_COLUMNS (allowlist ثابت ستون‌ها) تعریف شد. / یکپارچهسازی: shop.py از SHOP_ITEMS/SHOP_ITEM_COLUMNS و یک UPDATE شرطی استفاده میکند. |
| H-46 | تقویتی | کش فهرست مدیران | 🟡 رفع جزئی | is_admin برای مدیران اصلی بدون دسترسی DB پاسخ می‌دهد؛ برای extras عمداً کش اضافه نشد تا حذف مدیر فوراً اعمال شود (یک خواندن PK). |
| H-47 | تقویتی | پیکربندی یک‌باره‌ی SQLite و ایندکس‌های پرکاربرد | ✅ رفعشده | WAL یک‌بار در init_db، busy timeout هم‌راستا (۱۰ ثانیه)، ایندکس‌های deployed_bots(user_id,status)، library_installs(user_id,status)، payments(user_id)، payments(created_at)، pending_requests(status,type)، scrape_requests(user_id,created_at)، lottery_entries(lo |
| H-48 | تقویتی | مدیریت rate limit (429) در api | ✅ رفعشده | برای پاسخ 429 با retry_after ≤ ۱۰ ثانیه یک بار صبر و تکرار (نه برای ارسال فایل). |
| H-49 | تقویتی | پاک‌سازی دوره‌ای MEDIA_DIR | ✅ رفعشده | cleanup_media_dir و حلقه‌ی ساعتی اختیاری با MEDIA_RETENTION_HOURS (پیش‌فرض ۰ = خاموش)؛ فقط فایل‌های مستقیم، نه symlink/پوشه. |
| H-50 | تقویتی | شکست صریح مهاجرت‌های init_db | 🟡 رفع جزئی | هر گام مهاجرت جداگانه و با log.error «⛔ migration …» ثبت می‌شود؛ init_db فهرست گام‌های ناموفق را برمی‌گرداند و یک خلاصه‌ی خطا لاگ می‌کند؛ مهاجرت‌های داده‌ای اتمی‌اند و در صورت شکست در استارت بعد دوباره امتحان می‌شوند. |
| H-51 | تقویتی | ارسال مستقیم بایت‌های تصویر بدون فایل موقت و محدودیت حجم پاسخ | ✅ رفعشده | ارسال مستقیم بایت‌ها بدون فایل موقت و سقف حجم پاسخ. |
| H-52 | تقویتی | قفل‌کردن نسخه‌ی وابستگی‌ها | 🟡 رفع جزئی | نسخه‌ها pin نشدند چون نسخه‌ی آزموده‌شده‌ی مشخصی در دست نیست؛ راهنمای constraints (pip freeze) در requirements.txt اضافه شد. |
| H-53 | تقویتی | عدم فراخوانی شبکه داخل قفل سراسری دعوت | ✅ رفعشده | قفل سراسری حذف شد؛ بخش DB اتمی و پیام فعال‌سازی بیرون از تراکنش. |
| H-54 | تقویتی | استفاده از منبع تصادفی امن برای قرعه‌کشی و کدها | ✅ رفعشده | کد پیگیری LIB-XXXXXXXX و کلید کتابخانه‌ی اختصاصی با secrets تولید می‌شوند (random حذف شد). / یکپارچهسازی: قرعهکشی با SystemRandom و کدها/nonce با secrets. |

## ۳. تغییرات انجامشده

- فایلهای تغییرکرده: **106** — فایلهای ایجادشده: **12** — فایلهای حذفشده: **0**. ساختار پوشهها، نام فایلها و نام توابع عمومی حفظ شد.
- خطوط پایتون: 15,236 ← 25,433 (بیشتر افزایش مربوط به ~۳۵۰ تست جدید و منطق امنیتی/اتمیک است).

**فایلهای ایجادشده:**
- `tests/_bootstrap.py` — ایزولهسازی اجباری DATA_DIR برای همهی تستها (C-11)
- `tests/_fakes.py` — شبیهسازهای مشترک Bot API برای تست
- `tests/test_fix_integration.py` — تستهای یکپارچهسازی بین بخشها
- `tests/test_fix_v0.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v1.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v2.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v3.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v4.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v5.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v6.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v7.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)
- `tests/test_fix_v8.py` — تستهای اثبات اصلاحات همان بخش (اکسپلویت مسدود + قابلیت سالم)

**فایلهای تغییرکرده (بر اساس بخش مالک):**
- **V0_foundation**: `kodbot/db/connection.py`، `kodbot/db/schema.py`، `kodbot/db/settings_store.py`، `kodbot/db/user_state.py`، `kodbot/db/users.py`، `kodbot/config/settings.py`، `kodbot/config/plans.py`، `kodbot/config/constants.py`، `kodbot/access/admins.py`، `kodbot/access/plans.py`، `kodbot/bale/client.py`، `kodbot/bale/messaging.py`، `kodbot/bale/keyboards.py`، `kodbot/core/logger.py`، `kodbot/core/background.py`، `kodbot/handlers/hosting/common.py`، `kodbot/handlers/routes/base.py`، `kodbot/handlers/router.py`، `tests/test_smoke.py`، `tests/test_services.py`، `tests/test_architecture.py`، `kodbot/services/hosting/requirements.py`، `kodbot/app.py`
- **V1_payments**: `kodbot/handlers/commerce/shop.py`، `kodbot/handlers/commerce/subscription.py`، `kodbot/services/payments.py`، `kodbot/services/discounts.py`، `kodbot/services/pricing.py`، `kodbot/handlers/routes/commerce.py`، `kodbot/app.py`
- **V2_hosting_runtime**: `kodbot/services/hosting/process.py`، `kodbot/services/hosting/lifecycle.py`، `kodbot/services/hosting/control.py`، `kodbot/services/hosting/locks.py`، `kodbot/services/hosting/logs.py`، `kodbot/services/hosting/project.py`، `kodbot/services/hosting/code_analysis.py`، `kodbot/services/hosting/backups.py`، `kodbot/core/runtime.py`، `kodbot/tasks/watchdog.py`
- **V3_hosting_files**: `kodbot/services/hosting/staging.py`، `kodbot/services/hosting/updates.py`، `kodbot/services/hosting/requirements.py`، `kodbot/services/hosting/databases.py`، `kodbot/services/hosting/db_files.py`، `kodbot/services/hosting/env_vars.py`، `kodbot/utils/files.py`، `kodbot/handlers/hosting/bots.py`، `kodbot/handlers/hosting/database.py`، `kodbot/handlers/hosting/deploy.py`، `kodbot/handlers/hosting/env.py`، `kodbot/handlers/hosting/update.py`، `kodbot/handlers/hosting/upload.py`، `kodbot/handlers/routes/hosting.py`
- **V4_libraries**: `kodbot/handlers/libraries.py`، `kodbot/services/libraries.py`، `kodbot/handlers/admin/libraries.py`، `kodbot/handlers/routes/libraries.py`
- **V5_admin**: `kodbot/handlers/admin/__init__.py`، `kodbot/handlers/admin/bot_store.py`، `kodbot/handlers/admin/bots.py`، `kodbot/handlers/admin/communication.py`، `kodbot/handlers/admin/content.py`، `kodbot/handlers/admin/engagement.py`، `kodbot/handlers/admin/finance.py`، `kodbot/handlers/admin/managers.py`، `kodbot/handlers/admin/panel.py`، `kodbot/handlers/admin/requests.py`، `kodbot/handlers/admin/settings.py`، `kodbot/handlers/admin/stats.py`، `kodbot/handlers/admin/tickets.py`، `kodbot/handlers/admin/users.py`، `kodbot/handlers/routes/admin.py`، `kodbot/services/reports.py`، `kodbot/services/broadcast.py`، `kodbot/services/request_locks.py`، `kodbot/tasks/weekly.py`
- **V6_web**: `kodbot/handlers/web/editor.py`، `kodbot/handlers/web/helpers.py`، `kodbot/handlers/web/projects.py`، `kodbot/handlers/web/tools.py`، `kodbot/services/web_scrape.py`، `kodbot/services/web_templates.py`، `kodbot/handlers/routes/web.py`
- **V7_community**: `kodbot/handlers/community/bot_store.py`، `kodbot/handlers/community/challenges.py`، `kodbot/handlers/community/enterprise.py`، `kodbot/handlers/community/info.py`، `kodbot/handlers/community/profile.py`، `kodbot/handlers/community/tickets.py`، `kodbot/handlers/routes/community.py`، `kodbot/handlers/start.py`، `kodbot/services/invites.py`، `kodbot/services/points.py`، `kodbot/services/lottery.py`، `kodbot/handlers/fun.py`، `kodbot/handlers/routes/fun.py`، `kodbot/services/emoji.py`، `kodbot/services/content.py`
- **V8_infra_rest**: `kodbot/access/membership.py`، `kodbot/media/server.py`، `kodbot/utils/jalali.py`، `kodbot/ui/menus.py`، `kodbot/config/paths.py`، `kodbot_poro_max.py`، `requirements.txt`، `README.md`، `tools/parity_check.py`
- **هماهنگکننده (یکپارچهسازی):** `kodbot/handlers/router.py` (ارسال is_new_user، پاسخ منو پس از فعالسازی)، `kodbot/app.py` (بازیابی درخواستهای processing در استارت)، `kodbot/services/libraries.py` (constraint وابستگیهای میزبان)، `kodbot/services/hosting/locks.py` (شمارش ارجاعی maintenance)، `kodbot/handlers/admin/engagement.py` (Import بلااستفاده)، `tests/test_fix_v3.py` (رفع وابستگی تست به دادهی تستهای دیگر).

### تغییرات رفتاری عمدی (ناشی از رفع باگ)

- **C-01:** مدیر حذف‌شده فوراً دسترسی را از دست می‌دهد و با افزودن مدیر بعدی دوباره ذخیره نمی‌شود. مدیر اصلی از پنل قابل حذف نیست (پیام صریح).
- **C-02:** درخواست استقرار در انتظار، در سقف تعداد ربات پلن حساب می‌شود (کاربر رایگان با یک ربات pending یا running نمی‌تواند درخواست دوم ثبت کند) و هر کاربر حداکثر ۲ درخواست استقرار باز دارد. پوشه‌ی کد درخواست رد‌شده پاک می‌شود. تأییدی که از سقف running بگذرد اجرا نمی‌شود و درخواست در انتظار می‌ماند.
- **C-03:** غیرمدیری که callback مدیریتی بفرستد پیام «دسترسی ندارید» می‌گیرد (قبلاً بی‌صدا یا اجرای عملیات). مدیر حذف‌شده با state نیمه‌کاره: state پاک و پیام به fallback روتر می‌رود.
- **C-04:** پیام خطای دانلود عمومی و بدون URL است.
- **C-05:** مقادیر خارج از ۱/۵/۱۰/۲۵/۵۰ و قرعه‌کشی غیرفعال رد می‌شوند.
- **C-06:** میرور سفارشی فقط اگر یکی از میرورهای فهرست IRAN_MIRRORS یا https://pypi.org/simple/ باشد پذیرفته می‌شود (قبلاً هر متنی). همه‌ی مسیرهای میرور فقط برای کاربر فعال با پلن دارای personal_mirror است. ثبت نصب خودکار approved_by=NULL دارد. پیام خطای نصب برای کاربر دیگر خروجی pip را نشان نمی‌دهد. نام‌هایی با پسوند whl/zip/tar رد می‌شوند و spec بدون فاصله ذخیره می‌شود (مثلاً Flask>=2.0).
- **C-07:** کدی که بین ورود و پرداخت تمام/منقضی شود در pre_checkout رد می‌شود.
- **C-08:** بدون تنظیم KODBOT_BOT_UID_BASE رفتار اجرای ربات مثل قبل (همان uid) است؛ مجوز فایل‌های داده محدودتر شد؛ با تنظیم آن هر ربات uid جدا دارد.
- **C-09:** خطوط URL/VCS/مسیر/گزینه/marker در requirements.txt دیگر نصب نمی‌شوند و در پیام نتیجه به‌عنوان «رد شدند» نمایش داده می‌شوند. نسخه‌ها و extras حفظ می‌شوند (قبلاً حذف می‌شدند). پروسه‌ی pip دیگر هیچ متغیر محیطی جز allowlist را نمی‌بیند.
- **C-10:** سایت‌هایی که فقط با cloudscraper (عبور از Cloudflare) قابل دریافت بودند دیگر دریافت نمی‌شوند؛ آدرس داخلی با پیام امن رد می‌شود.
- **C-11:** اجرای تست‌ها دیگر هرگز DATA_DIR محیطی را لمس نمی‌کند.
- **C-12:** فاکتور ۱ ساعت معتبر است؛ فاکتور جدید قبلی را لغو می‌کند؛ پرداخت ناهمخوان فعال نمی‌شود ولی ثبت و به مدیر اعلام می‌شود.
- **C-13:** —
- **C-14:** پلن پولی منقضی در سقف ربات/کتابخانه (check_plan_limit) و هر جا helper استفاده شود free حساب می‌شود؛ پلن‌های دستی/سازمانی (NULL) منقضی نمی‌شوند.
- **C-15:** پرداخت‌های رسیده هنگام ری‌استارت پردازش می‌شوند.
- **C-16:** /menu و دکمه‌ی منوی اصلی اکنون هر جریان نیمه‌کاره (از جمله awaiting_payment و جریان‌های مدیر) را لغو می‌کنند؛ stateهای رهاشده منقضی می‌شوند.
- **C-17:** سالانه ۳۶۵ روز.
- **C-18:** pid کهنه‌ی دیتابیس دیگر هرگز signal نمی‌شود.
- **C-19:** stream لاگ پس از سقف زمان/تعداد متوقف می‌شود.
- **C-20:** درخواست هم‌زمان دوم یک کاربر رد می‌شود.
- **M-01:** پیام لاگ خطاهای شبکه فقط نام استثنا را دارد.
- **M-02:** بدون env ADMIN_IDS هیچ مدیر اصلی وجود ندارد (پیش‌تر شناسه‌ی 2063033830 مدیر می‌شد). ADMIN_IDS نامعتبر دیگر برنامه را در import از کار نمی‌اندازد. هشدار/اعلان توکن تستی در هر استارت.
- **M-03:** کتابخانه‌ی اختصاصی و «کلید» حالا کاربر فعال می‌خواهند؛ new_custom_lib/use_lib_key/ذخیره هم ویژگی custom_library پلن مؤثر را می‌خواهند (قبلاً فقط منو بررسی می‌کرد). پیام رد با sendMessage فرستاده می‌شود (روتر callback را از قبل answer کرده است).
- **M-04:** —
- **M-05:** mappingهای نامعتبر رد می‌شوند و به کاربر گفته می‌شود؛ جایگزینی فقط روی کلمه‌ی کامل انجام می‌شود (قبلاً زیررشته) و زنجیره‌ای نیست.
- **M-07:** کلیک دوم/هم‌زمان پیام «قبلاً پردازش شده» می‌گیرد؛ همگانی معرفی در پس‌زمینه با گزارش نتیجه.
- **M-08:** پیام‌های هم‌زمان (آلبوم/ارسال دوباره) دیگر همگانی یا رکورد تکراری نمی‌سازند؛ مدیر بلافاصله «شروع شد» و بعد نتیجه را می‌گیرد.
- **M-09:** درخواست غیرسازمانی یا رسیدگی‌شده تغییر نمی‌کند و پیام «قبلاً پردازش شده یا سازمانی نیست» نمایش داده می‌شود؛ پلن سازمانی بدون انقضا.
- **M-10:** رد پس از تأیید (یا با شناسه‌ی درخواست آپدیت) دیگر ربات در حال اجرا را rejected نمی‌کند.
- **M-11:** کلیک دوم یا مدیر دوم پیام «قبلاً پردازش شده» می‌گیرد. پیام مدیر بلافاصله «⏳ در حال نصب و اجرا» می‌شود و نتیجه بعداً ویرایش می‌شود.
- **M-12:** چند فایلی که هم‌زمان فرستاده شوند پشت‌سرهم پردازش می‌شوند (همه در یک staging). فایلی که پس از ثبت/لغو برسد نادیده گرفته می‌شود و کاربر پیام «نشست منقضی شده» می‌گیرد.
- **M-13:** درخواست‌های در انتظار در سهمیه‌ی کتابخانه شمرده می‌شوند و حداکثر ۳ درخواست باز مجاز است. وضعیت pending_requests پس از کلیک تایید فوراً processing می‌شود.
- **M-14:** —
- **M-15:** تصمیم ثبت‌شده هرگز بازنویسی نمی‌شود.
- **M-16:** مدیران اضافه پس از ری‌استارت هم اعلان‌های تأیید را دریافت می‌کنند.
- **M-17:** حذف آخرین کانال عضویت اجباری را غیرفعال می‌کند (قبلاً کانال پیش‌فرض برمی‌گشت).
- **M-18:** کاربر واجد شرایط با /start یا دکمه‌ی بررسی فعال می‌شود.
- **M-19:** تنظیمات پنل بعد از ری‌استارت حفظ می‌شوند؛ کیبورد عضویت روتر همان کیبورد /start است (لینک ble.ir و همه‌ی کانال‌های اجباری).
- **M-20:** ربات پس از نصب کتابخانه‌ها اجرا می‌شود (تأیید تا چند دقیقه طول می‌کشد)؛ پیام موفقیت شامل گزارش نصب است.
- **M-21:** mappingها واقعاً ذخیره و در دیپلوی بعدی روی کد کاربر اعمال می‌شوند (قبلاً عملاً بی‌اثر بود).
- **M-22:** کاربر قدیمی با /start <id> دیگر دعوت حساب نمی‌شود.
- **M-23:** «افزودن متن» کار می‌کند.
- **M-24:** حافظه‌ی خریداری‌شده واقعاً اعمال می‌شود؛ پلن پولی منقضی سقف free می‌گیرد.
- **M-25:** نصب خودکار تکراری ردیف تازه در library_installs نمی‌سازد و سهمیه را دوباره مصرف نمی‌کند.
- **M-26:** برای ماژول‌های رایجی که نام توزیعشان متفاوت است، پکیج درست نصب می‌شود.
- **M-27:** قرعه‌کشی انجام‌شده دوباره اجرا نمی‌شود.
- **M-28:** —
- **M-29:** پلن اعطایی مدیر/سازمانی سهمیه‌ی واقعی پلن را می‌گیرد.
- **M-30:** ربات با کرش‌های پراکنده دیگر دائماً error نمی‌شود.
- **M-31:** تاریخ‌های خورشیدی نمایش‌داده‌شده اکنون درست‌اند (قبلاً سال/ماه غلط).
- **M-32:** شروع هر جریان جدید، جریان نیمه‌کاره‌ی قبلی و فایل‌های موقت آن را پاک می‌کند.
- **M-33:** اتصال اضافه 503 می‌گیرد.
- **M-34:** —
- **M-35:** درخواستی که با ری‌استارت وسط کار مانده بود دوباره در صف مدیر ظاهر می‌شود؛ خطای غیرمنتظره در اعمال آپدیت، درخواست را failed می‌کند و به مدیر اطلاع می‌دهد.
- **M-36:** اجرا در هر دقیقه‌ی ساعت ۹ شنبه (نه فقط دقیقه‌ی ۰) ولی فقط یک بار؛ ری‌استارت در همان روز جایزه‌ی تکراری نمی‌دهد. اگر کاری وسط اجرا شکست بخورد در همان هفته تکرار نمی‌شود (لاگ می‌شود).
- **M-37:** در شکست یا حجم زیاد، کاربر پیام خطا می‌گیرد (قبلاً پیامی نمی‌آمد). کپشن فایل متن ساده است.
- **M-38:** مدیر برای پروژه‌ی چندفایلی یک zip بررسی می‌گیرد، نه چند فایل جدا.
- **M-39:** کاربرانی که ربات را بسته‌اند فقط یک بار تلاش می‌شوند؛ پیام Markdown نامعتبر به‌صورت متن ساده می‌رسد.
- **M-40:** درخواست‌های پشت‌سرهم پیام «کمی صبر کنید» می‌گیرند.
- **M-41:** خطاهای DB در خواندن تنظیمات اکنون در لاگ دیده می‌شوند.
- **M-42:** —
- **M-43:** zip خراب دیتابیس پیام خطای فارسی می‌دهد. zip دیتابیس با نسبت فشرده‌سازی مشکوک رد می‌شود.
- **M-44:** —
- **M-45:** فایل‌های جدید در پوشه‌ی challenge_submissions ذخیره می‌شوند (فایل‌های قدیمی دست نخوردند).
- **M-46:** درخواست‌های pending/rejected در سهمیه حساب می‌شوند.
- **M-47:** requests و دیگر وابستگی‌های خود کدبات در requirements.txt کاربر نادیده گرفته می‌شوند (نسخه‌ی سرور استفاده می‌شود).
- **L-01:** —
- **L-03:** وقتی ربات در حال نوشتن دیتابیس است، بکاپ/خروجی/آپدیت به‌جای کپی خام احتمالاً ناسازگار، پیام «بکاپ ناموفق» یا خطا می‌دهد (و هیچ تغییری اعمال نمی‌شود).
- **L-04:** —
- **L-06:** —
- **L-07:** پیام خطا به‌جای پاک‌کردن محتوا/همگانی خالی.
- **L-08:** درآمد ماه پرداخت‌های روز اول را کامل شامل می‌شود.
- **L-09:** ترتیب لیست از جدیدترین به قدیمی‌ترین تغییر کرد؛ دکمه‌های قبلی/بعدی.
- **L-10:** —
- **L-11:** «یک ساله» به‌جای yearly خام.
- **L-12:** —
- **L-13:** کد آپدیت مدیر با پلن و mapping صاحب ربات سنجیده می‌شود.
- **L-14:** سه خط /stats، /invite، /support از راهنما حذف شد.
- **L-15:** پیام «یافت نشد/بسته شده» و «ارسال ناموفق» به‌جای «ارسال شد» دروغین.
- **L-16:** کاربر واقعاً فایل پیش‌نمایش را دریافت می‌کند.
- **L-17:** —
- **L-18:** کاربران مسدود اعلان چالش نمی‌گیرند.
- **L-19:** —
- **L-20:** —
- **L-21:** جدول عادی کاربر با نام شبیه جدول سایه (مثل docs_users) هم پاک می‌شود. تریگرهای AFTER DELETE هنگام ریست اجرا نمی‌شوند.
- **L-22:** "C:\\new" دیگر به خط جدید تبدیل نمی‌شود.
- **L-23:** traceback کرش قبلی در لاگ می‌ماند.
- **L-24:** ربات متوقف «متوقف» نمایش داده می‌شود.
- **L-25:** —
- **L-26:** —
- **L-27:** —
- **L-28:** زیرپروسه‌های ربات هم متوقف می‌شوند.
- **L-29:** برای ربات‌هایی با فایل‌های دیتابیس زیاد، فقط ۲۰ فایل اول فهرست می‌شوند و بقیه با یک خط شمارش نشان داده می‌شوند.
- **L-30:** —
- **L-31:** —
- **L-32:** روی timeout/خطای شبکه دیگر پیام تکراری متن ساده ارسال نمی‌شود.
- **L-34:** پیام موفقیت فقط وقتی اجرا واقعاً موفق باشد ارسال می‌شود.
- **L-35:** کاربر برای دکمه‌ی خراب/دستکاری‌شده پیام «⚠️ درخواست نامعتبر است…» می‌گیرد.
- **L-36:** —
- **L-37:** —
- **L-38:** —
- **L-40:** پیام خطا برای مکان/مخاطب.
- **L-41:** —
- **L-42:** —
- **L-44:** ورودی‌های خارج از بازه با پیام خطا رد می‌شوند (state حفظ).
- **L-45:** —
- **L-46:** متغیر با کاراکتر کنترلی ذخیره نمی‌شود.
- **L-47:** نسخه‌ی pin‌شده (==، ~=، >=) رعایت می‌شود.
- **L-48:** نام‌های بلند .db/.py پسوندشان را از دست نمی‌دهند.
- **H-01:** آپدیت‌های بیش از سقف صف یک کاربر (غیر پرداخت) دور ریخته می‌شوند.
- **H-02:** —
- **H-03:** —
- **H-04:** state رهاشده پس از TTL نادیده و حذف می‌شود.
- **H-05:** —
- **H-07:** نصب‌های هم‌زمان پشت‌سرهم اجرا می‌شوند.
- **H-08:** —
- **H-11:** —
- **H-12:** —
- **H-14:** عملیات خیلی طولانی روی دیتابیس کاربر قطع می‌شود و خطا می‌دهد.
- **H-15:** —
- **H-16:** —
- **H-17:** —
- **H-18:** مدیران اضافه دیگر نمی‌توانند مدیر بسازند/حذف کنند.
- **H-19:** مدیر اضافه دکمه‌ی تغییر توکن را نمی‌بیند.
- **H-20:** کانال نامعتبر/بدون دسترسی ذخیره نمی‌شود؛ پیام «از قبل در فهرست است»؛ اعلام غیرفعال شدن عضویت اجباری با حذف آخرین کانال.
- **H-21:** —
- **H-23:** تا ۶۰ ثانیه پس از ترک کانال کاربر هنوز فعال دیده می‌شود.
- **H-24:** —
- **H-25:** همگانی‌های هم‌زمان پشت سر هم اجرا می‌شوند.
- **H-26:** کاربر با ۳ درخواست باز باید منتظر بررسی بماند.
- **H-27:** —
- **H-28:** —
- **H-29:** —
- **H-30:** —
- **H-31:** فایل دیتابیس hard-link‌شده در منوی دیتابیس دیده نمی‌شود.
- **H-34:** دانلود کند بعد از ۱۲۰ ثانیه با پیام امن متوقف می‌شود.
- **H-37:** ورودی بلند/خالی با پیام خطا رد می‌شود.
- **H-39:** —
- **H-40:** متن پیام حذف تغییر کرد.
- **H-41:** —
- **H-42:** —
- **H-43:** —
- **H-44:** —
- **H-48:** در 429 کوتاه، پیام با تأخیر ارسال می‌شود به‌جای گم شدن.
- **H-49:** —
- **H-51:** —
- **H-52:** —
- **H-53:** —

## ۴. اصلاحات امنیتی

- **C-01 — حذف مدیر دسترسی او را لغو نمی‌کند و افزودن مدیر بعدی، مدیر حذف‌شده را دوباره در دیتابیس ذخیره می‌کند** (✅ رفعشده): ریشه در access/admins (V0) اصلاح شد (BASE_ADMIN_IDS ثابت، get_admin_ids = پایه ∪ extras از DB). در managers.py سه محاسبه‌ی os.getenv('ADMIN_IDS','2063033830') و نوشتن «get_admin_ids() − پایه» حذف شد؛ افزودن/حذف فقط با add_extra_admin/remove_extra_admin (اتمی) و نگاشت کدهای خروجی به پیام انجام می‌شود.
- **C-02 — دور زدن سقف پلن با درخواست‌های استقرار pending نامحدود؛ پرشدن دیسک Volume و سیل فایل به مدیران** (✅ رفعشده): ریشه: سقف ربات فقط در deploy_new و فقط با شمارش running بررسی می‌شد؛ handle_deploy_submit هیچ بررسی نداشت، رد درخواست پوشه را پاک نمی‌کرد و تأیید سقف را چک نمی‌کرد. اصلاح: _deploy_quota_error سقف پلن را با include_pending=True (running+pending) و سقف درخواست‌های باز استقرار (MAX_PENDING_DEPLOYS_PER_USER=2) می‌سنجد؛ هم در deploy_new و هم دوباره سمت سرور در submit داخل plan_resource_lock و پیش از finalize_staged_project اجرا می‌شود. finish_reject_deploy پوشه‌ی ربات رد‌شده را با _remove_bot_dir (فقط زیر BOTS_DIR و غیرمشترک با ربات دیگر همان کاربر) پاک می‌کند. تأیید در پس‌زمینه سقف ربات‌های runnin — _ریسک باقیمانده:_ plan_resource_lock فقط در همین پروسه کار می‌کند (برنامه تک‌پروسه است).
- **C-03 — رفع مسدودی هر کاربر و بستن هر تیکت توسط کاربر عادی (شاخه‌های inline بدون is_admin)** (✅ رفعشده): همه‌ی منطق inline جدول مسیر (unblock، close_ticket، reply_ticket، gift/deduct/send، create_discount، weekly_stats، lottery/challenge، search_bot، تنظیمات، قیمت، توکن، reject_*) به هندلرهای handlers/admin/* منتقل شد و هرکدام is_admin سمت سرور دارند. در ابتدای route_callback/route_state یک دروازه‌ی deny-by-default بر اساس فهرست صریح _ADMIN_CALLBACKS/_ADMIN_CALLBACK_PREFIXES/_ADMIN_STATES قرار گرفت؛ غیرمدیر «⛔ دسترسی ندارید» می‌گیرد و state مدیریتی او پاک می‌شود. weekly_stats فقط برای مدیر. — _ریسک باقیمانده:_ وابستگی به finish_reject_deploy (V3) برطرف شد؛ تابع اکنون موجود است و import روتر بدون stub کار می‌کند.
- **C-04 — افشای توکن ربات (BOT_TOKEN) به کاربر در پیام خطای دانلود فایل چالش** (✅ رفعشده): شاخه‌ی submit_challenge دیگر URL حاوی توکن نمی‌سازد و متن استثنای requests را نشان نمی‌دهد؛ از bale.client.download_bale_file (V0: stream، سقف حجم، deadline، پیام امن BaleDownloadError) استفاده می‌کند؛ import توکن و requests حذف شد.
- **C-05 — ساخت امتیاز نامحدود با مقدار منفی در callback spend_lottery** (✅ رفعشده): ریشه: spend_points/add_points مقدار ≤ ۰ را می‌پذیرفت. _credit/_debit با اعتبارسنجی؛ LOTTERY_SPEND_OPTIONS مشترک؛ spend_points_on_lottery در یک تراکنش BEGIN IMMEDIATE: فعال بودن قرعه‌کشی + min_points + کسر شرطی + درج ورودی‌ها (rollback کامل در خطا)؛ callback با cb_parts/cb_int.
- **C-06 — میرور سفارشی بدون اعتبارسنجی: نصب بسته از ایندکس دلخواه مهاجم روی مفسر اصلی کدبات (RCE/زنجیره‌ی تأمین و SSRF)، حتی بدون تأیید ادمین** (✅ رفعشده): ریشه: متن دلخواه کاربر به‌عنوان میرور بدون هیچ بررسی در state ذخیره و با -i به pip روی مفسر خود کدبات داده می‌شد و برای کتابخانه‌ی از پیش تاییدشده بدون دخالت مدیر نصب می‌شد؛ بررسی پلن personal_mirror هم فقط در نمایش دکمه بود. اصلاح: (۱) منطق set_mirror/custom_mirror/select_mirror از routes به هندلرهای handlers/libraries منتقل شد و هر کدام سمت سرور «کاربر فعال یا مدیر + ویژگی personal_mirror در پلن مؤثر» را بررسی می‌کنند. (۲) state set_mirror فقط URLی را می‌پذیرد که is_allowed_index_url (V0: فقط https، بدون userinfo/query، تطبیق دقیق با IRAN_MIRRORS یا PyPI رسمی) تایید کند؛ سازوکار میرور تاییدش — _ریسک باقیمانده:_ تست‌ها نوشته شده ولی به‌دلیل در دسترس نبودن محیط اجرای کد در این نوبت اجرا نشدند (فقط بازبینی ایستا) — هماهنگ‌کننده باید tests/test_fix_v4.py را اجرا کند. pip همچنان روی مفسر مشترک کدبات با همان uid اجرا می‌شود؛ setup.py یک بسته‌ی PyPI (از ایندکس مجاز، پس از تایید مدیر یا نام قبلاً تاییدشده) هنوز می
- **C-07 — دور زدن سقف max_uses کد تخفیف (حتی کد یک‌بارمصرف/۱۰۰٪) با اعتبارسنجی در لحظه‌ی ورود و مصرف بی‌شرط در لحظه‌ی پرداخت** (✅ رفعشده): مصرف کد در لحظه‌ی پرداخت با consume_discount_in_tx شرطی (UPDATE ... WHERE is_active=1 AND used_count<max_uses AND انقضا) + INSERT discount_uses در تراکنش فعال‌سازی؛ رزرو: discount_problem فاکتورهای pending دیگران را هم حساب می‌کند؛ اعتبارسنجی مجدد در create_invoice و pre_checkout.
- **C-08 — اجرای کد ربات کاربر بدون هیچ ایزوله‌سازی؛ دسترسی کامل به دیتابیس اصلی، اسرار و ربات‌های دیگر** (🟡 رفع جزئی): ریشه: پروسه‌ی ربات با همان uid کدبات و بدون محدودیت اجرا می‌شد. اصلاح: (۱) ایزوله‌سازی uid اختیاری: با KODBOT_BOT_UID_BASE (uid=base+bot_id برای هر ربات) یا KODBOT_BOT_UID/GID، Popen(user, group, extra_groups=[]) و chown امن پوشه‌ی ربات (_prepare_sandbox_dir بدون دنبال کردن symlink/hardlink، رد پوشه‌ی خارج از BOTS_DIR)؛ اگر پیکربندی شده ولی کدبات root نیست، ربات اجرا نمی‌شود (fail-closed). (۲) همیشه: start_new_session، umask 077، stdin=DEVNULL، HOME پوشه‌ی ربات در حالت sandbox، env با نشانگر KODBOT_BOT_ID. (۳) _harden_storage: DATA_DIR 0711، kodbot.db و wal/shm 0600، لاگ/بکاپ/staging/pending/e — _ریسک باقیمانده:_ تا وقتی اپراتور KODBOT_BOT_UID_BASE را روی سرور (کانتینر root) تنظیم نکند، کد کاربر همچنان با uid کدبات اجرا می‌شود و می‌تواند kodbot.db و /proc/<pid>/environ کدبات را بخواند؛ ایزوله‌سازی شبکه/namespace هم وجود ندارد. پیشنهاد: تنظیم KODBOT_BOT_UID_BASE در Railway و مستندسازی در README (V8).
- **C-09 — اجرای مشخصه‌های دلخواه pip از requirements.txt با محیط کامل اسرار کدبات و بدون محدودیت منابع** (✅ رفعشده): ریشه: هر خط requirements.txt فقط با re.split بریده و بدون اعتبارسنجی (URL، @، git+، مسیر، گزینه‌ی pip) به pip داده می‌شد و pip با کل os.environ میزبان (BOT_TOKEN، PAYMENT_TOKEN، ...) اجرا می‌شد؛ مسیر auto_install فرمان pip جداگانه‌ی خودش را داشت. اصلاح: collect_bot_requirements_detailed هر خط را با validate_requirement_spec (V0) می‌سنجد و فقط «نام[extras]نسخه»ی PEP 508 را نگه می‌دارد؛ خطوط رد‌شده با دلیل گزارش می‌شوند؛ نام فایل آرشیو (whl/zip/tar) هم رد می‌شود (S-33). سقف حجم فایل requirements.txt (۶۴KB) و تعداد مشخصه (۵۰) اضافه شد. _pip_install_cmd تنها سازنده‌ی فرمان است: «--» پیش از spec، - — _ریسک باقیمانده:_ pip هنوز در مفسر خود میزبان (site-packages مشترک، --break-system-packages) و بدون RLIMIT اجرا می‌شود؛ یک پکیج مخرب منتشرشده در PyPI با نام معتبر همچنان می‌تواند کد build خود را اجرا کند، ولی دیگر به اسرار کدبات در env دسترسی ندارد. راه‌حل کامل (venv/--target جدا برای هر ربات) تصمیم معماری است و در ف
- **C-10 — SSRF در ابزار استخراج سایت: بلاک‌لیست رشته‌ای قابل دور زدن، دنبال کردن redirect و واکشی assetهای دلخواه** (✅ رفعشده): check_destination: فقط http/https، رد userinfo/پسوندهای داخلی، resolve با getaddrinfo و رد هر IP غیرسراسری (شامل IPv4-mapped/6to4/NAT64)؛ کلاس‌های اتصال urllib3 که خودشان resolve+اعتبارسنجی و به همان IP وصل می‌شوند (ضد DNS rebinding، SNI/Host حفظ)؛ trust_env=False؛ allow_redirects=False و دنبال کردن دستی (۵ صفحه/۳ asset) با اعتبارسنجی هر hop؛ assetها هم همین مسیر. cloudscraper حذف شد.
- **C-11 — اجرای تست‌ها با دستور مستند README، دیتابیس واقعی DATA_DIR را تغییر می‌دهد و شناسه‌ی 444 را مدیر دائمی می‌کند؛ تست ایزوله‌بودن در discover شکست می‌خورد** (✅ رفعشده): ریشه: test_services با setdefault مقدار DATA_DIR محیطی (Volume واقعی) را نگه می‌داشت و paths قبل از test_smoke با همان مسیر بارگذاری می‌شد. tests/_bootstrap.py ساخته شد که همیشه (نه setdefault) DATA_DIR را روی یک tempdir تازه‌ی همان پروسه، و BOT_TOKEN/ADMIN_IDS آزمایشی می‌گذارد، ROOT را به sys.path اضافه می‌کند و اگر paths.DB_PATH زیر tempdir نباشد با RuntimeError کل تست‌ها را متوقف می‌کند. همه‌ی فایل‌های تست اول آن را import می‌کنند؛ SmokeTests.setUpClass هم assert می‌کند و tearDown تنظیم extra_admin_ids را پاک می‌کند (نشت 444 بین تست‌ها). import بی‌استفاده‌ی io/os/sys حذف شد. — _ریسک باقیمانده:_ README (مالک V8) باید بخش تست را به‌روز کند (در requests ثبت شد).
- **C-12 — چرخه‌ی فاکتور بدون رکورد سمت سرور: pre_checkout همه را تأیید می‌کند، pay_now فاکتورهای متعدد با یک کد تخفیف می‌سازد و پرداخت دوم بدون فعال‌سازی و بدون ثبت از دست می‌رود** (✅ رفعشده): جدول invoices (V0): create_invoice با nonce تصادفی و لغو فاکتور pending قبلی، pop_state_if در pay_now، validate_pre_checkout (وضعیت، انقضای ۱ ساعت، پرداخت‌کننده، مبلغ/ارز، قیمت فعلی، کد تخفیف)، process_successful_payment با تطبیق فاکتور و ثبت پرداخت‌های تطبیق‌نیافته (unmatched/review/duplicate_payment) + اطلاع به مدیران.
- **C-13 — پرداخت موفق با کد تخفیفِ قبلاً مصرف‌شده توسط همان کاربر، به‌خاطر IntegrityError اشتراک را فعال نمی‌کند و پرداخت ثبت نمی‌شود** (✅ رفعشده): _activate_subscription همه‌چیز را در یک تراکنش انجام می‌دهد؛ شکست مصرف کد در مسیر پولی مانع فعال‌سازی نمی‌شود (هشدار به مدیر).
- **C-14 — انقضای اشتراک (plan_expires_at) هیچ‌جا جز web_scrape اعمال نمی‌شود؛ پلن پولی برای همیشه می‌ماند** (✅ رفعشده): ریشه: هیچ resolver واحدی برای انقضا نبود. در access/plans.py قاعده‌ی واحد resolve_plan_key (پولی با plan_expires_at گذشته→free؛ NULL=بدون انقضا؛ کلید ناشناخته→free؛ تاریخ خراب→منقضی‌نشده+هشدار) و get_effective_plan_key/get_effective_plan (ورودی user_id یا ردیف) و get_effective_limits (پلن مؤثر + extra_*) اضافه شد؛ check_plan_limit و get_effective_plan از آن استفاده می‌کنند. مهاجرت داده‌ای یک‌باره 2026_11_admin_granted_plan_no_expiry برای پلن‌هایی که مدیر بعد از خرید داده (پلن فعلی ≠ پلن آخرین پرداخت) plan_expires_at را NULL می‌کند تا با فعال شدن انقضا از دست نروند؛ گزارش قبل/بعد در admin_setti
- **C-15 — هنگام راه‌اندازی همه‌ی آپدیت‌های در صف، از جمله successful_payment، دور ریخته می‌شوند** (✅ رفعشده): _drain_pending_updates صف را با offset صعودی تا انتها می‌خواند، successful_payment را پردازش و بقیه را دور می‌ریزد؛ در خطا به رفتار قبلی (offset آخرین) برمی‌گردد.
- **C-16 — state ماشین FSM با /start، /menu، main_menu و دکمه‌های «انصراف» پاک نمی‌شود؛ پیام بعدی ادمین به عملیات حساس قبلی اعمال می‌شود (بازنویسی توکن پرداخت، پیام همگانی، پیام به کاربر)** (✅ رفعشده): ریشه: تنها راه خروج از FSM، _abort_managed_flow بود که فقط stateهای میزبانی را پاک می‌کرد. abort_any_flow(uid) در hosting/common اضافه شد (staging فقط برای MANAGED_FLOW_STATES پاک می‌شود، سپس هر state حذف می‌شود) و start_managed_flow برای نقاط شروع جریان. router برای /start، /menu، callback main_menu و callback مشترک جدید cancel_flow (CANCEL_FLOW_CALLBACK) پیش از جدول‌های مسیر abort_any_flow را صدا می‌زند؛ cancel_flow مثل main_menu منوی اصلی را نشان می‌دهد. انقضای state بر اساس updated_at (۲ ساعت برای stateهای حساس مدیریتی، ۲۴ ساعت بقیه) اضافه شد. / یکپارچهسازی: دکمههای «انصراف» جریانهای دارای
- **C-17 — اشتراک سالانه (yearly) فقط ۳۰ روز اعتبار می‌گیرد — ناسازگاری کلید مدت بین PLANS و payments** (✅ رفعشده): duration_days از config.plans (yearly=365)؛ مدت ناشناخته رد و لاگ می‌شود؛ مهاجرت داده‌ی V0 خریداران قبلی را اصلاح کرد.
- **C-18 — ارسال SIGKILL به pid کهنه‌ی ذخیره‌شده در دیتابیس؛ کشتن پروسه‌ی نامرتبط (حتی خود کدبات یا ربات کاربر دیگر)** (✅ رفعشده): _terminate_bot_process فقط از شیء Popen (کل گروه با killpg اگر رهبر گروه خودش باشد) یا pidهایی استفاده می‌کند که هویتشان تأیید شده (نشانگر KODBOT_BOT_ID در /proc/<pid>/environ یا argv دقیق ربات قدیمی)؛ بعد از wait هرگز kill روی pid نمی‌زند؛ همه‌ی مسیرهای error/stop pid=NULL می‌کنند.
- **C-19 — حلقه‌ی بی‌پایان stream_logs برای ربات پرلاگ: ارسال سند هر ۵ ثانیه و رشد نامحدود حافظه** (✅ رفعشده): stream_logs: سقف کل مدت و تعداد ارسال، deque(maxlen)، خواندن تکه‌ی جدید با سقف بایت از offset اجرای فعلی، یک stream در هر لحظه برای هر ربات؛ bot_log_msgs (فقط‌نوشتنی) حذف و bot_log_offsets اضافه شد.
- **C-20 — DoS در scraper: دانلود بدون سقف حجم، بدون مهلت کل و تعداد asset نامحدود در thread‌های پردازش آپدیت** (✅ رفعشده): stream با سقف بایت برای صفحه و assetها (Content-Length + شمارنده)، deadline کل ۶۰ ثانیه، حداکثر ۵۰ تلاش asset، سقف parse ۵MB، executor اختصاصی ۲ worker، یک scrape فعال برای هر کاربر و سقف صف سراسری.
- **M-01 — توکن ربات در لاگ‌ها ثبت می‌شود (خطاهای شبکه‌ی api و حلقه‌ی اصلی)** (✅ رفعشده): ریشه: متن استثنای requests شامل URL توکن‌دار بود و در api() و حلقه‌ی اصلی لاگ/برگردانده می‌شد. api و _send_document_big و حلقه‌ی اصلی فقط type(e).__name__ ثبت/برمی‌گردانند؛ SecretRedactingFilter روی logger KodBot و همه‌ی handlerهای root نصب شد که توکن ثبت‌شده (register_secret) و الگوی tapi.bale.ai/(file/)bot<...> را در پیام، آرگومان‌ها و traceback با *** جایگزین می‌کند.
- **M-02 — پیش‌فرض‌های fail-open برای ADMIN_IDS و PAYMENT_TOKEN، parse شکننده و تکرار parse در managers** (✅ رفعشده): ریشه: پیش‌فرض‌های hard-coded و parse شکننده. یک parser واحد _parse_admin_ids (جداکننده‌های , ; فاصله، حذف خالی/غیرعددی با هشدار) و BASE_ADMIN_IDS تغییرناپذیر؛ پیش‌فرض 2063033830 حذف شد (fail-closed با log.error؛ README هیچ پیش‌فرضی مستند نکرده بود). توکن تستی پرداخت فقط به‌عنوان fallback ماند ولی app.main در استارت اگر توکن مؤثر (get_payment_token: پنل← env ← تستی) تستی باشد هشدار بلند می‌دهد و به مدیران اعلان می‌کند (بدون چاپ توکن). / یکپارچهسازی: managers/finance/users از BASE_ADMIN_IDS استفاده میکنند؛ صدور فاکتور با get_payment_token و توقف در خطای DB.
- **M-03 — دور زدن محدودیت پلن و فعال‌سازی در مسیرهای کتابخانه (میرور شخصی و کتابخانه‌ی اختصاصی)** (✅ رفعشده): ریشه: فقط شاخه‌ی install_lib فعال‌بودن و فقط هندلرهای نمایشی پلن را بررسی می‌کردند؛ callbackهای مستقیم (select_mirror، custom_mirror، new_custom_lib، use_lib_key) و stateها هیچ بررسی نداشتند. اصلاح: تابع کمکی واحد _feature_denial (کاربر فعال یا مدیر + ویژگی پلن مؤثر از get_effective_plan) در همه‌ی هندلرهای callback و state دامنه (install_lib، set_mirror، custom_mirror، select_mirror، set_mirror state، install_lib_name، custom_lib، new_custom_lib، custom_lib_name، custom_lib_mappings، use_lib_key و state آن) فراخوانی می‌شود؛ در stateها اگر دسترسی نباشد state پاک می‌شود. — _ریسک باقیمانده:_ تست‌ها اجرا نشدند (محیط اجرا در دسترس نبود).
- **M-04 — دور زدن محدودیت پلن و سقف تعداد پروژه‌ی وب با callback دست‌ساز (web_template:/use_template:)** (✅ رفعشده): create_web_project: بررسی ویژگی web_assistant و max_web_projects پلن مؤثر + شمارش + INSERT زیر plan_resource_lock و BEGIN IMMEDIATE در نقطه‌ی درج؛ ورودی‌های web_template/use_template هم بررسی می‌کنند.
- **M-05 — process_custom_lib_code با mappingهای اعتبارسنجی‌نشده (کلید خالی/کوتاه و مقدار طولانی) خروجی را منفجر می‌کند (DoS حافظه) و کد را خراب می‌کند** (✅ رفعشده): ریشه: process_custom_lib_code برای هر mapping یک str.replace بدون مرز توکن اجرا می‌کرد و ورودی mapping اعتبارسنجی نمی‌شد (کلید خالی بین همه‌ی کاراکترها درج می‌شد، کلید کوتاه + مقدار طولانی کد را منفجر می‌کرد). اصلاح: validate_lib_mapping (کلید ۲ تا ۶۴ کاراکتر و شناسه‌ی یونیکد/نقطه‌دار با نیم‌فاصله، مقدار ۱ تا ۱۲۸ کاراکتر و نام پایتون نقطه‌دار)، add_mappings_from_text با سقف ۲۰۰ mapping و گزارش خطای هر خط؛ process_custom_lib_code فقط mappingهای معتبر را با یک regex روی مرز شناسه و در یک گذر (بدون جایگزینی زنجیره‌ای) اعمال می‌کند و خروجی را به‌صورت تدریجی می‌سازد؛ اگر از 4×طول کد + 64KiB بیشتر ش — _ریسک باقیمانده:_ تست‌ها اجرا نشدند. جایگزینی هنوز داخل رشته‌ها و کامنت‌های کد کاربر هم انجام می‌شود (رفتار قبلی؛ tokenize پیچیدگی اضافه داشت).
- **M-41 — get_setting همه‌ی خطاهای DB را می‌بلعد و مقدار پیش‌فرض (از جمله توکن تستی پرداخت) برمی‌گرداند** (✅ رفعشده): ریشه: except Exception: return default. get_setting_strict اضافه شد: فقط نبود کلید/جدول → default؛ هر خطای دیگر log.error و SettingsReadError. get_setting (امضای قبلی) خطا را ثبت و default برمی‌گرداند (فقط برای کلیدهای غیرحساس). get_payment_token از نسخه‌ی strict استفاده می‌کند و هرگز بی‌صدا به توکن env/تستی برنمی‌گردد. JSON نامعتبر هم هشدار ثبت می‌کند. / یکپارچهسازی: send_invoice و پنل مالی از get_payment_token استفاده میکنند؛ خطای DB فاکتور را متوقف میکند.
- **M-44 — callback enter_discount پلن/مدت را بدون اعتبارسنجی می‌پذیرد: دور زدن گارد قیمت checkout (خرید پلن free با مبلغ صفر) و گیرکردن state با KeyError** (✅ رفعشده): enter_discount با cb_parts و get_purchasable_subscription؛ route_state بدون KeyError و با clear_state؛ پلن رایگان/ناموجود رد می‌شود.
- **M-45 — ارسال کد چالش: نام فایل کاربر بدون پاک‌سازی در مسیر، بدون سقف حجم/نوع، بدون بررسی وجود/مهلت چالش و بدون بازخورد در شکست** (✅ رفعشده): نام فایل تولیدی (challenge_<id>_<uid>_<ts>_<rand>.py) در DATA_DIR/challenge_submissions، فقط .py و سقف ۱MB، بررسی وجود/وضعیت/deadline چالش در هر دو مرحله، clear_state و پیام در همه‌ی شکست‌ها.
- **M-46 — دور زدن سهمیه‌ی روزانه‌ی استخراج: درخواست‌های pending/rejected شمرده نمی‌شوند** (✅ رفعشده): رزرو ردیف scrape_requests با وضعیت running در BEGIN IMMEDIATE؛ سهمیه همه‌ی وضعیت‌ها جز blocked/error را می‌شمارد.
- **L-01 — share_to_group بدون بررسی مالکیت پروژه و گروه رکورد اشتراک درج می‌کند** (✅ رفعشده): share_to_group پس از بررسی مالکیت پروژه و گروه با INSERT ... SELECT ... WHERE NOT EXISTS (بدون ایندکس یکتا).

## ۵. بهبودهای عملکردی و پایداری

- **C-18 — ارسال SIGKILL به pid کهنه‌ی ذخیره‌شده در دیتابیس؛ کشتن پروسه‌ی نامرتبط (حتی خود کدبات یا ربات کاربر دیگر):** _terminate_bot_process فقط از شیء Popen (کل گروه با killpg اگر رهبر گروه خودش باشد) یا pidهایی استفاده می‌کند که هویتشان تأیید شده (نشانگر KODBOT_BOT_ID در /proc/<pid>/environ یا argv دقیق ربات قدیمی)؛ بعد از wait هرگز kill روی pid نمی‌زند؛ همه‌ی مسیرهای error/stop pid=NULL می‌کنند.
- **C-19 — حلقه‌ی بی‌پایان stream_logs برای ربات پرلاگ: ارسال سند هر ۵ ثانیه و رشد نامحدود حافظه:** stream_logs: سقف کل مدت و تعداد ارسال، deque(maxlen)، خواندن تکه‌ی جدید با سقف بایت از offset اجرای فعلی، یک stream در هر لحظه برای هر ربات؛ bot_log_msgs (فقط‌نوشتنی) حذف و bot_log_offsets اضافه شد.
- **C-20 — DoS در scraper: دانلود بدون سقف حجم، بدون مهلت کل و تعداد asset نامحدود در thread‌های پردازش آپدیت:** stream با سقف بایت برای صفحه و assetها (Content-Length + شمارنده)، deadline کل ۶۰ ثانیه، حداکثر ۵۰ تلاش asset، سقف parse ۵MB، executor اختصاصی ۲ worker، یک scrape فعال برای هر کاربر و سقف صف سراسری.
- **M-06 — اتصال‌های SQLite هرگز صریحاً بسته نمی‌شوند و init_db به استفاده از اتصال پس از خروج از with وابسته است:** ریشه: context manager خود sqlite3.Connection اتصال را نمی‌بست و init_db از conn بعد از with استفاده می‌کرد. get_db اکنون با factory=_ClosingConnection اتصالی می‌سازد که __exit__ آن commit/rollback و سپس close می‌کند (الگوی with بدون تغییر). init_db بازنویسی شد: اتصال خام با try/finally بسته می‌شود و هر گام مهاجرت در with get_db جداگانه اجرا می‌شود؛ هیچ استفاده‌ای از conn بعد از بلوک نمانده. busy_t
- **M-14 — start_bot_process پروسه‌ی زنده‌ی قبلی را بدون توقف بازنویسی می‌کند؛ پروسه‌ی تکراری یتیم و غیرقابل‌کنترل:** start_bot_process زیر قفل spawn هر ربات اجرا می‌شود و پیش از Popen نمونه‌ی قبلی (حافظه یا pid تأییدشده) را متوقف می‌کند.
- **M-30 — شمارنده‌ی ری‌استارت watchdog هرگز کاهش/ریست نمی‌شود؛ ربات سالم با کرش‌های پراکنده برای همیشه error می‌شود:** تابع مشترک _restart_allowed: پس از RESTART_COOLDOWN شمارنده صفر می‌شود؛ watchdog و start از همان استفاده می‌کنند.
- **M-33 — Media Server عمومی بدون timeout سوکت، بدون سقف thread و با خواندن کل فایل در حافظه (DoS روی کل پروسه):** timeout سوکت handler، سقف اتصال هم‌زمان با BoundedSemaphore و 503 فوری، ارسال تکه‌ای با Content-Length از fstat، nosniff، HEAD بدون body، رد NUL/نام پنهان/جداکننده.
- **M-34 — نشت file descriptor فایل لاگ در هر اجرای ربات:** لاگ با with باز و نسخه‌ی والد پس از Popen بسته می‌شود (در مسیر خطا هم).
- **M-36 — هر استثنا در زمان‌بند هفتگی thread را برای همیشه متوقف می‌کند:** run_weekly_jobs_if_due: هر کار در try/except جدا با log.exception؛ حلقه‌ی weekly_scheduler هم try/except دارد؛ اجرای هفتگی با کلید weekly_last_run در admin_settings (تصاحب اتمی BEGIN IMMEDIATE) یک‌بار در روز اجرا تضمین می‌شود. announce_weekly_winners دیگر settings.ADMIN_IDS[0] نمی‌خواند (SYSTEM_ACTOR_ID=0).
- **M-37 — خروجی ZIP کامل ربات: پردازش سنگین هم‌روند در worker، بدون سقف حجم، کپی خام DB در حال نوشتن و بدون گزارش خطا:** خروجی کامل در _run_async و زیر bot_op_lock (بدون انتظار؛ در صورت اشغال پیام BUSY) ساخته می‌شود. مسیر موقت یکتا با tempfile.mkdtemp در TMP_EXPORT_DIR است و پس از کار پاک می‌شود. دیتابیس‌ها با _snapshot_or_copy (snapshot سازگار) کپی می‌شوند و فایل‌های -wal/-shm کنار گذاشته می‌شوند. اگر پوشه‌ی ربات خودِ BOTS_DIR یا بیرون از آن باشد (داده‌ی قدیمی، S-12)، فقط فایل‌های ثبت‌شده‌ی همان ربات صادر می‌شوند. 
- **M-38 — ارسال هم‌روند تک‌تک فایل‌های پروژه به هر مدیر داخل worker؛ اشغال thread pool و سیل پیام:** پاسخ «درخواست ثبت شد» و پاک کردن state ابتدا انجام می‌شود. کل اعلان مدیران (پیام با md_escape، ذخیره‌ی admin_msg_id، فایل بررسی) با _run_async به پس‌زمینه رفت. برای هر مدیر دقیقاً یک فایل فرستاده می‌شود: zip اصلی، فایل تکی، یا یک review.zip از فایل‌های پروژه (به‌جای ارسال تک‌تک فایل‌ها). staging پس از ارسال در finally پاک می‌شود. آپدیت هم به همین شکل در پس‌زمینه اعلان می‌کند.
- **M-39 — ارسال همگانی روی خطاهای دائمی هم ۳ بار retry می‌کند، retry_after/429 را نادیده می‌گیرد و در هر تلاش کوئری DB اضافه می‌زند:** _deliver: retry فقط برای خطای گذرا (network_error، 429، 5xx) با رعایت parameters.retry_after (سقف 30s) و backoff نمایی؛ 403/400 بی‌تکرار؛ رد Markdown (4xx غیر 403/429) یک بار بدون parse_mode؛ get_user/upsert_user در هر تلاش حذف شد؛ _send_one یکپارچه برای رسانه‌ها.
- **M-40 — ترکیب ایموجی تا ۱۸ درخواست HEAD ترتیبی (تا ۷۲ ثانیه) + GET در ترد آپدیت، بدون محدودیت نرخ؛ قابل استفاده برای اشغال همه‌ی تردها:** cooldown per-user و سقف هم‌زمانی سراسری، deadline برای جست‌وجو، کش نتایج (خطای شبکه کش نمی‌شود)، دریافت stream با سقف حجم.
- **L-27 — نبود چرخش لاگ؛ رسیدن لاگ به RLIMIT_FSIZE=200MB باعث خطای نوشتن در خود ربات می‌شود:** watchdog با enforce_bot_log_size لاگ زنده‌ی بزرگ را copy-truncate می‌کند (امن با O_APPEND).
- **L-30 — خواندن کامل فایل لاگ (تا ۲۰۰MB) در حافظه برای نمایش چند خط آخر:** خواندن tail با seek و سقف بایت در read_bot_log_tail و رندر HTML.
- **H-04 — انقضای خودکار state کاربر بر اساس updated_at:** TTL بر اساس updated_at: stateهای حساس (admin_*، create_discount_*، new_challenge_*، new_lottery_*، reject_*، change_payment_token، broadcast_waiting_msg، scrape_reject_reason) ۲ ساعت و بقیه ۲۴ ساعت؛ حذف شرطی (WHERE updated_at=?) تا state تازه‌ی هم‌زمان پاک نشود. pop_state_if برای تصاحب اتمی state (M-08) اضافه شد.
- **H-22 — فیلتر redaction توکن در logger و helper مشترک برای URLهای حاوی توکن:** فیلتر redaction + register_secret/redact، FILE_BASE_URL و download_bale_file/BaleDownloadError مشترک (stream، سقف حجم، مهلت کل، پیام عمومی، زنجیره‌ی استثنای سرکوب‌شده).
- **H-47 — پیکربندی یک‌باره‌ی SQLite و ایندکس‌های پرکاربرد:** WAL یک‌بار در init_db، busy timeout هم‌راستا (۱۰ ثانیه)، ایندکس‌های deployed_bots(user_id,status)، library_installs(user_id,status)، payments(user_id)، payments(created_at)، pending_requests(status,type)، scrape_requests(user_id,created_at)، lottery_entries(lottery_id).
- **H-48 — مدیریت rate limit (429) در api:** برای پاسخ 429 با retry_after ≤ ۱۰ ثانیه یک بار صبر و تکرار (نه برای ارسال فایل).
- همهی درخواستهای شبکه timeout دارند؛ ارسال به Bot API با احترام به 429/retry_after؛ کارهای پسزمینه روی pool محدود؛ آپدیتهای هر کاربر بهترتیب و کاربران مختلف موازی پردازش میشوند؛ اتصالهای SQLite پس از هر بلوک بسته میشوند؛ ایندکسهای پرکاربرد اضافه شد.

## ۶. نتیجهی تستها

### تستهای اجراشده

| نام تست | بخش مورد بررسی | نتیجه | جزئیات |
|---|---|---|---|
| `tests/test_architecture.py` (7 تست) | معماری، عدم وابستگی دوری، پوشش جدول مسیرها | ✅ موفق | — |
| `tests/test_fix_integration.py` (7 تست) | یکپارچهسازی بین بخشها | ✅ موفق | — |
| `tests/test_fix_v0.py` (47 تست) | پایه: DB، مدیران، پلن، لاگ بدون توکن، FSM، pip امن | ✅ موفق | — |
| `tests/test_fix_v1.py` (29 تست) | زنجیرهی پرداخت، تخفیف، فاکتور، استارت | ✅ موفق | — |
| `tests/test_fix_v2.py` (46 تست) | اجرای ربات، kill امن، لاگ محدود، watchdog | ✅ موفق | — |
| `tests/test_fix_v3.py` (51 تست) | استقرار، آپدیت، requirements، دیتابیس و env ربات | ✅ موفق | — |
| `tests/test_fix_v4.py` (23 تست) | کتابخانهها و میرور | ✅ موفق | — |
| `tests/test_fix_v5.py` (42 تست) | پنل مدیر: دروازهی مجوز، قفلهای اتمیک، همگانی | ✅ موفق | — |
| `tests/test_fix_v6.py` (36 تست) | SSRF و منابع scraper، پروژههای وب | ✅ موفق | — |
| `tests/test_fix_v7.py` (34 تست) | امتیاز، قرعهکشی، دعوت، چالش، ایموجی | ✅ موفق | — |
| `tests/test_fix_v8.py` (24 تست) | عضویت کانال، تاریخ شمسی، Media Server | ✅ موفق | — |
| `tests/test_services.py` (12 تست) | سرویسهای پایه، env، zip، تاریخ شمسی | ✅ موفق | — |
| `tests/test_smoke.py` (12 تست) | پردازش واقعی آپدیتهای بله (start، منو، مسدودی، تنظیمات زنده) | ✅ موفق | — |
| اجرای یکجای کل مجموعه | همه | ✅ 370 تست، ۰ شکست، ۰ خطا | — |
| بررسی Syntax همهی فایلها | کل پروژه | ✅ موفق | `ast.parse` بدون خطا |
| بارگذاری همهی ماژولها | Importها و وابستگیها | ✅ 119 ماژول بدون خطا | ارجاع باقیمانده به نام حذفشده وجود ندارد |
| Importهای بلااستفاده | کل پکیج | ✅ ۰ مورد | بررسی AST |

### تست Regression (تستهای نسخهی قبل روی کد جدید)

| فایل تست قدیمی | نتیجه | توضیح |
|---|---|---|
| `tests/test_smoke.py` (نسخهی قبل) | ✅ 12 موفق | رفتار اصلی (start، منو، مسدودی، تنظیمات زنده، افزودن مدیر) حفظ شده است |
| `tests/test_services.py` (نسخهی قبل) | ⚠️ ۱ تفاوت مورد انتظار | تست قدیمی خروجی **غلط** تاریخ شمسی را قفل کرده بود (`2027,2,1`)؛ اکنون خروجی درست `1405,1,1` است و تست expectedFailure قدیمی حالا موفق میشود — تفاوت ناشی از رفع باگ M-31 |
| `tests/test_architecture.py` (نسخهی قبل) | ⚠️ ۲ تفاوت مورد انتظار | پارسر تست قدیمی شرط جدید دروازهی مجوز مدیر (`is_admin_callback/is_admin_state`) را نمیشناسد؛ نسخهی بهروزشدهی همان تست (عدم همپوشانی مسیرها) موفق است — تفاوت ناشی از رفع C-03 |

### تستهای امنیتی (بازآزمایی همان مسیرهای آسیبپذیر)

همهی اکسپلویتهای گزارششده دوباره اجرا شدند و مسدودند؛ از جمله: ارسال همهی callback/stateهای مدیر توسط کاربر عادی (بدون هیچ تغییر در داده)، مدیر حذفشده، توکن در پیام خطا و لاگ، مقدار منفی spend_lottery، میرور و مشخصهی pip مخرب (URL/git/مسیر/گزینه)، ۷ روش دور زدن SSRF (IPv6، IP دهدهی، userinfo، 172.16/12، `*.railway.internal`، redirect، asset داخلی)، چند فاکتور با یک کد یکبارمصرف، pre_checkout با مبلغ/ارز/پرداختکنندهی متفاوت، successful_payment تکراری، دور زدن سقف پلن با درخواستهای pending، path traversal در zip و نام فایل، kill روی pid کهنه.

### تستهای اجرانشده (به دلیل محدودیت محیط) — جدا از تستهای موفق

- ⏸ اجرای واقعی پروسهی ربات کاربر، setrlimit، kill گروه پروسه و تغییر uid (محیط آزمایش subprocess/signal را مسدود میکند؛ منطق با شبیهساز و توابع خالص تست شد).
- ⏸ اجرای واقعی pip install از PyPI/میرورها.
- ⏸ اتصال واقعی به Bot API بله، درگاه پرداخت و دریافت فایل (عمداً اجرا نشد؛ هیچ سرویس واقعی و توکن واقعی استفاده نشد).
- ⏸ استقرار واقعی روی Railway و تست بار/همزمانی واقعی چندکاربره.
- ⏸ `tools/parity_check.py` در برابر نسخهی تکفایلی قدیمی (فایل قدیمی در بستهی تحویلی نیست؛ ابزار بهروز شد ولی اجرا نشد).

## ۷. مشکلات باقیمانده

| شناسه | وضعیت | دلیل | ریسک | تأثیر و راهکار پیشنهادی |
|---|---|---|---|---|
| C-08 | 🟡 رفع جزئی | اجرای کد ربات کاربر بدون هیچ ایزوله‌سازی؛ دسترسی کامل به دیتابیس اصلی، اسرار و ربات‌های دیگر | بالا (تا تنظیم زیرساخت) | تا وقتی اپراتور KODBOT_BOT_UID_BASE را روی سرور (کانتینر root) تنظیم نکند، کد کاربر همچنان با uid کدبات اجرا می‌شود و می‌تواند kodbot.db و /proc/<pid>/environ کدبات را بخواند؛ ایزوله‌سازی شبکه/namespace هم وجود ندارد. پیشنهاد: تنظیم KODBOT_BOT_UID_BASE در Railway و مستندسازی در README (V8). |
| M-26 | 🟡 رفع جزئی | اسکن import نام ماژول را مستقیم به‌عنوان نام پکیج pip نصب می‌کند (نصب پکیج اشتباه/squatting) | کم | ماژول‌هایی که نگاشت ندارند، برای حفظ رفتار فعلی، همچنان با همان نام ماژول نصب می‌شوند (احتمال squatting برای نام‌های ناشناخته باقی است). پیشنهاد: آن‌ها را به‌جای نصب خودکار، به‌عنوان «نیاز به requirements.txt یا تأیید» گزارش کنیم (تصمیم محصول، چون نصب خودکار کتابخانه‌های هم‌نام را از کار می‌اندازد). |
| M-47 | 🟡 رفع جزئی | همه‌ی کتابخانه‌های کاربران در site-packages مشترک خود میزبان نصب می‌شوند | متوسط | کتابخانه‌های کاربران هنوز در site-packages مشترک نصب می‌شوند و می‌توانند کتابخانه‌ی ربات کاربر دیگری را ارتقا یا تنزل دهند. ایزوله‌سازی کامل (venv/--target به ازای هر ربات) تصمیم معماری است. استفاده از constraints در services/libraries.py و منع uninstall بسته‌های میزبان در handlers/admin/libraries.py به V4 درخواست شد. |
| L-10 | ❌ رفعنشده | قواعد اعلام‌شده‌ی خرید اشتراک (محدودیت ۳ بار خرید پایه و max_buy) هیچ‌جا اعمال نمی‌شوند | کم | پیام پس از سومین خرید پایه همچنان قاعده‌ای را اعلام می‌کند که اعمال نمی‌شود. پیشنهاد: صاحب محصول تصمیم بگیرد (اعمال در create_invoice با شمارش payments یا حذف پیام). |
| H-05 | 🟡 رفع جزئی | UNIQUE روی شناسه‌ی تراکنش درگاه و ثبت لاگ تطبیق پرداخت | کم | نمای پنل برای پرداخت‌های unmatched/review در پنل مدیر (فایل V5) ساخته نشد؛ مدیران فقط پیام دریافت می‌کنند. |
| H-06 | 🟡 رفع جزئی | executor محدود برای کارهای پس‌زمینه به‌جای thread خام | کم | ترد stream_logs پس از هر اجرای موفق هنوز threading.Thread جداگانه است (یکی به ازای هر شروع، محدود به زمان stream؛ پیاده‌سازی در logs.py متعلق به V2). |
| H-08 | 🟡 رفع جزئی | ثبت ممیزی (audit log) برای اقدامات حساس مدیران | کم | جدول admin_audit در DB ساخته نشد (نیاز به تغییر schema.py مال V0)؛ ردپا فقط در لاگ است. پیشنهاد در requests/V5_admin.md. |
| H-15 | 🟡 رفع جزئی | helper مشترک و اتمیک برای claim درخواست‌های pending_requests | کم | مسیرهای deploy/update/lib (V3/V4) پیاده‌سازی اتمی خودشان را دارند و به این helper منتقل نشدند (فایل‌های دیگر). |
| H-40 | 🟡 رفع جزئی | مرحله‌ی تأیید و پیام شفاف برای حذف کتابخانه | کم | مرحله‌ی تایید جداگانه نیازمند route جدید در routes/admin.py (V5) است — درخواست ثبت شد. |
| H-46 | 🟡 رفع جزئی | کش فهرست مدیران | کم | کش کامل با invalidation انجام نشد چون اولویت صحت لغو دسترسی است؛ هزینه یک SELECT روی کلید اصلی است. |
| H-50 | 🟡 رفع جزئی | شکست صریح مهاجرت‌های init_db | کم | استارت عمداً متوقف نمی‌شود (دسترس‌پذیری بقیه‌ی امکانات)؛ اعلان مدیران درباره‌ی شکست مهاجرت به app.py (V1) واگذار است. |
| H-52 | 🟡 رفع جزئی | قفل‌کردن نسخه‌ی وابستگی‌ها | کم | build تکرارپذیر هنوز به فایل constraints اپراتور وابسته است؛ پیشنهاد: pip freeze محیط سالم فعلی Railway. |

**موارد مشکوک باقیمانده:** بقیهی موارد S-xx در `AUDIT_REPORT.md` بخش ۶ همچنان «نیازمند بررسی بیشتر» هستند (اغلب نیازمند محیط واقعی یا تصمیم محصول).

## ۸. وضعیت نهایی

- **آیا پاکسازی کامل انجام شده است؟** بله، در همهی فایلهای سورس مطابق قواعد؛ موارد مشکوک عمداً نگه داشته شدند.
- **آیا تمام فایلهای سورس بررسی شدهاند؟** بله، هر ۱۲۶ فایل کد/تنظیمات/تست خطبهخط؛ سه سند فقط مطالعه شدند.
- **آیا تمام مشکلات ضروری رفع شدهاند؟** ۱۹ از ۲۰ کامل. C-08 (ایزولهسازی کد کاربر) در حد کد انجام شد؛ ایزولهسازی کامل به تنظیم `KODBOT_BOT_UID_BASE` روی سرور (کانتینر root) یا کانتینر جدا برای رباتها نیاز دارد.
- **آیا مشکلات متوسط و عادی باقی ماندهاند؟** ۲ متوسط با رفع جزئی (M-26، M-47: کتابخانهها هنوز در site-packages مشترک — تصمیم معماری) و ۱ عادی رفعنشده (L-10: نیاز به تصمیم محصول).
- **آیا اقدامات تقویتی اجرا شدهاند؟** ۴۶ از ۵۴ کامل؛ ۸ مورد جزئی با دلیل (بخش ۷).
- **آیا تستهای اصلی با موفقیت انجام شدهاند؟** بله: 370 تست، ۰ شکست، ۰ خطا. تستهای وابسته به پروسه/شبکهی واقعی اجرا نشدند (بخش ۶).
- **آیا پروژه آمادهی استقرار است؟** بله با سه پیششرط: (۱) `ADMIN_IDS` و `BOT_TOKEN` و `PAYMENT_TOKEN` واقعی در Railway تنظیم شود (پیشفرض مدیر حذف شد)؛ (۲) Volume روی `DATA_DIR` بماند — مهاجرتها خودکار و سازگار رو به عقب هستند؛ (۳) پیش از استقرار، از فایل دیتابیس فعلی بکاپ گرفته شود و ابتدا روی یک سرویس آزمایشی اجرا شود.
- **آیا محدودیت یا ریسک حلنشدهای وجود دارد؟** بله: C-08 تا تنظیم زیرساخت، site-packages مشترک (M-47)، و اینکه آزمونهای واقعی پروسه/شبکه/Railway در این محیط ممکن نبود. ادعای «بدون هیچ باگ» داده نمیشود؛ همهی ۱۱۵ مشکل شناساییشده بررسی شدند و جز موارد بالا رفع و با تست اثبات شدند.

### چکلیست استقرار Railway

- دستور اجرا بدون تغییر: `python kodbot_poro_max.py`؛ وابستگیها: `requirements.txt` (بدون وابستگی جدید؛ cloudscraper دیگر استفاده نمیشود).
- متغیرهای محیطی: `BOT_TOKEN` (الزامی)، `ADMIN_IDS` (الزامی)، `PAYMENT_TOKEN`، `DATA_DIR`، `PORT`، `PUBLIC_BASE_URL`؛ اختیاری جدید: `KODBOT_BOT_UID_BASE` (ایزولهسازی ربات کاربران، نیازمند root)، `MEDIA_RETENTION_HOURS` (پیشفرض ۰ = خاموش). جزئیات در README.
- متغیرهای محیطی دیگر میزبان (مثل `HTTP_PROXY`) دیگر به رباتهای کاربر نمیرسند مگر در allowlist `INFRA_ENV_KEYS` (config/constants.py) اضافه شوند.