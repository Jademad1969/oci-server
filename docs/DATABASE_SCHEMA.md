# المرجع الشامل لقاعدة البيانات والجداول والعلاقات (Database Schema Reference)

> **محرك قاعدة البيانات:** PostgreSQL 16 (`postgres:16-alpine`)  
> **قواعد البيانات المعتمدة:** `dic_donor_test` (الاختبار — منفذ محلي `5433`) و `dic_donor_prod` (الإنتاج — منفذ محلي `5432`)  
> **مصادر التوثيق:** المخططات الأساسية في `sql/*.sql` + التهجيرات التراكمية في `migrations/*.sql` + مطابقة الاستعلامات الفعلية في `app/main.py` و`app/telegram_bot.py` ونسخ `prod_backup.sql`/`test_backup.sql`.

---

## 1. نظرة عامة على بنية قاعدة البيانات
تتكون قاعدة البيانات الحالية (بعد تطبيق جميع ملفات `sql/` و`migrations/000` حتى `migrations/016`) من:
- **47 جدولاً أساسياً (Tables)** موزعة على 5 مجموعات وظيفية.
- **5 عروض (Views)** أبرزها `vw_standing_orders_summary`.
- **2 تسلسل مخصص (Custom Sequences):** `seq_so_id` و `seq_bnkstmnt_transid` (إضافةً لتسلسلات `SERIAL`/`BIGSERIAL`).
- **6 دوال/تريجرات (Functions & Triggers)** لحماية البيانات ومزامنة الكاش تلقائياً.
- **1 إجراء مخزن (Stored Procedure):** `sp_generate_monthly_payments`.

> **ملاحظة المطابقة مع البيئة المحلية:** عند تشغيل هذا التوثيق، كانت حاويات Docker المحلية متوقفة (`dic_db_test` غير متصل). تمت مطابقة كافة الجداول والأعمدة ضد الكود (`app/main.py`, `app/telegram_bot.py`) وجميع ملفات `sql/` و`migrations/` وملفي `prod_backup.sql`/`test_backup.sql` (اللذين يعودان لتاريخ `2026-11-23` قبل إضافة جداول التهجيرات `001`–`015`). يقوم سكربت `scripts/update_docs.ps1` عند تشغيل Docker بمطابقة هذا التوثيق آلياً مع `information_schema` في قاعدة البيانات المحلية الفعلية.

---

## 2. المجموعة الأولى: إدارة المستخدمين، الصلاحيات، والمراسلات (RBAC & Messaging — 7 جداول)

### `sys_roles`
- **الوظيفة:** تخزين الأدوار الوظيفية وصلاحياتها الافتراضية (`ADMIN`, `DATA_ENTRY`, `FOLLOWUP`, `EXECUTIVE`, `BOARD`).
- **أهم الأعمدة:** `role_id` (PK), `role_code` (Unique), `role_name_ar`, `role_name_en`, `permissions` (`JSONB`), `is_active`.
- **العلاقات:** يرتبط به جدول `sys_users` عبر `role_id`.

### `sys_users`
- **الوظيفة:** حسابات مستخدمي النظام وكلمات المرور المشفرة.
- **أهم الأعمدة:** `user_id` (PK), `username` (Unique — مثل `ADMIN`, `TAREK`, `HASAN`, `SAJJAD`, `IMRAN`, `DIRECTOR`), `password_hash` (`SHA-256 + dic_salt_`), `full_name_ar`, `full_name_en`, `role_id` (FK), `emp_id`, `is_active`, `ui_density` (`normal`/`compact`, أُضيف في `016`), `ui_theme` (`light`/`dark`, أُضيف في `016`), `last_login`, `created_at`.
- **العلاقات:**
  - `role_id` ← `sys_roles(role_id)`.
  - أب لـ `sys_user_permissions` و`sys_messages` و`sys_message_recipients` و`sys_message_replies`.

### `sys_pages`
- **الوظيفة:** الشجرة الهرمية لوحدات ومجموعات وصفحات النظام (`module` → `group` → `page`) لإدارة القائمة الجانبية والصلاحيات.
- **أهم الأعمدة:** `page_key` (PK), `parent_key` (Self-FK → `sys_pages.page_key`), `node_type` (`module`/`group`/`page`), `title_en`, `title_ar`, `route_path`, `sort_order`, `is_active`.
- **العلاقات:** علاقة هرمية مع نفسه (`parent_key`), ويرتبط به `sys_user_permissions`.

### `sys_user_permissions`
- **الوظيفة:** صلاحيات الوصول الفردية لكل مستخدم على كل شاشة (`none`, `view`, `edit`).
- **أهم الأعمدة:** `user_id` (PK, FK), `page_key` (PK, FK), `access_level`, `granted_by`, `granted_at`.
- **العلاقات:** `user_id` ← `sys_users(user_id)` (`ON DELETE CASCADE`)؛ `page_key` ← `sys_pages(page_key)` (`ON DELETE CASCADE`).

### `sys_messages`
- **الوظيفة:** المراسلات والتوجيهات الإدارية الداخلية، مع إمكانية ربطها بمتبرع استقطاع (`so`) أو متبرع نقدي (`cash`).
- **أهم الأعمدة:** `message_id` (PK), `msg_type` (`message`/`directive`), `category`, `priority` (`normal`/`high`/`urgent`), `subject`, `body`, `sender_user_id` (FK), `sender_username`, `sender_unread`, `entity_type` (`so`/`cash`), `entity_id`, `entity_label`, `entity_snapshot` (`JSONB`), `status` (`open`/`new`/`in_progress`/`done`/`cancelled`), `due_date`, `completed_by`, `completed_at`, `completion_note`, `created_at`, `updated_at`.
- **العلاقات:** `sender_user_id` ← `sys_users(user_id)`؛ ويرتبط به `sys_message_recipients` و`sys_message_replies`.

### `sys_message_recipients`
- **الوظيفة:** مستلمو كل رسالة أو توجيه (يدعم الإرسال الفردي والجماعي) وحالة القراءة والأرشفة.
- **أهم الأعمدة:** `message_id` (PK, FK), `recipient_user_id` (PK, FK), `recipient_username`, `is_read`, `read_at`, `is_archived`.
- **العلاقات:** `message_id` ← `sys_messages(message_id)`؛ `recipient_user_id` ← `sys_users(user_id)`.

### `sys_message_replies`
- **الوظيفة:** الردود المتسلسلة وأحداث تغيير الحالة داخل خيط الرسالة/التوجيه.
- **أهم الأعمدة:** `reply_id` (PK), `message_id` (FK), `sender_user_id` (FK), `sender_username`, `body`, `is_system_event`, `created_at`.
- **العلاقات:** `message_id` ← `sys_messages(message_id)`؛ `sender_user_id` ← `sys_users(user_id)`.

---

## 3. المجموعة الثانية: إعدادات النظام، التهجيرات، وبوت تليجرام/AI (6 جداول)

### `schema_migrations`
- **الوظيفة:** تتبع ملفات `migrations/*.sql` المطبقة لمنع إعادة التنفيذ.
- **أهم الأعمدة:** `id` (PK), `filename` (Unique), `applied_at`.
- **العلاقات:** جدول نظام مستقل.

### `sys_donor_setup`
- **الوظيفة:** الإعدادات التشغيلية العامة للاستقطاعات (سجل واحد `setup_id = 1`).
- **أهم الأعمدة:** `setup_id` (PK, `CHECK = 1`), `not_paid_month`, `not_paid_month2`, `so_min_amt` (الافتراضي `10.000`), `accepted_delayed_months` (`6`), `grace_period_months` (`2`), `auto_generate_monthly_so` (`BOOLEAN`, أُضيف في `007`), `updated_at`.
- **العلاقات:** يُقرأ منه داخل `vw_upto_specific_amt` و`sp_generate_monthly_payments` وشاشة `/settings`.

### `so_risk_config`
- **الوظيفة:** أوزان ومعاملات معادلة تقييم خطورة الاستقطاعات المتأخرة V2 (سجل واحد `config_id = 1`).
- **أهم الأعمدة:** `config_id` (PK, `CHECK = 1`), `weight_monthly` (`35`), `weight_delay` (`40`), `weight_loyalty` (`10`), `weight_followup` (`15`), `tier_critical_min` (`75`), `tier_high_min` (`55`), `tier_medium_min` (`35`), `followup_stale_days` (`60`), `grace_delay_months` (`2`), `inactive_so_multiplier` (`0.50`), `healthy_so_max_discount_pct` (`45`), `updated_by`, `updated_at`.
- **العلاقات:** جدول إعدادات يُستخدم في حساب خطورة `/so-delayed` و`/reports-dashboard`.

### `cash_risk_config`
- **الوظيفة:** أوزان وشرائح تقييم خطورة انقطاع المتبرعين النقديين (سجل واحد `config_id = 1`).
- **أهم الأعمدة:** `config_id` (PK, `CHECK = 1`), `weight_monetary` (`35`), `weight_frequency` (`25`), `weight_recency` (`25`), `weight_followup` (`15`), `tier_critical_min` (`75`), `tier_high_min` (`55`), `tier_medium_min` (`35`), `followup_stale_days` (`60`), `updated_by`, `updated_at`.
- **العلاقات:** جدول إعدادات يُستخدم في `/cash-followup` و`/cash-reports` و`/cash-dashboard`.

### `sys_telegram_users`
- **الوظيفة:** القائمة البيضاء للمصرح لهم باستخدام بوت تليجرام التنفيذي ودور كل مستخدم.
- **أهم الأعمدة:** `chat_id` (PK `BIGINT`), `username`, `display_name`, `role_code`, `active_role`, `is_active`, `created_at`, `last_seen_at`.
- **العلاقات:** يُربط منطقياً بـ `sys_roles(role_code)` وبـ `sys_ai_audit_log`.

### `sys_ai_audit_log`
- **الوظيفة:** سجل تدقيق استعلامات بوت تليجرام وتحليلات Gemini AI واستهلاك التوكنز.
- **أهم الأعمدة:** `log_id` (PK), `chat_id`, `display_name`, `role_used`, `query_key`, `summary_text`, `ai_model`, `ai_status` (`VARCHAR(80)` بعد `010`), `prompt_tokens`, `output_tokens`, `thinking_tokens`, `total_tokens`, `created_at`.
- **العلاقات:** سجل تدقيق مرتبط منطقياً بـ `sys_telegram_users(chat_id)`.

---

## 4. المجموعة الثالثة: الجداول المرجعية والثوابت (`lkp_*` — 15 جدولاً)

جميع هذه الجداول قابلة للإدارة من شاشة `/lookups` عبر `LOOKUP_REGISTRY` (عدا جداول التشغيل):

| اسم الجدول | الوظيفة الأساسية | أهم الأعمدة | العلاقات بالـ Tables الأخرى |
|---|---|---|---|
| `lkp_banks` | دليل البنوك وإعدادات مطابقة كشوفها وحدود إيقاف متأخراتها | `bank_cd` (PK), `bank_desc`, `bank_e_desc`, `bank_type_islam`, `dic_accno`, `fawri_keywords`, `bnkstmnt_code_type`, `run_deactivate_delayed_so`, `deactivate_delay_months` (أُضيف في `013`), `auto_so_based_code` | مرجع لـ: `lkp_bank_accounts`, `donor_master`, `donor_item`, `money_trans`, `bank_statement_load`, `bankmonthly_stmntupd`, `other_payments`, `vouch_mstr` |
| `lkp_bank_accounts` | الحسابات البنكية الخاصة بالجمعية لكل بنك | `bank_cd` (PK, FK), `bank_acc_no` (PK), `iban`, `account_name`, `account_status`, `so_account`, `deactivation_date`, `deactivation_reason` | `bank_cd` ← `lkp_banks(bank_cd)` |
| `lkp_acc_types` | أنواع الحسابات البنكية (توفير/جاري/بدون) | `acc_type_no` (PK), `acc_type_desc`, `acc_type_e_desc` | مرجع لـ `donor_master(acc_type_no)` |
| `lkp_payment_types` | طرق الدفع للتبرعات النقدية (نقدي، شيك، فيزا، تحويل، تعديل) | `type_cd` (PK), `type_desc`, `type_edesc` | مرجع لـ `vouch_mstr(trans_pay_type)` |
| `lkp_name_prefixes` | ألقاب ومسميات المتبرعين (السيد، الدكتور، الشيخ...) | `prefix_cd` (PK), `prefix_name`, `prefix_ename` | مرجع لـ `donor_master(name_prefix)` و`cash_donors(prefix)` |
| `lkp_cares` | صيغ المخاطبة والرعاية (حفظه الله...) | `care_cd` (PK), `care_nm`, `care_enm` (أُضيف في `sql/09`) | يُقرأ منطقياً مع `donor_master(care)` |
| `lkp_towns` | المجمعات والمدن البحرينية | `block_cd` (PK), `town_nm`, `etown_nm` | يُربط منطقياً مع `donor_master(donor_block)` |
| `lkp_regions` | المناطق الجغرافية | `region_cd` (PK), `region_desc`, `region_e_desc` | يُستخدم لتكويد المناطق في الاستقطاعات |
| `lkp_charity_items` | بنود التبرع الخيرية للاستقطاعات (صدقة، زكاة، دعوة...) | `item_cd` (PK `VARCHAR(4)`), `item_desc`, `item_e_desc`, `item_max_value`, `has_details`, `receipt_print` | يُستخدم في `donor_item(item_no)` و`money_trans(item_no)` |
| `lkp_band_master` | البنود الرئيسية للتبرعات النقدية والمشاريع | `band_cd` (PK), `band_desc`, `band_edesc`, `estimate_val`, `outgoing_val`, `benefit_code` | أب لـ `lkp_band_details(band_cd)` |
| `lkp_band_details` | البنود الفرعية التفصيلية للتبرعات النقدية | `band_det_cd` (PK), `band_cd` (FK), `band_det_desc`, `band_det_edesc`, `estimate_det_val`, `outgoing_det_val`, `nation_flag`, `model_cd` | `band_cd` ← `lkp_band_master(band_cd)`؛ مرجع لـ `vouch_mstr(band_det_cd)` |
| `lkp_contact_feedback` | تقييم حالة التواصل مع المتبرع | `feedback_cd` (PK), `feedback_desc`, `feedback_e_desc` (أُضيف في `sql/09`) | مرجع لـ `donor_master(contact_feedback)` |
| `lkp_follow_results` | نتائج مكالمات ورسائل المتابعة وأوزان خطورتها | `result_cd` (PK), `result_nm`, `result_enm`, `risk_subscore`, `risk_multiplier`, `risk_escalates_on_stale` (أُضيفت في `006_so_risk_v2`) | مرجع لـ `donor_followup`, `donor_item_followup`, `cash_donor_followup` |
| `lkp_delay_reasons` | أسباب تأخر أو توقف التبرع | `reason_cd` (PK), `reason_nm`, `reason_enm` | مرجع لـ `donor_item_followup` و`donor_followup` و`cash_donor_followup` |
| `lkp_messages` | قوالب رسائل المتابعة الجاهزة | `message_cd` (PK), `message_brief`, `message_text`, `message_etext`, `message_type` | مرجع لقوالب رسائل المتابعة |

---

## 5. المجموعة الرابعة: الاستقطاعات البنكية، الحركات المالية، والمتابعة (15 جدولاً)

### `donor_master`
- **الوظيفة:** السجل الرئيسي لبيانات المتبرع (المستقطع) ومعلومات الاتصال والعنوان والحساب البنكي الافتراضي.
- **أهم الأعمدة:** `donor_no` (PK), `name_prefix` (FK), `donor_name`, `donor_ename`, `f_nm..ll_nm`, `f_enm..l_enm`, `gen_cd` (`1/2`), `lang_cd`, `donor_contact`, `donor_cpr`, `care`, `address_type`, `donor_flat`, `donor_building`, `donor_road`, `donor_block`, `town_cd`, `donor_p_box`, `full_address`, `donor_tel1`, `donor_tel2`, `donor_mobile`, `donor_fax`, `bank1_cd` (FK), `bank2_cd` (FK), `acc_type_no` (FK), `donor_acc_no`, `donor_name_acc`, `status_no` (`1` فعال/`2` غير فعال), `contact_feedback` (FK), `notes`, `user_id`, `append_date`, `last_update`, `call_date`.
- **العلاقات:**
  - يعتمد على: `lkp_name_prefixes`, `lkp_banks` (`bank1_cd`, `bank2_cd`), `lkp_acc_types`, `lkp_contact_feedback`.
  - أب لـ: `donor_item`, `money_trans`, `donor_followup`, `donor_item_followup`, `donor_item_deactiv_hist`, `deactivate_donor_trans`, `donor_contact_update_requests`.

### `donor_item`
- **الوظيفة:** عقود/أوامر الاستقطاع البنكية (Standing Orders) لكل متبرع.
- **أهم الأعمدة:** `so_id` (PK من `seq_so_id`), `donor_no` (FK), `item_no`, `item_no2`, `region_no`, `donation_start_date`, `donation_expected_edate`, `frequency`, `monthly_pay` (`NUMERIC(10,3)`), `bank1_cd` (FK), `bank2_cd` (FK), `acc_type_no`, `donor_acc_no`, `sort_field` (كود البنك الأصلي), `alt_so_code` (الكود البديل), `through_form`, `status_no` (`1` فعال/`2` غير فعال), `dic_representer`, `userid`, `append_date`, `reactive_by`, `reactive_date`, `deactive_date`.
- **العلاقات:**
  - `donor_no` ← `donor_master(donor_no)`؛ `bank1_cd`/`bank2_cd` ← `lkp_banks(bank_cd)`.
  - أب لـ: `money_trans`, `bank_statement_load`, `donor_item_followup`, `donor_item_deactiv_hist`, `donor_item_actdeact_trns`.
  - **Triggers:** `trg_clean_donor_item_codes` (تنظيف `sort_field` و`alt_so_code`), `trg_log_donor_item_status_change` (تسجيل التفعيل/الإيقاف في `donor_item_actdeact_trns`).

### `money_trans`
- **الوظيفة:** سجل الأقساط/الاستحقاقات الشهرية لكل استقطاع (قلب التقارير والمطابقة البنكية وحساب التأخير).
- **أهم الأعمدة:** `so_id` (PK, FK), `month_year` (PK — دائماً `YYYY-MM-01`), `donor_no` (FK), `item_no`, `donation_start_date`, `paid_sum` (`NUMERIC(10,3)`), `status_no` (`1` مسدد / `2` غير مسدد), `pay_type`, `bank_cd` (FK), `st_order_no`, `alt_st_no`, `receipt_no`, `receipt_date`, `bank_statmnt_transid`, `bank_statmnt_transdate`, `bank_statmnt_trnauser`.
- **العلاقات:**
  - `so_id` ← `donor_item(so_id)`؛ `donor_no` ← `donor_master(donor_no)`؛ `bank_cd` ← `lkp_banks(bank_cd)`.
  - **Triggers:** `trg_money_trans_sync_summary_ins/upd/del` لتحديث جدول الكاش `so_payment_summary` فورياً.

### `so_payment_summary`
- **الوظيفة:** جدول كاش عالي الأداء يُحدَّث تلقائياً بالتريجرات لتسريع عرض آخر شهر سداد وأشهر التأخير.
- **أهم الأعمدة:** `so_id` (PK), `last_paid_month`, `last_trans_month` (أُضيف في `012`), `paid_count`, `unpaid_count`.
- **العلاقات:** يرتبط منطقياً بـ `donor_item(so_id)` ويُقرأ داخل `vw_standing_orders_summary`.

### `last_update_money_trans`
- **الوظيفة:** تسجيل تاريخ آخر توليد للاستحقاقات الشهرية.
- **أهم الأعمدة:** `last_up` (PK `DATE`).
- **العلاقات:** يُحدَّث عبر `sp_generate_monthly_payments`.

### `bank_statement_load`
- **الوظيفة:** تخزين صفوف كشوف الحسابات البنكية المحملة من Excel/CSV ونتيجة مطابقتها مع الاستقطاعات.
- **أهم الأعمدة:** `trans_id` (PK من `seq_bnkstmnt_transid`), `bank_cd` (FK), `money_trans_month`, `bank_stmnt_month`, `bank_stmnt_paydesc`, `bank_stmnt_payamt`, `cash_deposit` (`1` نقدي/فوري، `2` استقطاع، `3` فوري+), `st_order_no`, `sys_found`, `sys_amt`, `money_trans_found`, `money_trans_status`, `so_id` (FK), `donor_no`, `item_no`, `donation_start_date`, `user_nm`, `time_stamp`.
- **العلاقات:** `bank_cd` ← `lkp_banks`؛ `so_id` ← `donor_item`. **Trigger:** `trg_rollback_money_trans_on_delete` يعيد حالة `money_trans` إلى غير مسددة (`status_no = 2`) عند حذف كشف البنك.

### `bankmonthly_stmntupd`
- **الوظيفة:** قفل واعتماد كشف البنك الشهري ومنع التعديل بعد الإغلاق.
- **أهم الأعمدة:** `bank_cd` (PK, FK), `month_year` (PK), `updated_by`, `update_date`, `updated_amt`.
- **العلاقات:** `bank_cd` ← `lkp_banks(bank_cd)`.

### `last_bank_statement`
- **الوظيفة:** تسجيل آخر شهر كشف بنك تم تحميله لكل بنك.
- **أهم الأعمدة:** `bank_cd` (PK), `month_year` (PK).
- **العلاقات:** يرتبط منطقياً بـ `lkp_banks(bank_cd)`.

### `other_payments`
- **الوظيفة:** تسجيل إيداعات بنكية أخرى لا تتبع الاستقطاعات الشهرية المباشرة.
- **أهم الأعمدة:** `payment_id` (PK), `donation_desc`, `donation_date`, `donation_bank` (FK → `lkp_banks`), `donation_amt`.
- **العلاقات:** `donation_bank` ← `lkp_banks(bank_cd)`.

### `donor_followup`
- **الوظيفة:** سجل المتابعات العامة على مستوى المتبرع (اتصال/رسالة/إيميل/واتساب).
- **أهم الأعمدة:** `trans_id` (PK), `donor_no` (FK), `call_date`, `call_time`, `call_by`, `call_result_cd` (FK), `delay_reason_cd` (FK), `contact_method` (`1` اتصال، `2` SMS، `3` إيميل، `4` واتساب)، `call_result_notes`, `next_followup_date` (أُضيف في `003`), `append_date`.
- **العلاقات:** `donor_no` ← `donor_master`؛ `call_result_cd` ← `lkp_follow_results`؛ `delay_reason_cd` ← `lkp_delay_reasons`.

### `donor_item_followup`
- **الوظيفة:** سجل المتابعات التفصيلية المرتبطة باستقطاع معين (`so_id`).
- **أهم الأعمدة:** `trans_id` (PK), `so_id` (FK), `donor_no` (FK), `item_no`, `donation_start_date`, `call_date`, `call_time`, `call_by`, `call_result_cd` (FK), `delay_reason_cd` (FK), `contact_method` (أُضيف في `011`), `call_result_notes`, `delayed_months`, `last_paid_month`, `next_followup_date` (أُضيف في `005`), `msg_type`, `msg_date`, `msg_text`, `append_date`.
- **العلاقات:** `so_id` ← `donor_item`؛ `donor_no` ← `donor_master`؛ `call_result_cd` ← `lkp_follow_results`؛ `delay_reason_cd` ← `lkp_delay_reasons`.

### `donor_item_deactiv_hist`
- **الوظيفة:** أرشيف الاستقطاعات التي تم إيقافها تلقائياً أو جماعياً بسبب تجاوز حد التأخير.
- **أهم الأعمدة:** `id` (PK), `so_id` (FK), `donor_no` (FK), `item_no`, `donation_start_date`, `delay_month`, `deactive_date`, `bank_cd`, `deactive_reason`.
- **العلاقات:** `so_id` ← `donor_item(so_id)`؛ `donor_no` ← `donor_master(donor_no)`.

### `donor_item_actdeact_trns`
- **الوظيفة:** سجل تدقيق حركات تفعيل وإلغاء تفعيل كل استقطاع (يُملأ آلياً عبر Trigger).
- **أهم الأعمدة:** `trans_id` (PK), `so_id` (FK), `donor_no`, `item_no`, `start_date`, `trans_type` (`1` تفعيل / `2` إيقاف), `trans_date`.
- **العلاقات:** `so_id` ← `donor_item(so_id)`.

### `deactivate_donor_trans`
- **الوظيفة:** أرشيف أسباب إيقاف ملف المتبرع كلياً.
- **أهم الأعمدة:** `trans_cd` (PK), `donor_no` (FK), `trans_date`, `append_by`, `reason_notes`.
- **العلاقات:** `donor_no` ← `donor_master(donor_no)`.

### `donor_contact_update_requests`
- **الوظيفة:** جدول وسيط (Staging) لطلبات تحديث بيانات التواصل الذاتية المقدمة من المتبرعين عبر روابط 48 ساعة لحين اعتماد المدير.
- **أهم الأعمدة:** `request_id` (PK), `donor_no` (FK), `token` (Unique), `verify_mode` (`cpr`/`pin`), `pin_code`, `failed_attempts`, `status` (`LINK_SENT`, `PENDING`, `APPROVED`, `REJECTED`), `expires_at`, `created_by`, `created_at`, `submitted_at`, `submitted_ip`, `new_tel1`, `new_tel2`, `new_mobile`, `new_cpr`, `new_address_type`, `new_flat`, `new_building`, `new_road`, `new_block`, `new_p_box`, `donor_notes`, `reviewed_by`, `reviewed_at`, `review_note`.
- **العلاقات:** `donor_no` ← `donor_master(donor_no)`.

---

## 6. المجموعة الخامسة: التبرعات النقدية وسندات القبض (Cash Donations & Vouchers — 4 جداول)

### `cash_donors`
- **الوظيفة:** سجل المتبرعين النقديين (أفراد وشركات).
- **أهم الأعمدة:** `donor_cd` (PK), `donor_name`, `donor_ename` (`NOT NULL`), `donor_address`, `tel_home`, `tel_office`, `mobile`, `donor_status` (`1/2`), `profession`, `dic_representitive`, `prefix` (FK), `user_name`, `append_date`, `donor_type` (`1` فردي / `2` مؤسسة), `bahrain_status`, `sex_cd` (`1/2`), `block_no`, `followed_by`, `donor_importancy_lvl` (`1/2/3`).
- **العلاقات:**
  - `prefix` ← `lkp_name_prefixes(prefix_cd)`.
  - أب لـ `vouch_mstr` و`cash_donor_followup`.

### `vouch_mstr`
- **الوظيفة:** سندات القبض وإيصالات التبرعات النقدية والشيكات والفيزا والتحويلات.
- **أهم الأعمدة:** `vouch_no` (PK), `trns_year` (PK), `donor_type` (PK), `donor_code` (FK), `band_det_cd` (FK), `trans_date`, `trans_val` (`NUMERIC(10,3)`), `don_req_desc`, `req_reason`, `attachments`, `trans_pay_type` (FK), `cheq_visa_no`, `bank_cd` (FK), `visa_ex_date`, `user_name`, `amt_txt` (المبلغ بالحروف), `print_flag`, `print_date`, `print_counter`, `vouch_no2`, `cancel_replace_notes`, `receipt_status` (`1` ساري / `2` معدل أو ملغي), `cancelled_by`, `dic_bank` (FK), `dic_account`.
- **العلاقات:**
  - `donor_code` ← `cash_donors(donor_cd)`.
  - `band_det_cd` ← `lkp_band_details(band_det_cd)`.
  - `trans_pay_type` ← `lkp_payment_types(type_cd)`.
  - `bank_cd` و`dic_bank` ← `lkp_banks(bank_cd)`.

### `vouch_history`
- **الوظيفة:** سجل التدقيق والأرشفة عند تعديل أو إلغاء أي سند قبض في `vouch_mstr`.
- **أهم الأعمدة:** `hist_id` (PK), جميع حقول السند الأصلية + `delete_date`, `action_type` (`CANCEL`/`MODIFY`), `action_by`, `action_reason`, `action_at`.
- **العلاقات:** أرشيف تاريخي مرتبط منطقياً بـ `vouch_mstr(vouch_no, trns_year, donor_type)`.

### `cash_donor_followup`
- **الوظيفة:** سجل متابعات المتبرعين النقديين المتأخرين عن التبرع السنوي/الدوري.
- **أهم الأعمدة:** `followup_id` (PK), `donor_cd` (FK), `delay_reason_cd` (FK), `call_result_cd` (FK), `call_date`, `call_time`, `call_by`, `contact_method` (`1` اتصال، `2` واتساب/SMS، `3` إيميل، `4` زيارة), `next_followup_date`, `call_result_notes`, `extra_notes`, `delay_months_snap`, `last_don_date_snap`, `created_at`.
- **العلاقات:** `donor_cd` ← `cash_donors(donor_cd)` (`ON DELETE CASCADE`)؛ `delay_reason_cd` ← `lkp_delay_reasons`؛ `call_result_cd` ← `lkp_follow_results`.

---

## 7. العروض (Views)، الدوال (Functions)، التريجرات (Triggers)، والإجراءات (Procedures)

### 7.1 العروض (5 Views)
1. `vw_standing_orders_summary`: العرض الموحد الرئيسي للاستقطاعات؛ يدمج `donor_item` + `donor_master` + `lkp_banks` + `lkp_charity_items` + `so_payment_summary` + آخر متابعة من `donor_followup` لحساب `actual_delay_months` و`virtual_delay_months` بدقة (آخر تحديث له في `migrations/012`).
2. `vw_active_don_address`: المتبرعون الفعالون بعناوين المنازل للمراسلات البريدية.
3. `vw_active_don_pbox`: المتبرعون بصناديق البريد (`P.O. Box`).
4. `vw_sms_subscriptions`: دليل أرقام الهواتف وقابلية التواصل.
5. `vw_upto_specific_amt`: الاستقطاعات الفعالة التي تتجاوز الحد الأدنى المحدد في `sys_donor_setup`.

### 7.2 التريجرات والإجراء المخزن (Triggers & Stored Procedure)
- `trg_clean_donor_item_codes` ← `fn_clean_donor_item_codes()` على `donor_item`: تنظيف المسافات وتحويل `alt_so_code` إلى أحرف كبيرة قبل الحفظ.
- `trg_rollback_money_trans_on_delete` ← `fn_rollback_money_trans_on_stmnt_delete()` على `bank_statement_load`: التراجع الآمن عن تسديد الأقساط في `money_trans` عند حذف كشف البنك.
- `trg_log_donor_item_status_change` ← `fn_log_donor_item_status_change()` على `donor_item`: تسجيل تغير حالة الاستقطاع تلقائياً في `donor_item_actdeact_trns`.
- `trg_money_trans_sync_summary_ins` / `_upd` / `_del` ← `fn_refresh_so_payment_summary_for_ids()` على `money_trans`: تحديث جدول الكاش `so_payment_summary` فورياً.
- `sp_generate_monthly_payments(p_target_month)`: توليد أقساط الشهر الجديد في `money_trans` للاستقطاعات الفعالة (يحترم مفتاح `auto_generate_monthly_so` في `sys_donor_setup` بعد `migrations/007`).

---

<!-- AUTO-GEN:DB_SYNC:START -->
## 8. تقرير المطابقة الآلية لقاعدة البيانات (Auto-Generated DB Sync Check)

> **آخر تحديث آلي:** `2026-12-08 22:14:44` | **جداول الكود/التهجير:** `47` | **العروض (Views):** `5` | **الدوال والإجراءات:** `8`

- **حالة الاتصال بقاعدة البيانات المحلية (`dic_db_test`):** حاوية Docker متوقفة حالياً — تمت المطابقة مع ملفات `sql/` و `migrations/`.
- لتفعيل المطابقة الحية مع PostgreSQL المحلية، شغّل Docker ثم نفّذ: `powershell -ExecutionPolicy Bypass -File .\scripts\update_docs.ps1`.

### فهرس الجداول المستخرج آلياً من `sql/` و `migrations/` (47 جدولاً)
| الجدول | ملف التعريف |
|---|---|
| `bank_statement_load` | `sql/01_unified_schema.sql` |
| `bankmonthly_stmntupd` | `sql/01_unified_schema.sql` |
| `cash_donor_followup` | `migrations/001_cash_donor_followup.sql` |
| `cash_donors` | `sql/10_cash_donations_module.sql` |
| `cash_risk_config` | `migrations/002_cash_reports_page.sql` |
| `deactivate_donor_trans` | `sql/01_unified_schema.sql` |
| `donor_contact_update_requests` | `migrations/015_donor_contact_update_requests.sql` |
| `donor_followup` | `sql/01_unified_schema.sql` |
| `donor_item` | `sql/01_unified_schema.sql` |
| `donor_item_actdeact_trns` | `sql/01_unified_schema.sql` |
| `donor_item_deactiv_hist` | `sql/01_unified_schema.sql` |
| `donor_item_followup` | `sql/01_unified_schema.sql` |
| `donor_master` | `sql/01_unified_schema.sql` |
| `last_bank_statement` | `sql/01_unified_schema.sql` |
| `last_update_money_trans` | `sql/01_unified_schema.sql` |
| `lkp_acc_types` | `sql/01_unified_schema.sql` |
| `lkp_band_details` | `sql/01_unified_schema.sql` |
| `lkp_band_master` | `sql/01_unified_schema.sql` |
| `lkp_bank_accounts` | `sql/01_unified_schema.sql` |
| `lkp_banks` | `sql/01_unified_schema.sql` |
| `lkp_cares` | `sql/01_unified_schema.sql` |
| `lkp_charity_items` | `sql/01_unified_schema.sql` |
| `lkp_contact_feedback` | `sql/01_unified_schema.sql` |
| `lkp_delay_reasons` | `sql/01_unified_schema.sql` |
| `lkp_follow_results` | `sql/01_unified_schema.sql` |
| `lkp_messages` | `sql/01_unified_schema.sql` |
| `lkp_name_prefixes` | `sql/01_unified_schema.sql` |
| `lkp_payment_types` | `sql/10_cash_donations_module.sql` |
| `lkp_regions` | `sql/01_unified_schema.sql` |
| `lkp_towns` | `sql/01_unified_schema.sql` |
| `money_trans` | `sql/01_unified_schema.sql` |
| `other_payments` | `sql/01_unified_schema.sql` |
| `schema_migrations` | `migrations/000_init_migrations_table.sql` |
| `so_payment_summary` | `sql/09_performance_and_english_lookups.sql` |
| `so_risk_config` | `migrations/004_so_risk_config.sql` |
| `sys_ai_audit_log` | `migrations/008_telegram_ai_bot.sql` |
| `sys_donor_setup` | `sql/01_unified_schema.sql` |
| `sys_message_recipients` | `migrations/003_internal_messaging_and_rbac.sql` |
| `sys_message_replies` | `migrations/003_internal_messaging_and_rbac.sql` |
| `sys_messages` | `migrations/003_internal_messaging_and_rbac.sql` |
| `sys_pages` | `sql/07_sys_pages_and_user_permissions.sql` |
| `sys_roles` | `sql/01_unified_schema.sql` |
| `sys_telegram_users` | `migrations/008_telegram_ai_bot.sql` |
| `sys_user_permissions` | `sql/07_sys_pages_and_user_permissions.sql` |
| `sys_users` | `sql/01_unified_schema.sql` |
| `vouch_history` | `sql/10_cash_donations_module.sql` |
| `vouch_mstr` | `sql/10_cash_donations_module.sql` |
<!-- AUTO-GEN:DB_SYNC:END -->
