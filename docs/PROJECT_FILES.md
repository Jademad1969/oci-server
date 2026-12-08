# المرجع الشامل لملفات المشروع ونسخها (Project Files & Locations Reference)

> **المشروع:** Discover Islam Society ERP (`dic_erp`)  
> **الـ Repository:** `https://github.com/Jademad1969/oci-server.git`  
> **الفروع (Branches):** `test` (التطوير والاختبار) و `main` (الإنتاج Production)  
> **آلية التحديث الآلي:** يتم تحديث الجرد الآلي في نهاية هذا الملف عبر السكربت `scripts/update_docs.ps1`.

---

## 1. خريطة البيئات وأماكن وجود المشروع (Local vs Server)

قبل استعراض كل ملف، هذه هي الخريطة الكاملة لمواقع نسخ المشروع محلياً وعلى الـ Server:

| البيئة | المسار / الموقع | الفرع (Branch) | الحاويات المرتبطة (Containers) | ملاحظات |
|---|---|---|---|---|
| **التطوير المحلي (Local Dev)** | `d:\dic_erp` | `test` *(افتراضياً)* | `dic_web_test`، `dic_db_test`، `dic_db_prod`، `dic_telegram_bot_test` | يُربط المجلد داخل حاوية Docker عبر Volume: `./:/code` |
| **سيرفر الاختبار (OCI Test Server)** | `/home/ubuntu/dic_erp_test` على `84.13.147.2` (SSH Port `22`) | `test` | `dic_web_test` (Port `8001:8000`)، `dic_db_test` (DB: `dic_donor_test`) | يُحدّث آلياً عبر `scripts/deploy_to_test.ps1` ويُعرض على `https://dictest.hanygharba.com` |
| **سيرفر الإنتاج (OCI Production Server)** | `/home/ubuntu/dic_erp_prod` على `84.13.147.2` (SSH Port `22`) | `main` | `dic_web_prod` (Port `8000`)، `dic_db_prod` (DB: `dic_donor_prod`) | يُحدّث آلياً عبر `scripts/deploy_to_prod.ps1` ويُعرض على `https://dicprod.hanygharba.com` |
| **داخل حاويات Docker** | `/code` (للكود) و `/docker-entrypoint-initdb.d` (لملفات `sql/`) | حسب البيئة | `web_test`، `telegram_bot_test`، `db_test`، `db_prod` | ملفات `.env` و`backups/` و`*.key` لا تُرفع إلى GitHub |

---

## 2. ملفات التشغيل الأساسية (Core Application Files)

| الملف | الوظيفة الأساسية | أهم المحتويات | التواجد والتكرار (محلياً وعلى الـ Server) |
|---|---|---|---|
| `app/main.py` | الخادم الرئيسي (FastAPI Backend API + HTML Routing + RBAC Middleware) | تهيئة `APP_ENV_INFO`، التوثيق والجلسات (`verify_session_token`, `hash_password`)، طبقة الصلاحيات `auth_and_rbac_middleware`، قرابة 86 مساراً (`@app.get/post/delete`) تغطي شاشات الويب وواجهات الـ API، ومحرك `LOOKUP_REGISTRY` لإدارة الجداول المرجعية | محلياً في `d:\dic_erp\app\main.py`؛ وداخل Docker في `/code/app/main.py`؛ وعلى السيرفر في `/home/ubuntu/dic_erp_test/app/main.py` و`/home/ubuntu/dic_erp_prod/app/main.py` (مرفوع في Git) |
| `app/database.py` | طبقة الاتصال غير المتزامن بقاعدة البيانات (Async SQLAlchemy Engine) | قراءة `DATABASE_URL`، إنشاء `engine` (`create_async_engine`) و`AsyncSessionLocal`، وتوفير دالة `get_db()` كـ Dependency لمسارات FastAPI | محلياً + `/code/app/database.py` + السيرفرين `dic_erp_test` و`dic_erp_prod` (مرفوع في Git) |
| `app/telegram_bot.py` | بوت تليجرام التنفيذي للذكاء الاصطناعي (`@DiscoverIslamErp_bot`) | استعلامات تقارير مجلس الإدارة والمدير والموظفين (`run_report`)، رسم شرائح/صور تقارير عربية (`render_executive_slide` عبر `matplotlib`/`Pillow`/`arabic_reshaper`)، تكامل Gemini AI (`get_gemini_recommendations`)، وإدارة صلاحيات `sys_telegram_users` وسجل `sys_ai_audit_log` | محلياً + `/code/app/telegram_bot.py` + حاوية `dic_telegram_bot_test` (مرفوع في Git؛ يُشار في `TELEGRAM_BOT_GUIDE.md` أن تشغيله الحالي في بيئة الاختبار) |
| `requirements.txt` | اعتماديات تطبيق الويب (Python packages) | `fastapi==0.115.0`، `uvicorn[standard]==0.30.6`، `sqlalchemy[asyncio]==2.0.35`، `asyncpg==0.29.0`، `psycopg2-binary==2.9.9`، `jinja2==3.1.4`، `python-multipart==0.0.12`، `openpyxl==3.1.5` | محلياً + `/code/requirements.txt` + السيرفرين `dic_erp_test` و`dic_erp_prod` (مرفوع في Git) |
| `requirements_bot.txt` | اعتماديات بوت تليجرام والذكاء الاصطناعي | `httpx==0.27.2`، `asyncpg==0.29.0`، `matplotlib==3.9.2`، `pillow==10.4.0`، `arabic-reshaper==3.0.0`، `python-bidi==0.4.2`، `python-dotenv==1.0.1` | محلياً + `/code/requirements_bot.txt` + السيرفرين (مرفوع في Git) |
| `docker-compose.yml` | تعريف خدمات وحاويات Docker لبيئات التطوير والاختبار والإنتاج | 4 خدمات: `db_test` (منفذ `5433:5432`)، `db_prod` (منفذ `5432:5432`)، `web_test` (منفذ `8001:8000`)، `telegram_bot_test`، مع Volumes `pgdata_test` و`pgdata_prod` | محلياً + نسخته المرفوعة على السيرفرين (`dic_erp_test` و`dic_erp_prod` قد تحتوي إعدادات أو حاويات مخصصة مثل `dic_web_prod` حسب إعداد السيرفر) |

---

## 3. ملفات الواجهة الأمامية والملفات الثابتة (`app/static/` و `app/templates/`)

### 3.1 الملفات الثابتة (`app/static/`)
| الملف | الوظيفة الأساسية | أهم المحتويات | التواجد والتكرار |
|---|---|---|---|
| `app/static/erp-theme.css` | ورقة الأنماط الموحدة لهوية Discover Islam ERP | متغيرات الألوان (`#003d58` Navy، `#d29535` Gold، `#fffaea` Ivory)، تنسيقات البطاقات، الجداول، الأزرار، وشريط الحالة | محلياً + `/code/app/static/` + السيرفرين `dic_erp_test` و`dic_erp_prod` |
| `app/static/erp-help.js` | نظام المساعدة التفاعلي والـ Spotlight Tours | كائن `HELP_PAGES` (شروحات، أيقونات، أسئلة شائعة، وجولات تفاعلية لكل شاشة)، دالة فتح درج المساعدة الجانبي (`?`) متوافقاً مع صلاحيات RBAC | محلياً + `/code/app/static/` + السيرفرين |
| `app/static/logo.webp` | شعار جمعية اكتشف الإسلام | الشعار الرسمي المستخدم في صفحات الدخول، القائمة الجانبية، الطباعة، وحول النظام | محلياً + `/code/app/static/` + السيرفرين |

### 3.2 قوالب الواجهة (`app/templates/`) — 23 ملفاً
جميع قوالب Jinja2 HTML موجودة في `d:\dic_erp\app\templates\` ومرفوعة في Git لتعمل على السيرفرين:

| الملف | الوظيفة | ملاحظة التكرار / الاستخدام المشترك |
|---|---|---|
| `sidebar.html` | القائمة الجانبية الموحدة، شريط البيئة، درج الإشعارات، نافذة تنبيهات النظام (`erp-dialog-overlay`)، نافذة السجل التاريخي للاستقطاع، ونافذة توليد رابط تحديث البيانات | مُضمّن (`{% include 'sidebar.html' %}`) في أغلب الشاشات الداخلية |
| `_cash_followup_modal.html` | نافذة منبثقة (Modal) قابلة لإعادة الاستخدام لمتابعة المتبرع النقدي | مُضمّن في: `cash_dashboard.html`، `cash_donors.html`، `cash_reports.html` |
| `login.html` | شاشة تسجيل الدخول | شاشة مستقلة بدون `sidebar.html` |
| `about.html` | شاشة معلومات النظام والبيئة النشطة | صفحة البداية الافتراضية الآمنة |
| `messages.html` | المراسلات والتوجيهات الإدارية الداخلية | تتكامل مع جرس الإشعارات في `sidebar.html` |
| `donor_prototype.html` | الشاشة الرئيسية للمتبرعين والاستقطاعات البنكية | `/` |
| `bank_codes_audit.html` | تدقيق أكواد الاستقطاع في البنوك | `/bank-codes-audit` |
| `bank_statement_reconcile.html` | تحليل ومطابقة كشوف الحسابات البنكية | `/bank-reconcile` |
| `donor_followup.html` | شاشة متابعة المتبرع والاستقطاعات التفصيلية | `/followup` |
| `so_delayed.html` | طابور العمل اليومي للاستقطاعات المتأخرة حسب الخطورة | `/so-delayed` |
| `so_dashboard.html` | لوحة المؤشرات التنفيذية للاستقطاعات | `/reports-dashboard` |
| `reports.html` | التقارير التحليلية للاستقطاعات والبنوك | `/reports` |
| `matrix_reports.html` | تقارير المصفوفات السنوية (Year Tags & Matrix) | `/reports-matrix` |
| `data_views_export.html` | مركز عروض البيانات والتصدير | `/reports-views` |
| `cash_donors.html` | سجل المتبرعين النقديين | `/cash-donors` |
| `voucher_receipts.html` | إصدار إيصالات وسندات القبض النقدي/الشيك/الفيزا | `/voucher-receipts` |
| `voucher_control.html` | مراقبة وتعديل وإلغاء الإيصالات | `/voucher-control` |
| `cash_dashboard.html` | لوحة مؤشرات التبرعات النقدية | `/cash-dashboard` |
| `cash_followup.html` | مركز متابعة المتبرعين النقديين المتأخرين | `/cash-followup` |
| `cash_reports.html` | التقارير التحليلية للتبرعات النقدية | `/cash-reports` |
| `users.html` | إدارة المستخدمين وصلاحيات الشاشات الهرمية | `/users` |
| `system_settings.html` | إعدادات النظام، أوزان الخطورة، الإيقاف الجماعي، التدقيق، واعتماد تحديثات التواصل | `/settings` |
| `lookup_tables.html` | إدارة الجداول المرجعية والثوابت الـ 15 | `/lookups` |
| `public_contact_update.html` | صفحة عامة مؤقتة للمتبرع لتحديث بيانات تواصله (بدون تسجيل دخول) | `/update-contact/{token}` |

> **تنبيه فني مهم:** يوجد في `app/main.py` (السطر 2991) مسار قديم `/item-followup-test` يشير إلى قالب `item_followup_test.html`، لكن هذا القالب **غير موجود** حالياً في `app/templates/`.

---

## 4. ملفات قاعدة البيانات والتهجير (`sql/` و `migrations/`)

### 4.1 ملفات التأسيس الأولي (`sql/`) — تُحمَّل عند إنشاء قاعدة البيانات لأول مرة
تُربط مع `/docker-entrypoint-initdb.d` في `docker-compose.yml`:

| الملف | الوظيفة الأساسية |
|---|---|
| `sql/01_unified_schema.sql` | المخطط الموحد الأساسي (30 جدولاً + تسلسلات + فهارس + Trigger تنظيف الأكواد وتراجع كشف البنك) |
| `sql/02_complete_remaining.sql` | استكمال إنشاء الجداول والفهارس التكميلية بشكل آمن (`IF NOT EXISTS`) |
| `sql/03_seed_data.sql` | بيانات تأسيسية وتجريبية (إعدادات، أدوار، مستخدمين افتراضيين، بنوك، أكواد مرجعية، متبرعين) |
| `sql/04_create_unified_view.sql` | النسخة الأولى من الـ View الموحد `vw_standing_orders_summary` |
| `sql/05_update_followup_schema.sql` | تحديث جدول `donor_followup` وإعادة بناء `vw_standing_orders_summary` |
| `sql/06_seed_item_followup.sql` | بيانات تجريبية لجدول `donor_item_followup` |
| `sql/07_sys_pages_and_user_permissions.sql` | إنشاء جدولي `sys_pages` و`sys_user_permissions` وتعبئة شجرة الصفحات |
| `sql/08_views_and_triggers.sql` | عروض التصدير الـ 4 (`vw_active_don_address`, `vw_active_don_pbox`, `vw_sms_subscriptions`, `vw_upto_specific_amt`) + Trigger تتبع التفعيل/الإيقاف + إجراء `sp_generate_monthly_payments` |
| `sql/09_performance_and_english_lookups.sql` | جدول الكاش `so_payment_summary` وتريجرات مزامنته + استكمال الأوصاف الإنجليزية + تحديث العروض + فهارس الأداء |
| `sql/10_cash_donations_module.sql` | جداول التبرعات النقدية والإيصالات (`lkp_payment_types`, `cash_donors`, `vouch_mstr`, `vouch_history`) + بياناتها الأولية + صلاحيات `SAJJAD` و`IMRAN` |
| `sql/11_cash_dashboard.sql` | تسجيل صفحة `/cash-dashboard` وصلاحياتها في `sys_pages` و`sys_user_permissions` |

### 4.2 ملفات التهجير التراكمية (`migrations/`) — تُنفَّذ آلياً عند النشر على Test و Prod
تُنفَّذ عبر `deploy_to_test.ps1` و`deploy_to_prod.ps1` وتُسجَّل في جدول `schema_migrations`:

| الملف | الوظيفة الأساسية |
|---|---|
| `migrations/000_init_migrations_table.sql` | إنشاء جدول تتبع التهجيرات `schema_migrations` |
| `migrations/001_cash_donor_followup.sql` | إنشاء جدول `cash_donor_followup` وتسجيل صفحة `/cash-followup` |
| `migrations/002_cash_reports_page.sql` | إنشاء جدول `cash_risk_config` وتسجيل `/cash-reports` و`/settings` |
| `migrations/003_internal_messaging_and_rbac.sql` | جداول المراسلات (`sys_messages`, `sys_message_recipients`, `sys_message_replies`) + عمود `next_followup_date` + دور `EXECUTIVE` ومستخدم `DIRECTOR` وإعادة ضبط مصفوفة RBAC |
| `migrations/004_so_risk_config.sql` | إنشاء جدول `so_risk_config` لأوزان خطورة الاستقطاعات |
| `migrations/005_so_delayed_page.sql` | إضافة `next_followup_date` لـ `donor_item_followup` وتسجيل صفحة `/so-delayed` |
| `migrations/006_lookup_tables_page.sql` | تسجيل صفحة إدارة الجداول المرجعية `/lookups` وصلاحياتها |
| `migrations/006_so_risk_v2_followup_results_and_donor_mitigation.sql` | تطوير معادلة خطورة الاستقطاعات V2 (فترة السماح، معامل المتوقفة، خصم الاستقطاعات الصحية، وأوزان `lkp_follow_results`) |
| `migrations/007_donor_setup_auto_gen.sql` | إضافة مفتاح `auto_generate_monthly_so` في `sys_donor_setup` وتحديث `sp_generate_monthly_payments` |
| `migrations/008_telegram_ai_bot.sql` | دور `BOARD` وجدولي `sys_telegram_users` و`sys_ai_audit_log` |
| `migrations/009_ai_token_usage.sql` | إضافة أعمدة تتبع استهلاك التوكنز في `sys_ai_audit_log` |
| `migrations/010_widen_ai_status.sql` | توسيع عمود `ai_status` إلى `VARCHAR(80)` في `sys_ai_audit_log` |
| `migrations/011_so_item_followup_contact_method.sql` | إضافة عمود `contact_method` لجدول `donor_item_followup` |
| `migrations/012_fix_inactive_so_actual_delay.sql` | إضافة `last_trans_month` لـ `so_payment_summary` وتصحيح حساب `actual_delay_months` للاستقطاعات المتوقفة في `vw_standing_orders_summary` |
| `migrations/013_bank_deactivate_delay_months.sql` | إضافة حد أشهر التأخير قبل الإيقاف لكل بنك (`deactivate_delay_months`) في `lkp_banks` |
| `migrations/014_rebalance_so_risk_weights.sql` | إعادة موازنة أوزان خطورة الاستقطاعات (40% تأخير، 35% مبلغ، 15% متابعة، 10% ولاء، خصم أقصى 45%) |
| `migrations/015_donor_contact_update_requests.sql` | إنشاء جدول `donor_contact_update_requests` لطلبات التحديث الذاتي عبر روابط 48 ساعة |
| `migrations/016_user_display_preferences.sql` | إضافة أعمدة تفضيلات العرض لكل مستخدم (`ui_density`, `ui_theme`) في جدول `sys_users` |

> **ملاحظة تكرار في الترقيم والأجسام:**
> 1. الرقم `006_` مكرر في ملفين داخل `migrations/` (`006_lookup_tables_page.sql` و`006_so_risk_v2_...sql`)؛ لا يسبب هذا مشكلة عند النشر لأن التنفيذ يتتبع `filename` الكامل، لكن يجب استخدام `017_` وما بعده لأي تهجير جديد.
> 2. تعريف `vw_standing_orders_summary` متكرر ومُعدَّل عبر 4 ملفات (`sql/04` → `sql/05` → `sql/09` → `migrations/012`)، والنسخة المعتمدة نهائياً هي الموجودة في `migrations/012_fix_inactive_so_actual_delay.sql`.

---

## 5. سكربتات الأتمتة والنشر والتوثيق (`scripts/`)

| الملف | الوظيفة الأساسية | التواجد |
|---|---|---|
| `scripts/deploy_to_test.ps1` | نشر المرحلة الأولى (`Dev → Test`): فحص الفرع `test`، الرفع إلى `origin/test`، سحب الكود على `/home/ubuntu/dic_erp_test`، تطبيق `migrations/*.sql` الجديدة على `dic_donor_test`، إعادة تشغيل `dic_web_test`، وفحص `/health` | محلي فقط في `d:\dic_erp\scripts\` (مرفوع في Git، ويُشغَّل من جهاز المطور Windows) |
| `scripts/deploy_to_prod.ps1` | نشر المرحلة الثانية (`Test → Prod`): تأكيد `YES`، دمج `test` في `main`، أخذ نسخة احتياطية `pg_dump` في `/home/ubuntu/dic_erp_prod/backups/`، سحب `main`، تطبيق `migrations/*.sql` على `dic_donor_prod`، إعادة تشغيل `dic_web_prod`، وفحص `/health` | محلي فقط في `d:\dic_erp\scripts\` (مرفوع في Git، ويُشغَّل من جهاز المطور Windows) |
| `scripts/update_docs.ps1` | سكربت تحديث المراجع التوثيقية الـ 4 في `docs/` آلياً وفحص التطابق مع قاعدة البيانات المحلية (عند تشغيل Docker) | محلي + مرفوع في Git |

---

## 6. ملفات التوثيق والإعدادات والمشروع العامة

| الملف | الوظيفة الأساسية | التواجد والتكرار |
|---|---|---|
| `DEPLOYMENT_GUIDE.md` | دليل النشر الرسمي (`Dev → Test → Prod`) | Root + مرفوع في Git إلى السيرفرين |
| `ROLLBACK_PLAN.md` | خطة الطوارئ والتراجع السريع للكود وقاعدة البيانات | Root + مرفوع في Git إلى السيرفرين |
| `TELEGRAM_BOT_GUIDE.md` | دليل بوت تليجرام التنفيذي وصلاحياته وأوامره | Root + مرفوع في Git إلى السيرفرين |
| `PRODUCT.md` | وصف المنتج، الأدوار الخمسة، ومبادئ تجربة المستخدم (مرتبط بـ `.impeccable`) | Root + مرفوع في Git |
| `docs/PROJECT_FILES.md` | هذا الملف المرجعي لكل ملفات المشروع ونسخها | `docs/` + مرفوع في Git |
| `docs/DATABASE_SCHEMA.md` | المرجع الكامل لجداول وأعمدة وعلاقات قاعدة البيانات | `docs/` + مرفوع في Git |
| `docs/UI_SCREENS.md` | المرجع الكامل لشاشات الواجهة الرئيسية والفرعية وروابطها | `docs/` + مرفوع في Git |
| `docs/TERMINAL_COMMANDS.md` | مرجع أوامر Terminal للبيئة المحلية والسيرفر | `docs/` + مرفوع في Git |
| `.gitignore` | استثناءات Git (الأسرار، المفاتيح، النسخ الاحتياطية، الملفات المؤقتة) | Root + مرفوع في Git |
| `.env.example` | قالب متغيرات البيئة المطلوبة (بدون أسرار حقيقية) | Root + مرفوع في Git |
| `.gemini/settings.json` | إعدادات Hooks الخاصة ببيئة عمل Antigravity و`impeccable` | `.gemini/` (محلي/بيئة عمل) |
| `.impeccable/config.json` | إعدادات أداة تدقيق الواجهات `impeccable` | `.impeccable/` |

---

## 7. قسم منفصل: النسخ الاحتياطية، الملفات الحساسة، والأرشيف (غير مرفوعة لـ Git أو مؤقتة/قديمة)

هذه الملفات موجودة محلياً أو على السيرفر لأغراض الأمان، الاختبار، الأرشفة، أو العروض التقديمية، و**أغلبها مستثنى عبر `.gitignore`**:

### 7.1 ملفات حساسة وبيانات اتصال (Secrets & Keys) — **ممنوع رفعها إلى GitHub**
| الملف | الوظيفة | أماكن التكرار الفعلية المكتشفة |
|---|---|---|
| `.env` | يحفظ أسرار التشغيل الفعلية (`TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `TELEGRAM_ADMIN_CHAT_IDS`) | محلياً في `d:\dic_erp\.env`؛ وتوجد نسخة بيئة خاصة على السيرفر حسب الحاجة (مستثنى في `.gitignore`) |
| `ssh-key-2026-11-14.key` | مفتاح SSH الخاص للاتصال بسيرفر OCI (`ubuntu@84.13.147.2`) | **مكرر محلياً في موضعين:** `d:\dic_erp\ssh-key-2026-11-14.key` **وكذلك** `d:\ssh-key-2026-11-14.key` (مستثنى بـ `*.key`) |
| `ico_server_notes.txt` | يحتوي على عنوان IP السيرفر (`84.13.147.2`) ومنفذ SSH (`22`) | محلي فقط في `d:\dic_erp\ico_server_notes.txt` (مستثنى في `.gitignore`) |
| `subdomains.txt` | يحتوي على روابط تسجيل الدخول لبيئتي الاختبار والإنتاج (`dictest` و`dicprod`) | محلي فقط في `d:\dic_erp\subdomains.txt` (مستثنى في `.gitignore`) |

### 7.2 النسخ الاحتياطية والأرشيف القديم (Backups & Legacy Dumps)
| الملف / المجلد | الوظيفة / المحتوى | ملاحظات وتطابق |
|---|---|---|
| `prod_backup.sql` (~1.05 MB) | نسخة احتياطية قديمة لقاعدة بيانات الإنتاج بتاريخ `2026-11-23` | أقدم من ملفات `migrations/001`..`015`؛ لا يزال مستثنى بـ `*_backup.sql`. توجد نسخ أحدث منه يومياً على السيرفر داخل `/home/ubuntu/dic_erp_prod/backups/` |
| `test_backup.sql` (~100.8 MB) | نسخة احتياطية كبيرة لقاعدة بيانات الاختبار بتاريخ `2026-11-23` | تحتوي البيانات التجريبية قبل تطبيق `migrations/001`..`015` (مستثنى بـ `*_backup.sql`) |
| `old_schemas/donor.DMP` (~122.3 MB) | تصدير Oracle Dump قديم لبيانات المتبرعين والاستقطاعات | ملف أرشيفي مرجعي للنظام القديم (مستثنى عبر `old_schemas/` و`*.DMP`) |
| `old_schemas/lookup.DMP` (~333.8 KB) | تصدير Oracle Dump قديم للجداول المرجعية | ملف أرشيفي مرجعي للنظام القديم |
| `old_schemas/vouch2026_11_21.DMP` (~2.8 MB) | تصدير Oracle Dump قديم لسندات التبرعات النقدية | ملف أرشيفي مرجعي لوحدة النقدي |

### 7.3 ملفات الاختبار والعروض التقديمية وملاحظات التطوير
| الملف | الوظيفة | ملاحظة النسخ والتكرار |
|---|---|---|
| `Discover_Islam_ERP_Executive_Presentation.html` | العرض التقديمي التنفيذي للإدارة العليا (الإصدار الأول `v1`) | نسخة أقدم؛ استُبدلت وظيفياً بالنسخة الثانية التالية |
| `Discover_Islam_ERP_Executive_Presentation_v2.html` | العرض التقديمي التنفيذي للإدارة العليا — النسخة المرئية المحسّنة (`v2`) | النسخة الأحدث من العرض التقديمي |
| `Contact_Update_Test_Scenarios.html` | عرض تفاعلي لسيناريوهات اختبار ميزة تحديث بيانات التواصل الذاتي | ملف عرض/اختبار توثيقي |
| `BANK_STATEMENT/BisB_1026.csv` | عينة كشف حساب بنك البحرين الإسلامي (CSV) للاختبار | ملف اختبار محلي (مجلد `BANK_STATEMENT/` مستثنى في `.gitignore`) |
| `BANK_STATEMENT/Oct_2026.xlsx` | عينة كشف حساب بنكي (Excel) لشهر أكتوبر 2026 | ملف اختبار محلي (مستثنى في `.gitignore`) |
| `dic erp notes.rtf` | ملاحظات تطوير سريعة بصيغة RTF | ملف ملاحظات محلي |
| `.impeccable/config.local.json`, `.impeccable/hook.cache.json`, `.impeccable/shots/*.png` | ملفات كاش ولقطات شاشة محلية لأداة `impeccable` | ملفات بيئة تطوير محلية |

---

<!-- AUTO-GEN:FILES_INVENTORY:START -->
## 8. الجرد الآلي المحدّث لملفات المشروع (Auto-Generated Inventory)

> **آخر تحديث آلي:** `2026-12-08 22:14:44` | **إجمالي الملفات المرصودة:** `95` | **الملفات المرفوعة في Git:** `70`

### تنبيهات التكرار المرصودة آلياً:
- `ssh-key-2026-11-14.key` موجودة في مسارين: `d:\dic_erp\ssh-key-2026-11-14.key` و `D:\ssh-key-2026-11-14.key`.
- تكرار رقم التهجير `006_` في مجلد `migrations/`: `006_lookup_tables_page.sql` ، `006_so_risk_v2_followup_results_and_donor_mitigation.sql`

| المسار النسبي | الحجم | آخر تعديل | الحالة في Git |
|---|---:|---|---|
| `.env` | 265 B | 2026-11-28 19:59 | Local / Ignored |
| `.env.example` | 192 B | 2026-11-28 19:38 | Tracked |
| `.gemini/settings.json` | 898 B | 2026-12-04 21:10 | Local / Ignored |
| `.gitignore` | 164 B | 2026-11-28 19:36 | Tracked |
| `.impeccable/config.json` | 423 B | 2026-12-04 22:32 | Local / Ignored |
| `.impeccable/config.local.json` | 46 B | 2026-12-04 21:14 | Local / Ignored |
| `.impeccable/hook.cache.json` | 8.0 KB | 2026-12-08 22:01 | Local / Ignored |
| `app/database.py` | 588 B | 2026-11-19 22:17 | Tracked |
| `app/main.py` | 471.9 KB | 2026-12-08 21:58 | Tracked |
| `app/static/erp-help.js` | 29.8 KB | 2026-12-05 19:40 | Tracked |
| `app/static/erp-theme.css` | 46.3 KB | 2026-12-08 21:59 | Tracked |
| `app/static/logo.webp` | 15.5 KB | 2026-11-24 22:40 | Tracked |
| `app/telegram_bot.py` | 90.6 KB | 2026-12-04 19:27 | Tracked |
| `app/templates/_cash_followup_modal.html` | 18.3 KB | 2026-11-24 21:41 | Tracked |
| `app/templates/about.html` | 3.6 KB | 2026-11-25 12:57 | Tracked |
| `app/templates/bank_codes_audit.html` | 24.4 KB | 2026-12-04 22:02 | Tracked |
| `app/templates/bank_statement_reconcile.html` | 115.4 KB | 2026-12-04 22:03 | Tracked |
| `app/templates/cash_dashboard.html` | 38.1 KB | 2026-12-04 22:05 | Tracked |
| `app/templates/cash_donors.html` | 43.3 KB | 2026-12-04 22:05 | Tracked |
| `app/templates/cash_followup.html` | 36.1 KB | 2026-12-04 22:06 | Tracked |
| `app/templates/cash_reports.html` | 44.1 KB | 2026-12-04 22:06 | Tracked |
| `app/templates/data_views_export.html` | 27.3 KB | 2026-11-24 22:40 | Tracked |
| `app/templates/donor_followup.html` | 80.3 KB | 2026-12-05 19:42 | Tracked |
| `app/templates/donor_prototype.html` | 93.0 KB | 2026-12-05 19:42 | Tracked |
| `app/templates/login.html` | 8.6 KB | 2026-12-04 21:59 | Tracked |
| `app/templates/lookup_tables.html` | 26.8 KB | 2026-12-04 22:07 | Tracked |
| `app/templates/matrix_reports.html` | 29.4 KB | 2026-12-04 22:03 | Tracked |
| `app/templates/messages.html` | 61.9 KB | 2026-12-04 21:59 | Tracked |
| `app/templates/public_contact_update.html` | 15.5 KB | 2026-12-05 19:19 | Tracked |
| `app/templates/reports.html` | 21.5 KB | 2026-12-04 22:03 | Tracked |
| `app/templates/sidebar.html` | 146.9 KB | 2026-12-08 21:59 | Tracked |
| `app/templates/so_dashboard.html` | 49.9 KB | 2026-12-04 22:00 | Tracked |
| `app/templates/so_delayed.html` | 62.2 KB | 2026-12-05 20:32 | Tracked |
| `app/templates/system_settings.html` | 88.0 KB | 2026-12-05 19:23 | Tracked |
| `app/templates/users.html` | 24.3 KB | 2026-12-04 22:06 | Tracked |
| `app/templates/voucher_control.html` | 46.9 KB | 2026-12-04 22:06 | Tracked |
| `app/templates/voucher_receipts.html` | 75.6 KB | 2026-12-04 22:05 | Tracked |
| `BANK_STATEMENT/BisB_1026.csv` | 21.2 KB | 2026-11-23 06:33 | Local / Ignored |
| `BANK_STATEMENT/Oct_2026.xlsx` | 81.8 KB | 2026-11-23 06:35 | Local / Ignored |
| `Contact_Update_Test_Scenarios.html` | 39.6 KB | 2026-12-05 20:23 | Local / Ignored |
| `DEPLOYMENT_GUIDE.md` | 4.0 KB | 2026-11-24 21:41 | Tracked |
| `dic erp notes.rtf` | 800 B | 2026-11-26 06:50 | Local / Ignored |
| `Discover_Islam_ERP_Executive_Presentation.html` | 356.6 KB | 2026-11-27 20:26 | Local / Ignored |
| `Discover_Islam_ERP_Executive_Presentation_v2.html` | 432.2 KB | 2026-11-28 14:00 | Local / Ignored |
| `docker-compose.yml` | 2.1 KB | 2026-11-28 19:49 | Tracked |
| `docs/DATABASE_SCHEMA.md` | 30.4 KB | 2026-12-08 21:35 | Local / Ignored |
| `docs/PROJECT_FILES.md` | 32.3 KB | 2026-12-08 21:35 | Local / Ignored |
| `docs/TERMINAL_COMMANDS.md` | 12.1 KB | 2026-12-08 21:35 | Local / Ignored |
| `docs/UI_SCREENS.md` | 24.0 KB | 2026-12-08 21:35 | Local / Ignored |
| `ico_server_notes.txt` | 24 B | 2026-11-24 20:38 | Local / Ignored |
| `migrations/000_init_migrations_table.sql` | 193 B | 2026-11-24 20:49 | Tracked |
| `migrations/001_cash_donor_followup.sql` | 2.4 KB | 2026-11-24 21:41 | Tracked |
| `migrations/002_cash_reports_page.sql` | 3.3 KB | 2026-11-25 12:57 | Tracked |
| `migrations/003_internal_messaging_and_rbac.sql` | 10.4 KB | 2026-11-25 13:41 | Tracked |
| `migrations/004_so_risk_config.sql` | 1.6 KB | 2026-11-25 14:38 | Tracked |
| `migrations/005_so_delayed_page.sql` | 1.6 KB | 2026-11-25 17:27 | Tracked |
| `migrations/006_lookup_tables_page.sql` | 1.2 KB | 2026-11-26 05:54 | Tracked |
| `migrations/006_so_risk_v2_followup_results_and_donor_mitigation.sql` | 3.4 KB | 2026-11-29 13:34 | Tracked |
| `migrations/007_donor_setup_auto_gen.sql` | 2.4 KB | 2026-11-26 06:27 | Tracked |
| `migrations/008_telegram_ai_bot.sql` | 1.7 KB | 2026-11-28 19:48 | Tracked |
| `migrations/009_ai_token_usage.sql` | 451 B | 2026-11-29 10:43 | Tracked |
| `migrations/010_widen_ai_status.sql` | 317 B | 2026-12-04 19:17 | Tracked |
| `migrations/011_so_item_followup_contact_method.sql` | 469 B | 2026-12-04 23:16 | Tracked |
| `migrations/012_fix_inactive_so_actual_delay.sql` | 6.7 KB | 2026-12-05 11:13 | Tracked |
| `migrations/013_bank_deactivate_delay_months.sql` | 379 B | 2026-12-05 12:23 | Tracked |
| `migrations/014_rebalance_so_risk_weights.sql` | 719 B | 2026-12-05 17:50 | Tracked |
| `migrations/015_donor_contact_update_requests.sql` | 1.8 KB | 2026-12-05 19:18 | Tracked |
| `migrations/016_user_display_preferences.sql` | 532 B | 2026-12-08 21:20 | Tracked |
| `migrations/017_user_sound_preference.sql` | 421 B | 2026-12-08 21:58 | Tracked |
| `old_schemas/donor.DMP` | 116.60 MB | 2026-11-20 20:09 | Local / Ignored |
| `old_schemas/lookup.DMP` | 326.0 KB | 2026-11-20 20:09 | Local / Ignored |
| `old_schemas/vouch2026_11_21.DMP` | 2.67 MB | 2026-11-21 09:00 | Local / Ignored |
| `prod_backup.sql` | 1.00 MB | 2026-11-23 14:38 | Local / Ignored |
| `PRODUCT.md` | 2.2 KB | 2026-12-04 21:28 | Local / Ignored |
| `requirements.txt` | 173 B | 2026-12-05 12:06 | Tracked |
| `requirements_bot.txt` | 126 B | 2026-11-28 19:42 | Tracked |
| `ROLLBACK_PLAN.md` | 3.2 KB | 2026-11-24 21:41 | Tracked |
| `scripts/deploy_to_prod.ps1` | 5.9 KB | 2026-11-24 21:41 | Tracked |
| `scripts/deploy_to_test.ps1` | 4.6 KB | 2026-11-24 21:41 | Tracked |
| `scripts/update_docs.ps1` | 18.3 KB | 2026-12-08 21:31 | Local / Ignored |
| `sql/01_unified_schema.sql` | 17.2 KB | 2026-11-19 22:17 | Tracked |
| `sql/02_complete_remaining.sql` | 4.3 KB | 2026-11-20 00:22 | Tracked |
| `sql/03_seed_data.sql` | 7.9 KB | 2026-11-20 00:31 | Tracked |
| `sql/04_create_unified_view.sql` | 4.6 KB | 2026-11-19 22:17 | Tracked |
| `sql/05_update_followup_schema.sql` | 5.2 KB | 2026-11-19 22:17 | Tracked |
| `sql/06_seed_item_followup.sql` | 1.7 KB | 2026-11-19 22:17 | Tracked |
| `sql/07_sys_pages_and_user_permissions.sql` | 4.8 KB | 2026-11-20 22:48 | Tracked |
| `sql/08_views_and_triggers.sql` | 7.2 KB | 2026-11-20 23:33 | Tracked |
| `sql/09_performance_and_english_lookups.sql` | 22.1 KB | 2026-11-21 01:46 | Tracked |
| `sql/10_cash_donations_module.sql` | 1.28 MB | 2026-11-22 14:53 | Tracked |
| `sql/11_cash_dashboard.sql` | 1.3 KB | 2026-11-22 18:25 | Tracked |
| `ssh-key-2026-11-14.key` | 1.6 KB | 2026-11-23 13:17 | Local / Ignored |
| `subdomains.txt` | 76 B | 2026-11-24 20:44 | Local / Ignored |
| `TELEGRAM_BOT_GUIDE.md` | 4.1 KB | 2026-11-28 20:27 | Tracked |
| `test_backup.sql` | 96.17 MB | 2026-11-23 13:04 | Local / Ignored |
<!-- AUTO-GEN:FILES_INVENTORY:END -->
