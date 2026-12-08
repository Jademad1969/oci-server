# دليل أوامر الـ Terminal للمهام المتكررة (Local Dev & Production Server)

> **الغرض من الملف:** مرجع عملي للأوامر التي يمكنك تنفيذها مباشرة من الـ Terminal (PowerShell محلياً أو Bash على السيرفر عبر SSH) لإدارة النظام، البحث، التعديل، فحص قاعدة البيانات، والنشر بدون استهلاك توكنز في المهام البسيطة.

---

## 1. أوامر تحديث التوثيق والبحث السريع في المشروع (Local PowerShell)

### 1.1 تشغيل سكربت تحديث هذه الملفات التوثيقية الأربعة
```powershell
cd d:\dic_erp
powershell -ExecutionPolicy Bypass -File .\scripts\update_docs.ps1
```
*(يُفضّل تشغيله بعد أي تعديل في الملفات أو الشاشات أو الـ `migrations/`؛ وإذا كان Docker يعمل فسيطابق قاعدة البيانات المحلية تلقائياً).*

### 1.2 البحث عن نص أو جدول أو مسار داخل المشروع
```powershell
# البحث عن اسم جدول أو دالة داخل كود Python و SQL
Select-String -Path "app\*.py","sql\*.sql","migrations\*.sql" -Pattern "donor_contact_update_requests"

# البحث عن Route أو Endpoint معين في FastAPI
Select-String -Path "app\main.py" -Pattern "@app\.(get|post|delete|put)"

# البحث داخل قوالب الواجهة HTML
Select-String -Path "app\templates\*.html" -Pattern "so_risk_config"

# عرض آخر 15 تعديلاً (Commits) في المشروع
git log -n 15 --oneline
```

---

## 2. أوامر التشغيل والتطوير المحلي (Docker & App — Local Windows)

### 2.1 تشغيل وإيقاف حاويات النظام محلياً
```powershell
cd d:\dic_erp

# التأكد أن Docker Desktop يعمل وعرض حالة الحاويات
docker ps -a --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

# تشغيل بيئة الاختبار المحلية (قاعدة البيانات + الويب + البوت)
docker compose up -d db_test web_test telegram_bot_test

# تشغيل قاعدة البيانات فقط
docker compose up -d db_test

# إيقاف وإعادة تشغيل حاوية الويب بعد تعديل الكود
docker restart dic_web_test

# إعادة تشغيل بوت تليجرام بعد تعديل app/telegram_bot.py أو .env
docker restart dic_telegram_bot_test

# إيقاف جميع الحاويات بدون حذف البيانات (Volumes محفوظة)
docker compose stop
```

### 2.2 متابعة السجلات وفحص جاهزية التطبيق محلياً
```powershell
# متابعة Logs تطبيق الويب لحظياً (Ctrl+C للخروج)
docker logs -f --tail 100 dic_web_test

# متابعة Logs بوت تليجرام
docker logs -f --tail 100 dic_telegram_bot_test

# فحص نقطة /health محلياً
curl.exe -s http://127.0.0.1:8001/health
```

---

## 3. أوامر قاعدة البيانات المحلية (PostgreSQL via Docker `dic_db_test`)

### 3.1 الدخول التفاعلي وتنفيذ الاستعلامات السريعة
```powershell
# فتح سطر أوامر psql التفاعلي على قاعدة الاختبار المحلية
docker exec -it dic_db_test psql -U dic_admin -d dic_donor_test

# عرض جميع الجداول وعدد صفوفها التقريبي
docker exec dic_db_test psql -U dic_admin -d dic_donor_test -c "SELECT schemaname, relname AS table_name, n_live_tup AS approx_rows FROM pg_stat_user_tables ORDER BY relname;"

# عرض جميع ملفات Migrations المطبقة محلياً
docker exec dic_db_test psql -U dic_admin -d dic_donor_test -c "SELECT id, filename, applied_at FROM schema_migrations ORDER BY id;"

# عرض أعمدة جدول محدد (مثلاً donor_master)
docker exec dic_db_test psql -U dic_admin -d dic_donor_test -c "\d+ donor_master"

# عرض آخر 20 سجل من سجل تدقيق البوت والذكاء الاصطناعي
docker exec dic_db_test psql -U dic_admin -d dic_donor_test -c "SELECT log_id, display_name, query_key, ai_status, total_tokens, created_at FROM sys_ai_audit_log ORDER BY log_id DESC LIMIT 20;"
```

### 3.2 تطبيق ملف Migration جديد محلياً وأخذ نسخة احتياطية محلية
```powershell
# تطبيق ملف migration واحد محلياً بأمان (مثال: 017_my_change.sql)
Get-Content .\migrations\017_my_change.sql -Raw | docker exec -i dic_db_test psql -v ON_ERROR_STOP=1 -U dic_admin -d dic_donor_test

# تسجيل الملف في schema_migrations بعد نجاحه
docker exec dic_db_test psql -U dic_admin -d dic_donor_test -c "INSERT INTO schema_migrations (filename) VALUES ('017_my_change.sql') ON CONFLICT (filename) DO NOTHING;"

# أخذ نسخة احتياطية كاملة من قاعدة الاختبار المحلية
docker exec dic_db_test pg_dump -U dic_admin -d dic_donor_test > "local_test_backup_$(Get-Date -Format 'yyyyMMdd_HHmmss').sql"
```

---

## 4. أوامر Git والنشر الرسمي (`Dev → Test → Prod`)

### 4.1 دورة Git اليومية على فرع `test`
```powershell
# التحقق من الفرع الحالي والملفات المعدّلة
git status
git branch

# التأكد من وجودك على فرع test وسحب أي تحديثات
git checkout test
git pull origin test

# حفظ التعديلات محلياً (مراعاة عدم إضافة ملفات حساسة; تحقق بـ git status أولاً)
git add app/ migrations/ docs/ scripts/
git commit -m "feat: describe your change"
```

### 4.2 النشر الآلي إلى سيرفر الاختبار ثم سيرفر الإنتاج
```powershell
# 1. النشر إلى سيرفر الاختبار (https://dictest.hanygharba.com)
powershell -ExecutionPolicy Bypass -File .\scripts\deploy_to_test.ps1

# 2. النشر إلى سيرفر الإنتاج (https://dicprod.hanygharba.com) — يتطلب كتابة YES
powershell -ExecutionPolicy Bypass -File .\scripts\deploy_to_prod.ps1
```

---

## 5. أوامر إدارة الـ Production Server و Test Server عبر SSH

> **بيانات السيرفر (من `ico_server_notes.txt` و `ROLLBACK_PLAN.md`):**  
> • العنوان: `ubuntu@84.13.147.2` (المنفذ الافتراضي `22`)  
> • المفتاح: `.\ssh-key-2026-11-14.key`  
> • مسار الاختبار: `/home/ubuntu/dic_erp_test` (حاويات `dic_web_test`, `dic_db_test`, منفذ `8001`)  
> • مسار الإنتاج: `/home/ubuntu/dic_erp_prod` (حاويات `dic_web_prod`, `dic_db_prod`, منفذ `8000`)

### 5.1 الاتصال بالسيرفر وفحص الحالة العامة
```powershell
# فتح جلسة SSH مع سيرفر OCI
ssh -i .\ssh-key-2026-11-14.key ubuntu@84.13.147.2
```

بعد الدخول على السيرفر (Bash):
```bash
# فحص حالة جميع الحاويات ومساحة القرص والذاكرة
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
df -h
free -m

# فحص صحة تطبيق الإنتاج وتطبيق الاختبار
curl -s http://127.0.0.1:8000/health && echo ""
curl -s http://127.0.0.1:8001/health && echo ""

# فحص آخر 100 سطر من Logs الإنتاج (أو المتابعة اللحظية -f)
docker logs --tail 100 dic_web_prod
docker logs -f --tail 50 dic_web_prod

# فحص Logs قاعدة بيانات الإنتاج
docker logs --tail 50 dic_db_prod
```

### 5.2 أوامر قاعدة بيانات الإنتاج على السيرفر (`dic_db_prod` / `dic_donor_prod`)
> ⚠️ **تحذير:** نفّذ استعلامات القراءة أولاً، ولا تنفّذ أي `UPDATE`/`DELETE` على الإنتاج إلا بعد أخذ نسخة احتياطية فورية.

```bash
cd /home/ubuntu/dic_erp_prod

# 1. أخذ نسخة احتياطية يدوية فورية قبل أي إجراء حساس
mkdir -p backups
docker exec dic_db_prod pg_dump -U dic_admin -d dic_donor_prod > "backups/manual_prod_$(date +%Y%m%d_%H%M%S).sql"
ls -lh backups/ | tail -n 10

# 2. الدخول التفاعلي على قاعدة بيانات الإنتاج
docker exec -it dic_db_prod psql -U dic_admin -d dic_donor_prod

# 3. التحقق من الـ Migrations المطبقة على الإنتاج
docker exec dic_db_prod psql -U dic_admin -d dic_donor_prod -c "SELECT id, filename, applied_at FROM schema_migrations ORDER BY id;"

# 4. فحص إعدادات التوليد التلقائي الشهري وملخص أوزان الخطورة
docker exec dic_db_prod psql -U dic_admin -d dic_donor_prod -c "SELECT * FROM sys_donor_setup;"
docker exec dic_db_prod psql -U dic_admin -d dic_donor_prod -c "SELECT * FROM so_risk_config;"

# 5. تشغيل إجراء توليد أقساط الشهر يدوياً (إذا لزم وكان auto_generate_monthly_so = TRUE)
# docker exec dic_db_prod psql -U dic_admin -d dic_donor_prod -c "CALL sp_generate_monthly_payments();"
```

### 5.3 أوامر الصيانة وإعادة التشغيل على السيرفر
```bash
# إعادة تشغيل تطبيق الإنتاج فقط (بعد سحب كود أو تعديل بسيط)
docker restart dic_web_prod
curl -s http://127.0.0.1:8000/health

# إعادة تشغيل تطبيق الاختبار فقط
docker restart dic_web_test
curl -s http://127.0.0.1:8001/health

# سحب آخر تعديلات main يدوياً على الإنتاج (في الحالات الاستثنائية بدل deploy_to_prod.ps1)
cd /home/ubuntu/dic_erp_prod
git status
git pull origin main
docker restart dic_web_prod
```

### 5.4 أوامر الطوارئ والتراجع السريع على الإنتاج (Rollback — مرجع `ROLLBACK_PLAN.md`)
```bash
# --- الحالة أ: التراجع عن الكود فقط (خلال ثوانٍ) ---
cd /home/ubuntu/dic_erp_prod
git log -n 5 --oneline
# استبدل <PREVIOUS_COMMIT_HASH> برقم الكوميت المستقر السابق
git reset --hard <PREVIOUS_COMMIT_HASH>
docker restart dic_web_prod
curl -s http://127.0.0.1:8000/health

# --- الحالة ب: استرجاع قاعدة بيانات الإنتاج من نسخة احتياطية ---
cd /home/ubuntu/dic_erp_prod
ls -lh backups/
docker stop dic_web_prod
docker exec -i dic_db_prod psql -U dic_admin -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'dic_donor_prod' AND pid <> pg_backend_pid();"
docker exec -i dic_db_prod dropdb -U dic_admin --if-exists dic_donor_prod
docker exec -i dic_db_prod createdb -U dic_admin dic_donor_prod
# استبدل <BACKUP_FILE.sql> باسم الملف المطلوب من مجلد backups/
docker exec -i dic_db_prod psql -U dic_admin -d dic_donor_prod < backups/<BACKUP_FILE.sql>
docker start dic_web_prod
curl -s http://127.0.0.1:8000/health
```

---

## 6. مهام تشغيلية متكررة سريعة (Quick Recipes)

- **فحص صحة كود Python نحوياً بدون تشغيل السيرفر (داخل حاوية Test):**
  ```powershell
  docker exec dic_web_test python -m py_compile app/main.py app/database.py app/telegram_bot.py
  ```
- **فحص وجود ملفات تهجير لم تُطبَّق على السيرفر بعد (مقارنة محلي ↔ Prod):**
  ```powershell
  Get-ChildItem .\migrations\*.sql | Select-Object -ExpandProperty Name
  ssh -i .\ssh-key-2026-11-14.key ubuntu@84.13.147.2 "docker exec dic_db_prod psql -U dic_admin -d dic_donor_prod -tAc 'SELECT filename FROM schema_migrations ORDER BY filename;'"
  ```
- **مراجعة الفروقات قبل النشر إلى `main`:**
  ```powershell
  git diff main..test --stat
  ```

---

<!-- AUTO-GEN:CMD_META:START -->
## 7. ملخص الحالة الحالية للبيئة والسكربتات (Auto-Generated Metadata)

> **آخر تحديث آلي:** `2026-12-08 22:14:44`

- **الفرع الحالي في Git:** `test` | **آخر Commit:** `af794bc Add global visual & audio feedback system (toasts, milestone banners, row flash, Web Audio tones, Sound ON/OFF)`
- **أحدث ملف Migration في المشروع:** `migrations/017_user_sound_preference.sql`
- **السكربتات المتاحة في `scripts/`:** `scripts/deploy_to_prod.ps1` ، `scripts/deploy_to_test.ps1` ، `scripts/update_docs.ps1`
- **حالة قاعدة البيانات المحلية (`dic_db_test`):** غير متصلة (Docker متوقف)
<!-- AUTO-GEN:CMD_META:END -->
