# المرجع الشامل لشاشات الواجهة الرئيسية والفرعية (UI Screens & Routes Reference)

> **التقنية المستخدمة:** FastAPI + Jinja2 HTML Templates + Tailwind CSS + Alpine.js / Vanilla JS  
> **القالب المشترك:** `app/templates/sidebar.html` + `app/static/erp-theme.css` + `app/static/erp-help.js`  
> **نظام الصلاحيات:** RBAC على مستوى كل شاشة عبر `sys_pages` و`sys_user_permissions` (`none`, `view`, `edit`)

---

## 1. الشاشات العامة والمشتركة (General, Auth & Public Screens)

| اسم الشاشة | الرابط (Route) | القالب (`Template`) | مفتاح الصلاحية (`page_key`) | الوظيفة الأساسية وأهم المحتويات | الشاشات الفرعية (Modals / Drawers) |
|---|---|---|---|---|---|
| **تسجيل الدخول** | `/login` (`GET`, `POST`) | `login.html` | عام (`Public`) | مصادقة المستخدم عبر `sys_users`، عرض شارة البيئة (`DEV`/`TEST`/`PROD`)، وإنشاء كوكي الجلسة الموقع `dic_session` | لا يوجد |
| **تسجيل الخروج** | `/logout` (`GET`) | — *(Redirect)* | عام (`Public`) | مسح كوكي الجلسة وإعادة التوجيه إلى `/login` | — |
| **حول النظام** | `/about` (`GET`) | `about.html` | `about` | عرض هوية الجمعية، البيئة النشطة (`APP_ENV_INFO`)، رقم الإصدار (`APP_VERSION`)، واسم قاعدة البيانات الفعالة | القائمة الجانبية + درج الإشعارات + درج المساعدة (`?`) |
| **تحديث بيانات التواصل الذاتي للمتبرع** | `/update-contact/{token}` (`GET`) | `public_contact_update.html` | عام برابط مؤقت (`48h Token`) | صفحة عامة بالعربية تتيح للمتبرع التحقق بآخر 4 أرقام من `CPR` أو رمز `PIN` ثم إرسال أرقامه وعنوانه الجديدين إلى جدول `donor_contact_update_requests` بانتظار اعتماد المدير | خطوة التحقق (`Verify`) ← نموذج التعديل (`Submit`) ← شاشة التأكيد |
| **المراسلات والتوجيهات الداخلية** | `/messages` (`GET`) | `messages.html` | `messages` | إرسال واستقبال الرسائل والتوجيهات الإدارية مع ربطها بمتبرع (`so` أو `cash`)، تتبع الحالة (`new`/`in_progress`/`done`/`cancelled`)، وتاريخ الاستحقاق والردود | 1. نافذة إنشاء رسالة/توجيه (`#compose-modal`)<br>2. لوحة تفاصيل الخيط والردود<br>3. مجلدات الصندوق (`Inbox`, `Sent`, `Tasks`, `Archive`) |

---

## 2. العناصر المشتركة في كل الشاشات الداخلية (`sidebar.html` و `erp-help.js`)

تظهر هذه الشاشات/النوافذ الفرعية عبر أي شاشة تحتوي `{% include 'sidebar.html' %}`:
1. **القائمة الجانبية (Sidebar Navigation):** تجميع هرمي للشاشات حسب صلاحيات المستخدم، مع عرض مؤشر البيئة (`DEV`/`TEST`)، واسم المستخدم، وأزرار تفضيلات العرض (`ui_density` / `ui_theme` عبر `/api/user/display-preferences`).
2. **درج الإشعارات الذكي (`#erp-notif-drawer`):** يعرض الرسائل غير المقروءة، المهام المتأخرة، مواعيد المتابعات المستحقة، وتنبيهات الـ Smart Radar (الاستقطاعات المستحقة للإيقاف حسب حدود البنوك، تعارض حالة المتبرع مع استقطاعاته، وطلبات تحديث البيانات المعلقة).
3. **نافذة السجل التاريخي للاستقطاع (Shared SO History Modal):** تعرض الحركات البنكية الشهرية + سجل متابعات الاستقطاع من الأحدث للأقدم مع زر طباعة مباشر.
4. **نافذة توليد رابط تحديث البيانات (Shared Contact Update Link Modal):** توليد رابط `48h` لمرة واحدة (بالتحقق عبر CPR أو PIN عشوائي) مع زر نسخ مباشر وفتح واتساب.
5. **مركز المساعدة التفاعلي والـ Tour (`erp-help.js` — `#erp-help-drawer-overlay`):** دليل شرح عربي، بحث فوري، أسئلة شائعة، وجولة تفاعلية (`Spotlight Tour`) مخصصة لكل `page_key`.
6. **نافذة الحوار الموحدة (`#erp-dialog-overlay`):** بديل موحد لتنبيهات المتصفح (`alert`/`confirm`).

---

## 3. وحدة الاستقطاعات البنكية (`standing_orders` Module)

| اسم الشاشة | الرابط (Route) | القالب | `page_key` | الوظيفة الأساسية وأهم المحتويات | الشاشات الفرعية (Modals / Tabs / Drawers) |
|---|---|---|---|---|---|
| **المتبرعون والاستقطاعات** *(الشاشة الرئيسية)* | `/` (`GET`) | `donor_prototype.html` | `donors` | إدارة ملف المتبرع (`donor_master`)، بياناته البنكية، جدول استقطاعاته (`donor_item`) مع التأخير الفعلي والافتراضي، وبطاقة آخر متابعة للمتبرع | 1. درج تصفح وبحث المتبرعين (`Browse Donors Drawer`) + `Jump to #`<br>2. نافذة إضافة استقطاع جديد (`showAddSoModal`)<br>3. نافذة السجل التاريخي للاستقطاع (`historyModalOpen` + طباعة)<br>4. نافذة توليد رابط تحديث البيانات |
| **تدقيق أكواد البنوك** | `/bank-codes-audit` (`GET`) | `bank_codes_audit.html` | `audit` | فحص تطابق أكواد الاستقطاع (`sort_field`, `alt_so_code`) ومقارنتها مع حركات `money_trans` لاكتشاف الأكواد المكررة أو الناقصة وتصحيحها قبل المطابقة | 1. بطاقات ملخص المشاكل<br>2. جدول حركات `money_trans` مع شارة `Matched`/`Mismatch`<br>3. أداة توليد استحقاقات الشهر الجديد |
| **تحليل ومطابقة كشوف البنوك** | `/bank-reconcile` (`GET`) | `bank_statement_reconcile.html` | `reconcile` | رفع ملف كشف البنك (`.xlsx` أو `.csv`)، تصنيف الصفوف آلياً، اعتماد التحميل إلى `bank_statement_load`، مطابقة الأقساط، وتحديث `money_trans` وإغلاق الشهر (`bankmonthly_stmntupd`) | **خطوتان رئيسيتان (`activeStep`):**<br>• **Step 1 (`analyzer`):** مع 7 تبويبات فرعية (`READY`, `NOT_IN_SYS`, `NO_TXN`, `DUPLICATE`, `AMT_MISMATCH`, `FAWRI`, `EXCLUDED`) + تقرير الطباعة للصفوف المستبعدة<br>• **Step 2 (`reconcile`):** مراجعة واعتماد المطابقة وحذف الكشف أو قفل/فتح الشهر |
| **متابعة المتبرعين (تفصيلي)** | `/followup` (`GET`) | `donor_followup.html` | `followup` | شاشة متابعة شاملة للمتبرع الواحد: تعديل بيانات الاتصال والعنوان، استعراض استقطاعاته (`Active` / `Inactive` / `All`)، تسجيل متابعة عامة أو على استقطاع محدد، وإرسال واتساب ذكي | 1. درج تصفح المتبرعين (`Browse Drawer`) مع فلاتر `Delayed`/`Inactive`/`All`<br>2. قسم متابعة المتبرع العامة (`donor_followup`)<br>3. قسم متابعة الاستقطاع المحدد (`donor_item_followup`)<br>4. نافذة السجل التاريخي + نافذة رابط تحديث البيانات |
| **طابور الاستقطاعات المتأخرة** | `/so-delayed` (`GET`) | `so_delayed.html` | `so_delayed` | شاشة العمل اليومية المرتبة حسب درجة الخطورة (`SO Risk Score`)، مع فلترة حسب النطاق (`Active`/`Inactive`/`All`)، البنك، وشريحة الخطورة، مع حفظ حالة الفلاتر والصفحة والسطر عند التنقل والرجوع، والتصدير (`Excel`/`CSV`/طباعة) | 1. نافذة المتابعة السريعة (`modalOpen`) شاملة ملخص استقطاعات المتبرع (الصحية/المتأخرة/غير الفعالة)<br>2. نافذة السجل التاريخي (`History`)<br>3. نافذة رابط التحديث (`48h Link`)<br>4. نافذة طباعة التقرير المفلتر |

---

## 4. تقارير الاستقطاعات والتحليلات (`so_reports_group` Sub-Module)

| اسم الشاشة | الرابط (Route) | القالب | `page_key` | الوظيفة الأساسية وأهم المحتويات | الشاشات الفرعية (Tabs / Report Modes) |
|---|---|---|---|---|---|
| **لوحة المؤشرات التنفيذية للاستقطاعات** | `/reports-dashboard` (`GET`) | `so_dashboard.html` | `so_dashboard` | مؤشرات الأداء العليا (KPIs)، التحصيل الشهري، توزيع البنوك، ونسب الالتزام والتأخير | **3 تبويبات فرعية:**<br>1. `watchlist` (`tab-panel-watchlist`) — قائمة المراقبة والخطورة<br>2. `banks` (`tab-panel-banks`) — أداء البنوك<br>3. `followup` (`tab-panel-followup`) — ملخص المتابعات |
| **التقارير التحليلية للاستقطاعات** | `/reports` (`GET`) | `reports.html` | `reports` | تشغيل تقارير تشغيلية ومالية مفصلة للاستقطاعات والبنوك مع فلاتر الشهر/السنة/البنك/الحالة وإمكانية التصدير والطباعة | **6 تقارير فرعية (`report_type`):**<br>1. `paid_unpaid_so`<br>2. `so_revenues_summary`<br>3. `bank_statement_income`<br>4. `new_so`<br>5. `data_audit` (`NON_ACTIVE_DONOR_ACTIVE_SO` / `ACTIVE_DONOR_INACTIVE_SO`)<br>6. `unpaid_followup` |
| **تقارير المصفوفات السنوية** | `/reports-matrix` (`GET`) | `matrix_reports.html` | `reports_matrix` | مصفوفة سداد سنوية (12 شهراً في الأعمدة) لكل استقطاع/متبرع لتتبع السداد الشهري على مدار السنة مع فلاتر البنك والوضع | جدول مصفوفة تفصيلي + أداة Pagination وتغيير حجم الصفحة (`50`/`100`/`250`) |
| **مركز عروض وتصدير البيانات** | `/reports-views` (`GET`) | `data_views_export.html` | `data_views_export` | استعراض وتصدير القوائم الجاهزة من Views قاعدة البيانات للطباعة أو الرسائل البريدية/النصية | **5 عروض بيانات (`currentViewKey`):**<br>1. `ACTIVE_DON_ADDRESS`<br>2. `ACTIVE_DON_PBOX`<br>3. `SMS_SUBSCRIPTIONS`<br>4. `UPTO_SPECIFIC_AMT`<br>5. `VW_STANDING_ORDERS_SUMMARY` |

---

## 5. وحدة التبرعات النقدية وسندات القبض (`cash_donations` Module)

| اسم الشاشة | الرابط (Route) | القالب | `page_key` | الوظيفة الأساسية وأهم المحتويات | الشاشات الفرعية (Modals / Tabs) |
|---|---|---|---|---|---|
| **سجل المتبرعين النقديين** | `/cash-donors` (`GET`) | `cash_donors.html` | `cash_donors` | إدارة ملفات المتبرعين النقديين (`cash_donors`)، البحث، عرض تاريخ سنداتهم وإجمالي تبرعاتهم عبر رسم بياني مصغر، مع رابط مباشر لإصدار سند قبض | نافذة المتابعة المشتركة `_cash_followup_modal.html` (`window.openCashFollowupModal`) |
| **إصدار سند قبض (إيصال)** | `/voucher-receipts` (`GET`) | `voucher_receipts.html` | `voucher_receipt` | إصدار سندات القبض في `vouch_mstr` (نقدي، شيك، فيزا، تحويل، تعديل)، تحويل المبلغ إلى كلمات تلقائياً، التحقق من بيانات الشيك/الفيزا، والطباعة الفورية | 1. نافذة إضافة متبرع نقدي سريع (`showQuickDonorModal`)<br>2. قائمة البحث اللحظي عن المتبرعين<br>3. قالب طباعة الإيصال الرسمي (`no-print` / `print`) |
| **مراقبة وتعديل وإلغاء الإيصالات** | `/voucher-control` (`GET`) | `voucher_control.html` | `voucher_control` | مراجعة سندات القبض المصدرة، تعديل السند أو إلغاؤه مع إلزامية ذكر السبب والأرشفة الكاملة في `vouch_history` | **تبويبان رئيسيان (`activeTab`):**<br>1. `vouchers` (قائمة السندات + وضعي `MODIFY` و`CANCEL`)<br>2. `history` (سجل التعديلات والإلغاءات من `vouch_history`) |
| **لوحة مؤشرات التبرعات النقدية** | `/cash-dashboard` (`GET`) | `cash_dashboard.html` | `cash_dashboard` | مؤشرات الأداء النقدية (مقارنات YoY / YTD)، كبار المتبرعين، وقائمة الاسترداد (`Win-back`) | نافذة المتابعة المشتركة `_cash_followup_modal.html` |
| **متابعة المتبرعين النقديين** | `/cash-followup` (`GET`) | `cash_followup.html` | `cash_followup` | مركز متابعة المتبرعين النقديين المتأخرين المرتبين حسب درجة الخطورة (`cash_risk_config`) وتسجيل نتائج التواصل والموعد القادم | قائمة المتبرعين المتأخرين + لوحة تفاصيل المتبرع وسجل متابعاته (`cash_donor_followup`) |
| **التقارير التحليلية للنقدي** | `/cash-reports` (`GET`) | `cash_reports.html` | `cash_reports` | تقارير مالية وإدارية شاملة للتبرعات النقدية والسندات وتصدير CSV | **7 تقارير فرعية:**<br>1. `high_risk_missed`<br>2. `detailed_receipts`<br>3. `revenues_by_band`<br>4. `cashier_summary`<br>5. `non_cash_register`<br>6. `audit_cancellations`<br>7. `donor_statement`<br>+ نافذة `_cash_followup_modal.html` |

---

## 6. وحدة إدارة النظام (`admin` Module)

| اسم الشاشة | الرابط (Route) | القالب | `page_key` | الوظيفة الأساسية وأهم المحتويات | الشاشات الفرعية (Modals / Tabs) |
|---|---|---|---|---|---|
| **المستخدمون والصلاحيات** | `/users` (`GET`) | `users.html` | `users` | إدارة حسابات المستخدمين (`sys_users`)، تعديل الدور وكلمة المرور، وضبط مصفوفة الصلاحيات الهرمية لكل مستخدم على كل شاشة (`none`/`view`/`edit`) | 1. شجرة الوحدات والمجموعات القابلة للطي<br>2. نافذة إنشاء مستخدم جديد (`showModal`) |
| **إعدادات النظام** | `/settings` (`GET`) | `system_settings.html` | `system_settings` | مركز التحكم الإداري في قواعد الخطورة، التشغيل، التنظيف المؤرشف، واعتماد بيانات التواصل | **6 تبويبات فرعية (`activeTab`):**<br>1. `risk_rule` (أوزان خطورة النقدي `cash_risk_config`)<br>2. `so_risk_rule` (أوزان خطورة الاستقطاعات `so_risk_config` + أوزان `lkp_follow_results`)<br>3. `so_setup` (إعدادات `sys_donor_setup` ومفتاح التوليد الشهري)<br>4. `so_deactivation` (معاينة، استثناء، تصدير Excel، وتنفيذ إيقاف الاستقطاعات المتأخرة)<br>5. `so_status_audit` (تدقيق وتصحيح تعارض حالة المتبرع والاستقطاع)<br>6. `contact_updates` (مراجعة `القديم ← الجديد` واعتماد/رفض طلبات `donor_contact_update_requests`) |
| **الجداول المرجعية والثوابت** | `/lookups` (`GET`) | `lookup_tables.html` | `lookups` | إدارة مركزية موحدة لـ **15 جدولاً مرجعياً** (`lkp_*`) مقسمة إلى 4 مجموعات (`banking`, `donation`, `followup`, `general`) مع بحث وتصفح وإضافة وتعديل وحذف آمن | 1. قائمة الجداول حسب المجموعة (`LOOKUP_GROUPS`)<br>2. نافذة الإضافة والتعديل الموحدة (`modalOpen`) |

---

## 7. ملاحظات ومسارات خاصة (API-Only / Legacy / Telegram)
- **فحص الجاهزية:** `GET /health` — مسار JSON عام يُستخدم في سكربتات النشر لمراقبة الحالة والبيئة وقاعدة البيانات.
- **مسار قديم غير مكتمل:** `GET /item-followup-test` (وسطر `app/main.py:2991`) يشير إلى قالب `item_followup_test.html` **غير موجود** حالياً في `app/templates/` (تُستكمل بياناته عبر `/api/item-followup-test/data` فقط).
- **بوت تليجرام (`app/telegram_bot.py`):** يمثل واجهة تشغيلية موازية عبر تليجرام (`@DiscoverIslamErp_bot`) بأوامر `/start`, `/role`, `/users`, `/authorize` و4 أقسام تقارير مصورة بالذكاء الاصطناعي.

---

<!-- AUTO-GEN:UI_ROUTES:START -->
## 8. الجرد الآلي لمسارات التطبيق والقوالب (Auto-Generated Routes & Templates)

> **آخر تحديث آلي:** `2026-12-08 22:14:44` | **مسارات الشاشات (HTML):** `25` | **مسارات الـ API/Health:** `98` | **قوالب HTML على القرص:** `24`

- ⚠️ **قوالب مشار إليها في `app/main.py` وغير موجودة على القرص:** `item_followup_test.html`
- ℹ️ **قوالب فرعية/مضمنة (Partials) لا تُستدعى مباشرة كمسار مستقل:** `_cash_followup_modal.html` ، `public_contact_update.html` ، `sidebar.html`

### مسارات الشاشات المرصودة في `app/main.py`
| Method | Route | القالب المستخدم | السطر |
|---|---|---|---:|
| `GET` | `/` | `donor_prototype.html` | 318 |
| `GET` | `/bank-codes-audit` | `bank_codes_audit.html` | 929 |
| `GET` | `/bank-reconcile` | `bank_statement_reconcile.html` | 1543 |
| `GET` | `/followup` | `donor_followup.html` | 2010 |
| `GET` | `/item-followup-test` | `item_followup_test.html` | 2995 |
| `GET` | `/login` | `login.html` | 3282 |
| `POST` | `/login` | — | 3286 |
| `GET` | `/logout` | — | 3330 |
| `GET` | `/about` | `about.html` | 3336 |
| `GET` | `/users` | `users.html` | 3340 |
| `GET` | `/reports` | `reports.html` | 3456 |
| `GET` | `/reports-matrix` | `matrix_reports.html` | 3769 |
| `GET` | `/reports-dashboard` | `so_dashboard.html` | 4048 |
| `GET` | `/reports-views` | `data_views_export.html` | 4579 |
| `GET` | `/cash-donors` | `cash_donors.html` | 4927 |
| `GET` | `/voucher-receipts` | `voucher_receipts.html` | 4931 |
| `GET` | `/voucher-control` | `voucher_control.html` | 4935 |
| `GET` | `/cash-dashboard` | `cash_dashboard.html` | 5916 |
| `GET` | `/cash-followup` | `cash_followup.html` | 6251 |
| `GET` | `/cash-reports` | `cash_reports.html` | 6728 |
| `GET` | `/settings` | `system_settings.html` | 7280 |
| `GET` | `/update-contact/{token}` | — | 7704 |
| `GET` | `/messages` | `messages.html` | 8417 |
| `GET` | `/so-delayed` | `so_delayed.html` | 9161 |
| `GET` | `/lookups` | `lookup_tables.html` | 9893 |

### فهرس نقاط النهاية البرمجية (API Endpoints — 98 مساراً)
| Method | Endpoint | السطر |
|---|---|---:|
| `GET` | `/health` | 307 |
| `GET` | `/api/donors/record` | 423 |
| `GET` | `/api/standing-orders/{so_id}/history` | 430 |
| `GET` | `/api/donors/{donor_no}/whatsapp-context` | 504 |
| `GET` | `/api/init-data` | 553 |
| `POST` | `/api/donors/save` | 711 |
| `POST` | `/api/standing-orders/add` | 786 |
| `POST` | `/api/standing-orders/{so_id}/toggle` | 886 |
| `GET` | `/api/bank-codes-audit` | 933 |
| `POST` | `/api/bank-codes-audit/update-codes` | 1042 |
| `POST` | `/api/money-trans/generate-monthly` | 1088 |
| `GET` | `/api/bank-reconcile/data` | 1596 |
| `POST` | `/api/bank-reconcile/analyze` | 1670 |
| `POST` | `/api/bank-reconcile/approve-load` | 1758 |
| `POST` | `/api/bank-reconcile/upload-csv` | 1788 |
| `POST` | `/api/bank-reconcile/load-sample` | 1823 |
| `POST` | `/api/bank-reconcile/confirm-update` | 1861 |
| `POST` | `/api/bank-reconcile/delete-statement` | 1920 |
| `POST` | `/api/bank-reconcile/toggle-lock` | 1931 |
| `GET` | `/api/followup/record` | 2446 |
| `GET` | `/api/followup/data` | 2456 |
| `POST` | `/api/followup/add` | 2774 |
| `POST` | `/api/followup/item/add` | 2793 |
| `POST` | `/api/followup/update-contact` | 2828 |
| `GET` | `/api/followup/export-xlsx` | 2907 |
| `GET` | `/api/followup/export-csv` | 2947 |
| `GET` | `/api/item-followup-test/data` | 2999 |
| `GET` | `/api/item-followup-test/full-data` | 3014 |
| `DELETE` | `/api/donors/{donor_no}` | 3033 |
| `DELETE` | `/api/standing-orders/{so_id}` | 3064 |
| `GET` | `/api/user/display-preferences` | 3223 |
| `POST` | `/api/user/display-preferences` | 3249 |
| `GET` | `/api/users` | 3347 |
| `POST` | `/api/users/{user_id}/page-permissions` | 3367 |
| `POST` | `/api/users/create` | 3412 |
| `POST` | `/api/users/{user_id}/role` | 3443 |
| `POST` | `/api/users/{user_id}/password` | 3449 |
| `GET` | `/api/reports/meta` | 3469 |
| `GET` | `/api/reports/run` | 3484 |
| `GET` | `/api/reports/matrix` | 3773 |
| `GET` | `/api/reports/dashboard` | 4052 |
| `GET` | `/api/reports/views` | 4601 |
| `GET` | `/api/cash-donations/lookups` | 4940 |
| `GET` | `/api/cash-donors/list` | 5003 |
| `GET` | `/api/cash-donors/record` | 5152 |
| `POST` | `/api/cash-donors/save` | 5248 |
| `GET` | `/api/voucher-receipts/amount-words` | 5356 |
| `GET` | `/api/voucher-receipts/next-no` | 5361 |
| `GET` | `/api/voucher-receipts/list` | 5371 |
| `GET` | `/api/voucher-receipts/record` | 5498 |
| `POST` | `/api/voucher-receipts/save` | 5554 |
| `POST` | `/api/voucher-receipts/mark-printed` | 5647 |
| `GET` | `/api/voucher-control/overview` | 5661 |
| `POST` | `/api/voucher-control/cancel` | 5778 |
| `POST` | `/api/voucher-control/modify` | 5823 |
| `GET` | `/api/cash-dashboard/data` | 5921 |
| `GET` | `/api/cash-followup/lookups` | 6256 |
| `GET` | `/api/cash-followup/donor/{donor_cd}` | 6272 |
| `POST` | `/api/cash-followup/add` | 6349 |
| `GET` | `/api/cash-followup/queue` | 6538 |
| `GET` | `/api/donors/browse` | 6642 |
| `GET` | `/api/cash-reports/run` | 7198 |
| `GET` | `/api/cash-reports/export-csv` | 7223 |
| `GET` | `/api/settings/risk-config` | 7285 |
| `GET` | `/api/settings/so-deactivation/preview` | 7373 |
| `GET` | `/api/settings/so-deactivation/export-xlsx` | 7415 |
| `POST` | `/api/settings/so-deactivation/execute` | 7450 |
| `GET` | `/api/settings/so-status-audit/preview` | 7521 |
| `POST` | `/api/settings/so-status-audit/reactivate-donors` | 7573 |
| `POST` | `/api/settings/so-status-audit/deactivate-donors` | 7588 |
| `POST` | `/api/donors/{donor_no}/contact-update-link` | 7632 |
| `POST` | `/api/public/contact-update/{token}/verify` | 7773 |
| `POST` | `/api/public/contact-update/{token}/submit` | 7780 |
| `GET` | `/api/settings/contact-updates/list` | 7821 |
| `POST` | `/api/settings/contact-updates/{request_id}/approve` | 7871 |
| `POST` | `/api/settings/contact-updates/{request_id}/reject` | 7915 |
| `POST` | `/api/settings/risk-config` | 7929 |
| `GET` | `/api/settings/so-risk-config` | 7997 |
| `POST` | `/api/settings/so-risk-config` | 8002 |
| `GET` | `/api/settings/so-setup` | 8097 |
| `POST` | `/api/settings/so-setup` | 8127 |
| `GET` | `/api/messages/users` | 8422 |
| `GET` | `/api/messages/donor-lookup` | 8458 |
| `GET` | `/api/messages/donor-snapshot` | 8503 |
| `GET` | `/api/messages/list` | 8509 |
| `GET` | `/api/messages/{message_id}` | 8612 |
| `POST` | `/api/messages/send` | 8694 |
| `POST` | `/api/messages/{message_id}/reply` | 8772 |
| `POST` | `/api/messages/{message_id}/status` | 8815 |
| `GET` | `/api/notifications/summary` | 8865 |
| `GET` | `/api/so-delayed/queue` | 9498 |
| `POST` | `/api/so-delayed/log-followup` | 9541 |
| `GET` | `/api/so-delayed/export-xlsx` | 9577 |
| `GET` | `/api/so-delayed/export-csv` | 9635 |
| `GET` | `/api/lookups/catalog` | 9898 |
| `GET` | `/api/lookups/{table_key}` | 9919 |
| `POST` | `/api/lookups/{table_key}/save` | 9995 |
| `POST` | `/api/lookups/{table_key}/delete` | 10061 |
<!-- AUTO-GEN:UI_ROUTES:END -->
