"""
Discover Islam Society ERP — Executive Telegram Analytics Bot
Zero-Hallucination SQL Reports + Branded Executive Slide PNGs + Gemini AI Role-Aware Recommendations
"""
import asyncio
import hashlib
import html
import io
import json
import logging
import os
import time
from datetime import date, datetime
from typing import Any, Optional

import arabic_reshaper
import asyncpg
import httpx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from bidi.algorithm import get_display
from dotenv import load_dotenv
from PIL import Image

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("dic_telegram_bot")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3-flash-preview").strip() or "gemini-3-flash-preview"
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://dic_admin:TestPassword123!@db_test:5432/dic_donor_test",
).replace("postgresql+asyncpg://", "postgresql://")

ADMIN_CHAT_IDS = {
    int(x.strip())
    for x in os.getenv("TELEGRAM_ADMIN_CHAT_IDS", "").split(",")
    if x.strip().isdigit()
}

TG_API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"
LOGO_PATH = os.path.join(os.path.dirname(__file__), "static", "logo.webp")

# Discover Islam Brand Colors
NAVY = "#003d58"
NAVY_DARK = "#002435"
GOLD = "#d29535"
GOLD_LIGHT = "#f3c677"
EMERALD = "#10b981"
ROSE = "#f43f5e"
SKY = "#38bdf8"
SLATE_LIGHT = "#e2e8f0"

AR_MONTHS = {
    1: "يناير", 2: "فبراير", 3: "مارس", 4: "أبريل",
    5: "مايو", 6: "يونيو", 7: "يوليو", 8: "أغسطس",
    9: "سبتمبر", 10: "أكتوبر", 11: "نوفمبر", 12: "ديسمبر",
}

ROLE_LABELS = {
    "ADMIN": "مدير النظام (ADMIN)",
    "BOARD": "عضو مجلس الإدارة (BOARD)",
    "DIRECTOR": "المدير العام (DIRECTOR)",
    "TAREK": "مسؤول الاستقطاعات (TAREK)",
    "HASAN": "مسؤول المتابعة (HASAN)",
    "CASH": "مسؤول التبرعات النقدية (CASH)",
}

# Main Menu Access Matrix (Role -> Allowed Main Sections)
ROLE_SECTIONS = {
    "ADMIN": ["exec", "so", "risk", "cash"],
    "BOARD": ["exec", "so", "risk", "cash"],
    "DIRECTOR": ["exec", "so", "risk", "cash"],
    "TAREK": ["so"],
    "HASAN": ["risk"],
    "CASH": ["cash"],
}

def ar(text: str) -> str:
    """Shape and reorder Arabic text cleanly for Matplotlib rendering."""
    if not text:
        return ""
    try:
        reshaped = arabic_reshaper.reshape(str(text))
        return get_display(reshaped)
    except Exception:
        return str(text)

def fmt_bhd(val: float) -> str:
    return f"{float(val or 0):,.1f} BHD"

def fmt_pct_delta(curr: float, prev: float) -> str:
    if not prev:
        return "—"
    pct = ((curr - prev) / prev) * 100.0
    arrow = "▲" if pct >= 0 else "▼"
    return f"{arrow} {pct:+.1f}%"

def month_ar(d: date) -> str:
    return f"{AR_MONTHS.get(d.month, d.month)} {d.year}"

def next_month_start(d: date) -> date:
    return date(d.year + 1, 1, 1) if d.month == 12 else date(d.year, d.month + 1, 1)

def sanitize_ai_markdown(text: str) -> str:
    """Normalize Gemini Markdown so Telegram legacy Markdown parser doesn't fail on ** or stray _."""
    if not text:
        return ""
    # Convert GitHub-style **bold** to Telegram *bold* and escape underscores
    out = text.replace("**", "*").replace("_", "\\_")
    # If an odd number of * remains, strip stray * to prevent Telegram entity parse errors
    if out.count("*") % 2 != 0:
        out = out.replace("*", "")
    return out

# ==============================================================================
# 1. BRANDED EXECUTIVE SLIDE + CHART PNG GENERATOR
# ==============================================================================
def render_executive_slide(
    title_ar: str,
    subtitle_ar: str,
    kpis: list[tuple[str, str, str]],  # [(label_ar, value_str, color_hex), ...]
    chart_type: str,                   # "bar", "grouped_bar", "line", "barh"
    chart_data: dict[str, Any],
    footer_note_ar: str,
) -> bytes:
    """Render a crisp 1280x720 Discover Islam branded executive slide PNG."""
    plt.rcParams["font.family"] = "DejaVu Sans"
    fig = plt.figure(figsize=(12.8, 7.2), dpi=130, facecolor=NAVY_DARK)

    # Top Header Band
    header_ax = fig.add_axes([0, 0.84, 1, 0.16], facecolor=NAVY)
    header_ax.set_xticks([]); header_ax.set_yticks([])
    for sp in header_ax.spines.values():
        sp.set_visible(False)
    header_ax.axhline(0.02, color=GOLD, linewidth=4)
    header_ax.text(0.97, 0.62, ar(title_ar), ha="right", va="center", color="#ffffff", fontsize=20, fontweight="bold")
    header_ax.text(0.97, 0.24, ar(subtitle_ar), ha="right", va="center", color=GOLD_LIGHT, fontsize=11.5, fontweight="bold")

    # Embed Logo on top-left
    if os.path.exists(LOGO_PATH):
        try:
            logo_im = Image.open(LOGO_PATH).convert("RGBA")
            logo_ax = fig.add_axes([0.02, 0.865, 0.11, 0.11])
            logo_ax.set_facecolor("#ffffff")
            logo_ax.imshow(logo_im)
            logo_ax.set_xticks([]); logo_ax.set_yticks([])
            for sp in logo_ax.spines.values():
                sp.set_edgecolor(GOLD)
                sp.set_linewidth(1.5)
        except Exception as ex:
            logger.warning("Logo render skipped: %s", ex)

    # KPI Cards Row
    n_kpis = min(4, max(1, len(kpis)))
    card_w = (0.94 - 0.02 * (n_kpis - 1)) / n_kpis
    for i, (lbl, val, col) in enumerate(kpis[:n_kpis]):
        left = 0.03 + i * (card_w + 0.02)
        kax = fig.add_axes([left, 0.67, card_w, 0.135], facecolor="#063147")
        kax.set_xticks([]); kax.set_yticks([])
        for sp in kax.spines.values():
            sp.set_edgecolor(col)
            sp.set_linewidth(1.6)
        kax.text(0.5, 0.66, str(val), ha="center", va="center", color=col, fontsize=16, fontweight="bold")
        kax.text(0.5, 0.24, ar(lbl), ha="center", va="center", color=SLATE_LIGHT, fontsize=9.8, fontweight="bold")

    # Main Chart Area
    ax = fig.add_axes([0.08, 0.14, 0.87, 0.48], facecolor="#04293b")
    ax.tick_params(colors=SLATE_LIGHT, labelsize=9.5)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("bottom", "left"):
        ax.spines[sp].set_color("#2a5368")
    ax.grid(axis="y" if chart_type != "barh" else "x", linestyle="--", alpha=0.22, color="#94a3b8")

    labels = chart_data.get("labels", [])
    if chart_type == "grouped_bar":
        s1 = chart_data.get("series1", [])
        s2 = chart_data.get("series2", [])
        n1 = chart_data.get("name1", "Prev")
        n2 = chart_data.get("name2", "Curr")
        x = list(range(len(labels)))
        w = 0.36
        b1 = ax.bar([i - w / 2 for i in x], s1, width=w, color=GOLD, label=ar(n1), alpha=0.9)
        b2 = ax.bar([i + w / 2 for i in x], s2, width=w, color=SKY, label=ar(n2), alpha=0.95)
        ax.set_xticks(x)
        ax.set_xticklabels([ar(l) for l in labels], color="#ffffff", fontweight="bold")
        for bars, col in ((b1, GOLD_LIGHT), (b2, "#bae6fd")):
            for bar in bars:
                h = bar.get_height()
                if h > 0:
                    ax.text(bar.get_x() + bar.get_width() / 2, h, f"{h:,.0f}", ha="center", va="bottom", color=col, fontsize=8.5, fontweight="bold")
        leg = ax.legend(loc="upper left", facecolor=NAVY_DARK, edgecolor=GOLD, fontsize=9.5)
        for t in leg.get_texts():
            t.set_color("#ffffff")

    elif chart_type == "line":
        vals = chart_data.get("values", [])
        x = list(range(len(labels)))
        ax.plot(x, vals, color=EMERALD, linewidth=3.0, marker="o", markersize=7, markerfacecolor=GOLD_LIGHT, markeredgecolor="#ffffff")
        ax.fill_between(x, vals, alpha=0.18, color=EMERALD)
        ax.set_xticks(x)
        ax.set_xticklabels([ar(l) for l in labels], color="#ffffff", fontsize=8.5, rotation=20, ha="right")
        for i, v in enumerate(vals):
            ax.text(i, v, f"{v:,.0f}", ha="center", va="bottom", color=GOLD_LIGHT, fontsize=8, fontweight="bold")

    elif chart_type == "barh":
        vals = chart_data.get("values", [])
        colors = chart_data.get("colors", [SKY] * len(vals))
        y = list(range(len(labels)))
        bars = ax.barh(y, vals, color=colors, height=0.58)
        ax.set_yticks(y)
        ax.set_yticklabels([ar(l) for l in labels], color="#ffffff", fontsize=9.5, fontweight="bold")
        ax.invert_yaxis()
        for bar in bars:
            w = bar.get_width()
            ax.text(w, bar.get_y() + bar.get_height() / 2, f"  {w:,.1f}", va="center", ha="left", color=GOLD_LIGHT, fontsize=9, fontweight="bold")

    else:  # standard vertical bar
        vals = chart_data.get("values", [])
        colors = chart_data.get("colors", [SKY] * len(vals))
        x = list(range(len(labels)))
        bars = ax.bar(x, vals, color=colors, width=0.52)
        ax.set_xticks(x)
        ax.set_xticklabels([ar(l) for l in labels], color="#ffffff", fontweight="bold", fontsize=9.5)
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h, f"{h:,.0f}", ha="center", va="bottom", color=GOLD_LIGHT, fontsize=9, fontweight="bold")

    if chart_data.get("ylabel"):
        ax.set_ylabel(ar(chart_data["ylabel"]), color=GOLD_LIGHT, fontsize=10, fontweight="bold")

    # Footer Bar
    foot_ax = fig.add_axes([0, 0, 1, 0.065], facecolor="#001a27")
    foot_ax.set_xticks([]); foot_ax.set_yticks([])
    for sp in foot_ax.spines.values():
        sp.set_visible(False)
    foot_ax.text(0.97, 0.5, ar(footer_note_ar), ha="right", va="center", color="#cbd5e1", fontsize=9.2, fontweight="bold")
    foot_ax.text(0.03, 0.5, f"Discover Islam Society ERP  •  {datetime.now().strftime('%Y-%m-%d %H:%M')}", ha="left", va="center", color=GOLD_LIGHT, fontsize=8.8)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130)
    plt.close(fig)
    buf.seek(0)
    return buf.read()

# ==============================================================================
# 2. GEMINI AI EXECUTIVE INSIGHTS & ROLE-AWARE RECOMMENDATIONS (WITH 2H CACHE)
# ==============================================================================
_AI_CACHE: dict[str, tuple[float, str, str]] = {}
_AI_CACHE_TTL_SECONDS = 7200  # 2 hours

async def get_gemini_recommendations(role: str, report_title: str, facts: dict[str, Any]) -> tuple[str, str, dict[str, int]]:
    """Call Gemini Flash grounded strictly in verified SQL facts with minimal thinking, completeness check, and 2h cache."""
    zero_usage = {"prompt": 0, "output": 0, "thinking": 0, "total": 0}
    if not GEMINI_API_KEY:
        return "", "NO_KEY", zero_usage

    facts_json = json.dumps(facts, ensure_ascii=False, sort_keys=True, default=str)
    cache_key = hashlib.sha256(f"{role}|{report_title}|{facts_json}".encode("utf-8")).hexdigest()
    now_ts = time.time()
    cached = _AI_CACHE.get(cache_key)
    if cached and (now_ts - cached[0]) < _AI_CACHE_TTL_SECONDS:
        return cached[1], f"CACHE:{cached[2]}", zero_usage

    role_guidance = {
        "BOARD": "أنت مستشار استراتيجي لعضو مجلس إدارة جمعية اكتشف الإسلام. قدّم خلاصة استراتيجية واحدة وتوصيتين حوكمة/تنمية موارد شديدتي الاختصار.",
        "DIRECTOR": "أنت مستشار تنفيذي للمدير العام لجمعية اكتشف الإسلام. قدّم خلاصة تنفيذية واحدة وتوجيهين عمليين فوريين للأقسام باختصار شديد.",
        "TAREK": "أنت مستشار تشغيلي لمسؤول الاستقطاعات ومطابقة البنوك. قدّم خلاصة تشغيلية واحدة وإجراءين عمليين للمطابقة والتحصيل باختصار شديد.",
        "HASAN": "أنت مستشار متابعة لمسؤول متابعة الاستقطاعات المتأخرة. قدّم خلاصة واحدة وخطوتين عمليتين لرفع الاسترداد اليوم باختصار شديد.",
        "CASH": "أنت مستشار تنمية تبرعات نقدية. قدّم خلاصة واحدة وتوصيتين عمليتين لاستعادة وتنمية المتبرعين النقديين باختصار شديد.",
        "ADMIN": "أنت مستشار تنفيذي لمدير النظام والإدارة العليا في جمعية اكتشف الإسلام. قدّم خلاصة تنفيذية واحدة وتوصيتين عمليتين باختصار شديد.",
    }.get(role, "قدّم خلاصة تنفيذية واحدة وتوصيتين عمليتين باختصار شديد.")

    prompt = (
        f"{role_guidance}\n"
        f"القواعد الصارمة:\n"
        f"- اعتمد حصراً على الأرقام والمسميات الحقيقية المرفقة أدناه، ولا تخترع أي رقم.\n"
        f"- الاختصار الشديد إلزامي: سطر واحد فقط للخلاصة، وسطر واحد لكل توصية (10 إلى 14 كلمة بحد أقصى للسطر).\n"
        f"- ممنوع الحشو أو المقدمات أو تكرار شرح تأخر كشوفات البنوك كفقرة (فقط راعِ ذلك في صياغة التوصية إن لزم).\n"
        f"- استخدم الصيغة التالية بالضبط باللغة العربية الفصحى:\n"
        f"🧠 الخلاصة:\n• (جملة واحدة رقمية مركزة)\n"
        f"💡 التوصية:\n1) (إجراء عملي مباشر في سطر واحد)\n2) (إجراء عملي ثانٍ في سطر واحد)\n\n"
        f"اسم التقرير: {report_title}\n"
        f"البيانات الحقيقية المعتمدة (JSON):\n{facts_json}"
    )

    models_to_try = ["gemini-3-flash-preview", "gemini-flash-latest", "gemini-3.1-flash-lite-preview"]
    last_status = "ERR"
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            for m in models_to_try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
                gen_cfg: dict[str, Any] = {"temperature": 0.2, "maxOutputTokens": 2048}
                if "gemini-3" in m:
                    gen_cfg["thinkingConfig"] = {"thinkingLevel": "MINIMAL"}
                payload = {
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": gen_cfg,
                }
                r = await client.post(
                    url,
                    headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
                    json=payload,
                )
                # If a model doesn't support thinkingLevel, retry cleanly without thinkingConfig
                if r.status_code == 400 and "thinkingConfig" in gen_cfg:
                    gen_cfg.pop("thinkingConfig", None)
                    r = await client.post(
                        url,
                        headers={"x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json"},
                        json=payload,
                    )
                if r.status_code == 200:
                    data = r.json()
                    cand = (data.get("candidates") or [{}])[0]
                    finish_reason = cand.get("finishReason", "")
                    parts = (cand.get("content") or {}).get("parts") or []
                    txt = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                    um = data.get("usageMetadata") or {}
                    usage = {
                        "prompt": int(um.get("promptTokenCount") or 0),
                        "output": int(um.get("candidatesTokenCount") or 0),
                        "thinking": int(um.get("thoughtsTokenCount") or 0),
                        "total": int(um.get("totalTokenCount") or 0),
                    }
                    if txt and finish_reason != "MAX_TOKENS":
                        _AI_CACHE[cache_key] = (now_ts, txt, m)
                        return txt, f"OK:{m}", usage
                    logger.warning("Gemini (%s) incomplete finishReason=%s", m, finish_reason)
                    last_status = f"INCOMPLETE:{finish_reason}"
                    continue
                last_status = f"HTTP_{r.status_code}"
                logger.warning("Gemini (%s) HTTP %s: %s", m, r.status_code, r.text[:160])
        return "", last_status, zero_usage
    except Exception as ex:
        logger.warning("Gemini error: %s", ex)
        return "", "ERR", zero_usage

# ==============================================================================
# 3. VERIFIED ZERO-HALLUCINATION SQL ANALYTICS REPORTS
# ==============================================================================
async def get_latest_so_month(conn: asyncpg.Connection) -> tuple[date, Optional[date]]:
    """Always exclude the latest in-progress SO month from Standing Orders analytics (bank statements lag 1-2 months)."""
    max_all = await conn.fetchval("SELECT MAX(month_year) FROM money_trans")
    if max_all:
        dt = await conn.fetchval(
            "SELECT MAX(month_year) FROM money_trans WHERE status_no = 1 AND month_year < $1",
            max_all,
        )
        return (dt or date(2026, 10, 1)), max_all
    return date(2026, 10, 1), None

async def run_report(pool: asyncpg.Pool, query_key: str, role: str) -> dict[str, Any]:
    """Execute verified SQL for query_key and build (text, slide_png, facts_for_ai)."""
    async with pool.acquire() as conn:
        latest_so_m, excluded_m = await get_latest_so_month(conn)
        latest_yr = latest_so_m.year
        prev_yr = latest_yr - 1
        excl_txt = f" (تم استبعاد الشهر الجاري {month_ar(excluded_m)} لحين اكتمال كشوفات البنوك)" if excluded_m else ""
        so_lag_note = f"آخر شهر استقطاعات مكتمل: {month_ar(latest_so_m)}{excl_txt}"

        # -------------------- 1. EXEC: LATEST MONTH SUMMARY --------------------
        if query_key == "exec_latest_month":
            prev_m = date(latest_so_m.year - 1, 12, 1) if latest_so_m.month == 1 else date(latest_so_m.year, latest_so_m.month - 1, 1)
            yoy_m = date(latest_so_m.year - 1, latest_so_m.month, 1)

            async def _so_m(m: date):
                row = await conn.fetchrow("""
                    SELECT COALESCE(SUM(paid_sum) FILTER (WHERE status_no = 1), 0) AS paid_bhd,
                           COUNT(*) FILTER (WHERE status_no = 1) AS paid_cnt,
                           COUNT(*) AS total_cnt
                    FROM money_trans WHERE month_year = $1
                """, m)
                return float(row["paid_bhd"]), int(row["paid_cnt"]), int(row["total_cnt"])

            async def _cash_m(m: date):
                nxt = date(m.year + 1, 1, 1) if m.month == 12 else date(m.year, m.month + 1, 1)
                row = await conn.fetchrow("""
                    SELECT COALESCE(SUM(trans_val), 0) AS cash_bhd, COUNT(*) AS rv_cnt
                    FROM vouch_mstr
                    WHERE COALESCE(receipt_status, 1) <> 0
                      AND trans_date >= $1 AND trans_date < $2
                """, m, nxt)
                return float(row["cash_bhd"]), int(row["rv_cnt"])

            so_curr, so_curr_cnt, so_curr_tot = await _so_m(latest_so_m)
            so_prev, _, _ = await _so_m(prev_m)
            so_yoy, _, _ = await _so_m(yoy_m)
            c_curr, c_curr_cnt = await _cash_m(latest_so_m)
            c_prev, _ = await _cash_m(prev_m)
            c_yoy, _ = await _cash_m(yoy_m)

            tot_curr = so_curr + c_curr
            tot_prev = so_prev + c_prev
            tot_yoy = so_yoy + c_yoy
            rate = (so_curr_cnt / so_curr_tot * 100.0) if so_curr_tot else 0.0

            facts = {
                "month": month_ar(latest_so_m),
                "so_paid_bhd": round(so_curr, 2),
                "so_prev_month_bhd": round(so_prev, 2),
                "so_same_month_last_year_bhd": round(so_yoy, 2),
                "so_collection_rate_pct": round(rate, 1),
                "cash_bhd": round(c_curr, 2),
                "cash_receipts_count": c_curr_cnt,
                "cash_prev_month_bhd": round(c_prev, 2),
                "total_combined_bhd": round(tot_curr, 2),
                "mom_growth": fmt_pct_delta(tot_curr, tot_prev),
                "yoy_growth": fmt_pct_delta(tot_curr, tot_yoy),
            }
            slide = render_executive_slide(
                title_ar=f"الملخص التنفيذي — {month_ar(latest_so_m)}",
                subtitle_ar="مقارنة آخر شهر مكتمل المطابقة بالشهر السابق ونفس الشهر العام الماضي",
                kpis=[
                    ("إجمالي الشهر المجمّع", fmt_bhd(tot_curr), GOLD_LIGHT),
                    ("نمو مقابل الشهر السابق", fmt_pct_delta(tot_curr, tot_prev), EMERALD if tot_curr >= tot_prev else ROSE),
                    ("نمو مقابل العام الماضي", fmt_pct_delta(tot_curr, tot_yoy), EMERALD if tot_curr >= tot_yoy else ROSE),
                    ("نسبة تحصيل الاستقطاعات", f"{rate:.1f}%", SKY),
                ],
                chart_type="grouped_bar",
                chart_data={
                    "labels": [month_ar(yoy_m), month_ar(prev_m), month_ar(latest_so_m)],
                    "series1": [so_yoy, so_prev, so_curr],
                    "series2": [c_yoy, c_prev, c_curr],
                    "name1": "الاستقطاعات (SO)",
                    "name2": "التبرعات النقدية (Cash)",
                    "ylabel": "دينار بحريني (BHD)",
                },
                footer_note_ar=so_lag_note,
            )
            text = (
                f"📊 *الملخص التنفيذي — {month_ar(latest_so_m)}*\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"🏦 الاستقطاعات المحصّلة: *{fmt_bhd(so_curr)}* ({so_curr_cnt:,} حركة • نسبة {rate:.1f}%)\n"
                f"🧾 التبرعات النقدية: *{fmt_bhd(c_curr)}* ({c_curr_cnt:,} سند)\n"
                f"💰 الإجمالي المجمّع: *{fmt_bhd(tot_curr)}*\n"
                f"📈 مقابل {month_ar(prev_m)}: *{fmt_pct_delta(tot_curr, tot_prev)}*\n"
                f"📅 مقابل {month_ar(yoy_m)}: *{fmt_pct_delta(tot_curr, tot_yoy)}*\n"
                f"ℹ️ _{so_lag_note}_"
            )
            return {"title": "الملخص التنفيذي لآخر شهر", "text": text, "slide": slide, "facts": facts}

        # -------------------- 2. EXEC: QUARTERLY YoY (Q1-Q4) --------------------
        if query_key == "exec_quarterly":
            so_q = await conn.fetch("""
                SELECT EXTRACT(YEAR FROM month_year)::int AS yr,
                       EXTRACT(QUARTER FROM month_year)::int AS qtr,
                       COALESCE(SUM(paid_sum), 0) AS amt
                FROM money_trans
                WHERE status_no = 1 AND EXTRACT(YEAR FROM month_year) IN ($1, $2)
                  AND month_year <= $3
                GROUP BY 1, 2
            """, prev_yr, latest_yr, latest_so_m)
            cash_q = await conn.fetch("""
                SELECT EXTRACT(YEAR FROM trans_date)::int AS yr,
                       EXTRACT(QUARTER FROM trans_date)::int AS qtr,
                       COALESCE(SUM(trans_val), 0) AS amt
                FROM vouch_mstr
                WHERE COALESCE(receipt_status, 1) <> 0
                  AND EXTRACT(YEAR FROM trans_date) IN ($1, $2)
                  AND trans_date < $3
                GROUP BY 1, 2
            """, prev_yr, latest_yr, next_month_start(latest_so_m))

            totals = {(y, q): 0.0 for y in (prev_yr, latest_yr) for q in (1, 2, 3, 4)}
            for r in so_q:
                totals[(r["yr"], r["qtr"])] += float(r["amt"])
            for r in cash_q:
                totals[(r["yr"], r["qtr"])] += float(r["amt"])

            s_prev = [totals[(prev_yr, q)] for q in (1, 2, 3, 4)]
            s_curr = [totals[(latest_yr, q)] for q in (1, 2, 3, 4)]
            ytd_prev = sum(s_prev[:3])  # Complete Q1-Q3 YoY comparison
            ytd_curr = sum(s_curr[:3])

            lines = []
            q_facts = []
            for idx, q in enumerate((1, 2, 3, 4)):
                p_v, c_v = s_prev[idx], s_curr[idx]
                delta = fmt_pct_delta(c_v, p_v)
                note = f" *(جزئي حتى {AR_MONTHS.get(latest_so_m.month, latest_so_m.month)})*" if q == 4 and latest_so_m.month < 12 else ""
                lines.append(f"• *Q{q}*: {latest_yr}: *{fmt_bhd(c_v)}* | {prev_yr}: {fmt_bhd(p_v)} ({delta}){note}")
                q_facts.append({"quarter": f"Q{q}", str(prev_yr): round(p_v, 1), str(latest_yr): round(c_v, 1), "change": delta})

            facts = {"comparison": f"{latest_yr} vs {prev_yr}", "q1_to_q3_yoy": fmt_pct_delta(ytd_curr, ytd_prev), "quarters": q_facts, "note": so_lag_note}
            slide = render_executive_slide(
                title_ar=f"المقارنة الربع سنوية المجمّعة ({latest_yr} مقابل {prev_yr})",
                subtitle_ar="إجمالي الاستقطاعات + التبرعات النقدية حسب الربع السنوي (Q1 – Q4)",
                kpis=[
                    (f"إجمالي Q1–Q3 ({latest_yr})", fmt_bhd(ytd_curr), GOLD_LIGHT),
                    (f"إجمالي Q1–Q3 ({prev_yr})", fmt_bhd(ytd_prev), SKY),
                    ("نمو Q1–Q3 سنوياً", fmt_pct_delta(ytd_curr, ytd_prev), EMERALD if ytd_curr >= ytd_prev else ROSE),
                    ("الربع الرابع Q4", f"{month_ar(latest_so_m)}", GOLD),
                ],
                chart_type="grouped_bar",
                chart_data={
                    "labels": ["Q1 (الربع 1)", "Q2 (الربع 2)", "Q3 (الربع 3)", "Q4 (جزئي)"],
                    "series1": s_prev,
                    "series2": s_curr,
                    "name1": str(prev_yr),
                    "name2": str(latest_yr),
                    "ylabel": "دينار بحريني (BHD)",
                },
                footer_note_ar=so_lag_note,
            )
            text = (
                f"📆 *الأداء الربع سنوي المجمّع ({latest_yr} مقابل {prev_yr})*\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                + "\n".join(lines)
                + f"\n\n📊 مقارنة الأرباع المكتملة (Q1–Q3): *{fmt_pct_delta(ytd_curr, ytd_prev)}*\n"
                + f"ℹ️ _{so_lag_note}_"
            )
            return {"title": "الأداء الربع سنوي المجمّع", "text": text, "slide": slide, "facts": facts}

        # -------------------- 3. EXEC: 5-YEAR PERFORMANCE --------------------
        if query_key == "exec_yearly_5y":
            yrs = list(range(latest_yr - 4, latest_yr + 1))
            so_y = await conn.fetch("""
                SELECT EXTRACT(YEAR FROM month_year)::int AS yr, COALESCE(SUM(paid_sum), 0) AS amt
                FROM money_trans WHERE status_no = 1 AND EXTRACT(YEAR FROM month_year) = ANY($1::int[]) AND month_year <= $2
                GROUP BY 1
            """, yrs, latest_so_m)
            cash_y = await conn.fetch("""
                SELECT EXTRACT(YEAR FROM trans_date)::int AS yr, COALESCE(SUM(trans_val), 0) AS amt
                FROM vouch_mstr WHERE COALESCE(receipt_status, 1) <> 0 AND EXTRACT(YEAR FROM trans_date) = ANY($1::int[]) AND trans_date < $2
                GROUP BY 1
            """, yrs, next_month_start(latest_so_m))

            so_map = {r["yr"]: float(r["amt"]) for r in so_y}
            c_map = {r["yr"]: float(r["amt"]) for r in cash_y}
            s1 = [so_map.get(y, 0.0) for y in yrs]
            s2 = [c_map.get(y, 0.0) for y in yrs]
            tots = [s1[i] + s2[i] for i in range(len(yrs))]
            best_yr = yrs[tots.index(max(tots))]

            lines = [f"• *{y}*: {fmt_bhd(tots[i])} (SO: {s1[i]:,.0f} + Cash: {s2[i]:,.0f})" for i, y in enumerate(yrs)]
            facts = {"years": [{"year": y, "so_bhd": round(s1[i], 1), "cash_bhd": round(s2[i], 1), "total_bhd": round(tots[i], 1)} for i, y in enumerate(yrs)], "best_year": best_yr}
            slide = render_executive_slide(
                title_ar=f"مقارنة الأداء السنوي — آخر 5 سنوات ({yrs[0]}–{yrs[-1]})",
                subtitle_ar="الاستقطاعات الشهرية مقابل التبرعات النقدية لكل سنة",
                kpis=[
                    (f"إجمالي {latest_yr} (حتى {AR_MONTHS.get(latest_so_m.month, latest_so_m.month)})", fmt_bhd(tots[-1]), GOLD_LIGHT),
                    (f"إجمالي {prev_yr} (كامل)", fmt_bhd(tots[-2]), SKY),
                    ("أعلى سنة في 5 سنوات", str(best_yr), EMERALD),
                    ("إجمالي 5 سنوات", fmt_bhd(sum(tots)), GOLD),
                ],
                chart_type="grouped_bar",
                chart_data={"labels": [str(y) for y in yrs], "series1": s1, "series2": s2, "name1": "الاستقطاعات (SO)", "name2": "التبرعات النقدية (Cash)", "ylabel": "دينار بحريني (BHD)"},
                footer_note_ar=so_lag_note,
            )
            text = "📈 *مقارنة الأداء السنوي (آخر 5 سنوات)*\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines) + f"\nℹ️ _{so_lag_note}_"
            return {"title": "مقارنة الأداء السنوي (5 سنوات)", "text": text, "slide": slide, "facts": facts}

        # -------------------- 4. EXEC: COMBINED OVERVIEW --------------------
        if query_key == "exec_combined":
            so_stats = await conn.fetchrow("""
                SELECT (SELECT COUNT(*) FROM donor_item WHERE status_no = 1) AS active_so,
                       (SELECT COALESCE(SUM(monthly_pay),0) FROM donor_item WHERE status_no = 1) AS monthly_base,
                       (SELECT COALESCE(SUM(paid_sum),0) FROM money_trans WHERE status_no = 1 AND month_year <= $1) AS total_so_paid
            """, latest_so_m)
            cash_stats = await conn.fetchrow("""
                SELECT (SELECT COUNT(*) FROM cash_donors) AS cash_donors,
                       (SELECT COUNT(*) FROM vouch_mstr WHERE COALESCE(receipt_status,1) <> 0) AS rv_cnt,
                       (SELECT COALESCE(SUM(trans_val),0) FROM vouch_mstr WHERE COALESCE(receipt_status,1) <> 0) AS total_cash
            """)
            so_paid = float(so_stats["total_so_paid"])
            cash_paid = float(cash_stats["total_cash"])
            grand = so_paid + cash_paid
            facts = {
                "active_so_count": int(so_stats["active_so"]),
                "monthly_so_base_bhd": round(float(so_stats["monthly_base"]), 1),
                "historical_so_bhd": round(so_paid, 1),
                "cash_donors_count": int(cash_stats["cash_donors"]),
                "historical_cash_bhd": round(cash_paid, 1),
                "grand_total_bhd": round(grand, 1),
            }
            slide = render_executive_slide(
                title_ar="اللوحة التنفيذية المجمّعة — جمعية اكتشف الإسلام",
                subtitle_ar="نظرة شاملة على أصول الاستقطاعات الشهرية والتبرعات النقدية",
                kpis=[
                    ("الإجمالي التاريخي المجمّع", f"{grand/1e6:.2f}M BHD", GOLD_LIGHT),
                    ("الاستقطاعات الفعالة", f"{int(so_stats['active_so']):,}", SKY),
                    ("قاعدة التحصيل الشهري", fmt_bhd(float(so_stats["monthly_base"])), EMERALD),
                    ("المتبرعون النقديون", f"{int(cash_stats['cash_donors']):,}", GOLD),
                ],
                chart_type="bar",
                chart_data={
                    "labels": ["الاستقطاعات (SO)", "التبرعات النقدية (Cash)"],
                    "values": [so_paid, cash_paid],
                    "colors": [SKY, GOLD],
                    "ylabel": "دينار بحريني (BHD)",
                },
                footer_note_ar=so_lag_note,
            )
            text = (
                f"🏆 *اللوحة التنفيذية المجمّعة*\n━━━━━━━━━━━━━━━━━━\n"
                f"🏦 الاستقطاعات الفعالة: *{int(so_stats['active_so']):,}* (قاعدة شهرية: *{fmt_bhd(float(so_stats['monthly_base']))}*)\n"
                f"💵 إجمالي الاستقطاعات التاريخي: *{fmt_bhd(so_paid)}*\n"
                f"🧾 المتبرعون النقديون: *{int(cash_stats['cash_donors']):,}* ({int(cash_stats['rv_cnt']):,} سند)\n"
                f"💵 إجمالي الكاش التاريخي: *{fmt_bhd(cash_paid)}*\n"
                f"💎 الإجمالي المجمّع: *{fmt_bhd(grand)}*"
            )
            return {"title": "اللوحة التنفيذية المجمّعة", "text": text, "slide": slide, "facts": facts}

        # -------------------- 5. SO: PERFORMANCE BY BANK --------------------
        if query_key == "so_by_bank":
            rows = await conn.fetch("""
                SELECT COALESCE(b.bank_e_desc, 'Bank ' || m.bank_cd) AS bank_name,
                       COUNT(*) AS total_cnt,
                       COUNT(*) FILTER (WHERE m.status_no = 1) AS paid_cnt,
                       COALESCE(SUM(m.paid_sum) FILTER (WHERE m.status_no = 1), 0) AS paid_bhd
                FROM money_trans m
                LEFT JOIN lkp_banks b ON b.bank_cd = m.bank_cd
                WHERE m.month_year = $1
                GROUP BY 1
                ORDER BY paid_bhd DESC
                LIMIT 8
            """, latest_so_m)
            labels = [r["bank_name"][:22] for r in rows]
            vals = [float(r["paid_bhd"]) for r in rows]
            tot_paid = sum(vals)
            tot_c = sum(int(r["total_cnt"]) for r in rows)
            paid_c = sum(int(r["paid_cnt"]) for r in rows)
            rate = (paid_c / tot_c * 100.0) if tot_c else 0.0

            lines = []
            bfacts = []
            for r in rows:
                r_rate = (int(r["paid_cnt"]) / int(r["total_cnt"]) * 100.0) if r["total_cnt"] else 0.0
                lines.append(f"• *{r['bank_name']}*: {fmt_bhd(float(r['paid_bhd']))} ({int(r['paid_cnt'])}/{int(r['total_cnt'])} • {r_rate:.0f}%)")
                bfacts.append({"bank": r["bank_name"], "paid_bhd": round(float(r["paid_bhd"]), 1), "paid_cnt": int(r["paid_cnt"]), "total_cnt": int(r["total_cnt"]), "rate_pct": round(r_rate, 1)})

            slide = render_executive_slide(
                title_ar=f"أداء تحصيل الاستقطاعات حسب البنك — {month_ar(latest_so_m)}",
                subtitle_ar="أعلى البنوك تحصيلاً ونسبة السداد الفعلية لآخر شهر مكتمل",
                kpis=[
                    ("إجمالي المحصّل (أعلى 8 بنوك)", fmt_bhd(tot_paid), GOLD_LIGHT),
                    ("الحركات المسددة", f"{paid_c:,} / {tot_c:,}", SKY),
                    ("نسبة التحصيل العامة", f"{rate:.1f}%", EMERALD),
                    ("الشهر المرجعي", month_ar(latest_so_m), GOLD),
                ],
                chart_type="barh",
                chart_data={"labels": labels, "values": vals, "colors": [SKY, EMERALD, GOLD, "#60a5fa", "#a78bfa", "#34d399", "#fbbf24", "#f472b6"]},
                footer_note_ar=so_lag_note,
            )
            text = f"🏦 *أداء الاستقطاعات حسب البنك ({month_ar(latest_so_m)})*\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines) + f"\nℹ️ _{so_lag_note}_"
            return {"title": "أداء الاستقطاعات حسب البنك", "text": text, "slide": slide, "facts": {"month": month_ar(latest_so_m), "banks": bfacts}}

        # -------------------- 6. SO: QUARTERLY YoY --------------------
        if query_key == "so_quarterly":
            rows = await conn.fetch("""
                SELECT EXTRACT(YEAR FROM month_year)::int AS yr,
                       EXTRACT(QUARTER FROM month_year)::int AS qtr,
                       COALESCE(SUM(paid_sum), 0) AS amt,
                       COUNT(*) AS cnt
                FROM money_trans
                WHERE status_no = 1 AND EXTRACT(YEAR FROM month_year) IN ($1, $2) AND month_year <= $3
                GROUP BY 1, 2
            """, prev_yr, latest_yr, latest_so_m)
            mp = {(r["yr"], r["qtr"]): float(r["amt"]) for r in rows}
            s_prev = [mp.get((prev_yr, q), 0.0) for q in (1, 2, 3, 4)]
            s_curr = [mp.get((latest_yr, q), 0.0) for q in (1, 2, 3, 4)]
            ytd_p, ytd_c = sum(s_prev[:3]), sum(s_curr[:3])

            lines = [f"• *Q{q}*: {latest_yr}: *{fmt_bhd(s_curr[q-1])}* | {prev_yr}: {fmt_bhd(s_prev[q-1])} ({fmt_pct_delta(s_curr[q-1], s_prev[q-1])})" for q in (1, 2, 3, 4)]
            q_labels = ["الربع الأول (Q1)", "الربع الثاني (Q2)", "الربع الثالث (Q3)", "الربع الرابع (Q4 - غير مكتمل)"]
            facts = {
                "المقارنة": f"استقطاعات {latest_yr} مقابل {prev_yr}",
                "تغير_الأرباع_المكتملة_Q1_Q3": fmt_pct_delta(ytd_c, ytd_p),
                "تفصيل_الأرباع": [
                    {"الربع": q_labels[i], f"عام_{prev_yr}_BHD": round(s_prev[i], 1), f"عام_{latest_yr}_BHD": round(s_curr[i], 1), "نسبة_التغير": fmt_pct_delta(s_curr[i], s_prev[i])}
                    for i in range(4)
                ],
            }
            slide = render_executive_slide(
                title_ar=f"الاستقطاعات الربع سنوية ({latest_yr} مقابل {prev_yr})",
                subtitle_ar="مقارنة تحصيل الاستقطاعات الشهرية لكل ربع سنوي (Q1 – Q4)",
                kpis=[
                    (f"استقطاعات Q1–Q3 ({latest_yr})", fmt_bhd(ytd_c), GOLD_LIGHT),
                    (f"استقطاعات Q1–Q3 ({prev_yr})", fmt_bhd(ytd_p), SKY),
                    ("نمو Q1–Q3", fmt_pct_delta(ytd_c, ytd_p), EMERALD if ytd_c >= ytd_p else ROSE),
                    ("آخر شهر مكتمل", month_ar(latest_so_m), GOLD),
                ],
                chart_type="grouped_bar",
                chart_data={"labels": ["Q1", "Q2", "Q3", "Q4 (جزئي)"], "series1": s_prev, "series2": s_curr, "name1": str(prev_yr), "name2": str(latest_yr), "ylabel": "دينار بحريني (BHD)"},
                footer_note_ar=so_lag_note,
            )
            text = f"📆 *الاستقطاعات الربع سنوية ({latest_yr} مقابل {prev_yr})*\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines) + f"\nℹ️ _{so_lag_note}_"
            return {"title": "الاستقطاعات الربع سنوية", "text": text, "slide": slide, "facts": facts}

        # -------------------- 7. SO: 12-MONTH TREND --------------------
        if query_key == "so_trend_12m":
            rows = await conn.fetch("""
                SELECT month_year, COALESCE(SUM(paid_sum), 0) AS amt, COUNT(*) AS cnt
                FROM money_trans
                WHERE status_no = 1 AND month_year <= $1
                GROUP BY month_year
                ORDER BY month_year DESC
                LIMIT 12
            """, latest_so_m)
            rows = list(reversed(rows))
            labels = [r["month_year"].strftime("%b %y") for r in rows]
            vals = [float(r["amt"]) for r in rows]
            avg_v = sum(vals) / len(vals) if vals else 0.0
            max_r = max(rows, key=lambda x: float(x["amt"])) if rows else None
            min_r = min(rows, key=lambda x: float(x["amt"])) if rows else None

            facts = {
                "months": [{"month": r["month_year"].strftime("%Y-%m"), "paid_bhd": round(float(r["amt"]), 1), "count": int(r["cnt"])} for r in rows],
                "avg_monthly_bhd": round(avg_v, 1),
                "best_month": max_r["month_year"].strftime("%Y-%m") if max_r else "",
                "lowest_month": min_r["month_year"].strftime("%Y-%m") if min_r else "",
            }
            slide = render_executive_slide(
                title_ar="منحنى تحصيل الاستقطاعات — آخر 12 شهراً مكتملة",
                subtitle_ar="تتبع النمو الشهري وكشف أي تراجع مبكر في التحصيل البنكي",
                kpis=[
                    ("المتوسط الشهري", fmt_bhd(avg_v), SKY),
                    ("أعلى شهر", f"{fmt_bhd(float(max_r['amt']))}" if max_r else "—", EMERALD),
                    ("أقل شهر", f"{fmt_bhd(float(min_r['amt']))}" if min_r else "—", ROSE),
                    ("إجمالي 12 شهراً", fmt_bhd(sum(vals)), GOLD_LIGHT),
                ],
                chart_type="line",
                chart_data={"labels": labels, "values": vals, "ylabel": "دينار بحريني (BHD)"},
                footer_note_ar=so_lag_note,
            )
            text = (
                f"📈 *منحنى تحصيل الاستقطاعات (آخر 12 شهراً)*\n━━━━━━━━━━━━━━━━━━\n"
                f"• المتوسط الشهري: *{fmt_bhd(avg_v)}*\n"
                f"• أعلى شهر: *{max_r['month_year'].strftime('%Y-%m')}* ({fmt_bhd(float(max_r['amt']))})\n"
                f"• أقل شهر: *{min_r['month_year'].strftime('%Y-%m')}* ({fmt_bhd(float(min_r['amt']))})\n"
                f"• إجمالي 12 شهراً: *{fmt_bhd(sum(vals))}*\n"
                f"ℹ️ _{so_lag_note}_"
            )
            return {"title": "منحنى الاستقطاعات (12 شهراً)", "text": text, "slide": slide, "facts": facts}

        # -------------------- 8. SO: RECONCILE STATUS --------------------
        if query_key == "so_reconcile_status":
            rows = await conn.fetch("""
                SELECT COALESCE(b.bank_e_desc, 'Bank ' || di.bank2_cd) AS bank_name,
                       COUNT(*) AS active_so,
                       (SELECT COUNT(*) FROM bank_statement_load l WHERE l.bank_cd = di.bank2_cd AND l.money_trans_month = $1) AS loaded_rows,
                       EXISTS(SELECT 1 FROM bankmonthly_stmntupd u WHERE u.bank_cd = di.bank2_cd AND u.month_year = $1) AS is_closed
                FROM donor_item di
                LEFT JOIN lkp_banks b ON b.bank_cd = di.bank2_cd
                WHERE di.status_no = 1
                GROUP BY di.bank2_cd, b.bank_e_desc
                ORDER BY active_so DESC
                LIMIT 8
            """, latest_so_m)
            labels = [r["bank_name"][:20] for r in rows]
            vals = [int(r["active_so"]) for r in rows]
            closed_cnt = sum(1 for r in rows if r["is_closed"])
            loaded_cnt = sum(1 for r in rows if int(r["loaded_rows"]) > 0)
            lines = [f"• *{r['bank_name']}*: {r['active_so']} فعال | {'🔒 مغلق' if r['is_closed'] else ('📂 محمّل' if r['loaded_rows']>0 else '⏳ بانتظار الكشف')}" for r in rows]

            slide = render_executive_slide(
                title_ar=f"موقف مطابقة كشوفات البنوك — {month_ar(latest_so_m)}",
                subtitle_ar="عدد الاستقطاعات الفعالة وحالة تحميل وإغلاق كشف كل بنك",
                kpis=[
                    ("البنوك النشطة (أعلى 8)", str(len(rows)), SKY),
                    ("كشوفات محمّلة", str(loaded_cnt), GOLD_LIGHT),
                    ("بنوك مغلقة رسمياً", str(closed_cnt), EMERALD),
                    ("الشهر المرجعي", month_ar(latest_so_m), GOLD),
                ],
                chart_type="barh",
                chart_data={"labels": labels, "values": vals, "colors": [EMERALD if r["is_closed"] else (GOLD if r["loaded_rows"] > 0 else SKY) for r in rows]},
                footer_note_ar=so_lag_note,
            )
            text = f"📋 *موقف مطابقة البنوك ({month_ar(latest_so_m)})*\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines) + f"\nℹ️ _{so_lag_note}_"
            return {"title": "موقف مطابقة البنوك", "text": text, "slide": slide, "facts": {"month": month_ar(latest_so_m), "banks": [dict(r) for r in rows]}}

        # -------------------- 9. RISK: DELAYED SO TIERS --------------------
        if query_key == "risk_so_tiers":
            r = await conn.fetchrow("""
                WITH u AS (
                    SELECT m.so_id, COUNT(*) AS unpaid_m, SUM(m.paid_sum) AS missed_bhd
                    FROM money_trans m
                    JOIN donor_item di ON di.so_id = m.so_id AND di.status_no = 1
                    WHERE m.status_no = 2 AND m.month_year BETWEEN ($1::date - INTERVAL '11 months') AND $1::date
                    GROUP BY m.so_id
                )
                SELECT COUNT(*) FILTER (WHERE unpaid_m >= 6) AS crit_cnt,
                       COALESCE(SUM(missed_bhd) FILTER (WHERE unpaid_m >= 6), 0) AS crit_bhd,
                       COUNT(*) FILTER (WHERE unpaid_m BETWEEN 3 AND 5) AS high_cnt,
                       COALESCE(SUM(missed_bhd) FILTER (WHERE unpaid_m BETWEEN 3 AND 5), 0) AS high_bhd,
                       COUNT(*) FILTER (WHERE unpaid_m BETWEEN 1 AND 2) AS med_cnt,
                       COALESCE(SUM(missed_bhd) FILTER (WHERE unpaid_m BETWEEN 1 AND 2), 0) AS med_bhd
                FROM u
            """, latest_so_m)
            crit_c, high_c, med_c = int(r["crit_cnt"]), int(r["high_cnt"]), int(r["med_cnt"])
            crit_b, high_b, med_b = float(r["crit_bhd"]), float(r["high_bhd"]), float(r["med_bhd"])
            tot_b = crit_b + high_b + med_b
            show_money = role in ("ADMIN", "BOARD", "DIRECTOR")

            if show_money:
                kpis = [
                    ("حرج (6+ أشهر)", f"{crit_c} ({crit_b:,.0f} BHD)", ROSE),
                    ("عالي (3–5 أشهر)", f"{high_c} ({high_b:,.0f} BHD)", GOLD),
                    ("متوسط (1–2 شهر)", f"{med_c} ({med_b:,.0f} BHD)", SKY),
                    ("إجمالي غير المحصّل (12م)", fmt_bhd(tot_b), GOLD_LIGHT),
                ]
                chart_vals = [crit_b, high_b, med_b]
                ylabel = "دينار بحريني (BHD)"
                text = (
                    f"🔥 *توزيع الاستقطاعات المتأخرة حسب الخطورة (آخر 12 شهراً)*\n━━━━━━━━━━━━━━━━━━\n"
                    f"🔴 *حرج (6+ أشهر)*: {crit_c:,} استقطاع — *{fmt_bhd(crit_b)}*\n"
                    f"🟠 *عالي (3–5 أشهر)*: {high_c:,} استقطاع — *{fmt_bhd(high_b)}*\n"
                    f"🟡 *متوسط (1–2 شهر)*: {med_c:,} استقطاع — *{fmt_bhd(med_b)}*\n"
                    f"⚠️ إجمالي القيمة المعرضة للخطر: *{fmt_bhd(tot_b)}*\n"
                    f"ℹ️ _{so_lag_note}_"
                )
            else:
                # Privacy-safe view for HASAN (counts & percentages only)
                tot_c = crit_c + high_c + med_c
                kpis = [
                    ("حرج (6+ أشهر)", f"{crit_c:,}", ROSE),
                    ("عالي (3–5 أشهر)", f"{high_c:,}", GOLD),
                    ("متوسط (1–2 شهر)", f"{med_c:,}", SKY),
                    ("إجمالي الحالات", f"{tot_c:,}", GOLD_LIGHT),
                ]
                chart_vals = [crit_c, high_c, med_c]
                ylabel = "عدد الاستقطاعات"
                text = (
                    f"🔥 *توزيع حالات التأخر للمتابعة (آخر 12 شهراً)*\n━━━━━━━━━━━━━━━━━━\n"
                    f"🔴 *حرج (6+ أشهر)*: *{crit_c:,}* استقطاع\n"
                    f"🟠 *عالي (3–5 أشهر)*: *{high_c:,}* استقطاع\n"
                    f"🟡 *متوسط (1–2 شهر)*: *{med_c:,}* استقطاع\n"
                    f"ℹ️ _{so_lag_note}_"
                )

            facts = {"critical_count": crit_c, "high_count": high_c, "medium_count": med_c, "total_missed_12m_bhd": round(tot_b, 1) if show_money else "HIDDEN_FOR_ROLE"}
            slide = render_executive_slide(
                title_ar="تحليل مخاطر الاستقطاعات المتأخرة (آخر 12 شهراً)",
                subtitle_ar="تصنيف الاستقطاعات الفعالة غير المسددة لتحديد أولويات الاسترداد",
                kpis=kpis,
                chart_type="bar",
                chart_data={"labels": ["حرج (6+ أشهر)", "عالي (3–5 أشهر)", "متوسط (1–2 شهر)"], "values": chart_vals, "colors": [ROSE, GOLD, SKY], "ylabel": ylabel},
                footer_note_ar=so_lag_note,
            )
            return {"title": "مخاطر الاستقطاعات المتأخرة", "text": text, "slide": slide, "facts": facts}

        # -------------------- 10. RISK: TOP 10 PRIORITY QUEUE --------------------
        if query_key == "risk_top10":
            rows = await conn.fetch("""
                SELECT di.so_id, di.donor_no,
                       COALESCE(NULLIF(TRIM(dm.donor_ename), ''), dm.donor_name) AS dname,
                       di.monthly_pay, COUNT(*) AS unpaid_m, SUM(m.paid_sum) AS missed_bhd
                FROM money_trans m
                JOIN donor_item di ON di.so_id = m.so_id AND di.status_no = 1
                JOIN donor_master dm ON dm.donor_no = di.donor_no
                WHERE m.status_no = 2 AND m.month_year BETWEEN ($1::date - INTERVAL '11 months') AND $1::date
                GROUP BY di.so_id, di.donor_no, dname, di.monthly_pay
                ORDER BY missed_bhd DESC, unpaid_m DESC
                LIMIT 10
            """, latest_so_m)
            labels = [f"#{r['donor_no']} {r['dname'][:16]}" for r in rows]
            vals = [float(r["missed_bhd"]) for r in rows]
            lines = [f"{i+1}. *#{r['donor_no']}* {r['dname'][:24]} — {r['unpaid_m']} شهر ({fmt_bhd(float(r['missed_bhd']))})" for i, r in enumerate(rows)]
            slide = render_executive_slide(
                title_ar="أعلى 10 أولويات متابعة للاستقطاعات المتأخرة",
                subtitle_ar="مرتّبة تلقائياً حسب أعلى أثر مالي خلال آخر 12 شهراً",
                kpis=[
                    ("إجمالي أعلى 10 حالات", fmt_bhd(sum(vals)), ROSE),
                    ("أعلى حالة فردية", fmt_bhd(vals[0] if vals else 0), GOLD_LIGHT),
                    ("متوسط أشهر التأخر", f"{sum(int(r['unpaid_m']) for r in rows)/max(1,len(rows)):.1f} شهر", SKY),
                    ("عدد الحالات", str(len(rows)), EMERALD),
                ],
                chart_type="barh",
                chart_data={"labels": labels, "values": vals, "colors": [ROSE]*3 + [GOLD]*4 + [SKY]*3},
                footer_note_ar=so_lag_note,
            )
            text = "📞 *أعلى 10 أولويات متابعة اليوم*\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines)
            return {"title": "أعلى 10 أولويات متابعة", "text": text, "slide": slide, "facts": {"top10_total_bhd": round(sum(vals), 1), "count": len(rows)}}

        # -------------------- 11. RISK: FOLLOW-UP ACTIVITY --------------------
        if query_key == "risk_followup_activity":
            s = await conn.fetchrow("""
                SELECT (SELECT COUNT(*) FROM donor_followup WHERE call_date >= CURRENT_DATE - INTERVAL '30 days') AS df_30d,
                       (SELECT COUNT(*) FROM donor_item_followup WHERE call_date >= CURRENT_DATE - INTERVAL '30 days') AS dif_30d,
                       (SELECT COUNT(*) FROM donor_followup WHERE next_followup_date >= CURRENT_DATE) AS due_df,
                       (SELECT COUNT(*) FROM donor_item_followup WHERE next_followup_date >= CURRENT_DATE) AS due_dif,
                       (SELECT COUNT(*) FROM cash_donor_followup WHERE call_date >= CURRENT_DATE - INTERVAL '30 days') AS cf_30d,
                       (SELECT COUNT(*) FROM cash_donor_followup WHERE next_followup_date >= CURRENT_DATE) AS due_cf
            """)
            vals = [int(s["df_30d"]), int(s["dif_30d"]), int(s["cf_30d"]), int(s["due_df"]) + int(s["due_dif"]) + int(s["due_cf"])]
            slide = render_executive_slide(
                title_ar="نشاط فريق المتابعة ومواعيد التذكير القادمة",
                subtitle_ar="إحصائية المتابعات المسجلة خلال آخر 30 يوماً والمواعيد المجدولة",
                kpis=[
                    ("متابعات متبرعي SO (30ي)", str(vals[0]), SKY),
                    ("متابعات استقطاعات (30ي)", str(vals[1]), EMERALD),
                    ("متابعات الكاش (30ي)", str(vals[2]), GOLD),
                    ("مواعيد متابعة قادمة", str(vals[3]), GOLD_LIGHT),
                ],
                chart_type="bar",
                chart_data={"labels": ["متبرعو SO", "استقطاعات SO", "متبرعو الكاش", "مواعيد قادمة"], "values": vals, "colors": [SKY, EMERALD, GOLD, GOLD_LIGHT], "ylabel": "عدد السجلات"},
                footer_note_ar="سجل المتابعة الفعلي من قاعدة بيانات الجمعية",
            )
            text = (
                f"📅 *نشاط المتابعة (آخر 30 يوماً)*\n━━━━━━━━━━━━━━━━━━\n"
                f"• متابعات ملفات المتبرعين (SO): *{vals[0]}*\n"
                f"• متابعات الاستقطاعات المتأخرة: *{vals[1]}*\n"
                f"• متابعات المتبرعين النقديين: *{vals[2]}*\n"
                f"• مواعيد متابعة مجدولة قادمة: *{vals[3]}*"
            )
            return {"title": "نشاط المتابعة والمواعيد", "text": text, "slide": slide, "facts": {"so_donor_30d": vals[0], "so_item_30d": vals[1], "cash_30d": vals[2], "upcoming_due": vals[3]}}

        # -------------------- 12. CASH: RISK MAP --------------------
        if query_key == "cash_risk_map":
            r = await conn.fetchrow("""
                WITH ds AS (
                    SELECT donor_code, SUM(COALESCE(trans_val,0)) AS tot_bhd,
                           (CURRENT_DATE - MAX(trans_date)::date) / 30.4375 AS m_since
                    FROM vouch_mstr
                    WHERE COALESCE(receipt_status, 1) <> 0 AND donor_code IS NOT NULL
                    GROUP BY donor_code
                )
                SELECT COUNT(*) FILTER (WHERE m_since <= 12) AS c1,
                       COALESCE(SUM(tot_bhd) FILTER (WHERE m_since <= 12), 0) AS b1,
                       COUNT(*) FILTER (WHERE m_since > 12 AND m_since <= 24) AS c2,
                       COALESCE(SUM(tot_bhd) FILTER (WHERE m_since > 12 AND m_since <= 24), 0) AS b2,
                       COUNT(*) FILTER (WHERE m_since > 24) AS c3,
                       COALESCE(SUM(tot_bhd) FILTER (WHERE m_since > 24), 0) AS b3
                FROM ds
            """)
            c1, c2, c3 = int(r["c1"]), int(r["c2"]), int(r["c3"])
            b1, b2, b3 = float(r["b1"]), float(r["b2"]), float(r["b3"])
            facts = {"active_12m": {"count": c1, "bhd": round(b1, 1)}, "priority_13_24m": {"count": c2, "bhd": round(b2, 1)}, "lapsed_24m_plus": {"count": c3, "bhd": round(b3, 1)}}
            slide = render_executive_slide(
                title_ar="خريطة مخاطر المتبرعين النقديين (استعادة كبار المتبرعين)",
                subtitle_ar="تصنيف المتبرعين حسب حداثة آخر تبرع وقيمتهم التاريخية",
                kpis=[
                    ("نشط (≤ 12 شهراً)", f"{c1:,} متبرع", EMERALD),
                    ("أولوية إنقاذ (13–24م)", f"{c2:,} ({b2/1000:.0f}K)", GOLD_LIGHT),
                    ("منقطع (> 24 شهراً)", f"{c3:,} متبرع", ROSE),
                    ("إجمالي المصنّفين", f"{c1+c2+c3:,}", SKY),
                ],
                chart_type="bar",
                chart_data={"labels": ["نشط (≤12م)", "أولوية إنقاذ (13–24م)", "منقطع (>24م)"], "values": [b1, b2, b3], "colors": [EMERALD, GOLD, ROSE], "ylabel": "القيمة التاريخية (BHD)"},
                footer_note_ar="تشمل سندات القبض السارية فقط (بعد استبعاد الملغاة)",
            )
            text = (
                f"💎 *خريطة مخاطر المتبرعين النقديين*\n━━━━━━━━━━━━━━━━━━\n"
                f"🟢 *نشط (≤ 12 شهراً)*: {c1:,} متبرع ({fmt_bhd(b1)})\n"
                f"🟠 *أولوية إنقاذ قصوى (13–24 شهراً)*: *{c2:,} متبرع* — قيمة تاريخية *{fmt_bhd(b2)}*\n"
                f"🔴 *منقطع (> 24 شهراً)*: {c3:,} متبرع ({fmt_bhd(b3)})"
            )
            return {"title": "خريطة مخاطر المتبرعين النقديين", "text": text, "slide": slide, "facts": facts}

        # -------------------- 13. CASH: QUARTERLY YoY --------------------
        if query_key == "cash_quarterly":
            rows = await conn.fetch("""
                SELECT EXTRACT(YEAR FROM trans_date)::int AS yr,
                       EXTRACT(QUARTER FROM trans_date)::int AS qtr,
                       COALESCE(SUM(trans_val), 0) AS amt, COUNT(*) AS cnt
                FROM vouch_mstr
                WHERE COALESCE(receipt_status, 1) <> 0
                  AND EXTRACT(YEAR FROM trans_date) IN ($1, $2)
                GROUP BY 1, 2
            """, prev_yr, latest_yr)
            mp = {(r["yr"], r["qtr"]): float(r["amt"]) for r in rows}
            s_prev = [mp.get((prev_yr, q), 0.0) for q in (1, 2, 3, 4)]
            s_curr = [mp.get((latest_yr, q), 0.0) for q in (1, 2, 3, 4)]
            ytd_p, ytd_c = sum(s_prev[:3]), sum(s_curr[:3])
            lines = [f"• *Q{q}*: {latest_yr}: *{fmt_bhd(s_curr[q-1])}* | {prev_yr}: {fmt_bhd(s_prev[q-1])} ({fmt_pct_delta(s_curr[q-1], s_prev[q-1])})" for q in (1, 2, 3, 4)]
            slide = render_executive_slide(
                title_ar=f"التبرعات النقدية الربع سنوية ({latest_yr} مقابل {prev_yr})",
                subtitle_ar="مقارنة سندات القبض النقدية لكل ربع سنوي (Q1 – Q4)",
                kpis=[
                    (f"نقدي Q1–Q3 ({latest_yr})", fmt_bhd(ytd_c), GOLD_LIGHT),
                    (f"نقدي Q1–Q3 ({prev_yr})", fmt_bhd(ytd_p), SKY),
                    ("نمو Q1–Q3", fmt_pct_delta(ytd_c, ytd_p), EMERALD if ytd_c >= ytd_p else ROSE),
                    (f"إجمالي {latest_yr}", fmt_bhd(sum(s_curr)), GOLD),
                ],
                chart_type="grouped_bar",
                chart_data={"labels": ["Q1", "Q2", "Q3", "Q4"], "series1": s_prev, "series2": s_curr, "name1": str(prev_yr), "name2": str(latest_yr), "ylabel": "دينار بحريني (BHD)"},
                footer_note_ar="بيانات سندات القبض السارية من قاعدة بيانات الجمعية",
            )
            text = f"📆 *التبرعات النقدية الربع سنوية ({latest_yr} مقابل {prev_yr})*\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines)
            q_labels = ["الربع الأول (Q1)", "الربع الثاني (Q2)", "الربع الثالث (Q3)", "الربع الرابع (Q4)"]
            facts = {
                "المقارنة": f"التبرعات النقدية {latest_yr} مقابل {prev_yr}",
                "إجمالي_Q1_Q3_العام_السابق_BHD": round(ytd_p, 1),
                "إجمالي_Q1_Q3_العام_الحالي_BHD": round(ytd_c, 1),
                "نسبة_التغير_الإجمالية_Q1_Q3": fmt_pct_delta(ytd_c, ytd_p),
                "تفصيل_الأرباع": [
                    {"الربع": q_labels[i], f"عام_{prev_yr}_BHD": round(s_prev[i], 1), f"عام_{latest_yr}_BHD": round(s_curr[i], 1), "نسبة_التغير": fmt_pct_delta(s_curr[i], s_prev[i])}
                    for i in range(4)
                ],
            }
            return {"title": "التبرعات النقدية الربع سنوية", "text": text, "slide": slide, "facts": facts}

        # -------------------- 14. CASH: BY CHARITY BAND --------------------
        if query_key == "cash_by_band":
            rows = await conn.fetch("""
                SELECT COALESCE(bd.band_det_desc, 'بند #' || v.band_det_cd) AS band_name,
                       COUNT(*) AS cnt, COALESCE(SUM(v.trans_val), 0) AS amt
                FROM vouch_mstr v
                LEFT JOIN lkp_band_details bd ON bd.band_det_cd = v.band_det_cd
                WHERE COALESCE(v.receipt_status, 1) <> 0
                  AND EXTRACT(YEAR FROM v.trans_date) = $1
                GROUP BY 1
                ORDER BY amt DESC
                LIMIT 7
            """, latest_yr)
            labels = [r["band_name"][:22] for r in rows]
            vals = [float(r["amt"]) for r in rows]
            lines = [f"• *{r['band_name']}*: {fmt_bhd(float(r['amt']))} ({r['cnt']} سند)" for r in rows]
            slide = render_executive_slide(
                title_ar=f"توزيع التبرعات النقدية حسب البند الخيري ({latest_yr})",
                subtitle_ar="أعلى 7 بنود خيرية استقطاباً للتبرعات النقدية خلال العام",
                kpis=[
                    ("إجمالي أعلى 7 بنود", fmt_bhd(sum(vals)), GOLD_LIGHT),
                    ("عدد السندات", f"{sum(int(r['cnt']) for r in rows):,}", SKY),
                    ("البند الأول", labels[0] if labels else "—", EMERALD),
                    ("السنة", str(latest_yr), GOLD),
                ],
                chart_type="barh",
                chart_data={"labels": labels, "values": vals, "colors": [GOLD, SKY, EMERALD, "#a78bfa", "#fb7185", "#fbbf24", "#34d399"]},
                footer_note_ar=f"سندات القبض السارية لعام {latest_yr}",
            )
            text = f"🏷️ *أعلى البنود الخيرية النقدية ({latest_yr})*\n━━━━━━━━━━━━━━━━━━\n" + "\n".join(lines)
            return {"title": "التبرعات النقدية حسب البند الخيري", "text": text, "slide": slide, "facts": {"year": latest_yr, "bands": [{"band": r["band_name"], "bhd": round(float(r["amt"]), 1), "count": int(r["cnt"])} for r in rows]}}

    raise ValueError(f"Unknown query_key: {query_key}")

# ==============================================================================
# 4. TELEGRAM MENUS & BOT LOOP (LONG POLLING)
# ==============================================================================
def build_main_menu(role: str) -> dict:
    allowed = ROLE_SECTIONS.get(role, [])
    rows = []
    if "exec" in allowed:
        rows.append([{"text": "📊 الملخص التنفيذي والمقارنات الربع سنوية", "callback_data": "menu:exec"}])
    if "so" in allowed:
        rows.append([{"text": "🏦 الاستقطاعات الشهرية والبنوك", "callback_data": "menu:so"}])
    if "risk" in allowed:
        rows.append([{"text": "⚠️ المخاطر والمتأخرين والاسترداد", "callback_data": "menu:risk"}])
    if "cash" in allowed:
        rows.append([{"text": "🧾 التبرعات النقدية وكبار المتبرعين", "callback_data": "menu:cash"}])
    return {"inline_keyboard": rows}

def build_submenu(section: str) -> tuple[str, dict]:
    back = [{"text": "🔙 الرجوع للقائمة الرئيسية", "callback_data": "menu:home"}]
    if section == "exec":
        return "📊 *الملخص التنفيذي والمقارنات — اختر التقرير:*", {"inline_keyboard": [
            [{"text": "📅 ملخص آخر شهر مكتمل (مقابل السابق والماضي)", "callback_data": "run:exec_latest_month"}],
            [{"text": "📆 الأداء الربع سنوي المجمّع (Q1–Q4 مقارنة بالماضي)", "callback_data": "run:exec_quarterly"}],
            [{"text": "📈 مقارنة الأداء السنوي (آخر 5 سنوات)", "callback_data": "run:exec_yearly_5y"}],
            [{"text": "🏆 اللوحة التنفيذية المجمّعة (استقطاعات + كاش)", "callback_data": "run:exec_combined"}],
            back,
        ]}
    if section == "so":
        return "🏦 *الاستقطاعات الشهرية والبنوك — اختر التقرير:*", {"inline_keyboard": [
            [{"text": "🏦 أداء التحصيل حسب البنك", "callback_data": "run:so_by_bank"}],
            [{"text": "📆 الاستقطاعات الربع سنوية (Q1–Q4 مقارنة بالماضي)", "callback_data": "run:so_quarterly"}],
            [{"text": "📈 منحنى تحصيل الاستقطاعات (آخر 12 شهراً)", "callback_data": "run:so_trend_12m"}],
            [{"text": "📋 موقف مطابقة البنوك لآخر شهر", "callback_data": "run:so_reconcile_status"}],
            back,
        ]}
    if section == "risk":
        return "⚠️ *المخاطر والمتأخرين والاسترداد — اختر التقرير:*", {"inline_keyboard": [
            [{"text": "🔥 توزيع الاستقطاعات المتأخرة حسب الخطورة", "callback_data": "run:risk_so_tiers"}],
            [{"text": "📞 أعلى 10 أولويات متابعة اليوم", "callback_data": "run:risk_top10"}],
            [{"text": "📅 نشاط فريق المتابعة ومواعيد التذكير", "callback_data": "run:risk_followup_activity"}],
            back,
        ]}
    if section == "cash":
        return "🧾 *التبرعات النقدية وكبار المتبرعين — اختر التقرير:*", {"inline_keyboard": [
            [{"text": "💎 خريطة مخاطر المتبرعين النقديين (≤12م / 13–24م / >24م)", "callback_data": "run:cash_risk_map"}],
            [{"text": "📆 التبرعات النقدية الربع سنوية (Q1–Q4 مقارنة بالماضي)", "callback_data": "run:cash_quarterly"}],
            [{"text": "🏷️ التوزيع حسب البند الخيري", "callback_data": "run:cash_by_band"}],
            back,
        ]}
    return "اختر من القائمة:", {"inline_keyboard": [back]}

async def tg_call(client: httpx.AsyncClient, method: str, payload: dict = None, files: dict = None):
    if files:
        r = await client.post(f"{TG_API}/{method}", data=payload or {}, files=files, timeout=30.0)
    else:
        r = await client.post(f"{TG_API}/{method}", json=payload or {}, timeout=35.0)
    res = r.json()
    if not res.get("ok"):
        logger.warning("Telegram %s error: %s", method, res)
        # Auto-fallback: if parse_mode entity error occurs, retry cleanly as plain text
        if not files and payload and "parse_mode" in payload and "can't parse entities" in str(res.get("description", "")):
            clean_payload = {k: v for k, v in payload.items() if k != "parse_mode"}
            r2 = await client.post(f"{TG_API}/{method}", json=clean_payload, timeout=35.0)
            res = r2.json()
    return res

async def get_tg_user(pool: asyncpg.Pool, chat_id: int) -> Optional[dict]:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT chat_id, display_name, role_code, COALESCE(active_role, role_code) AS eff_role, is_active FROM sys_telegram_users WHERE chat_id = $1",
            chat_id,
        )
        if row and row["is_active"]:
            await conn.execute("UPDATE sys_telegram_users SET last_seen_at = CURRENT_TIMESTAMP WHERE chat_id = $1", chat_id)
            return dict(row)
        if chat_id in ADMIN_CHAT_IDS:
            return {"chat_id": chat_id, "display_name": "Admin", "role_code": "ADMIN", "eff_role": "ADMIN", "is_active": True}
    return None

async def handle_update(pool: asyncpg.Pool, client: httpx.AsyncClient, upd: dict):
    # 1. Text Commands (/start, /role, /authorize)
    if "message" in upd and "text" in upd["message"]:
        msg = upd["message"]
        chat_id = int(msg["chat"]["id"])
        text_in = (msg.get("text") or "").strip()
        user_rec = await get_tg_user(pool, chat_id)

        if not user_rec:
            # Built-in easy Chat ID discovery + instant Admin 1-click approval alert!
            u_obj = msg.get("from", {})
            first_nm = (u_obj.get("first_name", "") + " " + u_obj.get("last_name", "")).strip() or "مستخدم جديد"
            uname = u_obj.get("username") or ""
            await tg_call(client, "sendMessage", {
                "chat_id": chat_id,
                "parse_mode": "Markdown",
                "text": (
                    f"🔒 *أهلاً بك يا {first_nm}* في المساعد التنفيذي لجمعية اكتشف الإسلام.\n\n"
                    f"حسابك غير مفعّل بعد على قائمة المصرح لهم.\n"
                    f"📌 *رقم المعرّف الخاص بك (Chat ID):*\n`{chat_id}`\n\n"
                    f"✅ تم إرسال إشعار تلقائي لمدير النظام لتفعيل صلاحيتك، وسنبلغك فور التفعيل."
                ),
            })
            # Notify all active Admins with 1-click role approval buttons
            async with pool.acquire() as conn:
                adm_rows = await conn.fetch("SELECT chat_id FROM sys_telegram_users WHERE role_code = 'ADMIN' AND is_active = TRUE")
            admin_targets = {int(r["chat_id"]) for r in adm_rows} | ADMIN_CHAT_IDS
            safe_nm = first_nm.replace(":", " ").replace("|", " ")[:30]
            approve_kb = {"inline_keyboard": [
                [{"text": "🏛️ تفعيل: مجلس إدارة (BOARD)", "callback_data": f"appr:{chat_id}:BOARD:{safe_nm}"}],
                [{"text": "👔 تفعيل: المدير العام (DIRECTOR)", "callback_data": f"appr:{chat_id}:DIRECTOR:{safe_nm}"}],
                [{"text": "🏦 تفعيل: استقطاعات (TAREK)", "callback_data": f"appr:{chat_id}:TAREK:{safe_nm}"}, {"text": "📞 متابعة (HASAN)", "callback_data": f"appr:{chat_id}:HASAN:{safe_nm}"}],
                [{"text": "🧾 تفعيل: نقدي (CASH)", "callback_data": f"appr:{chat_id}:CASH:{safe_nm}"}, {"text": "❌ تجاهل", "callback_data": f"deny:{chat_id}"}],
            ]}
            for adm_id in admin_targets:
                if adm_id == chat_id:
                    continue
                e_nm = html.escape(first_nm)
                e_un = f" (@{html.escape(uname)})" if uname else ""
                await tg_call(client, "sendMessage", {
                    "chat_id": adm_id,
                    "parse_mode": "HTML",
                    "text": (
                        f"🔔 <b>طلب دخول جديد للبوت التنفيذي</b>\n"
                        f"👤 الاسم: <b>{e_nm}</b>{e_un}\n"
                        f"🆔 المعرّف (<code>Chat ID</code>): <code>{chat_id}</code>\n\n"
                        f"اضغط على الصلاحية المناسبة لتفعيله فوراً:"
                    ),
                    "reply_markup": approve_kb,
                })
            return

        role = user_rec["eff_role"]

        # Admin-only /usage command for live Gemini token & quota monitoring
        if (text_in.startswith("/usage") or text_in.lower() == "usage") and user_rec["role_code"] == "ADMIN":
            async with pool.acquire() as conn:
                today_s = await conn.fetchrow("""
                    SELECT COUNT(*) AS total_reqs,
                           COUNT(*) FILTER (WHERE ai_status LIKE 'OK:%') AS api_calls,
                           COUNT(*) FILTER (WHERE ai_status LIKE 'CACHE:%') AS cache_hits,
                           COUNT(*) FILTER (WHERE ai_status LIKE 'HTTP_429%') AS rate_limited,
                           COALESCE(SUM(prompt_tokens), 0) AS p_tok,
                           COALESCE(SUM(output_tokens), 0) AS o_tok,
                           COALESCE(SUM(thinking_tokens), 0) AS th_tok,
                           COALESCE(SUM(total_tokens), 0) AS t_tok
                    FROM sys_ai_audit_log
                    WHERE (created_at AT TIME ZONE 'Asia/Bahrain')::date = (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Bahrain')::date
                """)
                month_s = await conn.fetchrow("""
                    SELECT COUNT(*) AS total_reqs,
                           COUNT(*) FILTER (WHERE ai_status LIKE 'OK:%') AS api_calls,
                           COUNT(*) FILTER (WHERE ai_status LIKE 'CACHE:%') AS cache_hits,
                           COALESCE(SUM(total_tokens), 0) AS t_tok
                    FROM sys_ai_audit_log
                    WHERE DATE_TRUNC('month', created_at AT TIME ZONE 'Asia/Bahrain') = DATE_TRUNC('month', CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Bahrain')
                """)
                recent = await conn.fetch("""
                    SELECT display_name, query_key, ai_status, total_tokens,
                           TO_CHAR(created_at AT TIME ZONE 'Asia/Bahrain', 'HH24:MI') AS tm
                    FROM sys_ai_audit_log
                    ORDER BY log_id DESC LIMIT 5
                """)
            t_req = int(today_s["total_reqs"])
            t_api = int(today_s["api_calls"])
            t_cache = int(today_s["cache_hits"])
            cache_pct = (t_cache / t_req * 100.0) if t_req else 0.0
            m_tok = int(month_s["t_tok"])
            est_cost_usd = (m_tok / 1_000_000.0) * 0.40  # rough Flash blended estimate if paid
            rec_lines = [
                f"• <code>{r['tm']}</code> {html.escape(r['display_name'] or '')} — <code>{r['query_key']}</code> ({'⚡كاش 0' if str(r['ai_status']).startswith('CACHE:') else str(r['total_tokens']) + ' tok'})"
                for r in recent
            ]
            msg_html = (
                f"📊 <b>متابعة استهلاك وكيل الذكاء الاصطناعي (Gemini)</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"📅 <b>اليوم (بتوقيت البحرين):</b>\n"
                f"• إجمالي التقارير: <b>{t_req}</b> (نداء API: <b>{t_api}</b> | من الكاش: <b>{t_cache}</b> — توفير {cache_pct:.0f}%)\n"
                f"• التوكنز المستهلكة: <b>{int(today_s['t_tok']):,}</b>\n"
                f"  (إدخال: {int(today_s['p_tok']):,} | إخراج: {int(today_s['o_tok']):,} | تفكير: {int(today_s['th_tok']):,})\n"
                + (f"⚠️ تحذير حد مجاني (429): <b>{int(today_s['rate_limited'])}</b>\n" if int(today_s["rate_limited"]) > 0 else "✅ الحالة: <b>سليمة ومستقرة</b>\n")
                + f"\n🗓️ <b>الشهر الحالي:</b>\n"
                f"• إجمالي التقارير: <b>{int(month_s['total_reqs'])}</b> (API: {int(month_s['api_calls'])} | كاش: {int(month_s['cache_hits'])})\n"
                f"• إجمالي التوكنز: <b>{m_tok:,}</b> (ما يعادل ~<code>${est_cost_usd:.4f}</code>)\n\n"
                f"🕒 <b>آخر 5 استعلامات:</b>\n" + ("\n".join(rec_lines) if rec_lines else "لا توجد سجلات")
            )
            await tg_call(client, "sendMessage", {
                "chat_id": chat_id,
                "parse_mode": "HTML",
                "text": msg_html,
                "reply_markup": {"inline_keyboard": [[{"text": "🏠 القائمة الرئيسية", "callback_data": "newmenu:home"}]]},
            })
            return

        # Admin-only /users command to view & manage authorized Telegram users
        if (text_in.startswith("/users") or text_in.lower() == "users") and user_rec["role_code"] == "ADMIN":
            async with pool.acquire() as conn:
                urows = await conn.fetch("SELECT chat_id, display_name, role_code, is_active FROM sys_telegram_users ORDER BY created_at ASC")
            if not urows:
                await tg_call(client, "sendMessage", {"chat_id": chat_id, "text": "لا يوجد مستخدمون مسجّلون بعد."})
                return
            lines = [f"• <b>{r['display_name']}</b> (<code>{r['chat_id']}</code>) — <code>{r['role_code']}</code> {'✅' if r['is_active'] else '🚫'}" for r in urows]
            kb_rows = [
                [{"text": f"{'🚫 إيقاف' if r['is_active'] else '✅ تفعيل'}: {r['display_name']} ({r['role_code']})", "callback_data": f"toguser:{r['chat_id']}"}]
                for r in urows if int(r["chat_id"]) != chat_id
            ]
            kb_rows.append([{"text": "🏠 القائمة الرئيسية", "callback_data": "newmenu:home"}])
            await tg_call(client, "sendMessage", {
                "chat_id": chat_id,
                "parse_mode": "HTML",
                "text": (
                    "👥 <b>قائمة المستخدمين المصرح لهم على البوت:</b>\n━━━━━━━━━━━━━━━━━━\n"
                    + "\n".join(lines)
                    + "\n\n💡 <i>لإضافة مستخدم جديد: ابعتله رابط البوت https://t.me/DiscoverIslamErp_bot ويضغط Start، وهيوصلك إشعار فوري بأزرار التفعيل.</i>"
                ),
                "reply_markup": {"inline_keyboard": kb_rows},
            })
            return

        # Admin-only /role switcher for testing every role's view
        if text_in.startswith("/role") and user_rec["role_code"] == "ADMIN":
            kb = {"inline_keyboard": [
                [{"text": "🏛️ مجلس الإدارة (BOARD)", "callback_data": "setrole:BOARD"}, {"text": "👔 المدير العام (DIRECTOR)", "callback_data": "setrole:DIRECTOR"}],
                [{"text": "🏦 الاستقطاعات (TAREK)", "callback_data": "setrole:TAREK"}, {"text": "📞 المتابعة (HASAN)", "callback_data": "setrole:HASAN"}],
                [{"text": "🧾 الكاش (CASH)", "callback_data": "setrole:CASH"}, {"text": "⚙️ مدير النظام (ADMIN)", "callback_data": "setrole:ADMIN"}],
            ]}
            await tg_call(client, "sendMessage", {"chat_id": chat_id, "parse_mode": "Markdown", "text": f"🎭 *الدور الحالي للمعاينة:* `{ROLE_LABELS.get(role, role)}`\nاختر الدور الذي تريد تجربة قوائمه:", "reply_markup": kb})
            return

        # Admin-only /authorize <chat_id> <ROLE> <Name>
        if text_in.startswith("/authorize") and user_rec["role_code"] == "ADMIN":
            parts = text_in.split(maxsplit=3)
            if len(parts) < 4 or not parts[1].isdigit() or parts[2].upper() not in ROLE_SECTIONS:
                await tg_call(client, "sendMessage", {"chat_id": chat_id, "parse_mode": "Markdown", "text": "الاستخدام:\n`/authorize <chat_id> <BOARD|DIRECTOR|TAREK|HASAN|CASH|ADMIN> <الاسم>`"})
                return
            t_id, t_role, t_name = int(parts[1]), parts[2].upper(), parts[3].strip()
            async with pool.acquire() as conn:
                await conn.execute("""
                    INSERT INTO sys_telegram_users (chat_id, display_name, role_code, active_role, is_active)
                    VALUES ($1, $2, $3, $3, TRUE)
                    ON CONFLICT (chat_id) DO UPDATE SET display_name = $2, role_code = $3, active_role = $3, is_active = TRUE
                """, t_id, t_name, t_role)
            await tg_call(client, "sendMessage", {"chat_id": chat_id, "parse_mode": "Markdown", "text": f"✅ تم تفعيل *{t_name}* (`{t_id}`) بصلاحية `{t_role}` بنجاح!"})
            return

        # Default: Show Main Menu
        admin_hint = "\n_💡 أوامر المدير: /role لتبديل الدور • /users للمستخدمين • /usage لاستهلاك AI_" if user_rec["role_code"] == "ADMIN" else ""
        await tg_call(client, "sendMessage", {
            "chat_id": chat_id,
            "parse_mode": "Markdown",
            "text": (
                f"🏛️ *المساعد التنفيذي — جمعية اكتشف الإسلام*\n"
                f"مرحباً *{user_rec['display_name']}*\n"
                f"🔐 الصلاحية الحالية: `{ROLE_LABELS.get(role, role)}`\n\n"
                f"اختر القسم المطلوب من القائمة:{admin_hint}"
            ),
            "reply_markup": build_main_menu(role),
        })
        return

    # 2. Inline Button Callbacks
    if "callback_query" in upd:
        cq = upd["callback_query"]
        cq_id = cq["id"]
        chat_id = int(cq["message"]["chat"]["id"])
        msg_id = cq["message"]["message_id"]
        data = cq.get("data", "")

        await tg_call(client, "answerCallbackQuery", {"callback_query_id": cq_id})
        user_rec = await get_tg_user(pool, chat_id)
        if not user_rec:
            return
        role = user_rec["eff_role"]

        if data.startswith("appr:") and user_rec["role_code"] == "ADMIN":
            parts = data.split(":", 3)
            if len(parts) == 4 and parts[1].isdigit() and parts[2] in ROLE_SECTIONS:
                t_id, t_role, t_name = int(parts[1]), parts[2], parts[3]
                async with pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO sys_telegram_users (chat_id, display_name, role_code, active_role, is_active)
                        VALUES ($1, $2, $3, $3, TRUE)
                        ON CONFLICT (chat_id) DO UPDATE SET display_name = $2, role_code = $3, active_role = $3, is_active = TRUE
                    """, t_id, t_name, t_role)
                await tg_call(client, "editMessageText", {
                    "chat_id": chat_id, "message_id": msg_id, "parse_mode": "Markdown",
                    "text": f"✅ تم تفعيل *{t_name}* (`{t_id}`) بصلاحية `{ROLE_LABELS.get(t_role, t_role)}` بنجاح!",
                })
                await tg_call(client, "sendMessage", {
                    "chat_id": t_id, "parse_mode": "Markdown",
                    "text": (
                        f"🎉 *تم تفعيل حسابك بنجاح!*\n"
                        f"مرحباً *{t_name}* في المساعد التنفيذي لجمعية اكتشف الإسلام.\n"
                        f"🔐 صلاحيتك: `{ROLE_LABELS.get(t_role, t_role)}`\n\n"
                        f"اختر القسم المطلوب من القائمة:"
                    ),
                    "reply_markup": build_main_menu(t_role),
                })
            return

        if data.startswith("deny:") and user_rec["role_code"] == "ADMIN":
            t_id = data.split(":", 1)[1]
            await tg_call(client, "editMessageText", {
                "chat_id": chat_id, "message_id": msg_id, "parse_mode": "Markdown",
                "text": f"❌ تم تجاهل طلب المعرّف `{t_id}`.",
            })
            return

        if data.startswith("toguser:") and user_rec["role_code"] == "ADMIN":
            t_id = int(data.split(":", 1)[1])
            async with pool.acquire() as conn:
                new_st = await conn.fetchval(
                    "UPDATE sys_telegram_users SET is_active = NOT is_active WHERE chat_id = $1 RETURNING is_active",
                    t_id,
                )
            await tg_call(client, "sendMessage", {
                "chat_id": chat_id, "parse_mode": "Markdown",
                "text": f"{'✅ تم إعادة تفعيل' if new_st else '🚫 تم إيقاف'} المستخدم `{t_id}` بنجاح. استخدم /users لعرض القائمة المحدثة.",
            })
            return

        if data.startswith("setrole:") and user_rec["role_code"] == "ADMIN":
            new_role = data.split(":", 1)[1]
            if new_role in ROLE_SECTIONS:
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE sys_telegram_users SET active_role = $1 WHERE chat_id = $2", new_role, chat_id)
                await tg_call(client, "sendMessage", {
                    "chat_id": chat_id,
                    "parse_mode": "Markdown",
                    "text": f"✅ تم التبديل إلى معاينة دور: `{ROLE_LABELS.get(new_role, new_role)}`\nاختر القسم المطلوب:",
                    "reply_markup": build_main_menu(new_role),
                })
            return

        if data == "newmenu:home":
            await tg_call(client, "sendMessage", {
                "chat_id": chat_id,
                "parse_mode": "Markdown",
                "text": f"🏛️ *القائمة الرئيسية* — `{ROLE_LABELS.get(role, role)}`\nاختر القسم المطلوب:",
                "reply_markup": build_main_menu(role),
            })
            return

        if data.startswith("newmenu:"):
            sec = data.split(":", 1)[1]
            if sec not in ROLE_SECTIONS.get(role, []):
                await tg_call(client, "sendMessage", {"chat_id": chat_id, "text": "🚫 عذراً، هذا القسم خارج نطاق صلاحيتك الحالية."})
                return
            title_txt, kb = build_submenu(sec)
            await tg_call(client, "sendMessage", {
                "chat_id": chat_id,
                "parse_mode": "Markdown",
                "text": title_txt,
                "reply_markup": kb,
            })
            return

        if data == "menu:home":
            await tg_call(client, "editMessageText", {
                "chat_id": chat_id,
                "message_id": msg_id,
                "parse_mode": "Markdown",
                "text": f"🏛️ *القائمة الرئيسية* — `{ROLE_LABELS.get(role, role)}`\nاختر القسم المطلوب:",
                "reply_markup": build_main_menu(role),
            })
            return

        if data.startswith("menu:"):
            sec = data.split(":", 1)[1]
            if sec not in ROLE_SECTIONS.get(role, []):
                await tg_call(client, "sendMessage", {"chat_id": chat_id, "text": "🚫 عذراً، هذا القسم خارج نطاق صلاحيتك الحالية."})
                return
            title_txt, kb = build_submenu(sec)
            await tg_call(client, "editMessageText", {
                "chat_id": chat_id,
                "message_id": msg_id,
                "parse_mode": "Markdown",
                "text": title_txt,
                "reply_markup": kb,
            })
            return

        if data.startswith("run:"):
            qkey = data.split(":", 1)[1]
            sec = qkey.split("_", 1)[0]
            if sec not in ROLE_SECTIONS.get(role, []):
                await tg_call(client, "sendMessage", {"chat_id": chat_id, "text": "🚫 عذراً، هذا التقرير خارج نطاق صلاحيتك."})
                return

            # Immediate "Please wait..." feedback message
            wait_resp = await tg_call(client, "sendMessage", {
                "chat_id": chat_id,
                "parse_mode": "Markdown",
                "text": "⏳ *جاري استخراج النتائج وتجهيز الشريحة البيانية وتحليل الذكاء الاصطناعي...*\nيرجى الانتظار بضع ثوانٍ.",
            })
            wait_msg_id = (wait_resp.get("result") or {}).get("message_id")
            await tg_call(client, "sendChatAction", {"chat_id": chat_id, "action": "upload_photo"})
            try:
                res = await run_report(pool, qkey, role)
                ai_text, ai_status, ai_usage = await get_gemini_recommendations(role, res["title"], res["facts"])

                # Remove temporary waiting message cleanly
                if wait_msg_id:
                    await tg_call(client, "deleteMessage", {"chat_id": chat_id, "message_id": wait_msg_id})

                # 1. Send Branded Executive Slide PNG
                await tg_call(
                    client,
                    "sendPhoto",
                    payload={"chat_id": str(chat_id), "caption": f"📊 {res['title']} — Discover Islam Society ERP"},
                    files={"photo": ("executive_slide.png", res["slide"], "image/png")},
                )

                # 2. Send Verified Numbers + Gemini Role-Aware Recommendations + Back Buttons
                full_text = res["text"]
                if ai_text:
                    full_text += f"\n\n━━━━━━━━━━━━━━━━━━\n{sanitize_ai_markdown(ai_text)}"
                nav_kb = {"inline_keyboard": [
                    [{"text": "🔙 الرجوع للقائمة الفرعية", "callback_data": f"newmenu:{sec}"}, {"text": "🏠 الرئيسية", "callback_data": "newmenu:home"}],
                ]}
                await tg_call(client, "sendMessage", {
                    "chat_id": chat_id,
                    "parse_mode": "Markdown",
                    "text": full_text,
                    "reply_markup": nav_kb,
                })

                # 3. Audit Log with exact Gemini token usage (isolated so logging never shows a false error after delivery)
                try:
                    actual_model = ai_status.split(":", 1)[1] if ":" in str(ai_status) else GEMINI_MODEL
                    async with pool.acquire() as conn:
                        await conn.execute("""
                            INSERT INTO sys_ai_audit_log (
                                chat_id, display_name, role_used, query_key, summary_text, ai_model, ai_status,
                                prompt_tokens, output_tokens, thinking_tokens, total_tokens
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                        """, chat_id, (user_rec["display_name"] or "")[:100], role[:30], qkey[:80], res["title"],
                            actual_model[:60], str(ai_status)[:80],
                            ai_usage["prompt"], ai_usage["output"], ai_usage["thinking"], ai_usage["total"])
                except Exception as log_ex:
                    logger.warning("Audit log insert failed for %s: %s", qkey, log_ex)
            except Exception as ex:
                if wait_msg_id:
                    await tg_call(client, "deleteMessage", {"chat_id": chat_id, "message_id": wait_msg_id})
                logger.exception("Report %s failed", qkey)
                await tg_call(client, "sendMessage", {"chat_id": chat_id, "text": f"⚠️ حدث خطأ أثناء تجهيز التقرير: {ex}"})

async def main():
    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is missing! Check .env")
        return

    pool = await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=5)
    logger.info("Connected to PostgreSQL & starting Telegram Long Polling (@DiscoverIslamErp_bot)...")

    offset = 0
    async with httpx.AsyncClient() as client:
        while True:
            try:
                resp = await tg_call(client, "getUpdates", {"offset": offset, "timeout": 25})
                if resp.get("ok"):
                    for upd in resp.get("result", []):
                        offset = upd["update_id"] + 1
                        asyncio.create_task(handle_update(pool, client, upd))
            except Exception as ex:
                logger.warning("Polling error: %s", ex)
                await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(main())
