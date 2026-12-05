/* Discover Islam Society ERP — Contextual Help Drawer & Interactive Spotlight Tour */
(function () {
    const HELP_PAGES = {
        so_delayed: {
            title_ar: 'قائمة الاستقطاعات المتأخرة (Delayed SO Queue)',
            title_en: 'Delayed Standing Orders Queue',
            summary_ar: 'شاشة العمل اليومية لترتيب الاستقطاعات المتأخرة حسب درجة الخطورة الفعلية، مع إمكانية المتابعة السريعة، إرسال واتساب ذكي، توليد رابط تحديث البيانات، أو طباعة وتصدير القائمة.',
            icons: [
                { badge: '📞', bg: '#e11d48', label: 'تسجيل متابعة سريعة للاستقطاع (يظهر في رأس النافذة ملخص الاستقطاعات الصحية والمتأخرة وغير الفعالة وأرقام التواصل).' },
                { badge: 'WA', bg: '#25D366', label: 'إرسال رسالة واتساب ذكية: تفحص صحة الرقم، تستخدم نفس تبويب واتساب ويب، وتصيغ الرسالة تلقائياً حسب وجود استقطاعات صحية أم لا.' },
                { badge: '🔗', bg: '#4338ca', label: 'توليد رابط تحديث بيانات آمن صالح لمدة 48 ساعة (يُستخدم مرة واحدة بالتحقق عبر آخر 4 أرقام من CPR أو رمز PIN).' },
                { badge: '🕒', bg: '#003d58', label: 'السجل التاريخي للاستقطاع (الحركات البنكية + المتابعات من الأحدث للأقدم وقابل للطباعة).' },
                { badge: '✉️', bg: '#003d58', label: 'إرسال توجيه أو مراسلة داخلية للإدارة/الموظفين بخصوص هذا المتبرع.' },
                { badge: '↗', bg: '#475569', label: 'فتح ملف المتبرع الكامل في شاشة Donor Follow-up (وعند الرجوع تُحفظ فلاترك وصفحتك تلقائياً).' }
            ],
            faqs: [
                {
                    q: 'كيف تُحسب درجة الخطورة (SO Risk)؟',
                    a: 'تُحسب من 4 أوزان قابلة للتعديل: التأخير (40%) + المبلغ الشهري (35%) + فجوة المتابعة (15%) + الولاء (10%)، ثم تُضرب في معامل مرحلة التأخير (5–6 أشهر = 100%، 7–12 = 85%، 4 أشهر = 75%، 3 أشهر = 50%، أكثر من 24 = 40%)، ثم معامل نتيجة المتابعة، ثم خصم الاستقطاعات الفعالة الصحية للمتبرع (حتى -45%).'
                },
                {
                    q: 'لماذا يأخذ متأخر الـ 3 أشهر درجة أقل من الـ 5–6 أشهر؟',
                    a: 'لأن تأخير 3 أشهر قد يكون مجرد تأخير في رفع كشف البنك الشهري، لذا يأخذ معامل 50% (مراقبة فقط) حتى لا يزاحم الحالات الحرجة في الشهر 5–6 التي توشك على الإيقاف.'
                },
                {
                    q: 'هل تُحفظ فلاتري وصفحتي عند الانتقال لملف المتبرع والرجوع؟',
                    a: 'نعم! يحفظ النظام تلقائياً الفلاتر ورقم الصفحة والسطر المظلّل، ويعيدك لنفس المكان مع تمرير تلقائي، ويمكنك الضغط على زر Reset لمسح الفلاتر والعودة للصفحة 1.'
                }
            ],
            tour: [
                { selector: 'input[name="so_delayed_scope"]', parentClosest: 'div.inline-flex', title: '1. نطاق الاستقطاعات (Scope)', text: 'اختر عرض الاستقطاعات الفعالة فقط، أو غير الفعالة فقط، أو الكل.' },
                { selector: 'input[placeholder*="Search Donor No"]', title: '2. البحث والفلترة والترتيب', text: 'ابحث برقم المتبرع أو الاستقطاع أو الاسم أو الجوال، أو فلتر بالبنك وشريحة الخطورة، واضغط Reset لمسح الفلاتر.' },
                { selector: '.dis-pager', title: '3. أزرار التصفح (أعلى القائمة)', text: 'تنقل بين الصفحات بسهولة من أعلى الجدول، وتُحفظ صفحتك تلقائياً عند الانتقال لملف متبرع والرجوع.' },
                { selector: 'a[title*="Export Filtered Queue to Excel"]', title: '4. الطباعة والتصدير (Excel / CSV)', text: 'اطبع القائمة المفلترة أو صدّرها مباشرة إلى Excel مُنسّق شاملاً ملخص استقطاعات كل متبرع (الصحية والمتأخرة وغير الفعالة).' },
                { selector: 'table tbody tr', title: '5. سجل الاستقطاع وأزرار الإجراءات', text: 'اضغط على أي سطر لتظليله، واستخدم الأيقونات في عمود Actions للمتابعة السريعة أو الواتساب أو رابط التحديث أو السجل التاريخي.' }
            ]
        },
        followup: {
            title_ar: 'متابعة المستقطعين (Donor Follow-up)',
            title_en: 'Delayed Standing Orders & Donor Follow-up',
            summary_ar: 'شاشة متابعة شاملة على مستوى المتبرع الواحد: تحديث العنوان وأرقام التواصل، استعراض جميع استقطاعاته وسجلها التاريخي، وتسجيل المتابعات العامة ومتابعات كل استقطاع.',
            icons: [
                { badge: '☰', bg: '#003d58', label: 'زر Browse Donors للبحث السريع والتنقل الفوري لأي متبرع.' },
                { badge: '🔗', bg: '#003d58', label: 'توليد رابط تحديث بيانات آمن (48 ساعة) وإرساله للمتبرع لتحديث أرقامه وعنوانه بنفسه.' },
                { badge: 'WA', bg: '#25D366', label: 'فتح واتساب ويب في نفس التبويب مع رسالة مخصصة تلقائياً حسب حالة استقطاعات المتبرع.' },
                { badge: '🕒', bg: '#003d58', label: 'فتح السجل التاريخي القابل للطباعة لكل استقطاع (الحركات البنكية + المتابعات).' }
            ],
            faqs: [
                {
                    q: 'ما هو ترتيب إدخال المتابعة الصحيح؟',
                    a: '1) اختر طريقة المتابعة (اتصال، واتساب، SMS، إيميل) ← 2) اختر سبب التأخير (وسيمتلئ التاريخ والوقت آلياً!) ← 3) اختر نتيجة المتابعة ← اختيارياً أضف تاريخ المتابعة القادمة أو ملاحظات ثم اضغط Save. ويمكنك الضغط على Reset لمسح الحقول قبل الحفظ.'
                },
                {
                    q: 'ما الفرق بين Actual Delay و Virtual Delay؟',
                    a: 'Actual Delay هو عدد الأشهر غير المسددة فعلياً (للنشط حتى اليوم، وللموقوف حتى تاريخ التوقف/آخر حركة متولدة)، بينما Virtual Delay يحسب الأشهر المنقضية حتى اليوم دائماً.'
                }
            ],
            tour: [
                { selector: 'button[\\@click="openBrowseDrawer()"]', fallbackSelector: 'header', title: '1. تصفح وبحث المتبرعين', text: 'استخدم الفلاتر السريعة (Delayed / Inactive / All) أو زر Browse Donors للوصول الفوري لأي متبرع.' },
                { selector: 'input[name="fu_so_scope"]', parentClosest: 'div.inline-flex', title: '2. نطاق الاستقطاعات', text: 'بدّل بين الفعالة فقط، غير الفعالة فقط، أو الكل.' },
                { selector: 'button[aria-label="Generate Contact Update Link"]', title: '3. رابط التحديث والواتساب', text: 'ولّد رابط تحديث بيانات آمن (48 ساعة) أو أرسل رسالة واتساب ذكية بضغطة واحدة.' },
                { selector: 'table thead', title: '4. جدول الاستقطاعات والسجل التاريخي', text: 'اضغط على أي صف استقطاع لعرض متابعاته بالأسفل، أو اضغط أيقونة السجل التاريخي لطباعة حركاته.' }
            ]
        },
        donors: {
            title_ar: 'المستقطعون واستقطاعاتهم (Donors & Standing Orders)',
            title_en: 'Donors & Standing Orders Management',
            summary_ar: 'الشاشة الرئيسية لإدارة ملفات المستقطعين البنكيين، بياناتهم البنكية، إضافة/تفعيل/إيقاف الاستقطاعات، وعرض آخر متابعة والسجل التاريخي القابل للطباعة.',
            icons: [
                { badge: '🕒', bg: '#003d58', label: 'زر History بجانب كل استقطاع يعرض الحركات البنكية والمتابعات من الأحدث للأقدم مع زر طباعة.' },
                { badge: '☰', bg: '#003d58', label: 'زر Browse Donors للتصفح والبحث السريع أو Jump to # للقفز المباشر برقم المستقطع.' }
            ],
            faqs: [
                {
                    q: 'لماذا لا يمكن تعديل تاريخ البداية أو البنك بعد حفظ الاستقطاع؟',
                    a: 'لحماية سلامة جدول الأقساط الشهرية (MONEY_TRANS) والمطابقة البنكية، يتم قفل تاريخ البداية والبنك نهائياً بعد الحفظ.'
                },
                {
                    q: 'من أين تأتي بطاقة "Last Donor Follow-up"؟',
                    a: 'تقرأ تلقائياً آخر متابعة مسجلة في جدول متابعة المستقطعين (donor_followup)، وتعرض "No follow up" إذا لم تُسجل متابعة بعد.'
                }
            ],
            tour: [
                { selector: 'input[placeholder*="Jump to"]', parentClosest: 'div.flex', title: '1. البحث والقفز السريع', text: 'ابحث بالاسم أو الـ CPR أو الجوال أو كود البنك، أو اكتب رقم المستقطع في Jump to # للوصول الفوري.' },
                { selector: 'table thead', title: '2. جدول الاستقطاعات المسجلة', text: 'تابع حالة كل استقطاع، التأخير الفعلي والافتراضي، وافتح زر History لطباعة سجل الحركات البنكية والمتابعات.' }
            ]
        },
        system_settings: {
            title_ar: 'إعدادات النظام وإجراءات الإدارة (System Settings)',
            title_en: 'System Settings & Administrative Actions',
            summary_ar: 'لوحة تحكم الإدارة لضبط أوزان خطورة النقدي والاستقطاعات، وإجراءات إلغاء تنشيط المتأخرة، وتدقيق تطابق حالة المستقطعين، واعتماد طلبات تحديث البيانات.',
            icons: [
                { badge: '🛑', bg: '#be123c', label: 'تبويب Deactivate Delayed SOs: معاينة الاستقطاعات التي تجاوزت حد البنك (افتراضياً 6 أشهر) مع إمكانية الاستثناء والتصدير للإكسل قبل الإيقاف.' },
                { badge: '✓', bg: '#d97706', label: 'تبويب Status Audit: تدقيق المستقطعين غير الفعالين ولهم استقطاعات فعالة (أو العكس) ومعالجتهم بضغطة زر.' },
                { badge: '🔗', bg: '#4338ca', label: 'تبويب Contact Updates: مراجعة مقارنة (القديم ← الجديد) لطلبات تحديث البيانات المرسلة من المتبرعين واعتمادها أو رفضها.' }
            ],
            faqs: [
                {
                    q: 'كيف أغيّر عدد أشهر التأخير المسموح بها لكل بنك؟',
                    a: 'من قائمة Administration ← Lookup Tables ← Banks، يمكنك تعديل عمود Deactivate Delay Limit (Mos) لكل بنك على حدة (القيمة الافتراضية 6 أشهر).'
                },
                {
                    q: 'هل تتعدل بيانات المتبرع تلقائياً عند إرسال نموذج التحديث الذاتي؟',
                    a: 'لا، تُحفظ البيانات أولاً في جدول مؤقت ولا تتعدل في donor_master إلا بعد مراجعة المدير والضغط على Approve.'
                }
            ],
            tour: [
                { selector: 'button[\\@click*="so_deactivation"]', fallbackSelector: 'h1', title: '1. إلغاء تنشيط المتأخرة', text: 'عاين الاستقطاعات المتجاوزة لحد البنك، استثنِ أي سجل، صدّر المعاينة لإكسل، ثم نفّذ الإيقاف المؤرشف.' },
                { selector: 'button[\\@click*="so_status_audit"]', fallbackSelector: 'h1', title: '2. تدقيق حالة المستقطعين', text: 'تأكد دائماً من عدم وجود مستقطع غير فعال لديه استقطاع فعال أو العكس.' },
                { selector: 'button[\\@click*="contact_updates"]', fallbackSelector: 'h1', title: '3. اعتماد طلبات تحديث البيانات', text: 'راجع التحديثات الواردة من المتبرعين (القديم ← الجديد) واعتمدها بأمان.' }
            ]
        },
        reconcile: {
            title_ar: 'المطابقة البنكية (Bank Reconciliation)',
            title_en: 'Bank Statement Reconciliation',
            summary_ar: 'رفع كشوفات البنوك الشهرية ومطابقة الحركات تلقائياً مع الاستقطاعات وتحديث جدول الأقساط (MONEY_TRANS).',
            icons: [],
            faqs: [{ q: 'ماذا يحدث عند حذف كشف بنك؟', a: 'يعيد النظام تلقائياً عبر التريجر حالة الحركات المرتبطة في MONEY_TRANS إلى غير مسددة بأمان.' }],
            tour: []
        },
        audit: {
            title_ar: 'تدقيق أكواد البنوك (Bank Codes Audit)',
            title_en: 'Bank Codes Audit',
            summary_ar: 'اكتشاف الأكواد المكررة أو الناقصة للاستقطاعات على مستوى كل بنك لضمان دقة المطابقة الآلية.',
            icons: [],
            faqs: [],
            tour: []
        },
        so_dashboard: {
            title_ar: 'لوحة القيادة التنفيذية للاستقطاعات',
            title_en: 'SO Executive Dashboard',
            summary_ar: 'مؤشرات الأداء العليا، التحصيل الشهري، توزيع البنوك، ونسب الالتزام والتأخير لاتخاذ القرارات الإدارية.',
            icons: [],
            faqs: [],
            tour: []
        },
        cash_followup: {
            title_ar: 'متابعة متبرعي النقدي (Cash Donor Follow-up)',
            title_en: 'Cash Donor Follow-up',
            summary_ar: 'متابعة المتبرعين النقديين المرتبين حسب درجة الخطورة وتسجيل نتائج التواصل ومواعيد المتابعة القادمة.',
            icons: [],
            faqs: [],
            tour: []
        },
        messages: {
            title_ar: 'المراسلات والتوجيهات الداخلية (Messages & Directives)',
            title_en: 'Internal Messages & Directives',
            summary_ar: 'إرسال واستقبال التوجيهات الإدارية المرتبطة بمتبرع محدد وتتبع حالة التنفيذ والمواعيد المستحقة.',
            icons: [],
            faqs: [],
            tour: []
        }
    };

    const DEFAULT_HELP = {
        title_ar: 'دليل استخدام نظام جمعية اكتشف الإسلام',
        title_en: 'Discover Islam Society ERP Guide',
        summary_ar: 'استخدم شريط البحث أدناه للوصول السريع لأي معلومة حول شاشات الاستقطاعات البنكية، المتابعة، التبرعات النقدية، أو إعدادات الإدارة.',
        icons: [],
        faqs: [
            { q: 'اختصار فتح المساعدة السريعة؟', a: 'اضغط على أيقونة (?) في القائمة الجانبية من أي شاشة لفتح الدليل المخصص لشاشتك الحالية.' }
        ],
        tour: []
    };

    function esc(v) {
        return String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    function getCurrentPageKey() {
        return (window.ERP_USER && window.ERP_USER.page_key) || 'about';
    }

    function ensureHelpDrawer() {
        let el = document.getElementById('erp-help-drawer-overlay');
        if (el) return el;
        el = document.createElement('div');
        el.id = 'erp-help-drawer-overlay';
        el.className = 'fixed inset-0 z-[95] hidden justify-end bg-slate-950/45 backdrop-blur-[1px]';
        el.innerHTML = `
            <div class="w-full max-w-md bg-white h-full shadow-2xl border-l border-[#d7d3cb] flex flex-col" dir="rtl" onclick="event.stopPropagation()">
                <div class="px-5 py-4 text-white flex items-center justify-between gap-2 shrink-0" style="background: linear-gradient(135deg, #00354d, #004e70);">
                    <div>
                        <div class="text-sm font-extrabold flex items-center gap-2">
                            <span class="w-6 h-6 rounded-full bg-[#d29535] text-[#002435] inline-flex items-center justify-center font-extrabold text-xs">?</span>
                            <span>مركز المساعدة التفاعلي</span>
                        </div>
                        <div id="erp-help-subtitle" class="text-[11px] text-amber-200 mt-0.5"></div>
                    </div>
                    <button type="button" onclick="window.closeErpHelpDrawer()" class="p-1.5 rounded-lg bg-white/10 hover:bg-white/20 text-white text-xs font-bold">✕</button>
                </div>

                <div class="p-3 bg-[#faf8f2] border-b border-[#d7d3cb] flex items-center gap-2 shrink-0">
                    <input id="erp-help-search" type="text" placeholder="🔍 ابحث في دليل النظام والأسئلة الشائعة..."
                           oninput="window._erpRenderHelpBody(this.value)"
                           class="flex-1 h-9 px-3 rounded-lg bg-white border border-[#d7d3cb] text-xs outline-none focus:border-[#003d58]">
                    <button id="erp-help-tour-btn" type="button" onclick="window.erpStartPageTour()"
                            class="h-9 px-3 rounded-lg bg-[#d29535] hover:bg-[#e3b058] text-[#002435] text-xs font-extrabold whitespace-nowrap transition shadow-xs">
                        ▶ جولة تفاعلية
                    </button>
                </div>

                <div id="erp-help-body" class="flex-1 overflow-y-auto p-4 space-y-4 text-xs leading-relaxed"></div>

                <div class="px-4 py-2.5 bg-slate-50 border-t border-slate-200 text-[11px] text-slate-500 flex items-center justify-between shrink-0">
                    <span>Discover Islam Society ERP</span>
                    <span class="font-mono" id="erp-help-page-badge"></span>
                </div>
            </div>
        `;
        el.addEventListener('click', () => window.closeErpHelpDrawer());
        document.body.appendChild(el);
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && !el.classList.contains('hidden')) window.closeErpHelpDrawer();
        });
        return el;
    }

    window._erpRenderHelpBody = function (query = '') {
        const key = getCurrentPageKey();
        const page = HELP_PAGES[key] || DEFAULT_HELP;
        const body = document.getElementById('erp-help-body');
        const sub = document.getElementById('erp-help-subtitle');
        const tourBtn = document.getElementById('erp-help-tour-btn');
        const badge = document.getElementById('erp-help-page-badge');
        if (!body) return;

        sub.textContent = page.title_ar;
        badge.textContent = 'Page: ' + key;
        if (tourBtn) {
            tourBtn.style.display = (page.tour && page.tour.length > 0) ? 'inline-flex' : 'none';
        }

        const q = String(query || '').trim().toLowerCase();
        if (q) {
            const perms = (window.ERP_USER && window.ERP_USER.page_permissions) || {};
            const results = [];
            Object.entries(HELP_PAGES).forEach(([pk, p]) => {
                if (pk === 'system_settings' && perms.system_settings === 'none') return;
                const hay = [p.title_ar, p.title_en, p.summary_ar, ...(p.faqs || []).map(f => f.q + ' ' + f.a), ...(p.icons || []).map(i => i.label)].join(' ').toLowerCase();
                if (hay.includes(q)) results.push({ pk, p });
            });
            if (!results.length) {
                body.innerHTML = `<div class="py-10 text-center text-slate-400 font-bold">لم يتم العثور على نتائج مطابقة لـ "${esc(query)}".</div>`;
                return;
            }
            body.innerHTML = results.map(({ p }) => `
                <div class="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                    <div class="font-extrabold text-[#003d58] text-xs">${esc(p.title_ar)}</div>
                    <p class="text-slate-600 text-[11px]">${esc(p.summary_ar)}</p>
                    ${(p.faqs || []).map(f => `<div class="pt-1.5 border-t border-slate-200/70"><div class="font-bold text-slate-800">• ${esc(f.q)}</div><div class="text-slate-600 mt-0.5">${esc(f.a)}</div></div>`).join('')}
                </div>
            `).join('');
            return;
        }

        let html = `
            <div class="p-3.5 rounded-xl bg-[#fffaea] border border-[#d29535]/40 text-[#003d58]">
                <div class="font-extrabold text-xs mb-1">📌 نبذة عن هذه الشاشة</div>
                <p class="text-slate-700">${esc(page.summary_ar)}</p>
            </div>
        `;

        if (page.icons && page.icons.length) {
            html += `
                <div class="space-y-2">
                    <div class="font-extrabold text-[#003d58] text-xs">🎯 دليل الأزرار والأيقونات</div>
                    <div class="space-y-1.5">
                        ${page.icons.map(ic => `
                            <div class="flex items-start gap-2.5 p-2 rounded-lg bg-slate-50 border border-slate-200">
                                <span class="w-7 h-7 rounded-lg text-white font-bold text-[11px] inline-flex items-center justify-center shrink-0" style="background:${ic.bg};">${esc(ic.badge)}</span>
                                <span class="text-slate-700 leading-snug">${esc(ic.label)}</span>
                            </div>
                        `).join('')}
                    </div>
                </div>
            `;
        }

        if (page.faqs && page.faqs.length) {
            html += `
                <div class="space-y-2">
                    <div class="font-extrabold text-[#003d58] text-xs">💡 أسئلة شائعة لهذه الشاشة</div>
                    <div class="space-y-2">
                        ${page.faqs.map(f => `
                            <details class="group rounded-xl border border-slate-200 bg-white overflow-hidden" open>
                                <summary class="cursor-pointer px-3 py-2.5 font-bold text-[#003d58] bg-slate-50/80 hover:bg-slate-100 list-none flex items-center justify-between">
                                    <span>${esc(f.q)}</span>
                                    <span class="text-slate-400 text-[10px]">▼</span>
                                </summary>
                                <div class="px-3 py-2.5 text-slate-700 border-t border-slate-100">${esc(f.a)}</div>
                            </details>
                        `).join('')}
                    </div>
                </div>
            `;
        }

        body.innerHTML = html;
    };

    window.openErpHelpDrawer = function () {
        const el = ensureHelpDrawer();
        const inp = document.getElementById('erp-help-search');
        if (inp) inp.value = '';
        window._erpRenderHelpBody('');
        el.classList.remove('hidden');
        el.classList.add('flex');
    };

    window.closeErpHelpDrawer = function () {
        const el = document.getElementById('erp-help-drawer-overlay');
        if (el) { el.classList.add('hidden'); el.classList.remove('flex'); }
    };

    // Zero-Dependency Interactive Spotlight Tour
    let _tourSteps = [];
    let _tourIdx = 0;

    function clearTourUI() {
        const ov = document.getElementById('erp-tour-overlay');
        if (ov) ov.remove();
        document.querySelectorAll('.erp-tour-highlight').forEach(el => {
            el.classList.remove('erp-tour-highlight');
            el.style.position = el.dataset._tourOrigPos || '';
            el.style.zIndex = el.dataset._tourOrigZ || '';
            el.style.boxShadow = el.dataset._tourOrigShadow || '';
        });
    }

    function resolveTourTarget(step) {
        let el = null;
        try { el = document.querySelector(step.selector); } catch (e) {}
        if (el && step.parentClosest) {
            const p = el.closest(step.parentClosest);
            if (p) el = p;
        }
        if (!el && step.fallbackSelector) {
            try { el = document.querySelector(step.fallbackSelector); } catch (e) {}
        }
        return el;
    }

    function renderTourStep() {
        clearTourUI();
        if (_tourIdx < 0 || _tourIdx >= _tourSteps.length) return;
        const step = _tourSteps[_tourIdx];
        const target = resolveTourTarget(step);

        const ov = document.createElement('div');
        ov.id = 'erp-tour-overlay';
        ov.className = 'fixed inset-0 z-[98] bg-slate-950/60';
        document.body.appendChild(ov);

        let topPx = 120;
        let leftPx = Math.max(16, (window.innerWidth - 360) / 2);

        if (target) {
            target.scrollIntoView({ behavior: 'smooth', block: 'center' });
            target.dataset._tourOrigPos = target.style.position || '';
            target.dataset._tourOrigZ = target.style.zIndex || '';
            target.dataset._tourOrigShadow = target.style.boxShadow || '';
            if (getComputedStyle(target).position === 'static') target.style.position = 'relative';
            target.style.zIndex = '99';
            target.style.boxShadow = '0 0 0 4px #d29535, 0 0 0 8px rgba(0, 61, 88, 0.45)';
            target.classList.add('erp-tour-highlight');

            const rect = target.getBoundingClientRect();
            topPx = rect.bottom + 14;
            if (topPx + 185 > window.innerHeight) topPx = Math.max(16, rect.top - 185);
            leftPx = Math.min(Math.max(16, rect.left), Math.max(16, window.innerWidth - 380));
        }

        const card = document.createElement('div');
        card.dir = 'rtl';
        card.className = 'fixed z-[100] w-[360px] max-w-[92vw] bg-white rounded-2xl shadow-2xl border-2 border-[#d29535] overflow-hidden text-xs';
        card.style.top = topPx + 'px';
        card.style.left = leftPx + 'px';
        card.innerHTML = `
            <div class="px-4 py-2.5 text-white flex items-center justify-between" style="background:#003d58;">
                <span class="font-extrabold">${esc(step.title)}</span>
                <span class="font-mono text-[11px] px-2 py-0.5 rounded bg-[#d29535] text-[#002435] font-extrabold">${_tourIdx + 1} / ${_tourSteps.length}</span>
            </div>
            <div class="p-4 text-slate-700 leading-relaxed">${esc(step.text)}</div>
            <div class="px-4 py-2.5 bg-[#faf8f2] border-t border-slate-200 flex items-center justify-between gap-2">
                <button type="button" onclick="window.erpEndPageTour()" class="text-slate-500 hover:text-rose-700 font-bold">إنهاء</button>
                <div class="flex items-center gap-1.5">
                    ${_tourIdx > 0 ? '<button type="button" onclick="window.erpTourPrev()" class="px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 font-bold text-slate-700">السابق</button>' : ''}
                    ${_tourIdx < _tourSteps.length - 1
                        ? '<button type="button" onclick="window.erpTourNext()" class="px-3.5 py-1.5 rounded-lg bg-[#003d58] hover:bg-[#004f72] text-white font-bold">التالي</button>'
                        : '<button type="button" onclick="window.erpEndPageTour()" class="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold">تم ✓</button>'}
                </div>
            </div>
        `;
        ov.appendChild(card);
        ov.addEventListener('click', (e) => { if (e.target === ov) window.erpEndPageTour(); });
    }

    window.erpStartPageTour = function () {
        window.closeErpHelpDrawer();
        const key = getCurrentPageKey();
        const page = HELP_PAGES[key];
        if (!page || !page.tour || !page.tour.length) return;
        _tourSteps = page.tour.filter(s => resolveTourTarget(s) !== null);
        if (!_tourSteps.length) return;
        _tourIdx = 0;
        renderTourStep();
    };
    window.erpTourNext = function () { _tourIdx++; renderTourStep(); };
    window.erpTourPrev = function () { _tourIdx--; renderTourStep(); };
    window.erpEndPageTour = function () { clearTourUI(); };
})();
