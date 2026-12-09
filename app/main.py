from fastapi import FastAPI, Request, Depends, HTTPException, Form
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from pydantic import BaseModel, field_validator
from typing import Optional, Any
from datetime import date, datetime, time
import hashlib, hmac, json, base64, os, re, secrets

from app.database import get_db, DATABASE_URL

APP_VERSION = "v1.3.0"
APP_RELEASE_DATE = "2026-11-25"

def build_app_env_info() -> dict:
    db_name = DATABASE_URL.rsplit("/", 1)[-1].split("?")[0] if "/" in DATABASE_URL else "unknown"
    raw_env = (os.getenv("APP_ENV") or "").strip().lower()
    if raw_env in ("production", "prod", "live"):
        env_key = "production"
    elif raw_env in ("testing", "test", "staging", "stage"):
        env_key = "testing"
    elif raw_env in ("development", "dev", "local"):
        env_key = "development"
    else:
        db_lower = db_name.lower()
        if "prod" in db_lower:
            env_key = "production"
        elif "test" in db_lower:
            env_key = "testing"
        else:
            env_key = "development"

    meta = {
        "production": {
            "label": "Production",
            "label_ar": "بيئة التشغيل",
            "short_badge": "PROD",
            "tab_prefix": "",
            "banner_text": "",
        },
        "testing": {
            "label": "Testing",
            "label_ar": "بيئة الاختبار",
            "short_badge": "TEST",
            "tab_prefix": "[TEST] ",
            "banner_text": "TESTING ENVIRONMENT — نسخة اختبار (البيانات هنا للتجربة فقط)",
        },
        "development": {
            "label": "Development",
            "label_ar": "بيئة التطوير",
            "short_badge": "DEV",
            "tab_prefix": "[DEV] ",
            "banner_text": "LOCAL DEVELOPMENT — بيئة التطوير المحلية",
        },
    }[env_key]

    return {
        "key": env_key,
        "raw": raw_env or "auto",
        "is_production": env_key == "production",
        "is_testing": env_key == "testing",
        "is_development": env_key == "development",
        "db_name": db_name,
        "version": APP_VERSION,
        "release_date": APP_RELEASE_DATE,
        **meta,
    }

APP_ENV_INFO = build_app_env_info()

SECRET_KEY = os.getenv("SECRET_KEY", "dic_bahrain_erp_secret_key_2026")

def hash_password(raw_password: str) -> str:
    return hashlib.sha256(f"dic_salt_{raw_password}".encode("utf-8")).hexdigest()

def create_session_token(data: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(data).encode("utf-8")).decode("utf-8")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"

DEFAULT_PAGE_KEYS = ("about", "messages", "donors", "audit", "reconcile", "followup", "so_delayed", "so_dashboard", "reports", "reports_matrix", "data_views_export", "cash_donors", "voucher_receipt", "voucher_control", "cash_dashboard", "cash_followup", "cash_reports", "users", "system_settings", "lookups")

def normalize_page_permissions(role_code: Optional[str], raw_perms: Any, valid_keys: tuple = DEFAULT_PAGE_KEYS) -> dict:
    if isinstance(raw_perms, str):
        try:
            raw_perms = json.loads(raw_perms)
        except Exception:
            raw_perms = {}
    if not isinstance(raw_perms, dict):
        raw_perms = {}

    # If explicit page keys already exist in raw_perms, honor them
    code = (role_code or "").upper()
    default_for_missing = "edit" if code in ("READ_WRITE", "ADMIN") else ("view" if code == "FOLLOWUP" else "none")
    if any(k in raw_perms for k in valid_keys):
        base = {k: raw_perms.get(k, ("none" if k == "users" and default_for_missing == "view" else default_for_missing)) for k in valid_keys}
        if "reports_matrix" not in raw_perms and "reports" in raw_perms:
            base["reports_matrix"] = raw_perms.get("reports", "none")
        if "so_dashboard" not in raw_perms and "reports" in raw_perms:
            base["so_dashboard"] = raw_perms.get("reports", "none")
        if "data_views_export" not in raw_perms and "reports" in raw_perms:
            base["data_views_export"] = raw_perms.get("reports", "none")
        base["about"] = raw_perms.get("about", "view")
        for k, v in base.items():
            if v not in ("none", "view", "edit"):
                base[k] = "none"
        return base

    # Fallback based on legacy role_code
    code = (role_code or "").upper()
    if code in ("READ_WRITE", "ADMIN"):
        return {k: "edit" for k in valid_keys}
    return {
        k: ("none" if k == "users" else "view")
        for k in valid_keys
    }

def resolve_page_key(path: str) -> str:
    if path.startswith("/messages") or path.startswith("/api/messages"):
        return "messages"
    if path.startswith("/api/notifications"):
        return "about"
    if path.startswith("/lookups") or path.startswith("/api/lookups"):
        return "lookups"
    if path.startswith("/settings") or path.startswith("/api/settings"):
        return "system_settings"
    if path.startswith("/users") or path.startswith("/api/users"):
        return "users"
    if path.startswith("/cash-reports") or path.startswith("/api/cash-reports"):
        return "cash_reports"
    if path.startswith("/cash-followup") or path.startswith("/api/cash-followup"):
        return "cash_followup"
    if path.startswith("/cash-dashboard") or path.startswith("/api/cash-dashboard"):
        return "cash_dashboard"
    if path.startswith("/cash-donors") or path.startswith("/api/cash-donors"):
        return "cash_donors"
    if path.startswith("/voucher-receipts") or path.startswith("/api/voucher-receipts"):
        return "voucher_receipt"
    if path.startswith("/voucher-control") or path.startswith("/api/voucher-control"):
        return "voucher_control"
    if path.startswith("/api/cash-donations/"):
        return "voucher_receipt"
    if path.startswith("/reports-views") or path.startswith("/api/reports/views"):
        return "data_views_export"
    if path.startswith("/reports-dashboard") or path.startswith("/api/reports/dashboard"):
        return "so_dashboard"
    if path.startswith("/reports-matrix") or path.startswith("/api/reports/matrix"):
        return "reports_matrix"
    if path.startswith("/reports") or path.startswith("/api/reports"):
        return "reports"
    if path.startswith("/bank-codes-audit") or path.startswith("/api/bank-codes-audit"):
        return "audit"
    if path.startswith("/bank-reconcile") or path.startswith("/api/bank-reconcile"):
        return "reconcile"
    if path.startswith("/so-delayed") or path.startswith("/api/so-delayed"):
        return "so_delayed"
    if path.startswith("/followup") or path.startswith("/api/followup"):
        return "followup"
    if path in ("/", "/api/init-data") or path.startswith("/api/donors") or path.startswith("/api/standing-orders"):
        return "donors"
    return "about"

def verify_session_token(token: str) -> Optional[dict]:
    if not token or "." not in token:
        return None
    payload, sig = token.rsplit(".", 1)
    expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload.encode("utf-8")).decode("utf-8"))
        data["page_permissions"] = normalize_page_permissions(data.get("role_code"), data.get("page_permissions"))
        return data
    except Exception:
        return None

app = FastAPI(title="Discover Islam Society — ERP System")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")
templates.env.globals["APP_ENV_INFO"] = APP_ENV_INFO

@app.middleware("http")
async def auth_and_rbac_middleware(request: Request, call_next):
    path = request.url.path
    public_paths = ("/login", "/logout", "/health", "/favicon.ico")
    token = request.cookies.get("dic_session")
    user = verify_session_token(token)
    request.state.user = user

    page_key = resolve_page_key(path)
    request.state.current_page_key = page_key

    if path in public_paths or path.startswith("/static/") or path.startswith("/update-contact/") or path.startswith("/api/public/contact-update/"):
        return await call_next(request)

    if not user:
        if path.startswith("/api/"):
            return JSONResponse(status_code=401, content={"detail": "Authentication required. Please sign in."})
        return RedirectResponse(url="/login", status_code=302)

    if path == "/api/user/display-preferences":
        request.state.current_page_access = "edit"
        return await call_next(request)

    page_perms = user.get("page_permissions") or normalize_page_permissions(user.get("role_code"), None)
    access_level = page_perms.get(page_key, "none")
    if path.startswith("/api/reports/meta") and access_level == "none":
        # Shared metadata endpoint used by /reports-dashboard, /reports, and /reports-matrix
        if page_perms.get("reports_matrix", "none") != "none":
            access_level = page_perms.get("reports_matrix", "view")
        elif page_perms.get("so_dashboard", "none") != "none":
            access_level = page_perms.get("so_dashboard", "view")
    if (path.startswith("/api/cash-donations/") or path.startswith("/api/cash-donors/") or path.startswith("/api/voucher-receipts/") or path.startswith("/api/cash-followup/")) and access_level == "none":
        # Shared lookups/donor search/print record/follow-up modal across cash_donors, voucher_receipt, voucher_control, cash_dashboard, cash_followup, cash_reports
        for ck in ("cash_followup", "cash_reports", "cash_donors", "cash_dashboard", "voucher_receipt", "voucher_control"):
            if page_perms.get(ck, "none") != "none":
                access_level = page_perms.get(ck, "view")
                break
    if (path == "/api/donors/browse" or path.endswith("/whatsapp-context") or (path.startswith("/api/standing-orders/") and path.endswith("/history"))) and request.method == "GET" and access_level == "none":
        for sk in ("followup", "so_delayed", "donors", "so_dashboard"):
            if page_perms.get(sk, "none") != "none":
                access_level = "view"
                break
    if path.startswith("/api/donors/") and path.endswith("/contact-update-link") and request.method == "POST":
        for sk in ("followup", "so_delayed", "donors", "system_settings"):
            if page_perms.get(sk, "none") != "none":
                access_level = "edit"
                break
    request.state.current_page_access = access_level

    if access_level == "none":
        if path.startswith("/api/"):
            return JSONResponse(status_code=403, content={"detail": f"Access Denied: No permission for module '{page_key}'."})
        if path != "/about" and page_perms.get("about", "view") != "none":
            return RedirectResponse(url="/about", status_code=302)
        return JSONResponse(status_code=403, content={"detail": f"Access Denied: No permission for page '{page_key}'."})

    if request.method in ("POST", "PUT", "DELETE", "PATCH") and access_level != "edit":
        return JSONResponse(
            status_code=403,
            content={"detail": f"Access Denied: You only have View permission on '{page_key}'."}
        )

    return await call_next(request)


class DonorSaveSchema(BaseModel):
    donor_no: Optional[int] = None
    isNew: Optional[bool] = False
    name_prefix: Optional[int] = 1
    f_nm: Optional[str] = ""
    s_nm: Optional[str] = ""
    t_nm: Optional[str] = ""
    l_nm: Optional[str] = ""
    donor_name: str
    donor_ename: Optional[str] = ""
    gen_cd: Optional[int] = 1
    lang_cd: Optional[int] = 1
    donor_contact: Optional[int] = 1
    donor_cpr: Optional[str] = ""
    care: Optional[str] = "1"
    address_type: Optional[int] = 1
    donor_flat: Optional[int] = None
    donor_building: Optional[str] = ""
    donor_road: Optional[str] = ""
    donor_block: Optional[int] = None
    donor_p_box: Optional[int] = None
    donor_tel1: Optional[str] = ""
    donor_tel2: Optional[str] = ""
    donor_mobile: Optional[str] = ""
    bank2_cd: Optional[int] = 1
    acc_type_no: Optional[int] = 1
    donor_acc_no: Optional[str] = ""
    donor_name_acc: Optional[str] = ""
    status_no: Optional[int] = 1
    user_id: Optional[str] = "TAREK"

    @field_validator("*", mode="before")
    @classmethod
    def clean_values(cls, v: Any, info):
        if v == "" and info.field_name in ("donor_flat", "donor_block", "donor_p_box", "donor_no"):
            return None
        if v is None and info.field_name not in ("donor_flat", "donor_block", "donor_p_box", "donor_no"):
            return ""
        return v

class StandingOrderCreateSchema(BaseModel):
    donor_no: int
    item_no: str = "1"
    monthly_pay: float
    donation_start_date: date
    bank2_cd: int = 1
    donor_acc_no: Optional[str] = ""
    sort_field: Optional[str] = ""
    alt_so_code: Optional[str] = ""
    through_form: int = 1
    userid: str = "TAREK"

class ToggleSoStatusSchema(BaseModel):
    reason: Optional[str] = ""
    userid: str = "TAREK"

@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "environment": APP_ENV_INFO["key"],
        "raw_app_env": APP_ENV_INFO["raw"],
        "database": APP_ENV_INFO["db_name"],
        "version": APP_ENV_INFO["version"],
        "release_date": APP_ENV_INFO["release_date"],
    }

@app.get("/", response_class=HTMLResponse)
async def main_donor_screen(request: Request):
    return templates.TemplateResponse("donor_prototype.html", {"request": request})

async def _fetch_single_donor_with_items(db: AsyncSession, donor_no: Optional[int]) -> Optional[dict]:
    if not donor_no:
        return None
    d_res = await db.execute(text("""
        SELECT d.donor_no,
               COALESCE(d.name_prefix, 1) AS name_prefix,
               COALESCE(d.f_nm, '') AS f_nm,
               COALESCE(d.s_nm, '') AS s_nm,
               COALESCE(d.t_nm, '') AS t_nm,
               COALESCE(d.l_nm, '') AS l_nm,
               COALESCE(d.donor_name, '') AS donor_name,
               COALESCE(d.donor_ename, '') AS donor_ename,
               COALESCE(d.gen_cd, 1) AS gen_cd,
               COALESCE(d.lang_cd, 1) AS lang_cd,
               COALESCE(d.donor_contact, 1) AS donor_contact,
               COALESCE(d.donor_cpr, '') AS donor_cpr,
               COALESCE(d.care, '1') AS care,
               COALESCE(d.address_type, 1) AS address_type,
               d.donor_flat,
               COALESCE(d.donor_building, '') AS donor_building,
               COALESCE(d.donor_road, '') AS donor_road,
               d.donor_block,
               d.donor_p_box,
               COALESCE(d.donor_tel1, '') AS donor_tel1,
               COALESCE(d.donor_tel2, '') AS donor_tel2,
               COALESCE(d.donor_mobile, '') AS donor_mobile,
               COALESCE(d.bank2_cd, 1) AS bank2_cd,
               COALESCE(d.acc_type_no, 1) AS acc_type_no,
               COALESCE(d.donor_acc_no, '') AS donor_acc_no,
               COALESCE(d.donor_name_acc, '') AS donor_name_acc,
               COALESCE(d.status_no, 1) AS status_no,
               COALESCE(d.user_id, '') AS user_id,
               COALESCE(TO_CHAR(d.append_date, 'YYYY-MM-DD'), '') AS append_date,
               COALESCE(TO_CHAR(d.last_update, 'YYYY-MM-DD'), '') AS last_update,
               COALESCE(TO_CHAR(d.call_date, 'YYYY-MM-DD'), '') AS call_date,
               COALESCE(NULLIF(TRIM(t.etown_nm), ''), t.town_nm, '') AS town_name,
               (SELECT COUNT(*) FROM donor_followup f WHERE f.donor_no = d.donor_no) AS donor_followup_count
        FROM donor_master d
        LEFT JOIN lkp_towns t ON d.donor_block = t.block_cd
        WHERE d.donor_no = :dno
    """), {"dno": int(donor_no)})
    d_row = d_res.first()
    if not d_row:
        return None
    d = dict(d_row._mapping)

    so_res = await db.execute(text("""
        SELECT so_id,
               donor_no,
               item_no,
               item_no2,
               item_desc,
               COALESCE(NULLIF(TRIM(item_e_desc), ''), item_desc) AS item_e_desc,
               COALESCE(TO_CHAR(donation_start_date, 'YYYY-MM-DD'), '') AS donation_start_date,
               COALESCE(TO_CHAR(donation_expected_edate, 'YYYY-MM-DD'), '') AS donation_expected_edate,
               monthly_pay::float8 AS monthly_pay,
               bank2_cd,
               bank_desc,
               COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc) AS bank_e_desc,
               COALESCE(donor_acc_no, '') AS donor_acc_no,
               COALESCE(sort_field, '') AS sort_field,
               COALESCE(alt_so_code, '') AS alt_so_code,
               (through_form = 1) AS through_form,
               status_no,
               actual_delay_months,
               actual_delay_months AS delay_months,
               virtual_delay_months,
               payment_notes,
               last_followup_summary,
               has_followup
        FROM vw_standing_orders_summary
        WHERE donor_no = :dno
        ORDER BY so_id ASC
    """), {"dno": int(donor_no)})
    d["items"] = [dict(r._mapping) for r in so_res]

    last_fu_res = await db.execute(text("""
        SELECT COALESCE(TO_CHAR(f.call_date, 'YYYY-MM-DD'), '') AS call_date,
               COALESCE(f.call_time, '') AS call_time,
               COALESCE(f.call_by, '') AS call_by,
               COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS result_nm,
               COALESCE(NULLIF(TRIM(dr.reason_enm), ''), dr.reason_nm, '') AS reason_nm,
               COALESCE(f.call_result_notes, '') AS call_result_notes,
               CASE COALESCE(f.contact_method, 1)
                   WHEN 1 THEN 'Phone Call'
                   WHEN 2 THEN 'SMS'
                   WHEN 3 THEN 'Email'
                   WHEN 4 THEN 'WhatsApp'
                   ELSE 'Phone Call'
               END AS contact_method_nm
        FROM donor_followup f
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        LEFT JOIN lkp_delay_reasons dr ON f.delay_reason_cd = dr.reason_cd
        WHERE f.donor_no = :dno
        ORDER BY f.call_date DESC, f.trans_id DESC
        LIMIT 1
    """), {"dno": int(donor_no)})
    last_fu_row = last_fu_res.first()
    d["last_donor_followup"] = dict(last_fu_row._mapping) if last_fu_row else None
    return d

@app.get("/api/donors/record")
async def get_single_donor_record_api(donor_no: int, db: AsyncSession = Depends(get_db)):
    donor = await _fetch_single_donor_with_items(db, donor_no)
    if not donor:
        raise HTTPException(status_code=404, detail="Donor not found")
    return {"donor": donor}

@app.get("/api/standing-orders/{so_id}/history")
async def get_standing_order_history_api(so_id: int, db: AsyncSession = Depends(get_db)):
    so_res = await db.execute(text("""
        SELECT s.so_id,
               s.donor_no,
               COALESCE(d.donor_name, '') AS donor_name,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_ename,
               COALESCE(NULLIF(TRIM(s.item_e_desc), ''), s.item_desc, '') AS item_e_desc,
               COALESCE(TO_CHAR(s.donation_start_date, 'YYYY-MM-DD'), '') AS donation_start_date,
               COALESCE(TO_CHAR(s.donation_expected_edate, 'YYYY-MM-DD'), '') AS donation_expected_edate,
               s.monthly_pay::float8 AS monthly_pay,
               COALESCE(NULLIF(TRIM(s.bank_e_desc), ''), s.bank_desc, '') AS bank_e_desc,
               COALESCE(s.donor_acc_no, '') AS donor_acc_no,
               COALESCE(s.sort_field, '') AS sort_field,
               COALESCE(s.alt_so_code, '') AS alt_so_code,
               s.status_no,
               s.actual_delay_months,
               s.virtual_delay_months
        FROM vw_standing_orders_summary s
        JOIN donor_master d ON d.donor_no = s.donor_no
        WHERE s.so_id = :so_id
    """), {"so_id": int(so_id)})
    so_row = so_res.first()
    if not so_row:
        raise HTTPException(status_code=404, detail="Standing order not found")

    tx_res = await db.execute(text("""
        SELECT COALESCE(TO_CHAR(m.month_year, 'YYYY-MM-DD'), '') AS month_year,
               COALESCE(TO_CHAR(m.month_year, 'YYYY-MM'), '') AS month_label,
               m.paid_sum::float8 AS paid_sum,
               m.status_no,
               CASE WHEN m.status_no = 1 THEN 'Collected' ELSE 'Unpaid' END AS status_label,
               COALESCE(TO_CHAR(m.bank_statmnt_transdate, 'YYYY-MM-DD HH24:MI'), '') AS bank_statmnt_transdate,
               COALESCE(m.bank_statmnt_trnauser, '') AS bank_statmnt_trnauser,
               m.receipt_no,
               COALESCE(TO_CHAR(m.receipt_date, 'YYYY-MM-DD'), '') AS receipt_date
        FROM money_trans m
        WHERE m.so_id = :so_id
        ORDER BY m.month_year DESC
    """), {"so_id": int(so_id)})
    bank_transactions = [dict(r._mapping) for r in tx_res.fetchall()]

    fu_res = await db.execute(text("""
        SELECT f.trans_id,
               COALESCE(TO_CHAR(f.call_date, 'YYYY-MM-DD'), '') AS call_date,
               COALESCE(f.call_time, '') AS call_time,
               COALESCE(f.call_by, '') AS call_by,
               COALESCE(f.contact_method, 1) AS contact_method,
               CASE COALESCE(f.contact_method, 1)
                   WHEN 1 THEN 'Phone Call'
                   WHEN 2 THEN 'SMS'
                   WHEN 3 THEN 'Email'
                   WHEN 4 THEN 'WhatsApp'
                   ELSE 'Phone Call'
               END AS contact_method_nm,
               COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS result_nm,
               COALESCE(NULLIF(TRIM(dr.reason_enm), ''), dr.reason_nm, '') AS reason_nm,
               COALESCE(f.delayed_months, 0) AS delayed_months,
               COALESCE(TO_CHAR(f.last_paid_month, 'YYYY-MM-DD'), '') AS last_paid_month,
               COALESCE(f.call_result_notes, '') AS call_result_notes
        FROM donor_item_followup f
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        LEFT JOIN lkp_delay_reasons dr ON f.delay_reason_cd = dr.reason_cd
        WHERE f.so_id = :so_id
        ORDER BY f.call_date DESC, f.trans_id DESC
    """), {"so_id": int(so_id)})
    followups = [dict(r._mapping) for r in fu_res.fetchall()]

    return {
        "so": dict(so_row._mapping),
        "bank_transactions": bank_transactions,
        "followups": followups,
    }

@app.get("/api/donors/{donor_no}/whatsapp-context")
async def get_donor_whatsapp_context_api(donor_no: int, db: AsyncSession = Depends(get_db)):
    so_cfg = await _fetch_so_risk_config(db)
    grace = int(so_cfg.get("grace_delay_months", 2))
    d_res = await db.execute(text("""
        SELECT donor_no,
               COALESCE(donor_name, '') AS donor_name,
               COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name, '') AS donor_ename,
               COALESCE(donor_tel1, '') AS donor_tel1,
               COALESCE(donor_tel2, '') AS donor_tel2,
               COALESCE(donor_mobile, '') AS donor_mobile
        FROM donor_master
        WHERE donor_no = :dno
    """), {"dno": int(donor_no)})
    d_row = d_res.first()
    if not d_row:
        raise HTTPException(status_code=404, detail="Donor not found")
    d = dict(d_row._mapping)

    so_res = await db.execute(text("""
        SELECT so_id,
               monthly_pay::float8 AS monthly_pay,
               COALESCE(NULLIF(TRIM(bank_desc), ''), bank_e_desc, '') AS bank_ar,
               COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc, '') AS bank_en,
               COALESCE(NULLIF(TRIM(item_desc), ''), item_e_desc, '') AS item_ar,
               status_no,
               COALESCE(actual_delay_months, 0) AS delay_months,
               COALESCE(TO_CHAR(last_paid_month, 'YYYY-MM'), '') AS last_paid_month
        FROM vw_standing_orders_summary
        WHERE donor_no = :dno
        ORDER BY monthly_pay DESC, actual_delay_months DESC, so_id ASC
    """), {"dno": int(donor_no)})
    all_sos = [dict(r._mapping) for r in so_res.fetchall()]

    healthy_sos = [s for s in all_sos if int(s["status_no"] or 0) == 1 and int(s["delay_months"] or 0) <= grace]
    delayed_sos = [s for s in all_sos if int(s["status_no"] or 0) == 1 and int(s["delay_months"] or 0) > grace]
    if not delayed_sos:
        delayed_sos = [s for s in all_sos if int(s["delay_months"] or 0) > grace]
    delayed_sos.sort(key=lambda x: (-float(x["monthly_pay"] or 0), -int(x["delay_months"] or 0)))

    healthy_total = round(sum(float(s["monthly_pay"] or 0) for s in healthy_sos), 3)
    return {
        "donor": d,
        "grace_delay_months": grace,
        "healthy_so_count": len(healthy_sos),
        "healthy_monthly_total": healthy_total,
        "delayed_sos": delayed_sos,
    }

@app.get("/api/init-data")
async def get_initial_screen_data(
    filter_mode: str = "ALL",
    search_q: str = "",
    donor_no: Optional[int] = None,
    include_lookups: bool = True,
    db: AsyncSession = Depends(get_db)
):
    banks = []
    charity_items = []
    prefixes = []
    cares = []
    acc_types = []
    towns_map = {}

    if include_lookups:
        banks_res = await db.execute(text("""
            SELECT bank_cd, bank_desc,
                   COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc) AS bank_e_desc,
                   auto_so_based_code, run_deactivate_delayed_so
            FROM lkp_banks
            ORDER BY bank_cd
        """))
        banks = [dict(r._mapping) for r in banks_res]

        items_lkp_res = await db.execute(text("""
            SELECT item_cd, item_desc,
                   COALESCE(NULLIF(TRIM(item_e_desc), ''), item_desc) AS item_e_desc
            FROM lkp_charity_items
            ORDER BY item_cd
        """))
        charity_items = [dict(r._mapping) for r in items_lkp_res]

        prefixes_res = await db.execute(text("""
            SELECT prefix_cd, prefix_name,
                   COALESCE(NULLIF(TRIM(prefix_ename), ''), prefix_name) AS prefix_ename
            FROM lkp_name_prefixes
            ORDER BY prefix_cd
        """))
        prefixes = [dict(r._mapping) for r in prefixes_res]

        cares_res = await db.execute(text("""
            SELECT care_cd, care_nm,
                   COALESCE(NULLIF(TRIM(care_enm), ''), care_nm) AS care_enm
            FROM lkp_cares
            ORDER BY care_cd
        """))
        cares = [dict(r._mapping) for r in cares_res]

        acc_types_res = await db.execute(text("""
            SELECT acc_type_no, acc_type_desc,
                   COALESCE(NULLIF(TRIM(acc_type_e_desc), ''), acc_type_desc) AS acc_type_e_desc
            FROM lkp_acc_types
            ORDER BY acc_type_no
        """))
        acc_types = [dict(r._mapping) for r in acc_types_res]

        towns_res = await db.execute(text("""
            SELECT block_cd, COALESCE(NULLIF(TRIM(etown_nm), ''), town_nm, '') AS town_enm
            FROM lkp_towns
        """))
        towns_map = {str(r.block_cd): r.town_enm for r in towns_res}

    counts_res = await db.execute(text("""
        SELECT
            COUNT(*) AS total_all,
            COUNT(*) FILTER (WHERE COALESCE(ic.active_cnt, 0) > 0) AS total_active,
            COUNT(*) FILTER (WHERE COALESCE(ic.total_cnt, 0) > 0 AND COALESCE(ic.active_cnt, 0) = 0) AS total_inactive,
            COUNT(*) FILTER (WHERE COALESCE(ic.total_cnt, 0) = 0) AS total_no_items,
            COALESCE(MAX(d.donor_no), 0) AS max_donor_no
        FROM donor_master d
        LEFT JOIN (
            SELECT donor_no,
                   COUNT(*) AS total_cnt,
                   COUNT(*) FILTER (WHERE status_no = 1) AS active_cnt
            FROM donor_item
            GROUP BY donor_no
        ) ic ON d.donor_no = ic.donor_no
    """))
    c_row = counts_res.first()
    counts = {
        "ALL": int(c_row.total_all or 0) if c_row else 0,
        "ACTIVE": int(c_row.total_active or 0) if c_row else 0,
        "INACTIVE": int(c_row.total_inactive or 0) if c_row else 0,
        "NO_ITEMS": int(c_row.total_no_items or 0) if c_row else 0,
    }
    max_donor_no = int(c_row.max_donor_no or 0) if c_row else 0

    where_clauses = ["1=1"]
    params: dict[str, Any] = {}
    fm = (filter_mode or "ALL").upper()
    if fm == "ACTIVE":
        where_clauses.append("COALESCE(ic.active_cnt, 0) > 0")
    elif fm == "INACTIVE":
        where_clauses.append("COALESCE(ic.total_cnt, 0) > 0 AND COALESCE(ic.active_cnt, 0) = 0")
    elif fm == "NO_ITEMS":
        where_clauses.append("COALESCE(ic.total_cnt, 0) = 0")

    q_clean = (search_q or "").strip()
    if q_clean:
        params["q"] = f"%{q_clean}%"
        where_clauses.append("""
            (CAST(d.donor_no AS TEXT) ILIKE :q
             OR COALESCE(d.donor_name, '') ILIKE :q
             OR COALESCE(d.donor_ename, '') ILIKE :q
             OR COALESCE(d.donor_cpr, '') ILIKE :q
             OR COALESCE(d.donor_tel1, '') ILIKE :q
             OR COALESCE(d.donor_tel2, '') ILIKE :q
             OR COALESCE(d.donor_mobile, '') ILIKE :q
             OR EXISTS (
                 SELECT 1 FROM donor_item si
                 WHERE si.donor_no = d.donor_no
                   AND (COALESCE(si.sort_field, '') ILIKE :q OR COALESCE(si.donor_acc_no, '') ILIKE :q)
             ))
        """)

    ids_res = await db.execute(text(f"""
        SELECT d.donor_no
        FROM donor_master d
        LEFT JOIN (
            SELECT donor_no,
                   COUNT(*) AS total_cnt,
                   COUNT(*) FILTER (WHERE status_no = 1) AS active_cnt
            FROM donor_item
            GROUP BY donor_no
        ) ic ON d.donor_no = ic.donor_no
        WHERE {' AND '.join(where_clauses)}
        ORDER BY d.donor_no ASC
    """), params)
    donor_nos = [int(r[0]) for r in ids_res.fetchall()]

    target_dno = None
    current_index = 0
    if donor_nos:
        if donor_no and int(donor_no) in donor_nos:
            target_dno = int(donor_no)
            current_index = donor_nos.index(target_dno)
        else:
            target_dno = donor_nos[0]
            current_index = 0

    current_donor = await _fetch_single_donor_with_items(db, target_dno)

    return {
        "banks": banks,
        "charity_items": charity_items,
        "prefixes": prefixes,
        "cares": cares,
        "acc_types": acc_types,
        "towns_map": towns_map,
        "counts": counts,
        "max_donor_no": max_donor_no,
        "donor_nos": donor_nos,
        "current_index": current_index,
        "current_donor": current_donor,
        "donors": [current_donor] if current_donor else []
    }

@app.post("/api/donors/save")
async def save_donor(payload: DonorSaveSchema, request: Request, db: AsyncSession = Depends(get_db)):
    if not (payload.f_nm or "").strip() or not (payload.s_nm or "").strip() or not (payload.l_nm or "").strip():
        raise HTTPException(status_code=400, detail="First, Second, and Family/Last Name (AR) are required. / الاسم الأول والثاني والرابع (العائلة) بالعربي إلزامية.")
    if not payload.donor_name or payload.donor_name.strip() in ("", "جاري التحميل...", "Loading..."):
        raise HTTPException(status_code=400, detail="Full Donor Name (Arabic) is required. / الاسم الكامل بالعربي إلزامي.")
    if not payload.donor_ename or not payload.donor_ename.strip():
        raise HTTPException(status_code=400, detail="Full Donor Name (English) is required. / الاسم الكامل بالإنجليزي إلزامي.")

    data = payload.model_dump()
    is_new_flag = bool(data.pop("isNew", False))
    sess_user = (request.state.user or {}).get("username")
    if sess_user:
        data["user_id"] = sess_user
    data["name_prefix"] = int(data["name_prefix"] or 1)
    data["gen_cd"] = int(data["gen_cd"] or 1)
    data["lang_cd"] = int(data["lang_cd"] or 1)
    data["donor_contact"] = int(data["donor_contact"] or 1)
    data["address_type"] = int(data["address_type"] or 1)
    data["bank2_cd"] = int(data["bank2_cd"] or 1)
    data["acc_type_no"] = int(data["acc_type_no"] or 1)
    data["status_no"] = int(data["status_no"] or 1)

    row = None
    if not is_new_flag and data.get("donor_no"):
        existing = await db.execute(text("SELECT status_no FROM donor_master WHERE donor_no = :dno"), {"dno": data["donor_no"]})
        row = existing.first()

    if row is None:
        # Always auto-generate donor_no on server for new records to prevent collisions
        max_res = await db.execute(text("SELECT COALESCE(MAX(donor_no), 0) + 1 FROM donor_master"))
        data["donor_no"] = int(max_res.scalar() or 1)

        insert_sql = text("""
            INSERT INTO donor_master (
                donor_no, name_prefix, f_nm, s_nm, t_nm, l_nm, donor_name, donor_ename,
                gen_cd, lang_cd, donor_contact, donor_cpr, care, address_type,
                donor_flat, donor_building, donor_road, donor_block, donor_p_box,
                donor_tel1, donor_tel2, donor_mobile, bank2_cd, acc_type_no,
                donor_acc_no, donor_name_acc, status_no, user_id, append_date
            ) VALUES (
                :donor_no, :name_prefix, :f_nm, :s_nm, :t_nm, :l_nm, :donor_name, :donor_ename,
                :gen_cd, :lang_cd, :donor_contact, :donor_cpr, :care, :address_type,
                :donor_flat, :donor_building, :donor_road, :donor_block, :donor_p_box,
                :donor_tel1, :donor_tel2, :donor_mobile, :bank2_cd, :acc_type_no,
                :donor_acc_no, :donor_name_acc, :status_no, :user_id, CURRENT_DATE
            )
        """)
        await db.execute(insert_sql, data)
    else:
        old_status = row[0]
        update_sql = text("""
            UPDATE donor_master SET
                name_prefix = :name_prefix, f_nm = :f_nm, s_nm = :s_nm, t_nm = :t_nm, l_nm = :l_nm,
                donor_name = :donor_name, donor_ename = :donor_ename, gen_cd = :gen_cd,
                lang_cd = :lang_cd, donor_contact = :donor_contact, donor_cpr = :donor_cpr,
                care = :care, address_type = :address_type, donor_flat = :donor_flat,
                donor_building = :donor_building, donor_road = :donor_road, donor_block = :donor_block,
                donor_p_box = :donor_p_box, donor_tel1 = :donor_tel1, donor_tel2 = :donor_tel2,
                donor_mobile = :donor_mobile, bank2_cd = :bank2_cd, acc_type_no = :acc_type_no,
                donor_acc_no = :donor_acc_no, donor_name_acc = :donor_name_acc,
                status_no = :status_no, last_update = CURRENT_TIMESTAMP
            WHERE donor_no = :donor_no
        """)
        await db.execute(update_sql, data)

        if old_status == 1 and data["status_no"] == 2:
            await db.execute(
                text("INSERT INTO deactivate_donor_trans (donor_no, append_by, reason_notes) VALUES (:dno, :usr, 'إيقاف من الشاشة الرئيسية')"),
                {"dno": data["donor_no"], "usr": data["user_id"]}
            )

    await db.commit()
    return {"status": "success", "donor_no": data["donor_no"]}

@app.post("/api/standing-orders/add")
async def add_standing_order(payload: StandingOrderCreateSchema, request: Request, db: AsyncSession = Depends(get_db)):
    if not payload.monthly_pay or float(payload.monthly_pay) <= 0:
        raise HTTPException(status_code=400, detail="Monthly Amount (BHD) must be greater than 0. / قيمة الاستقطاع الشهري يجب أن تكون أكبر من صفر.")
    if not payload.bank2_cd:
        raise HTTPException(status_code=400, detail="Bank is required. / البنك إلزامي.")

    sf_clean = (payload.sort_field or "").strip()
    alt_clean = (payload.alt_so_code or "").strip()
    sf_valid = sf_clean if sf_clean and sf_clean != "0" else ""
    alt_valid = alt_clean if alt_clean and alt_clean != "0" else ""

    if not sf_valid and not alt_valid:
        raise HTTPException(
            status_code=400,
            detail="Either Bank SO Code or Alt. SO Code is required (both cannot be empty or 0). / يجب إدخال كود الاستقطاع أو الكود البديل على الأقل."
        )

    # Application-level duplicate check within the same bank (NO DB constraint added so legacy data stays intact)
    codes_to_check = list({c.upper() for c in (sf_valid, alt_valid) if c})
    dup_res = await db.execute(text("""
        SELECT i.so_id, i.donor_no,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_name,
               COALESCE(i.sort_field, '') AS sort_field,
               COALESCE(i.alt_so_code, '') AS alt_so_code
        FROM donor_item i
        LEFT JOIN donor_master d ON d.donor_no = i.donor_no
        WHERE i.bank2_cd = :bcd
          AND (
              (NULLIF(TRIM(i.sort_field), '') IS NOT NULL AND TRIM(i.sort_field) <> '0' AND UPPER(TRIM(i.sort_field)) = ANY(:codes))
              OR
              (NULLIF(TRIM(i.alt_so_code), '') IS NOT NULL AND TRIM(i.alt_so_code) <> '0' AND UPPER(TRIM(i.alt_so_code)) = ANY(:codes))
          )
        LIMIT 1
    """), {"bcd": int(payload.bank2_cd), "codes": codes_to_check})
    dup = dup_res.first()
    if dup:
        dm = dup._mapping
        raise HTTPException(
            status_code=409,
            detail=(
                f"Duplicate SO code in this bank! Code [{', '.join(codes_to_check)}] is already used by "
                f"SO #{dm['so_id']} (Donor #{dm['donor_no']} — {dm['donor_name']}). "
                f"/ كود مكرر في نفس البنك! مستخدم بالفعل في الاستقطاع #{dm['so_id']} للمتبرع #{dm['donor_no']}."
            )
        )

    sess_user = (request.state.user or {}).get("username") or payload.userid or "TAREK"
    so_data = payload.model_dump()
    so_data["item_no"] = str(payload.item_no or "1").strip()
    so_data["item_no2"] = int(so_data["item_no"]) if so_data["item_no"].isdigit() else 1
    so_data["sort_field"] = sf_valid or "0"
    so_data["alt_so_code"] = alt_valid or "0"
    so_data["userid"] = sess_user

    insert_so = text("""
        INSERT INTO donor_item (
            donor_no, item_no, item_no2, donation_start_date, monthly_pay,
            bank2_cd, donor_acc_no, sort_field, alt_so_code, through_form,
            status_no, userid, append_date
        ) VALUES (
            :donor_no, :item_no, :item_no2, :donation_start_date, :monthly_pay,
            :bank2_cd, :donor_acc_no, :sort_field, :alt_so_code, :through_form,
            1, :userid, CURRENT_DATE
        ) RETURNING so_id
    """)
    res = await db.execute(insert_so, so_data)
    new_so_id = res.scalar()

    retro_sql = text("""
        INSERT INTO money_trans (
            so_id, month_year, donor_no, item_no, region_no,
            donation_start_date, paid_sum, status_no, original_record,
            bank_cd, st_order_no, alt_st_no
        )
        SELECT
            :so_id, gs::date, :donor_no, :item_no, 0,
            :start_date, :monthly_pay, 2, '1',
            :bank2_cd, :sort_field, :alt_so_code
        FROM generate_series(
            DATE_TRUNC('month', CAST(:start_date AS TIMESTAMP)),
            DATE_TRUNC('month', CURRENT_TIMESTAMP),
            INTERVAL '1 month'
        ) AS gs
        ON CONFLICT (so_id, month_year) DO NOTHING
    """)
    await db.execute(retro_sql, {
        "so_id": new_so_id,
        "donor_no": payload.donor_no,
        "item_no": payload.item_no,
        "start_date": payload.donation_start_date,
        "monthly_pay": payload.monthly_pay,
        "bank2_cd": payload.bank2_cd,
        "sort_field": so_data["sort_field"],
        "alt_so_code": so_data["alt_so_code"]
    })

    await db.commit()
    return {"status": "success", "so_id": new_so_id}

@app.post("/api/standing-orders/{so_id}/toggle")
async def toggle_so_status(so_id: int, payload: ToggleSoStatusSchema, db: AsyncSession = Depends(get_db)):
    res = await db.execute(text("SELECT donor_no, item_no, donation_start_date, bank2_cd, status_no FROM donor_item WHERE so_id = :so_id"), {"so_id": so_id})
    so = res.first()
    if not so:
        raise HTTPException(status_code=404, detail="الاستقطاع غير موجود")

    donor_no, item_no, start_date, bank_cd, old_status = so
    new_status = 2 if old_status == 1 else 1

    if new_status == 2:
        await db.execute(text("UPDATE donor_item SET status_no = 2, deactive_date = CURRENT_DATE WHERE so_id = :so_id"), {"so_id": so_id})
        await db.execute(
            text("""
                INSERT INTO donor_item_deactiv_hist (so_id, donor_no, item_no, donation_start_date, delay_month, deactive_date, bank_cd, deactive_reason)
                VALUES (:so_id, :donor_no, CAST(:item_no AS SMALLINT), :start_date, 0, CURRENT_DATE, :bank_cd, :reason)
            """),
            {"so_id": so_id, "donor_no": donor_no, "item_no": item_no, "start_date": start_date, "bank_cd": bank_cd, "reason": payload.reason}
        )
    else:
        await db.execute(text("UPDATE donor_item SET status_no = 1, reactive_by = :usr, reactive_date = CURRENT_DATE WHERE so_id = :so_id"), {"so_id": so_id, "usr": payload.userid})
        await db.execute(text("UPDATE donor_master SET status_no = 1, last_update = CURRENT_TIMESTAMP WHERE donor_no = :dno AND status_no = 2"), {"dno": donor_no})

    await db.execute(
        text("""
            INSERT INTO donor_item_actdeact_trns (so_id, donor_no, item_no, start_date, trans_type)
            VALUES (:so_id, :donor_no, CAST(:item_no AS INT), :start_date, :trans_type)
        """),
        {"so_id": so_id, "donor_no": donor_no, "item_no": item_no, "start_date": start_date, "trans_type": new_status}
    )

    await db.commit()
    return {"status": "success", "new_status": new_status}

# ----------------- المرحلة 3: تدقيق أكواد البنوك وتوليد الاستحقاقات الشهرية -----------------

class BankAuditActionSchema(BaseModel):
    bank_cd: int
    month_str: str  # Format: YYYY-MM

class GenerateMonthlySchema(BaseModel):
    month_str: str  # Format: YYYY-MM

@app.get("/bank-codes-audit", response_class=HTMLResponse)
async def bank_codes_audit_screen(request: Request):
    return templates.TemplateResponse("bank_codes_audit.html", {"request": request})

@app.get("/api/bank-codes-audit")
async def get_bank_codes_audit_data(bank_cd: int = 1, month_str: str = "2026-11", db: AsyncSession = Depends(get_db)):
    month_date = datetime.strptime(f"{month_str}-01", "%Y-%m-%d").date()

    banks_res = await db.execute(text(ACTIVE_SO_BANKS_SQL))
    banks = [dict(r._mapping) for r in banks_res]

    # 1. جلب قائمة الاستقطاعات (SO List) لهذا البنك
    so_sql = text("""
        SELECT i.so_id, i.donor_no, i.donation_start_date, i.monthly_pay, i.donor_acc_no,
               COALESCE(i.sort_field, '') AS sort_field, COALESCE(i.alt_so_code, '') AS alt_so_code,
               i.status_no,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_ename,
               lp.last_paid_month AS last_payment
        FROM donor_item i
        JOIN donor_master d ON i.donor_no = d.donor_no
        LEFT JOIN so_payment_summary lp ON i.so_id = lp.so_id
        WHERE i.bank2_cd = :bank_cd
        ORDER BY i.donor_no ASC, i.so_id ASC
    """)
    so_res = await db.execute(so_sql, {"bank_cd": bank_cd})
    so_list = []
    so_map = {}
    active_count = 0
    inactive_count = 0
    active_sum = 0.0

    for r in so_res:
        row = dict(r._mapping)
        row["monthly_pay"] = float(row["monthly_pay"])
        row["donation_start_date"] = row["donation_start_date"].strftime("%Y-%m-%d") if row["donation_start_date"] else ""
        row["last_payment"] = row["last_payment"].strftime("%Y-%m-%d") if row["last_payment"] else ""
        if row["status_no"] == 1:
            active_count += 1
            active_sum += row["monthly_pay"]
        else:
            inactive_count += 1
        so_map[row["so_id"]] = row
        so_list.append(row)

    # 2. جلب حركات الشهر المحدد في MONEY_TRANS ومقارنة الأكواد
    trans_sql = text("""
        SELECT m.so_id, m.donor_no, m.donation_start_date, m.month_year, m.paid_sum, m.status_no,
               COALESCE(m.st_order_no, '') AS st_order_no, COALESCE(m.alt_st_no, '') AS alt_st_no,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_ename,
               COALESCE(i.sort_field, '') AS item_sort_field, COALESCE(i.alt_so_code, '') AS item_alt_code
        FROM money_trans m
        JOIN donor_master d ON m.donor_no = d.donor_no
        LEFT JOIN donor_item i ON m.so_id = i.so_id
        WHERE m.bank_cd = :bank_cd AND m.month_year = :month_date
        ORDER BY m.donor_no ASC, m.so_id ASC
    """)
    trans_res = await db.execute(trans_sql, {"bank_cd": bank_cd, "month_date": month_date})
    money_trans_list = []
    trans_so_ids = set()
    match_orig = 0
    unmatch_orig = 0
    match_alt = 0
    unmatch_alt = 0

    for r in trans_res:
        tr = dict(r._mapping)
        tr["paid_sum"] = float(tr["paid_sum"])
        tr["donation_start_date"] = tr["donation_start_date"].strftime("%Y-%m-%d") if tr["donation_start_date"] else ""
        tr["month_year"] = tr["month_year"].strftime("%Y-%m-%d") if tr["month_year"] else ""
        trans_so_ids.add(tr["so_id"])

        orig_ok = (tr["st_order_no"].strip() == tr["item_sort_field"].strip())
        if orig_ok:
            match_orig += 1
        else:
            unmatch_orig += 1

        alt_ok = True
        if tr["item_alt_code"].strip() or tr["alt_st_no"].strip():
            if tr["alt_st_no"].strip() == tr["item_alt_code"].strip():
                match_alt += 1
            else:
                unmatch_alt += 1
                alt_ok = False

        tr["is_code_matched"] = (orig_ok and alt_ok)
        money_trans_list.append(tr)

    # حساب الاستقطاعات النشطة التي بدأت في أو قبل هذا الشهر وليس لها حركة في MONEY_TRANS
    without_trans = sum(
        1 for s in so_list
        if s["status_no"] == 1
        and s["donation_start_date"] <= month_date.strftime("%Y-%m-%d")
        and s["so_id"] not in trans_so_ids
    )

    stats = {
        "so_total_count": len(so_list),
        "so_active_count": active_count,
        "so_inactive_count": inactive_count,
        "so_active_sum": round(active_sum, 3),
        "trans_count": len(money_trans_list),
        "match_orig": match_orig,
        "unmatch_orig": unmatch_orig,
        "match_alt": match_alt,
        "unmatch_alt": unmatch_alt,
        "without_trans": without_trans
    }

    return {"banks": banks, "so_list": so_list, "money_trans_list": money_trans_list, "stats": stats}

@app.post("/api/bank-codes-audit/update-codes")
async def update_bank_codes_and_missing(payload: BankAuditActionSchema, db: AsyncSession = Depends(get_db)):
    """تحديث الأكواد غير المطابقة وإضافة الحركات الناقصة للبنك والشهر المحددين فقط"""
    month_date = datetime.strptime(f"{payload.month_str}-01", "%Y-%m-%d").date()

    # 1. تحديث الأكواد في جدول الحركات لتطابق جدول الاستقطاعات لهذا البنك والشهر
    upd_sql = text("""
        UPDATE money_trans m
        SET st_order_no = COALESCE(i.sort_field, '0'),
            alt_st_no = i.alt_so_code
        FROM donor_item i
        WHERE m.so_id = i.so_id
          AND m.bank_cd = :bank_cd
          AND m.month_year = :month_date
          AND (COALESCE(m.st_order_no, '') <> COALESCE(i.sort_field, '')
               OR COALESCE(m.alt_st_no, '') <> COALESCE(i.alt_so_code, ''))
    """)
    upd_res = await db.execute(upd_sql, {"bank_cd": payload.bank_cd, "month_date": month_date})

    # 2. إدراج حركات للاستقطاعات النشطة التي ليس لها حركة في هذا الشهر والبنك
    ins_sql = text("""
        INSERT INTO money_trans (
            so_id, month_year, donor_no, item_no, region_no,
            donation_start_date, paid_sum, status_no, bank_cd, st_order_no, alt_st_no
        )
        SELECT
            i.so_id, :month_date, i.donor_no, i.item_no, COALESCE(i.region_no, 0),
            i.donation_start_date, i.monthly_pay, 2, i.bank2_cd, COALESCE(i.sort_field, '0'), i.alt_so_code
        FROM donor_item i
        WHERE i.bank2_cd = :bank_cd
          AND i.status_no = 1
          AND i.donation_start_date <= :month_date
          AND NOT EXISTS (
              SELECT 1 FROM money_trans m
              WHERE m.so_id = i.so_id AND m.month_year = :month_date
          )
    """)
    ins_res = await db.execute(ins_sql, {"bank_cd": payload.bank_cd, "month_date": month_date})

    await db.commit()
    return {
        "status": "success",
        "updated_codes": upd_res.rowcount,
        "inserted_missing": ins_res.rowcount
    }

@app.post("/api/money-trans/generate-monthly")
async def generate_monthly_payments_proc(payload: GenerateMonthlySchema, db: AsyncSession = Depends(get_db)):
    """يحاكي الإجراء المخزن Generat_Payments لتوليد استحقاقات الشهر لكافة الاستقطاعات النشطة مع التحقق من إعداد sys_donor_setup"""
    setup_res = await db.execute(text("SELECT COALESCE(auto_generate_monthly_so, FALSE) FROM sys_donor_setup WHERE setup_id = 1"))
    auto_enabled = bool(setup_res.scalar())
    if not auto_enabled:
        raise HTTPException(
            status_code=400,
            detail="Monthly SO generation is currently DISABLED in System Settings (SO Operational Setup). Enable it from /settings first. / توليد حركات الاستقطاعات الشهرية معطّل حالياً في إعدادات النظام (/settings)."
        )

    month_date = datetime.strptime(f"{payload.month_str}-01", "%Y-%m-%d").date()

    gen_sql = text("""
        INSERT INTO money_trans (
            so_id, month_year, donor_no, item_no, region_no,
            donation_start_date, paid_sum, status_no, bank_cd, st_order_no, alt_st_no
        )
        SELECT
            s.so_id, :month_date, s.donor_no, s.item_no, COALESCE(s.region_no, 0),
            s.donation_start_date, s.monthly_pay, 2, s.bank2_cd, COALESCE(s.sort_field, '0'), s.alt_so_code
        FROM donor_item s
        WHERE s.status_no = 1
          AND s.donation_start_date <= :month_date
          AND NOT EXISTS (
              SELECT 1 FROM money_trans x
              WHERE x.so_id = s.so_id AND x.month_year = :month_date
          )
        ON CONFLICT (so_id, month_year) DO NOTHING
    """)
    res = await db.execute(gen_sql, {"month_date": month_date})

    await db.execute(text("DELETE FROM last_update_money_trans"))
    await db.execute(text("INSERT INTO last_update_money_trans (last_up) VALUES (CURRENT_DATE)"))
    await db.commit()

    return {"status": "success", "generated_count": res.rowcount}

# ----------------- المرحلة 4: تحميل قوائم البنوك (Excel / CSV) والتحليل الذكي والمطابقة والتحديث وإغلاق الشهر -----------------
import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import timedelta as _timedelta
from fastapi import UploadFile, File, Form

class ReconcileActionSchema(BaseModel):
    bank_cd: int
    month_str: str
    close_month: Optional[bool] = True

class ApproveLoadRowSchema(BaseModel):
    date: str
    desc: str
    amt: float

class ApproveLoadSchema(BaseModel):
    bank_cd: int
    month_str: str
    rows: list[ApproveLoadRowSchema]

def _excel_serial_to_str(val: str) -> str:
    """Convert Excel numeric date serial (e.g. 46316) to dd/mm/YYYY if plausible."""
    try:
        num = float(val)
        if 30000 <= num <= 70000:
            d = date(1899, 12, 30) + _timedelta(days=int(num))
            return d.strftime("%d/%m/%Y")
    except Exception:
        pass
    return str(val).strip()

def _read_xlsx_workbook(file_bytes: bytes, target_sheet: Optional[str] = None, bank_cd: int = 1):
    """Pure-Python .xlsx reader (zero external deps). Returns (sheet_names, selected_sheet, rows)."""
    ns = {
        "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    with zipfile.ZipFile(io.BytesIO(file_bytes)) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rmap = {r.attrib["Id"]: r.attrib["Target"] for r in rels}

        shared_strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            sst = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in sst.findall("s:si", ns):
                shared_strings.append("".join(t.text or "" for t in si.findall(".//s:t", ns)))

        sheets = []
        for sh in wb.findall(".//s:sheet", ns):
            name = sh.attrib["name"]
            rid = sh.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            sheets.append((name, rmap[rid]))

        sheet_names = [s[0] for s in sheets]
        if not sheet_names:
            raise ValueError("Excel workbook contains no worksheets.")

        # Choose sheet
        chosen_name = None
        if target_sheet and target_sheet in sheet_names:
            chosen_name = target_sheet
        else:
            if bank_cd == 1:
                for nm in sheet_names:
                    low = nm.lower()
                    if "bisb" in low or "islamic" in low:
                        chosen_name = nm
                        break
            if not chosen_name:
                chosen_name = sheet_names[0]

        chosen_target = dict(sheets)[chosen_name]
        if not chosen_target.startswith("xl/"):
            chosen_target = "xl/" + chosen_target.lstrip("/")

        root = ET.fromstring(z.read(chosen_target))
        parsed_rows = []
        for row in root.findall(".//s:sheetData/s:row", ns):
            rnum = int(row.attrib.get("r", 0))
            vals = {}
            for c in row.findall("s:c", ns):
                ref = c.attrib.get("r", "")
                mcol = re.match(r"([A-Z]+)", ref)
                if not mcol:
                    continue
                col = mcol.group(1)
                ctype = c.attrib.get("t")
                v = c.find("s:v", ns)
                if v is not None and v.text is not None:
                    vals[col] = shared_strings[int(v.text)] if ctype == "s" else v.text
                else:
                    is_el = c.find("s:is", ns)
                    if is_el is not None:
                        vals[col] = "".join(x.text or "" for x in is_el.findall(".//s:t", ns))
            if vals:
                parsed_rows.append((rnum, vals))

        return sheet_names, chosen_name, parsed_rows

def _to_float(val) -> float:
    if val is None:
        return 0.0
    s = str(val).replace(",", "").strip()
    if not s or s == "-":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0

def _parse_statement_file(filename: str, file_bytes: bytes, bank_cd: int, month_date: date, keywords: list[str], sheet_name: Optional[str] = None):
    """Parse raw Excel (.xlsx) or CSV bank statement into (ready_rows, excluded_rows, meta)."""
    ext = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    ready_rows = []
    excluded_rows = []
    sheet_names = []
    selected_sheet = None
    parser_profile = "Generic 3-Column CSV"
    raw_total_rows = 0

    if ext == "xlsx":
        sheet_names, selected_sheet, xrows = _read_xlsx_workbook(file_bytes, target_sheet=sheet_name, bank_cd=bank_cd)

        if bank_cd == 1:
            parser_profile = "Bahrain Islamic Bank (BISB) Smart Excel Reader"
            for rnum, vals in xrows:
                raw_date = str(vals.get("A", "")).strip()
                desc = str(vals.get("B", "")).strip()
                debit_raw = vals.get("C", "")
                credit_raw = vals.get("D", "")

                if not raw_date and not desc:
                    continue
                # Skip header row
                if "DATE" in raw_date.upper() or "تاريخ" in raw_date or desc.upper() in ("DESCRIPTION", "NARRATION", "PARTICULARS", "DETAILS"):
                    continue

                raw_total_rows += 1
                p_date = _excel_serial_to_str(raw_date)
                debit = _to_float(debit_raw)
                credit = _to_float(credit_raw)
                upper_desc = desc.upper()

                # 1. Exclude Debit / Outgoing / Zero Credit rows (e.g. S/O To: ... with Debit > 0, Credit = 0)
                if credit <= 0:
                    excluded_rows.append({
                        "row_num": rnum,
                        "date": p_date,
                        "raw_desc": desc,
                        "debit": round(debit, 3),
                        "credit": round(credit, 3),
                        "reason_code": "DEBIT_OR_ZERO",
                        "reason_label": "Debit / Outgoing / Zero Credit"
                    })
                    continue

                # 2. Exclude Fawateer payments
                if "FAWATEER" in upper_desc:
                    excluded_rows.append({
                        "row_num": rnum,
                        "date": p_date,
                        "raw_desc": desc,
                        "debit": round(debit, 3),
                        "credit": round(credit, 3),
                        "reason_code": "FAWATEER",
                        "reason_label": "Fawateer Payment (Excluded)"
                    })
                    continue

                # 3. Standing Order: TFR:0000000005-Recurring - ...
                m_tfr = re.match(r"^TFR:0*(\d+)-", desc, re.IGNORECASE)
                if m_tfr:
                    so_code = m_tfr.group(1) or "0"
                    ready_rows.append({
                        "row_num": rnum,
                        "date": p_date,
                        "desc": so_code,
                        "raw_desc": desc,
                        "amt": round(credit, 3),
                        "source_type": "SO"
                    })
                    continue

                # 4. Fawri / Benefit Direct Transfers
                if "FAWRI" in upper_desc or "BENEFIT" in upper_desc:
                    ready_rows.append({
                        "row_num": rnum,
                        "date": p_date,
                        "desc": "Fawri",
                        "raw_desc": desc,
                        "amt": round(credit, 3),
                        "source_type": "FAWRI"
                    })
                    continue

                # 5. Exclude other non-SO credit rows (CASH DEPOSIT, CHEQUE, etc.)
                excluded_rows.append({
                    "row_num": rnum,
                    "date": p_date,
                    "raw_desc": desc,
                    "debit": round(debit, 3),
                    "credit": round(credit, 3),
                    "reason_code": "NON_SO",
                    "reason_label": "Cash Deposit / Cheque / Other"
                })
        else:
            parser_profile = "Generic 3-Column Excel Reader"
            for rnum, vals in xrows:
                raw_date = str(vals.get("A", "")).strip()
                desc = str(vals.get("B", "")).strip()
                amt_raw = vals.get("C", "")
                if not raw_date and not desc:
                    continue
                if "DATE" in raw_date.upper() or "تاريخ" in raw_date or "DESC" in desc.upper():
                    continue
                raw_total_rows += 1
                p_date = _excel_serial_to_str(raw_date)
                amt = _to_float(amt_raw)
                if amt <= 0:
                    excluded_rows.append({
                        "row_num": rnum, "date": p_date, "raw_desc": desc,
                        "debit": 0.0, "credit": round(amt, 3),
                        "reason_code": "DEBIT_OR_ZERO", "reason_label": "Zero / Invalid Amount"
                    })
                    continue
                ready_rows.append({
                    "row_num": rnum, "date": p_date, "desc": desc, "raw_desc": desc,
                    "amt": round(amt, 3), "source_type": "GENERIC"
                })

    elif ext == "csv":
        content = file_bytes.decode("utf-8-sig", errors="ignore")
        reader = csv.reader(io.StringIO(content))
        for idx, line in enumerate(reader, start=1):
            if not line or len(line) < 2:
                continue
            if "DATE" in line[0].upper() or "تاريخ" in line[0] or "DESC" in line[1].upper():
                continue
            raw_total_rows += 1
            if len(line) >= 3:
                p_date, desc, amt_str = line[0].strip(), line[1].strip(), line[2].strip()
            else:
                p_date, desc, amt_str = month_date.strftime("17/%m/%Y"), line[0].strip(), line[1].strip()
            amt = _to_float(amt_str)
            if amt <= 0:
                excluded_rows.append({
                    "row_num": idx, "date": p_date, "raw_desc": desc,
                    "debit": 0.0, "credit": round(amt, 3),
                    "reason_code": "DEBIT_OR_ZERO", "reason_label": "Zero / Invalid Amount"
                })
                continue
            ready_rows.append({
                "row_num": idx, "date": p_date, "desc": desc, "raw_desc": desc,
                "amt": round(amt, 3), "source_type": "CSV"
            })
    else:
        raise ValueError("Unsupported file format. Please upload an Excel (.xlsx) or CSV (.csv) file.")

    return ready_rows, excluded_rows, {
        "file_type": ext.upper(),
        "sheet_names": sheet_names,
        "selected_sheet": selected_sheet,
        "parser_profile": parser_profile,
        "raw_total_rows": raw_total_rows,
    }

async def _evaluate_statement_rows_dry_run(db: AsyncSession, bank_cd: int, month_date: date, ready_rows: list[dict], keywords: list[str], based_code: int):
    """Fast in-memory dry-run matching against donor_item and money_trans (zero DB writes)."""
    so_res = await db.execute(text("""
        SELECT di.donor_no, di.item_no, di.donation_start_date, di.monthly_pay, di.so_id,
               di.sort_field, di.alt_so_code,
               COALESCE(NULLIF(TRIM(dm.donor_ename), ''), dm.donor_name) AS donor_name
        FROM donor_item di
        LEFT JOIN donor_master dm ON dm.donor_no = di.donor_no
        WHERE di.bank2_cd = :bank_cd AND di.status_no = 1
    """), {"bank_cd": bank_cd})

    so_map: dict[str, list[dict]] = {}
    for r in so_res:
        m = r._mapping
        key_raw = m["sort_field"] if based_code == 1 else m["alt_so_code"]
        if key_raw is None:
            continue
        k = str(key_raw).strip().upper()
        if not k:
            continue
        so_map.setdefault(k, []).append({
            "donor_no": m["donor_no"],
            "item_no": int(m["item_no"]) if str(m["item_no"]).isdigit() else 1,
            "donation_start_date": m["donation_start_date"].strftime("%Y-%m-%d") if m["donation_start_date"] else "",
            "monthly_pay": float(m["monthly_pay"] or 0),
            "so_id": m["so_id"],
            "donor_name": m["donor_name"] or "",
        })

    mt_res = await db.execute(text("""
        SELECT so_id, st_order_no, alt_st_no
        FROM money_trans
        WHERE bank_cd = :bank_cd AND month_year = :m_date
    """), {"bank_cd": bank_cd, "m_date": month_date})
    mt_counts: dict[tuple[int, str], int] = {}
    for r in mt_res:
        code_val = r[1] if based_code == 1 else r[2]
        if code_val is not None:
            k = (int(r[0]), str(code_val).strip().upper())
            mt_counts[k] = mt_counts.get(k, 0) + 1

    evaluated = []
    code_counts: dict[str, int] = {}
    for idx, r in enumerate(ready_rows, start=1):
        pay_date_str = str(r.get("date", "")).strip()
        desc = str(r.get("desc", "")).strip()
        raw_desc = str(r.get("raw_desc", desc)).strip()
        amt = round(float(r.get("amt", 0.0)), 3)
        upper_desc = desc.upper()

        is_cash = any(kw in upper_desc for kw in keywords)
        cash_deposit = 1 if is_cash else 2
        st_order_no = None if is_cash else desc

        sys_found = 0
        sys_amt = None
        donor_no = None
        donor_name = ""
        item_no = None
        start_date = ""
        so_id = None
        money_trans_found = 0

        if st_order_no:
            code_key = st_order_no.strip().upper()
            code_counts[st_order_no] = code_counts.get(st_order_no, 0) + 1
            matches = so_map.get(code_key, [])
            sys_found = len(matches)
            if sys_found == 1:
                m = matches[0]
                donor_no = m["donor_no"]
                donor_name = m["donor_name"]
                item_no = m["item_no"]
                start_date = m["donation_start_date"]
                sys_amt = round(m["monthly_pay"], 3)
                so_id = m["so_id"]
                money_trans_found = mt_counts.get((int(so_id), code_key), 0)

        amt_mismatch = (cash_deposit == 2 and sys_found == 1 and sys_amt is not None and abs(amt - sys_amt) > 0.0005)
        evaluated.append({
            "idx": idx,
            "row_num": r.get("row_num", idx),
            "bank_stmnt_month": pay_date_str,
            "bank_stmnt_paydesc": desc,
            "raw_desc": raw_desc,
            "bank_stmnt_payamt": amt,
            "cash_deposit": cash_deposit,
            "st_order_no": st_order_no,
            "sys_found": sys_found,
            "sys_amt": sys_amt,
            "money_trans_found": money_trans_found,
            "money_trans_status": 2,
            "so_id": so_id,
            "donor_no": donor_no,
            "donor_name": donor_name,
            "donor_ename": donor_name,
            "item_no": item_no,
            "donation_start_date": start_date,
            "amt_mismatch": amt_mismatch,
        })

    # Attach duplicate flag
    for item in evaluated:
        c = item["st_order_no"]
        item["is_duplicate"] = bool(item["cash_deposit"] == 2 and c and code_counts.get(c, 0) > 1)

    so_rows = [r for r in evaluated if r["cash_deposit"] == 2]
    cash_rows = [r for r in evaluated if r["cash_deposit"] != 2]

    so_in_bank = len(so_rows)
    so_in_sys = sum(1 for r in so_rows if r["sys_found"] == 1)
    not_in_sys = sum(1 for r in so_rows if r["sys_found"] == 0)
    multi_in_sys = sum(1 for r in so_rows if r["sys_found"] > 1)
    in_money_trans = sum(1 for r in so_rows if r["sys_found"] == 1 and r["money_trans_found"] == 1)
    matched_no_trans = sum(1 for r in so_rows if r["sys_found"] == 1 and r["money_trans_found"] == 0)
    duplicated_in_bank = sum(1 for r in so_rows if r["is_duplicate"])
    amt_mismatch_count = sum(1 for r in so_rows if r["amt_mismatch"])
    cannot_update = not_in_sys + multi_in_sys + matched_no_trans

    sum_so_amt = round(sum(r["bank_stmnt_payamt"] for r in so_rows), 3)
    sum_cash_amt = round(sum(r["bank_stmnt_payamt"] for r in cash_rows), 3)
    sum_dup_amt = round(sum(r["bank_stmnt_payamt"] for r in so_rows if r["is_duplicate"]), 3)
    total_loaded_amt = round(sum_so_amt + sum_cash_amt, 3)
    potential_pct = round((in_money_trans / so_in_bank * 100), 1) if so_in_bank > 0 else 0.0

    indicators = {
        "so_in_bank": so_in_bank,
        "so_in_sys": so_in_sys,
        "not_in_sys": not_in_sys,
        "multi_in_sys": multi_in_sys,
        "duplicated_in_bank": duplicated_in_bank,
        "cannot_update": cannot_update,
        "unknown_count": not_in_sys,
        "in_money_trans": in_money_trans,
        "matched_no_trans": matched_no_trans,
        "amt_mismatch_count": amt_mismatch_count,
        "fawri_count": len(cash_rows),
        "sum_so_amt": sum_so_amt,
        "sum_cash_amt": sum_cash_amt,
        "sum_dup_amt": sum_dup_amt,
        "total_loaded_amt": total_loaded_amt,
        "potential_update_pct": potential_pct,
        "updated_count": 0,
    }
    return evaluated, indicators

@app.get("/bank-reconcile", response_class=HTMLResponse)
async def bank_reconcile_screen(request: Request):
    return templates.TemplateResponse("bank_statement_reconcile.html", {"request": request})

async def _process_and_insert_statement_rows(db: AsyncSession, bank_cd: int, month_date: date, raw_rows: list[dict], user_nm: str = "ADMIN"):
    """ينفذ منطق التريجر MANIPULATE_DATA بدقة: يميز النقدي/فوري عن الاستقطاع ويطابق بالكود الأصلي أو البديل"""
    bank_res = await db.execute(
        text("SELECT auto_so_based_code, COALESCE(fawri_keywords, 'FAWRI,CASH,BENEFIT') FROM lkp_banks WHERE bank_cd = :b"),
        {"b": bank_cd}
    )
    b_row = bank_res.first()
    based_code = b_row[0] if b_row else 1
    keywords = [k.strip().upper() for k in (b_row[1] if b_row else "FAWRI,CASH").split(",") if k.strip()]

    evaluated, _ = await _evaluate_statement_rows_dry_run(db, bank_cd, month_date, raw_rows, keywords, based_code)

    ins_q = text("""
        INSERT INTO bank_statement_load (
            bank_cd, money_trans_month, bank_stmnt_month, bank_stmnt_paydesc,
            bank_stmnt_payamt, cash_deposit, st_order_no, sys_found, sys_amt,
            money_trans_found, money_trans_status, so_id, donor_no, item_no,
            donation_start_date, user_nm
        ) VALUES (
            :bank_cd, :m_date, :p_date, :desc,
            :amt, :cash_deposit, :st_order_no, :sys_found, :sys_amt,
            :mt_found, 2, :so_id, :donor_no, :item_no,
            :start_date, :user_nm
        )
    """)

    for item in evaluated:
        start_dt = datetime.strptime(item["donation_start_date"], "%Y-%m-%d").date() if item["donation_start_date"] else None
        await db.execute(ins_q, {
            "bank_cd": bank_cd,
            "m_date": month_date,
            "p_date": item["bank_stmnt_month"] or month_date.strftime("%d/%m/%Y"),
            "desc": item["bank_stmnt_paydesc"],
            "amt": item["bank_stmnt_payamt"],
            "cash_deposit": item["cash_deposit"],
            "st_order_no": item["st_order_no"],
            "sys_found": item["sys_found"],
            "sys_amt": item["sys_amt"],
            "mt_found": item["money_trans_found"],
            "so_id": item["so_id"],
            "donor_no": item["donor_no"],
            "item_no": item["item_no"],
            "start_date": start_dt,
            "user_nm": user_nm,
        })

    await db.execute(text("DELETE FROM last_bank_statement"))
    await db.execute(text("INSERT INTO last_bank_statement (bank_cd, month_year) VALUES (:b, :m)"), {"b": bank_cd, "m": month_date})

@app.get("/api/bank-reconcile/data")
async def get_bank_reconcile_data(bank_cd: int = 1, month_str: str = "2026-11", db: AsyncSession = Depends(get_db)):
    month_date = datetime.strptime(f"{month_str}-01", "%Y-%m-%d").date()

    banks_res = await db.execute(text(ACTIVE_SO_BANKS_SQL))
    banks = [dict(r._mapping) for r in banks_res]

    closed_res = await db.execute(
        text("SELECT 1 FROM bankmonthly_stmntupd WHERE bank_cd = :b AND month_year = :m"),
        {"b": bank_cd, "m": month_date}
    )
    is_closed = closed_res.first() is not None

    rows_res = await db.execute(text("""
        SELECT l.*,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_ename
        FROM bank_statement_load l
        LEFT JOIN donor_master d ON l.donor_no = d.donor_no
        WHERE l.bank_cd = :b AND l.money_trans_month = :m
        ORDER BY l.trans_id ASC
    """), {"b": bank_cd, "m": month_date})

    rows = []
    code_counts = {}
    for r in rows_res:
        item = dict(r._mapping)
        item["bank_stmnt_payamt"] = float(item["bank_stmnt_payamt"] or 0)
        item["sys_amt"] = float(item["sys_amt"]) if item["sys_amt"] is not None else None
        item["money_trans_month"] = item["money_trans_month"].strftime("%Y-%m-%d") if item["money_trans_month"] else ""
        item["donation_start_date"] = item["donation_start_date"].strftime("%Y-%m-%d") if item["donation_start_date"] else ""
        item["time_stamp"] = item["time_stamp"].strftime("%Y-%m-%d") if item["time_stamp"] else ""
        if item["cash_deposit"] == 2 and item["st_order_no"]:
            code_counts[item["st_order_no"]] = code_counts.get(item["st_order_no"], 0) + 1
        rows.append(item)

    # حساب مؤشرات ونتائج المطابقة
    so_rows = [r for r in rows if r["cash_deposit"] == 2]
    cash_rows = [r for r in rows if r["cash_deposit"] != 2]

    so_in_bank = len(so_rows)
    so_in_sys = sum(1 for r in so_rows if r["sys_found"] == 1)
    not_in_sys = sum(1 for r in so_rows if r["sys_found"] == 0)
    in_money_trans = sum(1 for r in so_rows if r["sys_found"] == 1 and r["money_trans_found"] == 1)
    matched_no_trans = sum(1 for r in so_rows if r["sys_found"] == 1 and r["money_trans_found"] == 0)
    duplicated_in_bank = sum(1 for r in so_rows if code_counts.get(r["st_order_no"], 0) > 1)
    cannot_update = not_in_sys + matched_no_trans
    updated_count = sum(1 for r in so_rows if r["money_trans_status"] == 1)

    sum_so_amt = round(sum(r["bank_stmnt_payamt"] for r in so_rows), 3)
    sum_cash_amt = round(sum(r["bank_stmnt_payamt"] for r in cash_rows), 3)
    sum_dup_amt = round(sum(r["bank_stmnt_payamt"] for r in so_rows if code_counts.get(r["st_order_no"], 0) > 1), 3)
    total_loaded_amt = round(sum_so_amt + sum_cash_amt, 3)
    potential_pct = round((in_money_trans / so_in_bank * 100), 1) if so_in_bank > 0 else 0.0

    indicators = {
        "so_in_bank": so_in_bank,
        "so_in_sys": so_in_sys,
        "not_in_sys": not_in_sys,
        "duplicated_in_bank": duplicated_in_bank,
        "cannot_update": cannot_update,
        "unknown_count": not_in_sys,
        "in_money_trans": in_money_trans,
        "matched_no_trans": matched_no_trans,
        "sum_so_amt": sum_so_amt,
        "sum_cash_amt": sum_cash_amt,
        "sum_dup_amt": sum_dup_amt,
        "total_loaded_amt": total_loaded_amt,
        "potential_update_pct": potential_pct,
        "updated_count": updated_count
    }

    return {"banks": banks, "is_closed": is_closed, "rows": rows, "indicators": indicators}

@app.post("/api/bank-reconcile/analyze")
async def analyze_bank_statement(
    bank_cd: int = Form(...),
    month_str: str = Form(...),
    file: UploadFile = File(...),
    sheet_name: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db)
):
    """المرحلة 1 (Analyzer): فحص وتحليل ملف البنك الخام (Excel/CSV) ومطابقته تجريبياً بدون أي تعديل في قاعدة البيانات"""
    month_date = datetime.strptime(f"{month_str}-01", "%Y-%m-%d").date()

    bank_res = await db.execute(
        text("SELECT bank_e_desc, auto_so_based_code, COALESCE(fawri_keywords, 'FAWRI,CASH,BENEFIT') FROM lkp_banks WHERE bank_cd = :b"),
        {"b": bank_cd}
    )
    b_row = bank_res.first()
    bank_name = b_row[0] if b_row else f"Bank #{bank_cd}"
    based_code = b_row[1] if b_row else 1
    keywords = [k.strip().upper() for k in (b_row[2] if b_row else "FAWRI,CASH").split(",") if k.strip()]

    file_bytes = await file.read()
    try:
        ready_rows, excluded_rows, meta = _parse_statement_file(
            file.filename or "statement.xlsx", file_bytes, bank_cd, month_date, keywords, sheet_name=sheet_name
        )
    except Exception as ex:
        raise HTTPException(status_code=400, detail=f"Failed to parse bank statement file: {ex}")

    evaluated, indicators = await _evaluate_statement_rows_dry_run(db, bank_cd, month_date, ready_rows, keywords, based_code)

    # Check if statement already exists or month is closed
    existing_cnt = (await db.execute(
        text("SELECT COUNT(*) FROM bank_statement_load WHERE bank_cd = :b AND money_trans_month = :m"),
        {"b": bank_cd, "m": month_date}
    )).scalar() or 0
    is_closed = (await db.execute(
        text("SELECT 1 FROM bankmonthly_stmntupd WHERE bank_cd = :b AND month_year = :m"),
        {"b": bank_cd, "m": month_date}
    )).first() is not None

    # Breakdown of excluded rows
    excl_counts = {"DEBIT_OR_ZERO": 0, "FAWATEER": 0, "NON_SO": 0}
    excl_amt = 0.0
    for ex_r in excluded_rows:
        rc = ex_r.get("reason_code", "NON_SO")
        excl_counts[rc] = excl_counts.get(rc, 0) + 1
        excl_amt += float(ex_r.get("credit") or 0) + float(ex_r.get("debit") or 0)

    # Smart warnings
    warnings = []
    if is_closed:
        warnings.append({"level": "error", "text": f"Month {month_str} is CLOSED for {bank_name}. Reopen the month before approving."})
    if existing_cnt > 0:
        warnings.append({"level": "warning", "text": f"There are already {existing_cnt} row(s) loaded in Reconciliation for {bank_name} ({month_str}). Delete the existing statement first before loading a new one."})
    if indicators["so_in_bank"] == 0:
        warnings.append({"level": "error", "text": "No Standing Order rows were detected in the selected sheet/file. Please verify the selected Bank or Worksheet."})
    if evaluated:
        # Detect date month mismatch (informational warning)
        expected_mon_abbr = month_date.strftime("%b").upper()
        expected_mon_num = month_date.strftime("/%m/")
        sample_dates = [str(r.get("bank_stmnt_month", "")).upper() for r in evaluated[:30] if r.get("bank_stmnt_month")]
        if sample_dates and not any(expected_mon_abbr in d or expected_mon_num in d for d in sample_dates):
            warnings.append({
                "level": "info",
                "text": f"Statement dates (e.g. '{sample_dates[0]}') appear to differ from the selected Reconciliation Month ({month_str}). You may still proceed if this is intentional."
            })

    return {
        "filename": file.filename,
        "bank_cd": bank_cd,
        "bank_name": bank_name,
        "month_str": month_str,
        "is_closed": is_closed,
        "already_loaded_count": existing_cnt,
        "meta": meta,
        "warnings": warnings,
        "excluded_summary": {
            "total": len(excluded_rows),
            "fawateer": excl_counts.get("FAWATEER", 0),
            "debit_or_zero": excl_counts.get("DEBIT_OR_ZERO", 0),
            "non_so": excl_counts.get("NON_SO", 0),
            "total_amt": round(excl_amt, 3),
        },
        "indicators": indicators,
        "ready_rows": evaluated,
        "excluded_rows": excluded_rows,
    }

@app.post("/api/bank-reconcile/approve-load")
async def approve_and_load_statement(payload: ApproveLoadSchema, request: Request, db: AsyncSession = Depends(get_db)):
    """المرحلة 2: اعتماد نتيجة الـ Analyzer وإدراج الصفوف المعتمدة في bank_statement_load للبدء في المطابقة والتحديث"""
    month_date = datetime.strptime(f"{payload.month_str}-01", "%Y-%m-%d").date()

    is_closed = (await db.execute(
        text("SELECT 1 FROM bankmonthly_stmntupd WHERE bank_cd = :b AND month_year = :m"),
        {"b": payload.bank_cd, "m": month_date}
    )).first() is not None
    if is_closed:
        raise HTTPException(status_code=400, detail="This month is closed for the selected bank. Reopen it first.")

    existing_cnt = (await db.execute(
        text("SELECT COUNT(*) FROM bank_statement_load WHERE bank_cd = :b AND money_trans_month = :m"),
        {"b": payload.bank_cd, "m": month_date}
    )).scalar() or 0
    if existing_cnt > 0:
        raise HTTPException(status_code=409, detail=f"Statement already loaded ({existing_cnt} rows). Please delete the existing statement in Step 2 first.")

    if not payload.rows:
        raise HTTPException(status_code=400, detail="No rows to load.")

    user_info = getattr(request.state, "user", None) or {}
    user_nm = str(user_info.get("username") or "ADMIN")[:30]

    raw_rows = [{"date": r.date, "desc": r.desc, "amt": r.amt} for r in payload.rows]
    await _process_and_insert_statement_rows(db, payload.bank_cd, month_date, raw_rows, user_nm=user_nm)
    await db.commit()
    return {"status": "success", "loaded_count": len(raw_rows)}

@app.post("/api/bank-reconcile/upload-csv")
async def upload_bank_csv(
    request: Request,
    bank_cd: int = Form(...),
    month_str: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    month_date = datetime.strptime(f"{month_str}-01", "%Y-%m-%d").date()
    content = (await file.read()).decode("utf-8-sig", errors="ignore")
    reader = csv.reader(io.StringIO(content))

    raw_rows = []
    for line in reader:
        if not line or len(line) < 2:
            continue
        # يتخطى سطر العناوين إن وجد
        if "DATE" in line[0].upper() or "تاريخ" in line[0] or "DESC" in line[1].upper():
            continue
        if len(line) >= 3:
            p_date, desc, amt_str = line[0], line[1], line[2]
        else:
            p_date, desc, amt_str = month_date.strftime("17/%m/%Y"), line[0], line[1]
        try:
            amt = float(str(amt_str).replace(",", "").strip())
        except ValueError:
            continue
        raw_rows.append({"date": p_date, "desc": desc, "amt": amt})

    user_info = getattr(request.state, "user", None) or {}
    user_nm = str(user_info.get("username") or "ADMIN")[:30]
    await _process_and_insert_statement_rows(db, bank_cd, month_date, raw_rows, user_nm=user_nm)
    await db.commit()
    return {"status": "success", "loaded_count": len(raw_rows)}

@app.post("/api/bank-reconcile/load-sample")
async def load_sample_statement_for_testing(payload: ReconcileActionSchema, db: AsyncSession = Depends(get_db)):
    """يولد كشف حساب تجريبي من الاستقطاعات النشطة للبنك المحدد + حركة FAWRI لتجربة المطابقة فوراً"""
    month_date = datetime.strptime(f"{payload.month_str}-01", "%Y-%m-%d").date()

    # نتأكد أولاً من وجود حركات الشهر في MONEY_TRANS
    await update_bank_codes_and_missing(BankAuditActionSchema(bank_cd=payload.bank_cd, month_str=payload.month_str), db)

    bank_res = await db.execute(text("SELECT auto_so_based_code FROM lkp_banks WHERE bank_cd = :b"), {"b": payload.bank_cd})
    based_code = bank_res.scalar() or 1

    so_res = await db.execute(text("""
        SELECT sort_field, alt_so_code, monthly_pay
        FROM donor_item
        WHERE bank2_cd = :b AND status_no = 1
    """), {"b": payload.bank_cd})

    raw_rows = []
    for r in so_res:
        code = r[0] if based_code == 1 else (r[1] or r[0])
        if code:
            raw_rows.append({
                "date": month_date.strftime("17/%m/%Y"),
                "desc": str(code).strip(),
                "amt": float(r[2])
            })

    # إضافة إيداع فوري مباشر (FAWRI) لاختبار فرز النقدي عن الاستقطاعات
    raw_rows.append({
        "date": month_date.strftime("18/%m/%Y"),
        "desc": "FAWRI+ DIRECT CHARITY TRANSFER",
        "amt": 25.000
    })

    await _process_and_insert_statement_rows(db, payload.bank_cd, month_date, raw_rows)
    await db.commit()
    return {"status": "success", "loaded_count": len(raw_rows)}

@app.post("/api/bank-reconcile/confirm-update")
async def confirm_reconcile_update(payload: ReconcileActionSchema, request: Request, db: AsyncSession = Depends(get_db)):
    """يحول حالة الأقساط المطابقة في MONEY_TRANS إلى مسدد (1) ويحدّث قيمة الاستقطاع في DONOR_ITEM و MONEY_TRANS إذا اختلفت عن قيمة البنك"""
    month_date = datetime.strptime(f"{payload.month_str}-01", "%Y-%m-%d").date()
    user_info = getattr(request.state, "user", None) or {}
    user_nm = str(user_info.get("username") or "ADMIN")[:30]

    # 1. Update MONEY_TRANS: mark Paid (1) and sync paid_sum with bank_stmnt_payamt when different
    upd_money_trans = text("""
        UPDATE money_trans m
        SET status_no = 1,
            paid_sum = CASE WHEN l.bank_stmnt_payamt > 0 THEN l.bank_stmnt_payamt ELSE m.paid_sum END,
            bank_statmnt_transid = l.trans_id,
            bank_statmnt_transdate = CURRENT_TIMESTAMP,
            bank_statmnt_trnauser = :user_nm
        FROM bank_statement_load l
        WHERE l.bank_cd = :b
          AND l.money_trans_month = :m
          AND l.cash_deposit = 2
          AND l.sys_found = 1
          AND l.money_trans_found = 1
          AND m.so_id = l.so_id
          AND m.month_year = l.money_trans_month
          AND m.bank_cd = l.bank_cd
    """)
    res = await db.execute(upd_money_trans, {"b": payload.bank_cd, "m": month_date, "user_nm": user_nm})

    # 2. Update DONOR_ITEM (جدول الاستقطاعات) when bank amount differs from monthly_pay
    upd_donor_item = text("""
        UPDATE donor_item di
        SET monthly_pay = l.bank_stmnt_payamt
        FROM bank_statement_load l
        WHERE l.bank_cd = :b
          AND l.money_trans_month = :m
          AND l.cash_deposit = 2
          AND l.sys_found = 1
          AND l.money_trans_found = 1
          AND l.bank_stmnt_payamt > 0
          AND di.so_id = l.so_id
          AND di.monthly_pay IS DISTINCT FROM l.bank_stmnt_payamt
    """)
    res_di = await db.execute(upd_donor_item, {"b": payload.bank_cd, "m": month_date})

    # 3. Mark rows as updated in bank_statement_load (and sync sys_amt)
    await db.execute(text("""
        UPDATE bank_statement_load
        SET money_trans_status = 1,
            sys_amt = CASE WHEN bank_stmnt_payamt > 0 THEN bank_stmnt_payamt ELSE sys_amt END
        WHERE bank_cd = :b AND money_trans_month = :m
          AND cash_deposit = 2 AND sys_found = 1 AND money_trans_found = 1
    """), {"b": payload.bank_cd, "m": month_date})

    await db.commit()
    return {
        "status": "success",
        "updated_count": res.rowcount,
        "amt_updated_so_count": res_di.rowcount,
    }

@app.post("/api/bank-reconcile/delete-statement")
async def delete_loaded_statement(payload: ReconcileActionSchema, db: AsyncSession = Depends(get_db)):
    """يحذف القائمة المحملة ويقوم التريجر trg_rollback_money_trans_on_delete بإرجاع الحركات إلى غير مسدد تلقائياً"""
    month_date = datetime.strptime(f"{payload.month_str}-01", "%Y-%m-%d").date()
    await db.execute(
        text("DELETE FROM bank_statement_load WHERE bank_cd = :b AND money_trans_month = :m"),
        {"b": payload.bank_cd, "m": month_date}
    )
    await db.commit()
    return {"status": "success"}

@app.post("/api/bank-reconcile/toggle-lock")
async def toggle_month_lock_status(payload: ReconcileActionSchema, request: Request, db: AsyncSession = Depends(get_db)):
    """إغلاق الشهر في جدول BANKMONTHLY_STMNTUPD أو إعادة فتحه"""
    month_date = datetime.strptime(f"{payload.month_str}-01", "%Y-%m-%d").date()
    user_info = getattr(request.state, "user", None) or {}
    user_nm = str(user_info.get("username") or "ADMIN")[:30]
    if payload.close_month:
        sum_res = await db.execute(
            text("SELECT COALESCE(SUM(bank_stmnt_payamt), 0) FROM bank_statement_load WHERE bank_cd = :b AND money_trans_month = :m"),
            {"b": payload.bank_cd, "m": month_date}
        )
        total_amt = sum_res.scalar() or 0
        await db.execute(text("""
            INSERT INTO bankmonthly_stmntupd (bank_cd, month_year, updated_by, update_date, updated_amt)
            VALUES (:b, :m, :user_nm, CURRENT_TIMESTAMP, :amt)
            ON CONFLICT (bank_cd, month_year) DO NOTHING
        """), {"b": payload.bank_cd, "m": month_date, "user_nm": user_nm, "amt": total_amt})
    else:
        await db.execute(
            text("DELETE FROM bankmonthly_stmntupd WHERE bank_cd = :b AND month_year = :m"),
            {"b": payload.bank_cd, "m": month_date}
        )
    await db.commit()
    return {"status": "success"}

# ----------------- المرحلة 5: شاشة متابعة الاستقطاعات المتأخرة وتصدير كشف المتابعة -----------------
from fastapi.responses import StreamingResponse

class FollowupCreateSchema(BaseModel):
    donor_no: int
    call_date: date
    call_time: Optional[str] = ""
    contact_method: int = 1
    call_result_cd: int
    delay_reason_cd: int = 1
    call_result_notes: Optional[str] = ""
    next_followup_date: Optional[date] = None

    @field_validator("next_followup_date", mode="before")
    @classmethod
    def clean_next_fu(cls, v: Any):
        if v == "" or v is None:
            return None
        return v

class ItemFollowupCreateSchema(BaseModel):
    so_id: int
    donor_no: int
    item_no: Optional[str] = "1"
    donation_start_date: Optional[str] = None
    call_date: date
    call_time: Optional[str] = ""
    contact_method: int = 1
    call_result_cd: int
    delay_reason_cd: int = 1
    call_result_notes: Optional[str] = ""
    delayed_months: Optional[int] = 0
    last_paid_month: Optional[str] = None
    next_followup_date: Optional[date] = None

    @field_validator("next_followup_date", mode="before")
    @classmethod
    def clean_next_fu(cls, v: Any):
        if v == "" or v is None:
            return None
        return v

class FollowupContactUpdateSchema(BaseModel):
    donor_no: int
    address_type: Optional[int] = 1
    donor_flat: Optional[Any] = None
    donor_building: Optional[str] = ""
    donor_road: Optional[str] = ""
    donor_block: Optional[Any] = None
    donor_p_box: Optional[Any] = None
    donor_tel1: Optional[str] = ""
    donor_tel2: Optional[str] = ""
    donor_mobile: Optional[str] = ""

@app.get("/followup", response_class=HTMLResponse)
async def donor_followup_screen(request: Request):
    return templates.TemplateResponse("donor_followup.html", {"request": request})

async def _fetch_single_followup_donor(db: AsyncSession, donor_no: Optional[int]) -> Optional[dict]:
    if not donor_no:
        return None
    d_res = await db.execute(text("""
        SELECT d.donor_no,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_ename,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name,
               COALESCE(d.donor_cpr, '') AS donor_cpr,
               COALESCE(d.gen_cd, 1) AS gen_cd,
               COALESCE(d.status_no, 1) AS status_no,
               COALESCE(d.address_type, 1) AS address_type,
               d.donor_flat,
               COALESCE(d.donor_building, '') AS donor_building,
               COALESCE(d.donor_road, '') AS donor_road,
               d.donor_block,
               d.donor_p_box,
               COALESCE(d.donor_tel1, '') AS donor_tel1,
               COALESCE(d.donor_tel2, '') AS donor_tel2,
               COALESCE(d.donor_mobile, '') AS donor_mobile,
               COALESCE(NULLIF(TRIM(t.etown_nm), ''), t.town_nm, '') AS town_name
        FROM donor_master d
        LEFT JOIN lkp_towns t ON d.donor_block = t.block_cd
        WHERE d.donor_no = :dno
    """), {"dno": int(donor_no)})
    d_row = d_res.first()
    if not d_row:
        return None
    d = dict(d_row._mapping)

    so_res = await db.execute(text("""
        SELECT so_id,
               donor_no,
               item_no,
               item_desc,
               COALESCE(NULLIF(TRIM(item_e_desc), ''), item_desc) AS item_e_desc,
               COALESCE(TO_CHAR(donation_start_date, 'YYYY-MM-DD'), '') AS donation_start_date,
               COALESCE(TO_CHAR(donation_expected_edate, 'YYYY-MM-DD'), '') AS donation_expected_edate,
               monthly_pay::float8 AS monthly_pay,
               bank2_cd,
               COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc) AS bank_e_desc,
               COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc) AS bank_desc,
               COALESCE(donor_acc_no, '') AS donor_acc_no,
               COALESCE(sort_field, '') AS sort_field,
               COALESCE(alt_so_code, '') AS alt_so_code,
               (through_form = 1) AS through_form,
               status_no,
               COALESCE(TO_CHAR(last_paid_month, 'YYYY-MM-DD'), '') AS last_paid_month,
               actual_delay_months,
               actual_delay_months AS delay_months,
               virtual_delay_months,
               payment_notes,
               last_followup_summary
        FROM vw_standing_orders_summary
        WHERE donor_no = :dno
        ORDER BY so_id ASC
    """), {"dno": int(donor_no)})
    items = [dict(r._mapping) for r in so_res]

    f_res = await db.execute(text("""
        SELECT f.trans_id,
               f.donor_no,
               COALESCE(TO_CHAR(f.call_date, 'YYYY-MM-DD'), '') AS call_date,
               COALESCE(TO_CHAR(f.next_followup_date, 'YYYY-MM-DD'), '') AS next_followup_date,
               COALESCE(f.call_time, '') AS call_time,
               COALESCE(f.call_by, '') AS call_by,
               f.call_result_cd,
               f.delay_reason_cd,
               COALESCE(f.contact_method, 1) AS contact_method,
               COALESCE(f.call_result_notes, '') AS call_result_notes,
               COALESCE(TO_CHAR(f.append_date, 'YYYY-MM-DD'), '') AS append_date,
               COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS result_nm,
               COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS result_enm,
               COALESCE(r.risk_subscore, 55) AS risk_subscore,
               COALESCE(r.risk_multiplier, 1.00) AS risk_multiplier,
               COALESCE(r.risk_escalates_on_stale, TRUE) AS risk_escalates_on_stale,
               COALESCE(NULLIF(TRIM(dr.reason_enm), ''), dr.reason_nm, '-') AS reason_nm,
               COALESCE(NULLIF(TRIM(dr.reason_enm), ''), dr.reason_nm, '-') AS reason_enm,
               CASE COALESCE(f.contact_method, 1)
                   WHEN 1 THEN 'Phone Call'
                   WHEN 2 THEN 'SMS'
                   WHEN 3 THEN 'Email'
                   WHEN 4 THEN 'WhatsApp'
                   ELSE 'Phone Call'
               END AS contact_method_nm
        FROM donor_followup f
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        LEFT JOIN lkp_delay_reasons dr ON f.delay_reason_cd = dr.reason_cd
        WHERE f.donor_no = :dno
        ORDER BY f.call_date DESC, f.trans_id DESC
    """), {"dno": int(donor_no)})
    followups = [dict(r._mapping) for r in f_res]

    item_f_res = await db.execute(text("""
        SELECT f.trans_id,
               f.so_id,
               f.donor_no,
               COALESCE(f.item_no, '') AS item_no,
               COALESCE(TO_CHAR(f.donation_start_date, 'YYYY-MM-DD'), '') AS donation_start_date,
               COALESCE(TO_CHAR(f.call_date, 'YYYY-MM-DD'), '') AS call_date,
               COALESCE(TO_CHAR(f.next_followup_date, 'YYYY-MM-DD'), '') AS next_followup_date,
               COALESCE(f.call_time, '') AS call_time,
               COALESCE(f.call_by, '') AS call_by,
               COALESCE(f.contact_method, 1) AS contact_method,
               CASE COALESCE(f.contact_method, 1)
                   WHEN 1 THEN 'Phone Call'
                   WHEN 2 THEN 'SMS'
                   WHEN 3 THEN 'Email'
                   WHEN 4 THEN 'WhatsApp'
                   ELSE 'Phone Call'
               END AS contact_method_nm,
               f.call_result_cd,
               f.delay_reason_cd,
               COALESCE(f.call_result_notes, '') AS call_result_notes,
               COALESCE(f.delayed_months, 0) AS delayed_months,
               COALESCE(TO_CHAR(f.last_paid_month, 'YYYY-MM-DD'), '') AS last_paid_month,
               COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS result_nm,
               COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS result_enm,
               COALESCE(r.risk_subscore, 55) AS risk_subscore,
               COALESCE(r.risk_multiplier, 1.00) AS risk_multiplier,
               COALESCE(r.risk_escalates_on_stale, TRUE) AS risk_escalates_on_stale,
               COALESCE(NULLIF(TRIM(d.reason_enm), ''), d.reason_nm, '') AS reason_nm,
               COALESCE(NULLIF(TRIM(d.reason_enm), ''), d.reason_nm, '') AS reason_enm
        FROM donor_item_followup f
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        LEFT JOIN lkp_delay_reasons d ON f.delay_reason_cd = d.reason_cd
        WHERE f.donor_no = :dno
        ORDER BY f.call_date DESC, f.trans_id DESC
    """), {"dno": int(donor_no)})
    item_followups = [dict(r._mapping) for r in item_f_res]

    d["items"] = items
    d["followups"] = followups
    d["old_item_followups"] = item_followups
    d["max_delay"] = max((i["delay_months"] for i in items), default=0)

    # Compute Per-SO Composite Risk Score V2 (0-100) using dynamic so_risk_config & follow-up result weights
    so_cfg = await _fetch_so_risk_config(db)
    grace_delay = int(so_cfg.get("grace_delay_months", 2))
    max_hd_pct = int(so_cfg.get("healthy_so_max_discount_pct", 30))

    paid_map_res = await db.execute(text("""
        SELECT di.so_id, COALESCE(lp.paid_count, 0) AS paid_count
        FROM donor_item di
        LEFT JOIN so_payment_summary lp ON lp.so_id = di.so_id
        WHERE di.donor_no = :dno
    """), {"dno": int(donor_no)})
    paid_map = {int(r.so_id): int(r.paid_count or 0) for r in paid_map_res.fetchall()}

    # Latest donor-level follow-up (already sorted DESC by call_date, trans_id)
    latest_donor_fu_rec = next((f for f in followups if f.get("call_date")), None)
    # Latest SO-level follow-up per so_id (already sorted DESC by call_date, trans_id)
    so_fu_rec_map: dict[int, dict] = {}
    for f in item_followups:
        sid = f.get("so_id")
        if sid and f.get("call_date") and int(sid) not in so_fu_rec_map:
            so_fu_rec_map[int(sid)] = f

    for it in items:
        sid = int(it["so_id"])
        p_cnt = paid_map.get(sid, 0)
        so_fu = so_fu_rec_map.get(sid)
        eff_fu = None
        eff_source = None
        if so_fu and latest_donor_fu_rec:
            if so_fu["call_date"] >= latest_donor_fu_rec["call_date"]:
                eff_fu, eff_source = so_fu, "SO"
            else:
                eff_fu, eff_source = latest_donor_fu_rec, "DONOR"
        elif so_fu:
            eff_fu, eff_source = so_fu, "SO"
        elif latest_donor_fu_rec:
            eff_fu, eff_source = latest_donor_fu_rec, "DONOR"

        r_info = _compute_so_risk_score(
            monthly_val=float(it.get("monthly_pay") or 0),
            delay_months=int(it.get("virtual_delay_months") or 0) if int(it.get("status_no") or 1) == 2 else int(it.get("delay_months") or 0),
            paid_months=p_cnt,
            status_no=int(it.get("status_no") or 1),
            last_fu_iso=eff_fu.get("call_date") if eff_fu else None,
            next_fu_iso=eff_fu.get("next_followup_date") if eff_fu else None,
            fu_subscore=int(eff_fu.get("risk_subscore", 55)) if eff_fu else 100,
            fu_multiplier=float(eff_fu.get("risk_multiplier", 1.0)) if eff_fu else 1.0,
            fu_escalates_on_stale=bool(eff_fu.get("risk_escalates_on_stale", True)) if eff_fu else True,
            cfg=so_cfg,
        )
        it["paid_count"] = p_cnt
        it["risk_score"] = r_info["score"]
        it["risk_tier"] = r_info["tier"]
        it["last_followup_date"] = eff_fu.get("call_date") if eff_fu else None
        it["last_followup_result"] = eff_fu.get("result_enm") if eff_fu else ""
        it["last_followup_source"] = eff_source or ""
        it["next_followup_date"] = eff_fu.get("next_followup_date") if eff_fu else ""

    # Donor-level Healthy Active SO Protection Factor (applied to each delayed SO as well as donor total)
    healthy_active_sos = [x for x in items if int(x.get("status_no") or 1) == 1 and int(x.get("delay_months") or 0) <= grace_delay]
    all_active_sos = [x for x in items if int(x.get("status_no") or 1) == 1]
    healthy_active_monthly = sum(float(x.get("monthly_pay") or 0) for x in healthy_active_sos)
    total_active_monthly = sum(float(x.get("monthly_pay") or 0) for x in all_active_sos)
    healthy_ratio = (healthy_active_monthly / total_active_monthly) if total_active_monthly > 0 else 0.0
    healthy_discount_pct = round(max_hd_pct * healthy_ratio, 1)
    healthy_discount_factor = 1.0 - (max_hd_pct / 100.0) * healthy_ratio

    for it in items:
        raw_sc = int(it.get("risk_score") or 0)
        it["raw_risk_score"] = raw_sc
        if raw_sc > 0 and healthy_discount_factor < 1.0:
            adj_sc = max(1, int(round(raw_sc * healthy_discount_factor)))
            it["risk_score"] = adj_sc
            it["risk_tier"] = _score_to_risk_tier(adj_sc, so_cfg)

    # Sort donor's Standing Orders internally by Risk Score DESC, Delay DESC, Monthly Pay DESC
    items.sort(key=lambda x: (-int(x.get("risk_score") or 0), -int(x.get("delay_months") or 0), -float(x.get("monthly_pay") or 0)))

    active_delayed = [x for x in items if int(x.get("status_no") or 1) == 1 and int(x.get("delay_months") or 0) > grace_delay]
    all_delayed = [x for x in items if int(x.get("delay_months") or 0) > grace_delay]
    raw_active_pts = sum(int(x["raw_risk_score"]) for x in active_delayed)
    raw_all_pts = sum(int(x["raw_risk_score"]) for x in all_delayed)
    adj_active_pts = sum(int(x["risk_score"]) for x in active_delayed)
    adj_all_pts = sum(int(x["risk_score"]) for x in all_delayed)

    d["raw_delayed_risk_points_active"] = raw_active_pts
    d["raw_delayed_risk_points_all"] = raw_all_pts
    d["total_delayed_risk_points_active"] = adj_active_pts
    d["total_delayed_risk_points_all"] = adj_all_pts
    d["delayed_so_count_active"] = len(active_delayed)
    d["delayed_so_count_all"] = len(all_delayed)
    d["healthy_active_so_count"] = len(healthy_active_sos)
    d["healthy_active_monthly"] = round(healthy_active_monthly, 3)
    d["healthy_discount_pct"] = healthy_discount_pct

    # Default donor-level risk score & tier based on Adjusted Total Risk (active scope by default; overridden for 'all' scope in /api/followup/data)
    d["raw_delayed_risk_points"] = raw_active_pts
    d["total_delayed_risk_points"] = adj_active_pts
    d["risk_score"] = adj_active_pts
    d["risk_tier"] = _score_to_risk_tier(adj_active_pts, so_cfg)
    d["top_so_risk"] = max((int(x["risk_score"]) for x in items), default=0)
    d["active_monthly_total"] = round(total_active_monthly, 3)
    d["paid_months_total"] = sum(paid_map.values())
    all_fu_dates = [f["call_date"] for f in followups if f.get("call_date")] + [f["call_date"] for f in item_followups if f.get("call_date")]
    d["last_followup_date"] = max(all_fu_dates) if all_fu_dates else None
    return d


def _score_to_risk_tier(score: int, cfg: dict) -> str:
    if score <= 0:
        return "Healthy"
    if score >= int(cfg.get("tier_critical_min", 75)):
        return "Critical"
    if score >= int(cfg.get("tier_high_min", 55)):
        return "High"
    if score >= int(cfg.get("tier_medium_min", 35)):
        return "Medium"
    return "Low"


async def _fetch_so_risk_config(db: AsyncSession) -> dict:
    defaults = {
        "weight_monthly": 35,
        "weight_delay": 30,
        "weight_loyalty": 20,
        "weight_followup": 15,
        "tier_critical_min": 75,
        "tier_high_min": 55,
        "tier_medium_min": 35,
        "followup_stale_days": 60,
        "grace_delay_months": 2,
        "inactive_so_multiplier": 0.50,
        "healthy_so_max_discount_pct": 30,
        "updated_by": "SYSTEM",
        "updated_at": "",
        "follow_result_weights": [],
    }
    cfg = dict(defaults)
    try:
        res = await db.execute(text("""
            SELECT weight_monthly, weight_delay, weight_loyalty, weight_followup,
                   tier_critical_min, tier_high_min, tier_medium_min, followup_stale_days,
                   COALESCE(grace_delay_months, 2) AS grace_delay_months,
                   COALESCE(inactive_so_multiplier, 0.50) AS inactive_so_multiplier,
                   COALESCE(healthy_so_max_discount_pct, 30) AS healthy_so_max_discount_pct,
                   COALESCE(updated_by, 'SYSTEM') AS updated_by,
                   COALESCE(TO_CHAR(updated_at, 'YYYY-MM-DD HH24:MI'), '') AS updated_at
            FROM so_risk_config
            WHERE config_id = 1
        """))
        row = res.first()
        if row:
            m = dict(row._mapping)
            m["inactive_so_multiplier"] = round(float(m.get("inactive_so_multiplier", 0.50)), 2)
            cfg.update(m)
    except Exception:
        pass
    try:
        r_res = await db.execute(text("""
            SELECT result_cd,
                   COALESCE(result_nm, '') AS result_nm,
                   COALESCE(NULLIF(TRIM(result_enm), ''), result_nm, '') AS result_enm,
                   COALESCE(risk_subscore, 55) AS risk_subscore,
                   COALESCE(risk_multiplier, 1.00) AS risk_multiplier,
                   COALESCE(risk_escalates_on_stale, TRUE) AS risk_escalates_on_stale
            FROM lkp_follow_results
            ORDER BY result_cd
        """))
        fw = []
        for rr in r_res.fetchall():
            rm = dict(rr._mapping)
            rm["risk_multiplier"] = round(float(rm["risk_multiplier"]), 2)
            fw.append(rm)
        cfg["follow_result_weights"] = fw
    except Exception:
        pass
    return cfg


def _compute_so_risk_score(
    monthly_val: float,
    delay_months: int,
    paid_months: int,
    status_no: int = 1,
    last_fu_iso: Optional[str] = None,
    next_fu_iso: Optional[str] = None,
    fu_subscore: int = 100,
    fu_multiplier: float = 1.0,
    fu_escalates_on_stale: bool = True,
    cfg: Optional[dict] = None,
) -> dict:
    cfg = cfg or {}
    grace_delay = int(cfg.get("grace_delay_months", 2))
    if delay_months <= grace_delay:
        return {"score": 0, "tier": "Healthy"}

    # 1. Monthly Amount sub-score (0-100)
    if monthly_val >= 100:
        s_monthly = 100
    elif monthly_val >= 50:
        s_monthly = 85
    elif monthly_val >= 25:
        s_monthly = 70
    elif monthly_val >= 10:
        s_monthly = 50
    elif monthly_val >= 5:
        s_monthly = 35
    elif monthly_val > 0:
        s_monthly = 20
    else:
        s_monthly = 0

    # 2. Delay Months sub-score (0-100, peak win-back urgency 5-6m=100, 4m=90, 3m=80)
    if 5 <= delay_months <= 6:
        s_delay = 100
    elif delay_months == 4:
        s_delay = 90
    elif delay_months == 3:
        s_delay = 80
    elif 7 <= delay_months <= 12:
        s_delay = 85
    elif 13 <= delay_months <= 24:
        s_delay = 65
    elif 1 <= delay_months <= 2:
        s_delay = 45
    elif delay_months > 24:
        s_delay = 35
    else:
        s_delay = 0

    # 3. Loyalty / Paid History sub-score (0-100)
    if paid_months >= 36:
        s_loyalty = 100
    elif paid_months >= 18:
        s_loyalty = 80
    elif paid_months >= 6:
        s_loyalty = 60
    elif paid_months >= 1:
        s_loyalty = 35
    else:
        s_loyalty = 15

    # 4. Follow-up Result & Recency sub-score (0-100)
    stale_days = max(1, int(cfg.get("followup_stale_days", 60)))
    if not last_fu_iso:
        s_followup = 100
        eff_fu_mult = 1.0
    else:
        s_followup = max(0, min(100, int(fu_subscore)))
        eff_fu_mult = max(0.0, float(fu_multiplier))
        if fu_escalates_on_stale:
            today = date.today()
            if next_fu_iso:
                try:
                    d_next = date.fromisoformat(next_fu_iso[:10])
                    if today > d_next:
                        s_followup = max(s_followup, 85)
                except Exception:
                    pass
            else:
                try:
                    d_last = date.fromisoformat(last_fu_iso[:10])
                    if (today - d_last).days >= stale_days:
                        s_followup = max(s_followup, 85)
                except Exception:
                    s_followup = max(s_followup, 85)

    raw_score = (
        int(cfg.get("weight_monthly", 35)) * s_monthly +
        int(cfg.get("weight_delay", 30)) * s_delay +
        int(cfg.get("weight_loyalty", 20)) * s_loyalty +
        int(cfg.get("weight_followup", 15)) * s_followup
    ) / 100.0

    # Delay stage urgency multiplier (prevents 3m early-delay SOs from crowding Critical 5-6m cases)
    if 5 <= delay_months <= 6:
        delay_stage_mult = 1.00
    elif 7 <= delay_months <= 12:
        delay_stage_mult = 0.85
    elif delay_months == 4:
        delay_stage_mult = 0.75
    elif 13 <= delay_months <= 24:
        delay_stage_mult = 0.65
    elif delay_months == 3:
        delay_stage_mult = 0.50
    elif delay_months > 24:
        delay_stage_mult = 0.40
    else:
        delay_stage_mult = 0.40

    # Apply delay stage multiplier, follow-up result multiplier & inactive SO status multiplier
    status_mult = 1.0 if int(status_no or 1) == 1 else float(cfg.get("inactive_so_multiplier", 0.50))
    score = int(round(raw_score * delay_stage_mult * eff_fu_mult * status_mult))
    score = max(0, min(100, score))

    return {"score": score, "tier": _score_to_risk_tier(score, cfg)}

@app.get("/api/followup/record")
async def get_single_followup_record_api(donor_no: int, db: AsyncSession = Depends(get_db)):
    donor = await _fetch_single_followup_donor(db, donor_no)
    if not donor:
        raise HTTPException(status_code=404, detail="Donor not found")
    return {
        "donor": donor,
        "all_item_followups": donor.get("old_item_followups", [])
    }

@app.get("/api/followup/data")
async def get_followup_screen_data(
    filter_mode: str = "ALL",
    search_q: str = "",
    donor_no: Optional[int] = None,
    sort_by: str = "risk",
    so_scope: str = "active",
    risk_tier: str = "",
    include_lookups: bool = True,
    db: AsyncSession = Depends(get_db)
):
    so_cfg = await _fetch_so_risk_config(db)
    follow_results = []
    delay_reasons = []
    towns_map = {}

    if include_lookups:
        res_lkp = await db.execute(text("""
            SELECT result_cd,
                   COALESCE(NULLIF(TRIM(result_enm), ''), result_nm) AS result_enm,
                   COALESCE(NULLIF(TRIM(result_enm), ''), result_nm) AS result_nm
            FROM lkp_follow_results
            ORDER BY result_cd
        """))
        follow_results = [dict(r._mapping) for r in res_lkp]

        reason_lkp = await db.execute(text("""
            SELECT reason_cd,
                   COALESCE(NULLIF(TRIM(reason_enm), ''), reason_nm) AS reason_enm,
                   COALESCE(NULLIF(TRIM(reason_enm), ''), reason_nm) AS reason_nm
            FROM lkp_delay_reasons
            ORDER BY reason_cd
        """))
        delay_reasons = [dict(r._mapping) for r in reason_lkp]

        towns_res = await db.execute(text("""
            SELECT block_cd, COALESCE(NULLIF(TRIM(etown_nm), ''), town_nm, '') AS town_enm
            FROM lkp_towns
        """))
        towns_map = {str(r.block_cd): r.town_enm for r in towns_res}

    scope = (so_scope or "active").strip().lower()
    if scope not in ("active", "inactive", "all"):
        scope = "active"
    if scope == "active":
        scope_cond = "i.status_no = 1"
    elif scope == "inactive":
        scope_cond = "i.status_no = 2"
    else:
        scope_cond = "TRUE"

    so_score_cte = f"""
        WITH donor_fu AS (
            SELECT DISTINCT ON (f.donor_no)
                   f.donor_no,
                   f.call_date AS d_last_call,
                   f.next_followup_date AS d_next_fu,
                   COALESCE(r.risk_subscore, 55) AS d_subscore,
                   COALESCE(r.risk_multiplier, 1.00) AS d_mult,
                   COALESCE(r.risk_escalates_on_stale, TRUE) AS d_escalate
            FROM donor_followup f
            LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
            WHERE f.call_date IS NOT NULL
            ORDER BY f.donor_no, f.call_date DESC, f.trans_id DESC
        ),
        so_fu AS (
            SELECT DISTINCT ON (f.so_id)
                   f.so_id,
                   f.call_date AS so_last_call,
                   f.next_followup_date AS so_next_fu,
                   COALESCE(r.risk_subscore, 55) AS so_subscore,
                   COALESCE(r.risk_multiplier, 1.00) AS so_mult,
                   COALESCE(r.risk_escalates_on_stale, TRUE) AS so_escalate
            FROM donor_item_followup f
            LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
            WHERE f.call_date IS NOT NULL
            ORDER BY f.so_id, f.call_date DESC, f.trans_id DESC
        ),
        so_base AS (
            SELECT i.so_id,
                   i.donor_no,
                   i.status_no,
                   COALESCE(i.monthly_pay, 0) AS monthly_pay,
                   COALESCE(lp.paid_count, 0) AS paid_count,
                   GREATEST(0, (
                       EXTRACT(YEAR FROM AGE(
                           DATE_TRUNC('month', CASE WHEN i.status_no = 2 AND i.deactive_date IS NOT NULL THEN i.deactive_date ELSE CURRENT_DATE END),
                           DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))
                       )) * 12 +
                       EXTRACT(MONTH FROM AGE(
                           DATE_TRUNC('month', CASE WHEN i.status_no = 2 AND i.deactive_date IS NOT NULL THEN i.deactive_date ELSE CURRENT_DATE END),
                           DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))
                       ))
                   )::int) AS delay_months,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_last_call
                       ELSE df.d_last_call
                   END AS eff_last_call,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_next_fu
                       ELSE df.d_next_fu
                   END AS eff_next_fu,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_subscore
                       WHEN df.d_last_call IS NOT NULL THEN df.d_subscore
                       ELSE 100
                   END AS eff_subscore,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_mult
                       WHEN df.d_last_call IS NOT NULL THEN df.d_mult
                       ELSE 1.00
                   END AS eff_mult,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_escalate
                       WHEN df.d_last_call IS NOT NULL THEN df.d_escalate
                       ELSE TRUE
                   END AS eff_escalate,
                   ({scope_cond}) AS in_scope
            FROM donor_item i
            LEFT JOIN so_payment_summary lp ON i.so_id = lp.so_id
            LEFT JOIN so_fu sf ON sf.so_id = i.so_id
            LEFT JOIN donor_fu df ON df.donor_no = i.donor_no
        ),
        so_scored AS (
            SELECT sb.*,
                   CASE
                       WHEN sb.delay_months <= :grace THEN 0
                       ELSE LEAST(100, GREATEST(0, ROUND((
                           (
                               :wm * (CASE
                                   WHEN sb.monthly_pay >= 100 THEN 100
                                   WHEN sb.monthly_pay >= 50  THEN 85
                                   WHEN sb.monthly_pay >= 25  THEN 70
                                   WHEN sb.monthly_pay >= 10  THEN 50
                                   WHEN sb.monthly_pay >= 5   THEN 35
                                   WHEN sb.monthly_pay > 0    THEN 20
                                   ELSE 0 END)
                               + :wd * (CASE
                                   WHEN sb.delay_months BETWEEN 5 AND 6   THEN 100
                                   WHEN sb.delay_months = 4               THEN 90
                                   WHEN sb.delay_months = 3               THEN 80
                                   WHEN sb.delay_months BETWEEN 7 AND 12  THEN 85
                                   WHEN sb.delay_months BETWEEN 13 AND 24 THEN 65
                                   WHEN sb.delay_months BETWEEN 1 AND 2   THEN 45
                                   WHEN sb.delay_months > 24              THEN 35
                                   ELSE 0 END)
                               + :wl * (CASE
                                   WHEN sb.paid_count >= 36 THEN 100
                                   WHEN sb.paid_count >= 18 THEN 80
                                   WHEN sb.paid_count >= 6  THEN 60
                                   WHEN sb.paid_count >= 1  THEN 35
                                   ELSE 15 END)
                               + :wf * (CASE
                                   WHEN sb.eff_last_call IS NULL THEN 100
                                   WHEN sb.eff_escalate AND sb.eff_next_fu IS NOT NULL AND CURRENT_DATE > sb.eff_next_fu THEN GREATEST(sb.eff_subscore, 85)
                                   WHEN sb.eff_escalate AND sb.eff_next_fu IS NULL AND (CURRENT_DATE - sb.eff_last_call) >= :stale THEN GREATEST(sb.eff_subscore, 85)
                                   ELSE sb.eff_subscore END)
                           ) / 100.0
                       ) * (CASE
                               WHEN sb.delay_months BETWEEN 5 AND 6   THEN 1.00
                               WHEN sb.delay_months BETWEEN 7 AND 12  THEN 0.85
                               WHEN sb.delay_months = 4               THEN 0.75
                               WHEN sb.delay_months BETWEEN 13 AND 24 THEN 0.65
                               WHEN sb.delay_months = 3               THEN 0.50
                               ELSE 0.40 END)
                         * sb.eff_mult * (CASE WHEN sb.status_no = 1 THEN 1.00 ELSE :inactive_mult END))))::int
                   END AS so_risk
            FROM so_base sb
        ),
        donor_delays_raw AS (
            SELECT donor_no,
                   COALESCE(MAX(delay_months) FILTER (WHERE in_scope), 0) AS max_delay,
                   COUNT(*) FILTER (WHERE in_scope AND delay_months > :grace) AS delayed_so_cnt,
                   COALESCE(SUM(so_risk) FILTER (WHERE in_scope AND delay_months > :grace), 0) AS raw_delayed_risk_pts,
                   COALESCE(MAX(so_risk) FILTER (WHERE in_scope AND delay_months > :grace), 0) AS top_so_risk,
                   COALESCE(SUM(monthly_pay) FILTER (WHERE in_scope AND delay_months > :grace), 0) AS delayed_monthly_val,
                   COALESCE(SUM(monthly_pay) FILTER (WHERE status_no = 1 AND delay_months <= :grace), 0) AS healthy_active_monthly,
                   COALESCE(SUM(monthly_pay) FILTER (WHERE status_no = 1), 0) AS total_active_monthly
            FROM so_scored
            GROUP BY donor_no
        ),
        donor_delays AS (
            SELECT dr.*,
                   ROUND(
                       dr.raw_delayed_risk_pts * (
                           1.0 - (:hd_pct / 100.0) * (
                               CASE WHEN dr.total_active_monthly > 0
                                    THEN (dr.healthy_active_monthly / dr.total_active_monthly)
                                    ELSE 0.0 END
                           )
                       )
                   )::int AS total_delayed_risk_pts
            FROM donor_delays_raw dr
        )
    """

    base_params: dict[str, Any] = {
        "wm": int(so_cfg["weight_monthly"]),
        "wd": int(so_cfg["weight_delay"]),
        "wl": int(so_cfg["weight_loyalty"]),
        "wf": int(so_cfg["weight_followup"]),
        "stale": int(so_cfg["followup_stale_days"]),
        "grace": int(so_cfg.get("grace_delay_months", 2)),
        "inactive_mult": float(so_cfg.get("inactive_so_multiplier", 0.50)),
        "hd_pct": int(so_cfg.get("healthy_so_max_discount_pct", 30)),
    }

    counts_res = await db.execute(text(f"""
        {so_score_cte}
        SELECT
            COUNT(*) AS total_all,
            COUNT(*) FILTER (WHERE COALESCE(dd.delayed_so_cnt, 0) > 0) AS total_delayed,
            COUNT(*) FILTER (WHERE COALESCE(d.status_no, 1) = 2) AS total_inactive
        FROM donor_master d
        LEFT JOIN donor_delays dd ON d.donor_no = dd.donor_no
    """), base_params)
    c_row = counts_res.first()
    counts = {
        "ALL": int(c_row.total_all or 0) if c_row else 0,
        "DELAYED": int(c_row.total_delayed or 0) if c_row else 0,
        "INACTIVE": int(c_row.total_inactive or 0) if c_row else 0
    }

    where_clauses = ["1=1"]
    params = dict(base_params)
    fm = (filter_mode or "ALL").upper()
    if fm == "DELAYED":
        where_clauses.append("COALESCE(dd.delayed_so_cnt, 0) > 0")
    elif fm == "INACTIVE":
        where_clauses.append("COALESCE(d.status_no, 1) = 2")

    rt = (risk_tier or "").strip().lower()
    t_crit = int(so_cfg["tier_critical_min"])
    t_high = int(so_cfg["tier_high_min"])
    t_med = int(so_cfg["tier_medium_min"])
    if rt == "critical":
        where_clauses.append(f"COALESCE(dd.total_delayed_risk_pts, 0) >= {t_crit}")
    elif rt == "high":
        where_clauses.append(f"COALESCE(dd.total_delayed_risk_pts, 0) >= {t_high} AND COALESCE(dd.total_delayed_risk_pts, 0) < {t_crit}")
    elif rt == "medium":
        where_clauses.append(f"COALESCE(dd.total_delayed_risk_pts, 0) >= {t_med} AND COALESCE(dd.total_delayed_risk_pts, 0) < {t_high}")
    elif rt == "low":
        where_clauses.append(f"COALESCE(dd.total_delayed_risk_pts, 0) > 0 AND COALESCE(dd.total_delayed_risk_pts, 0) < {t_med}")
    elif rt == "healthy":
        where_clauses.append("COALESCE(dd.total_delayed_risk_pts, 0) = 0")

    q_clean = (search_q or "").strip()
    if q_clean:
        params["q"] = f"%{q_clean}%"
        where_clauses.append("""
            (CAST(d.donor_no AS TEXT) ILIKE :q
             OR COALESCE(d.donor_name, '') ILIKE :q
             OR COALESCE(d.donor_ename, '') ILIKE :q
             OR COALESCE(d.donor_cpr, '') ILIKE :q
             OR COALESCE(d.donor_tel1, '') ILIKE :q
             OR COALESCE(d.donor_tel2, '') ILIKE :q
             OR COALESCE(d.donor_mobile, '') ILIKE :q)
        """)

    sb = (sort_by or "risk").strip().lower()
    if sb == "donor_no":
        order_sql = "ORDER BY d.donor_no ASC"
    else:
        order_sql = "ORDER BY COALESCE(dd.total_delayed_risk_pts, 0) DESC, COALESCE(dd.top_so_risk, 0) DESC, COALESCE(dd.delayed_monthly_val, 0) DESC, d.donor_no ASC"

    ids_res = await db.execute(text(f"""
        {so_score_cte}
        SELECT d.donor_no
        FROM donor_master d
        LEFT JOIN donor_delays dd ON d.donor_no = dd.donor_no
        WHERE {' AND '.join(where_clauses)}
        {order_sql}
    """), params)
    donor_nos = [int(r[0]) for r in ids_res.fetchall()]

    target_dno = None
    current_index = 0
    if donor_nos:
        if donor_no and int(donor_no) in donor_nos:
            target_dno = int(donor_no)
            current_index = donor_nos.index(target_dno)
        else:
            target_dno = donor_nos[0]
            current_index = 0

    current_donor = await _fetch_single_followup_donor(db, target_dno)
    if current_donor:
        scoped_adj = (
            current_donor.get("total_delayed_risk_points_active", 0)
            if scope == "active"
            else current_donor.get("total_delayed_risk_points_all", 0)
        )
        scoped_raw = (
            current_donor.get("raw_delayed_risk_points_active", 0)
            if scope == "active"
            else current_donor.get("raw_delayed_risk_points_all", 0)
        )
        current_donor["raw_delayed_risk_points"] = scoped_raw
        current_donor["total_delayed_risk_points"] = scoped_adj
        current_donor["risk_score"] = scoped_adj
        current_donor["risk_tier"] = _score_to_risk_tier(int(scoped_adj or 0), so_cfg)

    return {
        "donors": [current_donor] if current_donor else [],
        "current_donor": current_donor,
        "donor_nos": donor_nos,
        "current_index": current_index,
        "counts": counts,
        "all_item_followups": current_donor.get("old_item_followups", []) if current_donor else [],
        "follow_results": follow_results,
        "delay_reasons": delay_reasons,
        "towns_map": towns_map,
        "risk_config": so_cfg,
        "sort_by": sb,
        "so_scope": scope,
        "risk_tier": rt,
    }

@app.post("/api/followup/add")
async def add_donor_followup(payload: FollowupCreateSchema, request: Request, db: AsyncSession = Depends(get_db)):
    current_logged_in_employee = (request.state.user or {}).get("username") or "HASAN"
    sql = text("""
        INSERT INTO donor_followup (
            donor_no, call_date, call_time, call_by, contact_method,
            call_result_cd, delay_reason_cd, call_result_notes, next_followup_date
        ) VALUES (
            :donor_no, :call_date, :call_time, :call_by, :contact_method,
            :call_result_cd, :delay_reason_cd, :call_result_notes, :next_followup_date
        )
    """)
    data = payload.model_dump()
    data["call_by"] = current_logged_in_employee
    await db.execute(sql, data)
    await db.execute(text("UPDATE donor_master SET call_date = :cdate WHERE donor_no = :dno"), {"cdate": payload.call_date, "dno": payload.donor_no})
    await db.commit()
    return {"status": "success"}

@app.post("/api/followup/item/add")
async def add_item_followup(payload: ItemFollowupCreateSchema, request: Request, db: AsyncSession = Depends(get_db)):
    current_logged_in_employee = (request.state.user or {}).get("username") or "HASAN"
    start_dt = datetime.strptime(payload.donation_start_date[:10], "%Y-%m-%d").date() if payload.donation_start_date else payload.call_date
    last_paid_dt = datetime.strptime(payload.last_paid_month[:10], "%Y-%m-%d").date() if payload.last_paid_month else start_dt
    sql = text("""
        INSERT INTO donor_item_followup (
            so_id, donor_no, item_no, donation_start_date, call_date, call_time,
            call_by, contact_method, call_result_cd, delay_reason_cd, call_result_notes,
            delayed_months, last_paid_month, next_followup_date
        ) VALUES (
            :so_id, :donor_no, :item_no, :start_dt, :call_date, :call_time,
            :call_by, :contact_method, :call_result_cd, :delay_reason_cd, :call_result_notes,
            :delayed_months, :last_paid_dt, :next_followup_date
        )
    """)
    await db.execute(sql, {
        "so_id": payload.so_id,
        "donor_no": payload.donor_no,
        "item_no": str(payload.item_no or "1"),
        "start_dt": start_dt,
        "call_date": payload.call_date,
        "call_time": payload.call_time or "",
        "call_by": current_logged_in_employee,
        "contact_method": int(payload.contact_method or 1),
        "call_result_cd": payload.call_result_cd,
        "delay_reason_cd": payload.delay_reason_cd,
        "call_result_notes": payload.call_result_notes or "",
        "delayed_months": int(payload.delayed_months or 0),
        "last_paid_dt": last_paid_dt,
        "next_followup_date": payload.next_followup_date,
    })
    await db.commit()
    return {"status": "success"}

@app.post("/api/followup/update-contact")
async def update_donor_contact_from_followup(payload: FollowupContactUpdateSchema, db: AsyncSession = Depends(get_db)):
    def _to_int_or_none(val):
        if val is None or str(val).strip() == "":
            return None
        try:
            return int(str(val).strip())
        except ValueError:
            return None

    await db.execute(text("""
        UPDATE donor_master
        SET address_type = :address_type,
            donor_flat = :donor_flat,
            donor_building = :donor_building,
            donor_road = :donor_road,
            donor_block = :donor_block,
            donor_p_box = :donor_p_box,
            donor_tel1 = :donor_tel1,
            donor_tel2 = :donor_tel2,
            donor_mobile = :donor_mobile,
            last_update = CURRENT_TIMESTAMP
        WHERE donor_no = :donor_no
    """), {
        "donor_no": payload.donor_no,
        "address_type": int(payload.address_type or 1),
        "donor_flat": _to_int_or_none(payload.donor_flat),
        "donor_building": payload.donor_building or "",
        "donor_road": payload.donor_road or "",
        "donor_block": _to_int_or_none(payload.donor_block),
        "donor_p_box": _to_int_or_none(payload.donor_p_box),
        "donor_tel1": payload.donor_tel1 or "",
        "donor_tel2": payload.donor_tel2 or "",
        "donor_mobile": payload.donor_mobile or ""
    })
    await db.commit()
    return {"status": "success"}

def _build_excel_response(sheet_title: str, headers: list[str], rows: list[list[Any]], filename: str) -> StreamingResponse:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    ws.freeze_panes = "A2"

    header_fill = PatternFill(start_color="003D58", end_color="003D58", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    header_align = Alignment(horizontal="center", vertical="center")

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align

    max_lens = [len(str(h)) for h in headers]
    for row in rows:
        ws.append(row)
        for idx, val in enumerate(row):
            l = len(str(val or ""))
            if l > max_lens[idx]:
                max_lens[idx] = l

    for col_idx, max_l in enumerate(max_lens, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_l + 3, 10), 42)

    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(
        out,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )

@app.get("/api/followup/export-xlsx")
async def export_followup_excel_xlsx(db: AsyncSession = Depends(get_db)):
    """Export comprehensive follow-up report directly to formatted Excel (.xlsx)"""
    query = text("""
        SELECT donor_no,
               COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name) AS donor_ename,
               donor_tel1, donor_tel2, donor_mobile,
               so_id,
               COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc) AS bank_e_desc,
               monthly_pay,
               CASE WHEN status_no = 1 THEN 'Active' ELSE 'Inactive' END AS so_status,
               last_paid_month,
               actual_delay_months,
               virtual_delay_months,
               payment_notes,
               donor_total_so_count,
               donor_active_so_count,
               last_followup_summary
        FROM vw_standing_orders_summary
        ORDER BY virtual_delay_months DESC, donor_no ASC
    """)
    res = await db.execute(query)
    headers = [
        "Donor No", "Donor Name", "Phone 1", "Mobile 1", "Mobile 2",
        "SO ID", "Bank", "Monthly Amount (BHD)", "SO Status",
        "Last Paid Month", "Actual Delay Months", "Virtual Delay Months",
        "Payment Notes", "Donor Total SOs", "Donor Active SOs", "Last Follow-up Summary"
    ]
    excel_rows = [
        [
            r.donor_no, r.donor_ename, r.donor_tel1 or "", r.donor_tel2 or "", r.donor_mobile or "",
            r.so_id, r.bank_e_desc or "", round(float(r.monthly_pay or 0), 3), r.so_status,
            r.last_paid_month.strftime("%Y-%m-%d") if r.last_paid_month else "Never Paid",
            r.actual_delay_months, r.virtual_delay_months, r.payment_notes or "",
            r.donor_total_so_count, r.donor_active_so_count, r.last_followup_summary
        ]
        for r in res
    ]
    return _build_excel_response("Donor Follow-up", headers, excel_rows, f"donor_followup_report_{date.today().isoformat()}.xlsx")

@app.get("/api/followup/export-csv")
async def export_followup_excel_csv(db: AsyncSession = Depends(get_db)):
    """Export comprehensive follow-up report from vw_standing_orders_summary in English"""
    query = text("""
        SELECT donor_no,
               COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name) AS donor_ename,
               donor_tel1, donor_tel2, donor_mobile,
               so_id,
               COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc) AS bank_e_desc,
               monthly_pay,
               CASE WHEN status_no = 1 THEN 'Active' ELSE 'Inactive' END AS so_status,
               last_paid_month,
               actual_delay_months,
               virtual_delay_months,
               payment_notes,
               donor_total_so_count,
               donor_active_so_count,
               last_followup_summary
        FROM vw_standing_orders_summary
        ORDER BY virtual_delay_months DESC, donor_no ASC
    """)
    res = await db.execute(query)

    output = io.StringIO()
    output.write('\ufeff')
    writer = csv.writer(output)
    writer.writerow([
        "Donor No", "Donor Name", "Phone 1", "Mobile 1", "Mobile 2",
        "SO ID", "Bank", "Monthly Amount (BHD)", "SO Status",
        "Last Paid Month", "Actual Delay Months", "Virtual Delay Months",
        "Payment Notes", "Donor Total SOs", "Donor Active SOs", "Last Follow-up Summary"
    ])
    for r in res:
        writer.writerow([
            r.donor_no, r.donor_ename, r.donor_tel1 or "", r.donor_tel2 or "", r.donor_mobile or "",
            r.so_id, r.bank_e_desc or "", float(r.monthly_pay), r.so_status,
            r.last_paid_month.strftime("%Y-%m-%d") if r.last_paid_month else "Never Paid",
            r.actual_delay_months, r.virtual_delay_months, r.payment_notes or "",
            r.donor_total_so_count, r.donor_active_so_count, r.last_followup_summary
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=donor_followup_report.csv"}
    )

@app.get("/item-followup-test", response_class=HTMLResponse)
async def item_followup_test_page(request: Request):
    return templates.TemplateResponse("item_followup_test.html", {"request": request})

@app.get("/api/item-followup-test/data")
async def item_followup_test_api(db: AsyncSession = Depends(get_db)):
    res = await db.execute(text("""
        SELECT f.trans_id, f.so_id, f.donor_no, f.item_no,
               TO_CHAR(f.call_date, 'YYYY-MM-DD') AS call_date,
               f.call_time, f.call_by, f.call_result_notes,
               r.result_nm, d.reason_nm
        FROM donor_item_followup f
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        LEFT JOIN lkp_delay_reasons d ON f.delay_reason_cd = d.reason_cd
        ORDER BY f.trans_id ASC
    """))
    rows = [dict(r._mapping) for r in res]
    return {"followups": rows}

@app.get("/api/item-followup-test/full-data")
async def item_followup_test_full_api(db: AsyncSession = Depends(get_db)):
    items_res = await db.execute(text("SELECT so_id, donor_no, item_no, monthly_pay, TO_CHAR(donation_start_date, 'YYYY-MM-DD') AS donation_start_date FROM donor_item ORDER BY so_id ASC"))
    items = [dict(r._mapping) for r in items_res]

    f_res = await db.execute(text("""
        SELECT f.trans_id, f.so_id, f.donor_no, 
               TO_CHAR(f.call_date, 'YYYY-MM-DD') AS call_date,
               f.call_time, f.call_by, f.call_result_notes,
               r.result_nm, d.reason_nm
        FROM donor_item_followup f
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        LEFT JOIN lkp_delay_reasons d ON f.delay_reason_cd = d.reason_cd
        ORDER BY f.trans_id ASC
    """))
    followups = [dict(r._mapping) for r in f_res]
    return {"items": items, "followups": followups}


@app.delete("/api/donors/{donor_no}")
async def delete_donor(donor_no: int, db: AsyncSession = Depends(get_db)):
    checks = [
        ("استقطاعات", "SELECT COUNT(*) FROM donor_item WHERE donor_no = :dno"),
        ("حركات مالية", "SELECT COUNT(*) FROM money_trans WHERE donor_no = :dno"),
        ("متابعات عامة", "SELECT COUNT(*) FROM donor_followup WHERE donor_no = :dno"),
        ("متابعات استقطاعات", "SELECT COUNT(*) FROM donor_item_followup WHERE donor_no = :dno"),
        ("سجلات إيقاف استقطاع", "SELECT COUNT(*) FROM donor_item_deactiv_hist WHERE donor_no = :dno"),
        ("حركات إيقاف متبرع", "SELECT COUNT(*) FROM deactivate_donor_trans WHERE donor_no = :dno"),
        ("كشوف بنك محملة", "SELECT COUNT(*) FROM bank_statement_load WHERE donor_no = :dno"),
    ]
    reasons = []
    for label, sql in checks:
        res = await db.execute(text(sql), {"dno": donor_no})
        cnt = res.scalar() or 0
        if cnt > 0:
            reasons.append(f"{cnt} {label}")

    if reasons:
        raise HTTPException(
            status_code=400,
            detail=f"لا يمكن حذف هذا المتبرع لوجود سجلات فرعية مرتبطة به: ({'، '.join(reasons)})."
        )

    del_res = await db.execute(text("DELETE FROM donor_master WHERE donor_no = :dno"), {"dno": donor_no})
    await db.commit()
    if del_res.rowcount == 0:
        raise HTTPException(status_code=404, detail="السجل غير موجود في قاعدة البيانات.")
    return {"status": "deleted", "donor_no": donor_no}


@app.delete("/api/standing-orders/{so_id}")
async def delete_standing_order(so_id: int, db: AsyncSession = Depends(get_db)):
    checks = [
        ("حركات تحصيل مسددة", "SELECT COUNT(*) FROM money_trans WHERE so_id = :sid AND status_no = 1"),
        ("متابعات استقطاع", "SELECT COUNT(*) FROM donor_item_followup WHERE so_id = :sid"),
        ("كشوف بنك محملة", "SELECT COUNT(*) FROM bank_statement_load WHERE so_id = :sid"),
        ("سجلات إيقاف سابقة", "SELECT COUNT(*) FROM donor_item_deactiv_hist WHERE so_id = :sid"),
        ("حركات تفعيل/إيقاف", "SELECT COUNT(*) FROM donor_item_actdeact_trns WHERE so_id = :sid"),
    ]
    reasons = []
    for label, sql in checks:
        res = await db.execute(text(sql), {"sid": so_id})
        cnt = res.scalar() or 0
        if cnt > 0:
            reasons.append(f"{cnt} {label}")

    if reasons:
        raise HTTPException(
            status_code=400,
            detail=f"لا يمكن حذف الاستقطاع لوجود حركات مرتبطة به: ({'، '.join(reasons)}). يمكنك إيقاف الاستقطاع بدلاً من حذفه."
        )

    # حذف حركات الاستحقاق غير المسددة (إن وجدت) قبل حذف الاستقطاع
    await db.execute(text("DELETE FROM money_trans WHERE so_id = :sid AND status_no != 1"), {"sid": so_id})
    del_res = await db.execute(text("DELETE FROM donor_item WHERE so_id = :sid"), {"sid": so_id})
    await db.commit()
    if del_res.rowcount == 0:
        raise HTTPException(status_code=404, detail="الاستقطاع غير موجود.")
    return {"status": "deleted", "so_id": so_id}


class UserCreateSchema(BaseModel):
    username: str
    full_name: str
    password: str
    role_id: int = 2
    page_permissions: Optional[dict[str, str]] = None

class UserRoleUpdateSchema(BaseModel):
    role_id: int

class UserPasswordUpdateSchema(BaseModel):
    password: str

async def get_active_page_keys(db: AsyncSession) -> tuple:
    try:
        res = await db.execute(text("SELECT page_key FROM sys_pages WHERE node_type = 'page' AND is_active = TRUE ORDER BY sort_order ASC, page_key ASC"))
        keys = tuple(r.page_key for r in res)
        return keys if keys else DEFAULT_PAGE_KEYS
    except Exception:
        return DEFAULT_PAGE_KEYS

async def load_user_permissions_from_db(db: AsyncSession, user_id: int, role_code: Optional[str], fallback_perms: Any, valid_keys: tuple = DEFAULT_PAGE_KEYS) -> dict:
    try:
        res = await db.execute(
            text("SELECT page_key, access_level FROM sys_user_permissions WHERE user_id = :uid"),
            {"uid": user_id}
        )
        rows = res.fetchall()
        if rows:
            db_map = {r.page_key: r.access_level for r in rows}
            return normalize_page_permissions(role_code, db_map, valid_keys)
    except Exception:
        pass
    return normalize_page_permissions(role_code, fallback_perms, valid_keys)

async def load_page_hierarchy_from_db(db: AsyncSession) -> list:
    res = await db.execute(text("""
        SELECT page_key, parent_key, node_type, title_en, title_ar, route_path, sort_order
        FROM sys_pages
        WHERE is_active = TRUE
        ORDER BY sort_order ASC, page_key ASC
    """))
    all_nodes = [dict(r._mapping) for r in res]
    by_parent: dict[Optional[str], list] = {}
    for n in all_nodes:
        by_parent.setdefault(n["parent_key"], []).append(n)

    def build_module_node(mod: dict) -> dict:
        direct_pages = []
        sub_groups = []
        for child in by_parent.get(mod["page_key"], []):
            if child["node_type"] == "page":
                direct_pages.append({
                    "key": child["page_key"],
                    "label": child["title_en"],
                    "label_ar": child["title_ar"],
                    "route": child["route_path"] or ""
                })
            elif child["node_type"] in ("group", "module"):
                grp_pages = [
                    {
                        "key": leaf["page_key"],
                        "label": leaf["title_en"],
                        "label_ar": leaf["title_ar"],
                        "route": leaf["route_path"] or ""
                    }
                    for leaf in by_parent.get(child["page_key"], [])
                    if leaf["node_type"] == "page"
                ]
                sub_groups.append({
                    "group_id": child["page_key"],
                    "group_label": child["title_en"],
                    "group_label_ar": child["title_ar"],
                    "expanded": True,
                    "pages": grp_pages
                })
        return {
            "group_id": mod["page_key"],
            "group_label": mod["title_en"],
            "group_label_ar": mod["title_ar"],
            "expanded": True,
            "pages": direct_pages,
            "sub_groups": sub_groups
        }

    return [build_module_node(m) for m in by_parent.get(None, []) if m["node_type"] == "module"]

VALID_UI_DENSITIES = ("comfortable", "normal", "compact")
VALID_UI_THEMES = ("light", "dark")
_UI_PREF_COLS_ENSURED = False

def normalize_ui_density(val: Optional[str]) -> str:
    v = (val or "").strip().lower()
    return v if v in VALID_UI_DENSITIES else "normal"

def normalize_ui_theme(val: Optional[str]) -> str:
    v = (val or "").strip().lower()
    return v if v in VALID_UI_THEMES else "light"

def normalize_ui_sound(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return True
    s = str(val).strip().lower()
    return s not in ("0", "false", "off", "no")

async def ensure_user_ui_pref_columns(db: AsyncSession):
    global _UI_PREF_COLS_ENSURED
    if _UI_PREF_COLS_ENSURED:
        return
    try:
        await db.execute(text("""
            ALTER TABLE sys_users
                ADD COLUMN IF NOT EXISTS ui_density VARCHAR(16) NOT NULL DEFAULT 'normal',
                ADD COLUMN IF NOT EXISTS ui_theme   VARCHAR(16) NOT NULL DEFAULT 'light',
                ADD COLUMN IF NOT EXISTS ui_sound   BOOLEAN     NOT NULL DEFAULT true
        """))
        await db.commit()
        _UI_PREF_COLS_ENSURED = True
    except Exception:
        await db.rollback()

class DisplayPreferencesSchema(BaseModel):
    ui_density: Optional[str] = None
    ui_theme: Optional[str] = None
    ui_sound: Optional[bool] = None

@app.get("/api/user/display-preferences")
async def get_user_display_preferences(request: Request, db: AsyncSession = Depends(get_db)):
    user = request.state.user
    if not user or not user.get("user_id"):
        raise HTTPException(status_code=401, detail="Authentication required.")
    await ensure_user_ui_pref_columns(db)
    res = await db.execute(text("""
        SELECT COALESCE(ui_density, 'normal') AS ui_density,
               COALESCE(ui_theme, 'light')    AS ui_theme,
               COALESCE(ui_sound, true)       AS ui_sound
        FROM sys_users
        WHERE user_id = :uid
    """), {"uid": user["user_id"]})
    row = res.first()
    density = normalize_ui_density(row.ui_density if row else user.get("ui_density"))
    theme = normalize_ui_theme(row.ui_theme if row else user.get("ui_theme"))
    sound = normalize_ui_sound(row.ui_sound if row else user.get("ui_sound"))
    resp = JSONResponse(content={"ui_density": density, "ui_theme": theme, "ui_sound": sound})
    if user.get("ui_density") != density or user.get("ui_theme") != theme or user.get("ui_sound") != sound:
        updated_user = dict(user)
        updated_user["ui_density"] = density
        updated_user["ui_theme"] = theme
        updated_user["ui_sound"] = sound
        resp.set_cookie(key="dic_session", value=create_session_token(updated_user), httponly=True, max_age=86400 * 7)
    return resp

@app.post("/api/user/display-preferences")
async def save_user_display_preferences(payload: DisplayPreferencesSchema, request: Request, db: AsyncSession = Depends(get_db)):
    user = request.state.user
    if not user or not user.get("user_id"):
        raise HTTPException(status_code=401, detail="Authentication required.")
    await ensure_user_ui_pref_columns(db)
    cur_res = await db.execute(text("""
        SELECT COALESCE(ui_density, 'normal') AS ui_density,
               COALESCE(ui_theme, 'light')    AS ui_theme,
               COALESCE(ui_sound, true)       AS ui_sound
        FROM sys_users
        WHERE user_id = :uid
    """), {"uid": user["user_id"]})
    cur_row = cur_res.first()
    density = normalize_ui_density(payload.ui_density if payload.ui_density is not None else (cur_row.ui_density if cur_row else user.get("ui_density")))
    theme = normalize_ui_theme(payload.ui_theme if payload.ui_theme is not None else (cur_row.ui_theme if cur_row else user.get("ui_theme")))
    sound = normalize_ui_sound(payload.ui_sound if payload.ui_sound is not None else (cur_row.ui_sound if cur_row else user.get("ui_sound")))

    await db.execute(text("""
        UPDATE sys_users
        SET ui_density = :d, ui_theme = :t, ui_sound = :s
        WHERE user_id = :uid
    """), {"d": density, "t": theme, "s": sound, "uid": user["user_id"]})
    await db.commit()

    updated_user = dict(user)
    updated_user["ui_density"] = density
    updated_user["ui_theme"] = theme
    updated_user["ui_sound"] = sound
    resp = JSONResponse(content={"status": "saved", "ui_density": density, "ui_theme": theme, "ui_sound": sound})
    resp.set_cookie(key="dic_session", value=create_session_token(updated_user), httponly=True, max_age=86400 * 7)
    return resp

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})

@app.post("/login", response_class=HTMLResponse)
async def login_submit(request: Request, username: str = Form(...), password: str = Form(...), db: AsyncSession = Depends(get_db)):
    await ensure_user_ui_pref_columns(db)
    uname = username.strip().upper()
    pwd_hash = hash_password(password.strip())
    sql = text("""
        SELECT u.user_id, u.username, u.full_name_en, u.full_name_ar, u.is_active,
               COALESCE(u.ui_density, 'normal') AS ui_density,
               COALESCE(u.ui_theme, 'light') AS ui_theme,
               COALESCE(u.ui_sound, true) AS ui_sound,
               r.role_id, r.role_code, r.role_name_en, r.permissions
        FROM sys_users u
        JOIN sys_roles r ON u.role_id = r.role_id
        WHERE UPPER(u.username) = :u AND u.password_hash = :p
    """)
    res = await db.execute(sql, {"u": uname, "p": pwd_hash})
    row = res.first()
    if not row:
        return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid username or password."})
    user_data = dict(row._mapping)
    if not user_data["is_active"]:
        return templates.TemplateResponse("login.html", {"request": request, "error": "This user account is disabled."})

    await db.execute(text("UPDATE sys_users SET last_login = CURRENT_TIMESTAMP WHERE user_id = :uid"), {"uid": user_data["user_id"]})
    await db.commit()

    valid_keys = await get_active_page_keys(db)
    page_perms = await load_user_permissions_from_db(db, user_data["user_id"], user_data.get("role_code"), user_data.get("permissions"), valid_keys)
    token = create_session_token({
        "user_id": user_data["user_id"],
        "username": user_data["username"],
        "full_name": user_data["full_name_en"] or user_data["full_name_ar"],
        "role_id": user_data["role_id"],
        "role_code": user_data["role_code"],
        "role_name": user_data["role_name_en"],
        "page_permissions": page_perms,
        "ui_density": normalize_ui_density(user_data.get("ui_density")),
        "ui_theme": normalize_ui_theme(user_data.get("ui_theme")),
        "ui_sound": normalize_ui_sound(user_data.get("ui_sound")),
    })
    response = RedirectResponse(url="/about", status_code=302)
    response.set_cookie(key="dic_session", value=token, httponly=True, max_age=86400 * 7)
    return response

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie("dic_session")
    return response

@app.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    return templates.TemplateResponse("about.html", {"request": request})

@app.get("/users", response_class=HTMLResponse)
async def users_page(request: Request):
    return templates.TemplateResponse("users.html", {"request": request})

class UserPagePermissionsSchema(BaseModel):
    page_permissions: dict[str, str]

@app.get("/api/users")
async def list_users(db: AsyncSession = Depends(get_db)):
    valid_keys = await get_active_page_keys(db)
    hierarchy = await load_page_hierarchy_from_db(db)
    res = await db.execute(text("""
        SELECT u.user_id, u.username, u.full_name_ar, u.full_name_en, u.role_id, u.is_active, r.role_code, r.role_name_en, r.permissions
        FROM sys_users u
        JOIN sys_roles r ON u.role_id = r.role_id
        ORDER BY u.user_id ASC
    """))
    user_rows = [dict(r._mapping) for r in res]
    rows = []
    for item in user_rows:
        item["page_permissions"] = await load_user_permissions_from_db(
            db, item["user_id"], item.get("role_code"), item.get("permissions"), valid_keys
        )
        item.pop("permissions", None)
        rows.append(item)
    return {"users": rows, "module_hierarchy": hierarchy, "page_keys": list(valid_keys)}

@app.post("/api/users/{user_id}/page-permissions")
async def update_user_page_permissions_api(user_id: int, payload: UserPagePermissionsSchema, request: Request, db: AsyncSession = Depends(get_db)):
    u_res = await db.execute(text("""
        SELECT u.user_id, u.username, u.full_name_en, u.full_name_ar, u.role_id, r.role_code, r.role_name_en
        FROM sys_users u
        JOIN sys_roles r ON u.role_id = r.role_id
        WHERE u.user_id = :uid
    """), {"uid": user_id})
    u_row = u_res.first()
    if not u_row:
        raise HTTPException(status_code=404, detail="User not found.")

    valid_keys = await get_active_page_keys(db)
    actor = (request.state.user or {}).get("username") or "ADMIN"
    cleaned = {}
    for k in valid_keys:
        val = payload.page_permissions.get(k, "none")
        cleaned[k] = val if val in ("none", "view", "edit") else "none"
        await db.execute(text("""
            INSERT INTO sys_user_permissions (user_id, page_key, access_level, granted_by, granted_at)
            VALUES (:uid, :pk, :lvl, :by, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id, page_key) DO UPDATE SET
                access_level = EXCLUDED.access_level,
                granted_by = EXCLUDED.granted_by,
                granted_at = CURRENT_TIMESTAMP
        """), {"uid": user_id, "pk": k, "lvl": cleaned[k], "by": actor})

    await db.commit()
    resp = JSONResponse(content={"status": "updated", "page_permissions": cleaned})
    if request.state.user and request.state.user.get("user_id") == user_id:
        new_token = create_session_token({
            "user_id": u_row.user_id,
            "username": u_row.username,
            "full_name": u_row.full_name_en or u_row.full_name_ar,
            "role_id": u_row.role_id,
            "role_code": u_row.role_code,
            "role_name": u_row.role_name_en,
            "page_permissions": cleaned,
            "ui_density": normalize_ui_density(request.state.user.get("ui_density")),
            "ui_theme": normalize_ui_theme(request.state.user.get("ui_theme")),
            "ui_sound": normalize_ui_sound(request.state.user.get("ui_sound")),
        })
        resp.set_cookie(key="dic_session", value=new_token, httponly=True, max_age=86400 * 7)
    return resp

@app.post("/api/users/create")
async def create_user_api(payload: UserCreateSchema, request: Request, db: AsyncSession = Depends(get_db)):
    uname = payload.username.strip().upper()
    if not uname or not payload.password:
        raise HTTPException(status_code=400, detail="Username and password are required.")
    pwd_hash = hash_password(payload.password.strip())
    valid_keys = await get_active_page_keys(db)
    actor = (request.state.user or {}).get("username") or "ADMIN"
    try:
        ins_res = await db.execute(text("""
            INSERT INTO sys_users (username, password_hash, full_name_ar, full_name_en, role_id, is_active)
            VALUES (:u, :p, :fn, :fn, :rid, true)
            RETURNING user_id
        """), {"u": uname, "p": pwd_hash, "fn": payload.full_name.strip() or uname, "rid": payload.role_id})
        new_uid = ins_res.scalar()
        raw_p = payload.page_permissions or {}
        for k in valid_keys:
            lvl = raw_p.get(k, "none" if k == "users" else "view")
            if lvl not in ("none", "view", "edit"):
                lvl = "none"
            await db.execute(text("""
                INSERT INTO sys_user_permissions (user_id, page_key, access_level, granted_by)
                VALUES (:uid, :pk, :lvl, :by)
                ON CONFLICT (user_id, page_key) DO UPDATE SET access_level = EXCLUDED.access_level
            """), {"uid": new_uid, "pk": k, "lvl": lvl, "by": actor})
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=400, detail=f"Could not create user: {str(e)}")
    return {"status": "created", "user_id": new_uid}

@app.post("/api/users/{user_id}/role")
async def update_user_role_api(user_id: int, payload: UserRoleUpdateSchema, db: AsyncSession = Depends(get_db)):
    await db.execute(text("UPDATE sys_users SET role_id = :rid WHERE user_id = :uid"), {"rid": payload.role_id, "uid": user_id})
    await db.commit()
    return {"status": "updated"}

@app.post("/api/users/{user_id}/password")
async def update_user_password_api(user_id: int, payload: UserPasswordUpdateSchema, db: AsyncSession = Depends(get_db)):
    pwd_hash = hash_password(payload.password.strip())
    await db.execute(text("UPDATE sys_users SET password_hash = :p WHERE user_id = :uid"), {"p": pwd_hash, "uid": user_id})
    await db.commit()
    return {"status": "password_updated"}
# ----------------- Module 5: Reports & Analytics (/reports) -----------------
@app.get("/reports", response_class=HTMLResponse)
async def reports_page(request: Request):
    return templates.TemplateResponse("reports.html", {"request": request})

ACTIVE_SO_BANKS_SQL = """
    SELECT b.bank_cd, b.bank_desc, COALESCE(NULLIF(TRIM(b.bank_e_desc), ''), b.bank_desc) AS bank_e_desc
    FROM lkp_banks b
    WHERE EXISTS (SELECT 1 FROM donor_item i WHERE i.bank2_cd = b.bank_cd)
       OR EXISTS (SELECT 1 FROM money_trans m WHERE m.bank_cd = b.bank_cd)
       OR EXISTS (SELECT 1 FROM bank_statement_load s WHERE s.bank_cd = b.bank_cd)
    ORDER BY b.bank_cd
"""

@app.get("/api/reports/meta")
async def get_reports_meta(db: AsyncSession = Depends(get_db)):
    banks_res = await db.execute(text(ACTIVE_SO_BANKS_SQL))
    banks = [dict(r._mapping) for r in banks_res]
    return {"banks": banks}

def _parse_month_range(from_month: Optional[str], to_month: Optional[str]):
    fm_str = (from_month or "2026-01")[:7]
    tm_str = (to_month or "2026-12")[:7]
    d_from = datetime.strptime(f"{fm_str}-01", "%Y-%m-%d").date()
    d_to = datetime.strptime(f"{tm_str}-01", "%Y-%m-%d").date()
    if d_to < d_from:
        d_from, d_to = d_to, d_from
    return d_from, d_to

@app.get("/api/reports/run")
async def run_report_api(
    report_type: str,
    bank_cd: Optional[int] = None,
    status_filter: Optional[str] = "ALL",
    audit_mode: Optional[str] = "NON_ACTIVE_DONOR_ACTIVE_SO",
    from_month: Optional[str] = None,
    to_month: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    bank_filter_sql = ""
    params: dict[str, Any] = {}
    if bank_cd and int(bank_cd) > 0:
        params["bank_cd"] = int(bank_cd)

    if report_type == "paid_unpaid_so":
        d_from, d_to = _parse_month_range(from_month, to_month)
        params["d_from"] = d_from
        params["d_to"] = d_to
        if "bank_cd" in params:
            bank_filter_sql = " AND m.bank_cd = :bank_cd"
        status_sql = ""
        if status_filter == "PAID":
            status_sql = " AND m.status_no = 1"
        elif status_filter == "UNPAID":
            status_sql = " AND COALESCE(m.status_no, 2) <> 1"

        sql = text(f"""
            SELECT TO_CHAR(m.month_year, 'YYYY-MM') AS month_str,
                   m.donor_no,
                   COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name_en,
                   COALESCE(NULLIF(TRIM(c.item_e_desc), ''), c.item_desc, m.item_no) AS item_no,
                   COALESCE(b.bank_e_desc, b.bank_desc, '') AS bank_name,
                   COALESCE(m.st_order_no, '') AS so_code,
                   m.paid_sum AS amount,
                   CASE WHEN m.status_no = 1 THEN 'Paid' ELSE 'Unpaid' END AS payment_status
            FROM money_trans m
            JOIN donor_master d ON m.donor_no = d.donor_no
            LEFT JOIN lkp_banks b ON m.bank_cd = b.bank_cd
            LEFT JOIN lkp_charity_items c ON m.item_no = c.item_cd
            WHERE m.month_year >= :d_from AND m.month_year <= :d_to
            {bank_filter_sql}
            {status_sql}
            ORDER BY m.month_year ASC, m.donor_no ASC
        """)
        res = await db.execute(sql, params)
        rows = [dict(r._mapping) for r in res]
        for r in rows:
            r["amount"] = float(r["amount"] or 0)
        paid_amt = round(sum(r["amount"] for r in rows if r["payment_status"] == "Paid"), 3)
        unpaid_amt = round(sum(r["amount"] for r in rows if r["payment_status"] != "Paid"), 3)
        return {
            "columns": ["month_str", "donor_no", "donor_name_en", "item_no", "bank_name", "so_code", "amount", "payment_status"],
            "headers": ["Month", "Donor No", "Donor Name", "Item", "Bank", "SO Code", "Amount (BHD)", "Status"],
            "rows": rows,
            "summary": {
                "total_rows": len(rows),
                "paid_amount": paid_amt,
                "unpaid_amount": unpaid_amt,
                "total_amount": round(paid_amt + unpaid_amt, 3)
            }
        }

    elif report_type == "so_revenues_summary":
        d_from, d_to = _parse_month_range(from_month, to_month)
        params["d_from"] = d_from
        params["d_to"] = d_to
        if "bank_cd" in params:
            bank_filter_sql = " AND m.bank_cd = :bank_cd"

        sql = text(f"""
            SELECT TO_CHAR(m.month_year, 'YYYY-MM') AS month_str,
                   COALESCE(b.bank_e_desc, b.bank_desc, 'All Banks') AS bank_name,
                   COUNT(*) AS total_txns,
                   SUM(CASE WHEN m.status_no = 1 THEN 1 ELSE 0 END) AS paid_txns,
                   SUM(CASE WHEN COALESCE(m.status_no, 2) <> 1 THEN 1 ELSE 0 END) AS unpaid_txns,
                   COALESCE(SUM(CASE WHEN m.status_no = 1 THEN m.paid_sum ELSE 0 END), 0) AS paid_amount,
                   COALESCE(SUM(CASE WHEN COALESCE(m.status_no, 2) <> 1 THEN m.paid_sum ELSE 0 END), 0) AS unpaid_amount,
                   COALESCE(SUM(m.paid_sum), 0) AS total_amount
            FROM money_trans m
            LEFT JOIN lkp_banks b ON m.bank_cd = b.bank_cd
            WHERE m.month_year >= :d_from AND m.month_year <= :d_to
            {bank_filter_sql}
            GROUP BY TO_CHAR(m.month_year, 'YYYY-MM'), COALESCE(b.bank_e_desc, b.bank_desc, 'All Banks')
            ORDER BY month_str ASC, bank_name ASC
        """)
        res = await db.execute(sql, params)
        rows = [dict(r._mapping) for r in res]
        for r in rows:
            r["paid_amount"] = float(r["paid_amount"] or 0)
            r["unpaid_amount"] = float(r["unpaid_amount"] or 0)
            r["total_amount"] = float(r["total_amount"] or 0)
        return {
            "columns": ["month_str", "bank_name", "total_txns", "paid_txns", "unpaid_txns", "paid_amount", "unpaid_amount", "total_amount"],
            "headers": ["Month", "Bank", "Total Txns", "Paid Txns", "Unpaid Txns", "Paid (BHD)", "Unpaid (BHD)", "Total SO (BHD)"],
            "rows": rows,
            "summary": {
                "total_rows": len(rows),
                "paid_amount": round(sum(r["paid_amount"] for r in rows), 3),
                "unpaid_amount": round(sum(r["unpaid_amount"] for r in rows), 3),
                "total_amount": round(sum(r["total_amount"] for r in rows), 3)
            }
        }

    elif report_type == "bank_statement_income":
        d_from, d_to = _parse_month_range(from_month, to_month)
        params["d_from"] = d_from
        params["d_to"] = d_to
        if "bank_cd" in params:
            bank_filter_sql = " AND l.bank_cd = :bank_cd"

        # Includes Cash/Fawri deposits AND Standing Orders updated via bank statement reconciliation
        sql = text(f"""
            SELECT TO_CHAR(l.money_trans_month, 'YYYY-MM') AS month_str,
                   COALESCE(b.bank_e_desc, b.bank_desc, '') AS bank_name,
                   CASE
                       WHEN COALESCE(l.cash_deposit, 2) <> 2 THEN 'Cash / Fawri'
                       ELSE 'Reconciled Standing Order'
                   END AS income_source,
                   COALESCE(l.donor_no, 0) AS donor_no,
                   COALESCE(l.bank_stmnt_paydesc, '') AS pay_description,
                   l.bank_stmnt_payamt AS amount,
                   CASE WHEN l.money_trans_status = 1 THEN 'Updated / Paid' ELSE 'Loaded Only' END AS recon_status
            FROM bank_statement_load l
            LEFT JOIN lkp_banks b ON l.bank_cd = b.bank_cd
            WHERE l.money_trans_month >= :d_from AND l.money_trans_month <= :d_to
            {bank_filter_sql}
              AND (COALESCE(l.cash_deposit, 2) <> 2 OR l.money_trans_status = 1)
            ORDER BY l.money_trans_month ASC, l.trans_id ASC
        """)
        res = await db.execute(sql, params)
        rows = [dict(r._mapping) for r in res]
        for r in rows:
            r["amount"] = float(r["amount"] or 0)
        cash_amt = round(sum(r["amount"] for r in rows if r["income_source"] == "Cash / Fawri"), 3)
        so_amt = round(sum(r["amount"] for r in rows if r["income_source"] != "Cash / Fawri"), 3)
        return {
            "columns": ["month_str", "bank_name", "income_source", "donor_no", "pay_description", "amount", "recon_status"],
            "headers": ["Month", "Bank", "Source Type", "Donor No", "Description", "Amount (BHD)", "Status"],
            "rows": rows,
            "summary": {
                "total_rows": len(rows),
                "cash_fawri_amount": cash_amt,
                "reconciled_so_amount": so_amt,
                "total_amount": round(cash_amt + so_amt, 3)
            }
        }

    elif report_type == "new_so":
        df_str = from_date or "2026-01-01"
        dt_str = to_date or "2026-12-31"
        params["df"] = datetime.strptime(df_str, "%Y-%m-%d").date()
        params["dt"] = datetime.strptime(dt_str, "%Y-%m-%d").date()
        if "bank_cd" in params:
            bank_filter_sql = " AND i.bank2_cd = :bank_cd"

        sql = text(f"""
            SELECT i.so_id,
                   i.donor_no,
                   COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name_en,
                   COALESCE(NULLIF(TRIM(c.item_e_desc), ''), c.item_desc, i.item_no) AS item_no,
                   COALESCE(b.bank_e_desc, b.bank_desc, '') AS bank_name,
                   TO_CHAR(i.donation_start_date, 'YYYY-MM-DD') AS start_date,
                   i.monthly_pay AS amount,
                   CASE WHEN i.status_no = 1 THEN 'Active' ELSE 'Inactive' END AS so_status
            FROM donor_item i
            JOIN donor_master d ON i.donor_no = d.donor_no
            LEFT JOIN lkp_banks b ON i.bank2_cd = b.bank_cd
            LEFT JOIN lkp_charity_items c ON i.item_no = c.item_cd
            WHERE i.donation_start_date >= :df AND i.donation_start_date <= :dt
            {bank_filter_sql}
            ORDER BY i.donation_start_date DESC, i.so_id DESC
        """)
        res = await db.execute(sql, params)
        rows = [dict(r._mapping) for r in res]
        for r in rows:
            r["amount"] = float(r["amount"] or 0)
        return {
            "columns": ["so_id", "donor_no", "donor_name_en", "item_no", "bank_name", "start_date", "amount", "so_status"],
            "headers": ["SO ID", "Donor No", "Donor Name", "Item", "Bank", "Start Date", "Monthly Pay (BHD)", "SO Status"],
            "rows": rows,
            "summary": {
                "total_rows": len(rows),
                "total_amount": round(sum(r["amount"] for r in rows), 3)
            }
        }

    elif report_type == "data_audit":
        if "bank_cd" in params:
            bank_filter_sql = " AND i.bank2_cd = :bank_cd"
        if audit_mode == "ACTIVE_DONOR_INACTIVE_SO":
            sql = text(f"""
                SELECT i.so_id,
                       i.donor_no,
                       COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name_en,
                       'Active Donor' AS donor_state,
                       'Inactive SO' AS so_state,
                       COALESCE(b.bank_e_desc, b.bank_desc, '') AS bank_name,
                       i.monthly_pay AS amount
                FROM donor_item i
                JOIN donor_master d ON i.donor_no = d.donor_no
                LEFT JOIN lkp_banks b ON i.bank2_cd = b.bank_cd
                WHERE d.status_no = 1 AND i.status_no <> 1
                {bank_filter_sql}
                ORDER BY i.donor_no ASC, i.so_id ASC
            """)
        else:
            sql = text(f"""
                SELECT i.so_id,
                       i.donor_no,
                       COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name_en,
                       'Inactive Donor' AS donor_state,
                       'Active SO' AS so_state,
                       COALESCE(b.bank_e_desc, b.bank_desc, '') AS bank_name,
                       i.monthly_pay AS amount
                FROM donor_item i
                JOIN donor_master d ON i.donor_no = d.donor_no
                LEFT JOIN lkp_banks b ON i.bank2_cd = b.bank_cd
                WHERE d.status_no <> 1 AND i.status_no = 1
                {bank_filter_sql}
                ORDER BY i.donor_no ASC, i.so_id ASC
            """)
        res = await db.execute(sql, params)
        rows = [dict(r._mapping) for r in res]
        for r in rows:
            r["amount"] = float(r["amount"] or 0)
        return {
            "columns": ["so_id", "donor_no", "donor_name_en", "donor_state", "so_state", "bank_name", "amount"],
            "headers": ["SO ID", "Donor No", "Donor Name", "Donor Status", "SO Status", "Bank", "Monthly Pay (BHD)"],
            "rows": rows,
            "summary": {
                "total_rows": len(rows),
                "total_amount": round(sum(r["amount"] for r in rows), 3)
            }
        }

    elif report_type == "unpaid_followup":
        df_str = from_date or "2026-01-01"
        dt_str = to_date or "2026-12-31"
        params["df"] = datetime.strptime(df_str, "%Y-%m-%d").date()
        params["dt"] = datetime.strptime(dt_str, "%Y-%m-%d").date()
        if "bank_cd" in params:
            bank_filter_sql = " AND m.bank_cd = :bank_cd"
        so_status_sql = ""
        if status_filter == "ACTIVE_SO":
            so_status_sql = " AND i.status_no = 1"
        elif status_filter == "INACTIVE_SO":
            so_status_sql = " AND i.status_no <> 1"

        sql = text(f"""
            SELECT m.donor_no,
                   COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name_en,
                   COALESCE(d.donor_mobile, d.donor_tel1, '') AS mobile,
                   COALESCE(b.bank_e_desc, b.bank_desc, '') AS bank_name,
                   CASE WHEN i.status_no = 1 THEN 'Active' ELSE 'Inactive' END AS so_status,
                   TO_CHAR(m.month_year, 'YYYY-MM') AS unpaid_month,
                   m.paid_sum AS unpaid_amount
            FROM money_trans m
            JOIN donor_master d ON m.donor_no = d.donor_no
            LEFT JOIN donor_item i ON m.so_id = i.so_id
            LEFT JOIN lkp_banks b ON m.bank_cd = b.bank_cd
            WHERE COALESCE(m.status_no, 2) <> 1
              AND m.month_year >= :df AND m.month_year <= :dt
              {bank_filter_sql}
              {so_status_sql}
            ORDER BY m.month_year DESC, m.donor_no ASC
        """)
        res = await db.execute(sql, params)
        rows = [dict(r._mapping) for r in res]
        for r in rows:
            r["unpaid_amount"] = float(r["unpaid_amount"] or 0)
        return {
            "columns": ["donor_no", "donor_name_en", "mobile", "bank_name", "so_status", "unpaid_month", "unpaid_amount"],
            "headers": ["Donor No", "Donor Name", "Mobile", "Bank", "SO Status", "Unpaid Month", "Unpaid (BHD)"],
            "rows": rows,
            "summary": {
                "total_rows": len(rows),
                "total_amount": round(sum(r["unpaid_amount"] for r in rows), 3)
            }
        }

    raise HTTPException(status_code=400, detail="Unsupported report_type")
# ----------------- Matrix Reports API (/api/reports/matrix) -----------------
@app.get("/reports-matrix", response_class=HTMLResponse)
async def reports_matrix_page(request: Request):
    return templates.TemplateResponse("matrix_reports.html", {"request": request})

@app.get("/api/reports/matrix")
async def get_reports_matrix_api(
    years: Optional[str] = "2025,2026",
    bank_cd: Optional[int] = None,
    search_q: Optional[str] = None,
    page: int = 1,
    page_size: int = 100,
    export_all: bool = False,
    db: AsyncSession = Depends(get_db)
):
    raw_years = [int(y.strip()) for y in (years or "2026").split(",") if y.strip().isdigit()]
    if not raw_years:
        raw_years = [2026]
    selected_years = sorted(set(raw_years))
    single_year = (len(selected_years) == 1)

    month_names = {
        1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
        7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"
    }

    periods = []
    for yr in selected_years:
        for m in range(1, 13):
            periods.append({
                "key": f"{yr}-{m:02d}",
                "month_start": f"{yr}-{m:02d}-01",
                "label": month_names[m] if single_year else f"{yr}-{m:02d}",
                "year": yr,
                "month": m
            })

    period_keys = [p["key"] for p in periods]

    banks_res = await db.execute(text(ACTIVE_SO_BANKS_SQL))
    all_banks = [dict(r._mapping) for r in banks_res]
    if bank_cd and int(bank_cd) > 0:
        target_banks = [b for b in all_banks if int(b["bank_cd"]) == int(bank_cd)]
    else:
        target_banks = all_banks

    min_date = date(min(selected_years), 1, 1)
    max_date = date(max(selected_years), 12, 31)
    date_params = {"yrs": selected_years, "min_date": min_date, "max_date": max_date}

    bsl_sql = text(
        "SELECT bank_cd, TO_CHAR(money_trans_month, 'YYYY-MM') AS p_key, "
        "COALESCE(SUM(bank_stmnt_payamt), 0) AS gen_amt "
        "FROM bank_statement_load "
        "WHERE money_trans_month >= :min_date AND money_trans_month <= :max_date "
        "AND EXTRACT(YEAR FROM money_trans_month)::int = ANY(:yrs) "
        "AND (COALESCE(cash_deposit, 2) <> 2 OR money_trans_status = 1) "
        "GROUP BY bank_cd, TO_CHAR(money_trans_month, 'YYYY-MM')"
    )
    bsl_res = await db.execute(bsl_sql, date_params)
    gen_map = {}
    for r in bsl_res:
        m = r._mapping
        gen_map[(int(m["bank_cd"]), str(m["p_key"]))] = float(m["gen_amt"] or 0)

    paid_so_sql = text(
        "SELECT bank_cd, TO_CHAR(month_year, 'YYYY-MM') AS p_key, "
        "COALESCE(SUM(paid_sum), 0) AS so_amt "
        "FROM money_trans "
        "WHERE month_year >= :min_date AND month_year <= :max_date "
        "AND EXTRACT(YEAR FROM month_year)::int = ANY(:yrs) "
        "AND status_no = 1 "
        "GROUP BY bank_cd, TO_CHAR(month_year, 'YYYY-MM')"
    )
    paid_so_res = await db.execute(paid_so_sql, date_params)
    bank_so_map = {}
    for r in paid_so_res:
        m = r._mapping
        bank_so_map[(int(m["bank_cd"]), str(m["p_key"]))] = float(m["so_amt"] or 0)

    bank_rows = []
    period_gen_totals = {k: 0.0 for k in period_keys}
    period_so_totals = {k: 0.0 for k in period_keys}
    grand_gen_total = 0.0
    grand_so_total = 0.0

    for b in target_banks:
        bcd = int(b["bank_cd"])
        bname = b["bank_e_desc"] or b["bank_desc"] or f"Bank #{bcd}"
        cells = {}
        row_gen = 0.0
        row_so = 0.0
        for k in period_keys:
            g_val = round(gen_map.get((bcd, k), 0.0), 3)
            s_val = round(bank_so_map.get((bcd, k), 0.0), 3)
            cells[k] = {"general": g_val, "so": s_val}
            row_gen = round(row_gen + g_val, 3)
            row_so = round(row_so + s_val, 3)
            period_gen_totals[k] = round(period_gen_totals[k] + g_val, 3)
            period_so_totals[k] = round(period_so_totals[k] + s_val, 3)

        grand_gen_total = round(grand_gen_total + row_gen, 3)
        grand_so_total = round(grand_so_total + row_so, 3)

        if not (bank_cd and int(bank_cd) > 0) and row_gen == 0.0 and row_so == 0.0:
            continue

        bank_rows.append({
            "bank_cd": bcd,
            "bank_name": bname,
            "cells": cells,
            "total_general": row_gen,
            "total_so": row_so
        })

    so_params: dict[str, Any] = {"yrs": selected_years, "min_date": min_date, "max_date": max_date}
    # Exclude inactive SOs that have NO paid transaction in the selected years
    so_where = [
        "(i.status_no = 1 OR EXISTS ("
        "SELECT 1 FROM money_trans m "
        "WHERE m.so_id = i.so_id AND m.status_no = 1 "
        "AND m.month_year >= :min_date AND m.month_year <= :max_date "
        "AND EXTRACT(YEAR FROM m.month_year)::int = ANY(:yrs)"
        "))"
    ]
    if bank_cd and int(bank_cd) > 0:
        so_where.append("i.bank2_cd = :bank_cd")
        so_params["bank_cd"] = int(bank_cd)
    if search_q and search_q.strip():
        so_where.append(
            "(CAST(i.so_id AS TEXT) ILIKE :q OR CAST(i.donor_no AS TEXT) ILIKE :q "
            "OR COALESCE(d.donor_ename, '') ILIKE :q OR COALESCE(d.donor_name, '') ILIKE :q)"
        )
        so_params["q"] = f"%{search_q.strip()}%"

    so_list_sql = text(
        "SELECT i.so_id, i.donor_no, "
        "COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name_en, "
        "COALESCE(i.monthly_pay, 0)::float8 AS monthly_pay, "
        "COALESCE(i.status_no, 2) AS so_status, "
        "COALESCE(TO_CHAR(i.donation_start_date, 'YYYY-MM-DD'), '') AS start_date_str, "
        "COALESCE(b.bank_e_desc, b.bank_desc, '') AS bank_name "
        "FROM donor_item i "
        "JOIN donor_master d ON i.donor_no = d.donor_no "
        "LEFT JOIN lkp_banks b ON i.bank2_cd = b.bank_cd "
        f"WHERE {' AND '.join(so_where)} "
        "ORDER BY COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) ASC, i.so_id ASC"
    )
    so_list_res = await db.execute(so_list_sql, so_params)
    so_rows_raw = so_list_res.fetchall()

    mt_sql = text(
        "SELECT so_id, TO_CHAR(month_year, 'YYYY-MM') AS p_key, "
        "COALESCE(status_no, 2) AS status_no, COALESCE(paid_sum, 0)::float8 AS amt "
        "FROM money_trans "
        "WHERE month_year >= :min_date AND month_year <= :max_date "
        "AND EXTRACT(YEAR FROM month_year)::int = ANY(:yrs)"
    )
    mt_res = await db.execute(mt_sql, date_params)
    mt_by_so: dict[int, dict[str, tuple[int, float]]] = {}
    for sid_val, p_key_val, st_val, amt_val in mt_res.fetchall():
        sub = mt_by_so.get(sid_val)
        if sub is None:
            mt_by_so[sid_val] = {p_key_val: (st_val, amt_val)}
        else:
            sub[p_key_val] = (st_val, amt_val)

    so_matrix_all_rows = []
    col_paid_totals = {k: 0.0 for k in period_keys}
    col_unpaid_totals = {k: 0.0 for k in period_keys}
    all_paid_sum = 0.0
    all_unpaid_sum = 0.0
    period_pairs = [(p["key"], p["month_start"]) for p in periods]

    eff_page_size = max(1, int(page_size or 100))
    total_raw = len(so_rows_raw)
    total_pages_est = max(1, (total_raw + eff_page_size - 1) // eff_page_size)
    cur_page = max(1, min(int(page or 1), total_pages_est))
    start_idx = (cur_page - 1) * eff_page_size
    end_idx = start_idx + eff_page_size

    valid_idx = 0
    for sid, donor_no, donor_name_en, monthly_pay, so_status, start_str, bank_name in so_rows_raw:
        monthly_amt = round(monthly_pay, 3)
        is_so_active = (so_status == 1)
        start_prefix = start_str[:10] if start_str else ""
        so_mt = mt_by_so.get(sid)

        in_page = export_all or (start_idx <= valid_idx < end_idx)
        cells = {} if in_page else None
        row_paid = 0.0
        row_unpaid = 0.0

        for k, m_start in period_pairs:
            rec = so_mt.get(k) if so_mt else None
            if rec is not None:
                st_no, rec_amt = rec
                amt_val = round(rec_amt, 3) if rec_amt > 0 else monthly_amt
                if st_no == 1:
                    if in_page:
                        cells[k] = {"state": "paid", "amt": amt_val}
                    row_paid += amt_val
                    col_paid_totals[k] += amt_val
                else:
                    if in_page:
                        cells[k] = {"state": "unpaid", "amt": amt_val}
                    row_unpaid += amt_val
                    col_unpaid_totals[k] += amt_val
            else:
                if is_so_active and (not start_prefix or start_prefix <= m_start):
                    if in_page:
                        cells[k] = {"state": "unpaid", "amt": monthly_amt}
                    row_unpaid += monthly_amt
                    col_unpaid_totals[k] += monthly_amt
                else:
                    if in_page:
                        cells[k] = {"state": "none", "amt": 0.0}

        if not is_so_active and row_paid <= 0:
            continue

        row_paid = round(row_paid, 3)
        row_unpaid = round(row_unpaid, 3)
        all_paid_sum += row_paid
        all_unpaid_sum += row_unpaid

        if in_page:
            donor_label = donor_name_en.strip() if donor_name_en else f"Donor #{donor_no}"
            so_matrix_all_rows.append({
                "so_id": sid,
                "donor_no": donor_no,
                "donor_name": donor_label,
                "bank_name": bank_name,
                "monthly_pay": monthly_amt,
                "so_active": is_so_active,
                "cells": cells,
                "paid_total": row_paid,
                "unpaid_total": row_unpaid
            })
        valid_idx += 1

    total_valid_rows = valid_idx
    total_pages = max(1, (total_valid_rows + eff_page_size - 1) // eff_page_size)
    if cur_page > total_pages:
        cur_page = total_pages

    for k in period_keys:
        col_paid_totals[k] = round(col_paid_totals[k], 3)
        col_unpaid_totals[k] = round(col_unpaid_totals[k], 3)
    all_paid_sum = round(all_paid_sum, 3)
    all_unpaid_sum = round(all_unpaid_sum, 3)

    return {
        "years": selected_years,
        "periods": periods,
        "banks_matrix": {
            "rows": bank_rows,
            "period_totals": {
                k: {"general": period_gen_totals[k], "so": period_so_totals[k]}
                for k in period_keys
            },
            "grand_total": {"general": grand_gen_total, "so": grand_so_total}
        },
        "so_matrix": {
            "rows": so_matrix_all_rows,
            "period_totals": {
                k: {"paid": col_paid_totals[k], "unpaid": col_unpaid_totals[k]}
                for k in period_keys
            },
            "grand_total": {"paid": all_paid_sum, "unpaid": all_unpaid_sum},
            "pagination": {
                "page": cur_page,
                "page_size": eff_page_size,
                "total_rows": total_valid_rows,
                "total_pages": total_pages
            }
        }
    }

# ----------------- Executive Standing Orders Dashboard (/reports-dashboard) -----------------
@app.get("/reports-dashboard", response_class=HTMLResponse)
async def reports_dashboard_page(request: Request):
    return templates.TemplateResponse("so_dashboard.html", {"request": request})

@app.get("/api/reports/dashboard")
async def get_so_executive_dashboard_api(
    year: int = 2026,
    bank_cd: Optional[int] = None,
    item_no: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    prev_year = year - 1
    yr_start = date(year, 1, 1)
    yr_end = date(year, 12, 31)
    prev_start = date(prev_year, 1, 1)
    prev_end = date(prev_year, 12, 31)

    # 1. Load Setup, Banks & Charity Items
    setup_res = await db.execute(text("SELECT not_paid_month, not_paid_month2, so_min_amt, accepted_delayed_months, grace_period_months FROM sys_donor_setup LIMIT 1"))
    setup_row = setup_res.first()
    ref_month = (setup_row.not_paid_month2 or setup_row.not_paid_month or date(2026, 9, 1)) if setup_row else date(2026, 9, 1)
    accepted_delay = int(setup_row.accepted_delayed_months or 6) if setup_row else 6
    grace_months = int(setup_row.grace_period_months or 2) if setup_row else 2

    banks_res = await db.execute(text(ACTIVE_SO_BANKS_SQL))
    all_banks = [dict(r._mapping) for r in banks_res]

    items_res = await db.execute(text("SELECT item_cd, item_desc, item_e_desc FROM lkp_charity_items ORDER BY item_cd"))
    all_items = [dict(r._mapping) for r in items_res]

    # Build dynamic filter clauses
    di_filters = ["1=1"]
    mt_filters = ["1=1"]
    bsl_filters = ["1=1"]
    params: dict[str, Any] = {
        "yr_start": yr_start,
        "yr_end": yr_end,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "ref_month": ref_month
    }

    if bank_cd and int(bank_cd) > 0:
        params["bank_cd"] = int(bank_cd)
        di_filters.append("i.bank2_cd = :bank_cd")
        mt_filters.append("m.bank_cd = :bank_cd")
        bsl_filters.append("b.bank_cd = :bank_cd")

    if item_no and item_no.strip():
        params["item_no"] = item_no.strip()
        di_filters.append("i.item_no = :item_no")
        mt_filters.append("m.item_no = :item_no")

    di_where = " AND ".join(di_filters)
    mt_where = " AND ".join(mt_filters)
    bsl_where = " AND ".join(bsl_filters)

    # 2. Donors & Standing Orders Portfolio Summary
    donors_res = await db.execute(text("""
        SELECT
            COUNT(*) FILTER (WHERE status_no = 1) AS active_donors,
            COUNT(*) FILTER (WHERE status_no <> 1) AS inactive_donors,
            COUNT(*) AS total_donors
        FROM donor_master
    """))
    d_row = donors_res.first()

    portfolio_res = await db.execute(text(f"""
        SELECT
            COUNT(*) FILTER (WHERE i.status_no = 1) AS active_so_count,
            COUNT(*) FILTER (WHERE i.status_no <> 1) AS inactive_so_count,
            COALESCE(SUM(i.monthly_pay) FILTER (WHERE i.status_no = 1), 0) AS expected_monthly_bhd,
            COALESCE(AVG(i.monthly_pay) FILTER (WHERE i.status_no = 1), 0) AS avg_so_bhd,
            COUNT(DISTINCT i.donor_no) FILTER (WHERE i.status_no = 1) AS active_so_donors,
            COUNT(*) FILTER (WHERE i.donation_start_date >= :yr_start AND i.donation_start_date <= :yr_end) AS new_so_count,
            COALESCE(SUM(i.monthly_pay) FILTER (WHERE i.donation_start_date >= :yr_start AND i.donation_start_date <= :yr_end), 0) AS new_so_bhd
        FROM donor_item i
        WHERE {di_where}
    """), params)
    p_row = portfolio_res.first()

    expected_monthly_bhd = round(float(p_row.expected_monthly_bhd or 0), 3)
    active_so_count = int(p_row.active_so_count or 0)
    inactive_so_count = int(p_row.inactive_so_count or 0)
    avg_so_bhd = round(float(p_row.avg_so_bhd or 0), 3)

    # Deactivations in selected year
    deact_where = "h.deactive_date >= :yr_start AND h.deactive_date <= :yr_end"
    if bank_cd and int(bank_cd) > 0:
        deact_where += " AND h.bank_cd = :bank_cd"
    if item_no and item_no.strip():
        deact_where += " AND CAST(h.item_no AS TEXT) = :item_no"

    deact_res = await db.execute(text(f"""
        SELECT
            COUNT(*) AS deact_count,
            COALESCE(SUM(COALESCE(i.monthly_pay, 0)), 0) AS deact_bhd
        FROM donor_item_deactiv_hist h
        LEFT JOIN donor_item i ON (
            h.so_id = i.so_id
            OR (h.so_id IS NULL AND h.donor_no = i.donor_no AND CAST(h.item_no AS TEXT) = i.item_no AND h.donation_start_date = i.donation_start_date)
        )
        WHERE {deact_where}
    """), params)
    deact_row = deact_res.first()
    deact_count = int(deact_row.deact_count or 0)
    deact_bhd = round(float(deact_row.deact_bhd or 0), 3)

    # 3. Monthly Trend for Selected Year & Previous Year (from money_trans)
    mt_trend_res = await db.execute(text(f"""
        SELECT
            EXTRACT(YEAR FROM m.month_year)::int AS yr,
            EXTRACT(MONTH FROM m.month_year)::int AS mo,
            COALESCE(SUM(m.paid_sum) FILTER (WHERE m.status_no = 1), 0) AS collected_bhd,
            COUNT(*) FILTER (WHERE m.status_no = 1) AS paid_count,
            COALESCE(SUM(m.paid_sum) FILTER (WHERE m.status_no <> 1), 0) AS unpaid_bhd,
            COUNT(*) FILTER (WHERE m.status_no <> 1) AS unpaid_count
        FROM money_trans m
        WHERE m.month_year >= :prev_start AND m.month_year <= :yr_end
          AND {mt_where}
        GROUP BY EXTRACT(YEAR FROM m.month_year)::int, EXTRACT(MONTH FROM m.month_year)::int
    """), params)

    mt_by_ym: dict[tuple[int, int], dict] = {}
    for r in mt_trend_res:
        mt_by_ym[(int(r.yr), int(r.mo))] = {
            "collected_bhd": round(float(r.collected_bhd or 0), 3),
            "paid_count": int(r.paid_count or 0),
            "unpaid_bhd": round(float(r.unpaid_bhd or 0), 3),
            "unpaid_count": int(r.unpaid_count or 0)
        }

    # General / Fawri / Cash donations from bank_statement_load in Selected Year
    bsl_trend_res = await db.execute(text(f"""
        SELECT
            EXTRACT(MONTH FROM b.money_trans_month)::int AS mo,
            COALESCE(SUM(b.bank_stmnt_payamt) FILTER (WHERE COALESCE(b.cash_deposit, 2) <> 2), 0) AS general_bhd,
            COUNT(*) AS total_rows,
            COUNT(*) FILTER (WHERE b.sys_found = 1) AS matched_rows,
            COUNT(*) FILTER (WHERE COALESCE(b.sys_found, 0) <> 1) AS unmatched_rows
        FROM bank_statement_load b
        WHERE b.money_trans_month >= :yr_start AND b.money_trans_month <= :yr_end
          AND {bsl_where}
        GROUP BY EXTRACT(MONTH FROM b.money_trans_month)::int
    """), params)
    bsl_by_mo: dict[int, dict] = {}
    for r in bsl_trend_res:
        bsl_by_mo[int(r.mo)] = {
            "general_bhd": round(float(r.general_bhd or 0), 3),
            "total_rows": int(r.total_rows or 0),
            "matched_rows": int(r.matched_rows or 0),
            "unmatched_rows": int(r.unmatched_rows or 0)
        }

    month_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    monthly_trend = []
    ytd_collected_bhd = 0.0
    ytd_paid_installments = 0
    ytd_unpaid_bhd = 0.0
    ytd_unpaid_installments = 0
    prev_year_same_months_bhd = 0.0
    prev_year_full_bhd = 0.0
    ytd_general_bank_bhd = 0.0
    stmnt_total_rows = 0
    stmnt_matched_rows = 0
    stmnt_unmatched_rows = 0
    active_months_in_year = 0

    for m_idx in range(1, 13):
        cur_m = mt_by_ym.get((year, m_idx), {"collected_bhd": 0.0, "paid_count": 0, "unpaid_bhd": 0.0, "unpaid_count": 0})
        prv_m = mt_by_ym.get((prev_year, m_idx), {"collected_bhd": 0.0, "paid_count": 0, "unpaid_bhd": 0.0, "unpaid_count": 0})
        bsl_m = bsl_by_mo.get(m_idx, {"general_bhd": 0.0, "total_rows": 0, "matched_rows": 0, "unmatched_rows": 0})

        col_val = cur_m["collected_bhd"]
        unp_val = cur_m["unpaid_bhd"]
        prv_val = prv_m["collected_bhd"]
        gen_val = bsl_m["general_bhd"]
        exp_val = round(col_val + unp_val, 3) if (col_val + unp_val) > 0 else expected_monthly_bhd

        ytd_collected_bhd = round(ytd_collected_bhd + col_val, 3)
        ytd_paid_installments += cur_m["paid_count"]
        ytd_unpaid_bhd = round(ytd_unpaid_bhd + unp_val, 3)
        ytd_unpaid_installments += cur_m["unpaid_count"]
        prev_year_full_bhd = round(prev_year_full_bhd + prv_val, 3)
        if col_val > 0 or unp_val > 0:
            active_months_in_year += 1
            prev_year_same_months_bhd = round(prev_year_same_months_bhd + prv_val, 3)

        ytd_general_bank_bhd = round(ytd_general_bank_bhd + gen_val, 3)
        stmnt_total_rows += bsl_m["total_rows"]
        stmnt_matched_rows += bsl_m["matched_rows"]
        stmnt_unmatched_rows += bsl_m["unmatched_rows"]

        monthly_trend.append({
            "month_num": m_idx,
            "month_label": month_labels[m_idx - 1],
            "month_key": f"{year}-{m_idx:02d}",
            "expected_so_bhd": exp_val,
            "collected_so_bhd": col_val,
            "unpaid_so_bhd": unp_val,
            "prev_year_so_bhd": prv_val,
            "general_donations_bhd": gen_val,
            "total_inflow_bhd": round(col_val + gen_val, 3)
        })

    ytd_billed_total = round(ytd_collected_bhd + ytd_unpaid_bhd, 3)
    collection_efficiency_pct = round((ytd_collected_bhd / ytd_billed_total) * 100, 1) if ytd_billed_total > 0 else 0.0
    cmp_base = prev_year_same_months_bhd if prev_year_same_months_bhd > 0 else prev_year_full_bhd
    yoy_growth_pct = round(((ytd_collected_bhd - cmp_base) / cmp_base) * 100, 1) if cmp_base > 0 else 0.0
    stmnt_match_rate_pct = round((stmnt_matched_rows / stmnt_total_rows) * 100, 1) if stmnt_total_rows > 0 else 0.0

    # 4. Bank Performance & Statement Freshness Matrix
    bank_perf_res = await db.execute(text(f"""
        SELECT
            b.bank_cd,
            b.bank_desc,
            b.bank_e_desc,
            COALESCE(di.active_so_count, 0) AS active_so_count,
            COALESCE(di.expected_monthly_bhd, 0) AS expected_monthly_bhd,
            COALESCE(mt.collected_bhd, 0) AS ytd_collected_bhd,
            COALESCE(mt.unpaid_bhd, 0) AS ytd_unpaid_bhd,
            COALESCE(bsl.general_bhd, 0) AS ytd_general_bhd,
            COALESCE(bsl.matched_rows, 0) AS stmnt_matched,
            COALESCE(bsl.unmatched_rows, 0) AS stmnt_unmatched,
            TO_CHAR(bsl_max.last_stmnt_month, 'YYYY-MM') AS last_stmnt_month,
            upd.updated_by AS last_updated_by,
            COALESCE(upd.updated_amt, 0) AS last_updated_amt
        FROM lkp_banks b
        LEFT JOIN (
            SELECT bank2_cd AS bank_cd,
                   COUNT(*) FILTER (WHERE status_no = 1) AS active_so_count,
                   SUM(monthly_pay) FILTER (WHERE status_no = 1) AS expected_monthly_bhd
            FROM donor_item i
            WHERE {di_where}
            GROUP BY bank2_cd
        ) di ON b.bank_cd = di.bank_cd
        LEFT JOIN (
            SELECT bank_cd,
                   SUM(paid_sum) FILTER (WHERE status_no = 1) AS collected_bhd,
                   SUM(paid_sum) FILTER (WHERE status_no <> 1) AS unpaid_bhd
            FROM money_trans m
            WHERE m.month_year >= :yr_start AND m.month_year <= :yr_end
              AND {mt_where}
            GROUP BY bank_cd
        ) mt ON b.bank_cd = mt.bank_cd
        LEFT JOIN (
            SELECT bank_cd,
                   SUM(bank_stmnt_payamt) FILTER (WHERE COALESCE(cash_deposit, 2) <> 2) AS general_bhd,
                   COUNT(*) FILTER (WHERE sys_found = 1) AS matched_rows,
                   COUNT(*) FILTER (WHERE COALESCE(sys_found, 0) <> 1) AS unmatched_rows
            FROM bank_statement_load b
            WHERE b.money_trans_month >= :yr_start AND b.money_trans_month <= :yr_end
              AND {bsl_where}
            GROUP BY bank_cd
        ) bsl ON b.bank_cd = bsl.bank_cd
        LEFT JOIN (
            SELECT bank_cd, MAX(money_trans_month) AS last_stmnt_month
            FROM bank_statement_load
            GROUP BY bank_cd
        ) bsl_max ON b.bank_cd = bsl_max.bank_cd
        LEFT JOIN (
            SELECT DISTINCT ON (bank_cd) bank_cd, month_year, updated_by, updated_amt
            FROM bankmonthly_stmntupd
            ORDER BY bank_cd, month_year DESC
        ) upd ON b.bank_cd = upd.bank_cd
        WHERE (COALESCE(di.active_so_count, 0) > 0 OR COALESCE(mt.collected_bhd, 0) > 0 OR COALESCE(bsl.general_bhd, 0) > 0)
        ORDER BY COALESCE(mt.collected_bhd, 0) DESC, COALESCE(di.expected_monthly_bhd, 0) DESC
    """), params)

    banks_performance = []
    latest_overall_stmnt = None
    for r in bank_perf_res:
        col_b = round(float(r.ytd_collected_bhd or 0), 3)
        unp_b = round(float(r.ytd_unpaid_bhd or 0), 3)
        tot_b = round(col_b + unp_b, 3)
        rate_b = round((col_b / tot_b) * 100, 1) if tot_b > 0 else 0.0
        l_mo = r.last_stmnt_month
        if l_mo and (not latest_overall_stmnt or l_mo > latest_overall_stmnt):
            latest_overall_stmnt = l_mo
        banks_performance.append({
            "bank_cd": int(r.bank_cd),
            "bank_name_en": r.bank_e_desc or r.bank_desc,
            "bank_name_ar": r.bank_desc,
            "active_so_count": int(r.active_so_count or 0),
            "expected_monthly_bhd": round(float(r.expected_monthly_bhd or 0), 3),
            "ytd_collected_bhd": col_b,
            "ytd_unpaid_bhd": unp_b,
            "collection_rate_pct": rate_b,
            "ytd_general_bhd": round(float(r.ytd_general_bhd or 0), 3),
            "last_reconciled_month": l_mo or "None",
            "last_updated_by": r.last_updated_by or "-",
            "last_updated_amt": round(float(r.last_updated_amt or 0), 3),
            "stmnt_matched": int(r.stmnt_matched or 0),
            "stmnt_unmatched": int(r.stmnt_unmatched or 0)
        })

    # 5. Delinquency Aging & Risk Funnel across Active Standing Orders
    aging_res = await db.execute(text(f"""
        WITH active_so_delays AS (
            SELECT
                i.so_id,
                i.monthly_pay,
                GREATEST(0, (
                    EXTRACT(YEAR FROM AGE(DATE_TRUNC('month', CAST(:ref_month AS DATE)), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date)))) * 12 +
                    EXTRACT(MONTH FROM AGE(DATE_TRUNC('month', CAST(:ref_month AS DATE)), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))))
                )::int) AS delay_months
            FROM donor_item i
            LEFT JOIN so_payment_summary lp ON i.so_id = lp.so_id
            WHERE i.status_no = 1 AND {di_where}
        )
        SELECT
            CASE
                WHEN delay_months <= 0 THEN 'on_time'
                WHEN delay_months BETWEEN 1 AND 2 THEN 'grace_period'
                WHEN delay_months BETWEEN 3 AND 5 THEN 'followup_needed'
                ELSE 'critical_risk'
            END AS bucket,
            COUNT(*) AS so_count,
            COALESCE(SUM(monthly_pay), 0) AS monthly_bhd
        FROM active_so_delays
        GROUP BY 1
    """), params)

    aging_map = {
        "on_time": {"label": "On-Time (0 Months Delay)", "count": 0, "monthly_bhd": 0.0, "pct": 0.0},
        "grace_period": {"label": "Grace Period (1–2 Months)", "count": 0, "monthly_bhd": 0.0, "pct": 0.0},
        "followup_needed": {"label": "Follow-up Required (3–5 Months)", "count": 0, "monthly_bhd": 0.0, "pct": 0.0},
        "critical_risk": {"label": "Critical / Auto-Deact Risk (6+ Months)", "count": 0, "monthly_bhd": 0.0, "pct": 0.0}
    }
    for r in aging_res:
        b_key = r.bucket
        if b_key in aging_map:
            cnt = int(r.so_count or 0)
            amt = round(float(r.monthly_bhd or 0), 3)
            aging_map[b_key]["count"] = cnt
            aging_map[b_key]["monthly_bhd"] = amt
            aging_map[b_key]["pct"] = round((cnt / active_so_count) * 100, 1) if active_so_count > 0 else 0.0

    # 6. Charity Funds Breakdown
    funds_res = await db.execute(text(f"""
        SELECT
            c.item_cd,
            c.item_desc,
            COALESCE(c.item_e_desc, c.item_desc) AS item_e_desc,
            COUNT(i.so_id) FILTER (WHERE i.status_no = 1) AS active_so_count,
            COALESCE(SUM(i.monthly_pay) FILTER (WHERE i.status_no = 1), 0) AS monthly_portfolio_bhd,
            COALESCE(mt.collected_bhd, 0) AS ytd_collected_bhd
        FROM lkp_charity_items c
        LEFT JOIN donor_item i ON c.item_cd = i.item_no AND ({di_where})
        LEFT JOIN (
            SELECT m.item_no, SUM(m.paid_sum) FILTER (WHERE m.status_no = 1) AS collected_bhd
            FROM money_trans m
            WHERE m.month_year >= :yr_start AND m.month_year <= :yr_end
              AND {mt_where}
            GROUP BY m.item_no
        ) mt ON c.item_cd = mt.item_no
        GROUP BY c.item_cd, c.item_desc, c.item_e_desc, mt.collected_bhd
        HAVING COUNT(i.so_id) FILTER (WHERE i.status_no = 1) > 0 OR COALESCE(mt.collected_bhd, 0) > 0
        ORDER BY COALESCE(SUM(i.monthly_pay) FILTER (WHERE i.status_no = 1), 0) DESC
    """), params)

    charity_funds = []
    for r in funds_res:
        m_bhd = round(float(r.monthly_portfolio_bhd or 0), 3)
        charity_funds.append({
            "item_cd": r.item_cd,
            "item_name_ar": r.item_desc,
            "item_name_en": r.item_e_desc,
            "active_so_count": int(r.active_so_count or 0),
            "monthly_portfolio_bhd": m_bhd,
            "ytd_collected_bhd": round(float(r.ytd_collected_bhd or 0), 3),
            "portfolio_share_pct": round((m_bhd / expected_monthly_bhd) * 100, 1) if expected_monthly_bhd > 0 else 0.0
        })

    # 7. High-Value At-Risk Watchlist (Top 25 active SOs delayed >= 2 months ordered by monthly_pay DESC)
    watchlist_res = await db.execute(text(f"""
        SELECT
            i.so_id,
            i.donor_no,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_name_en,
            d.donor_name AS donor_name_ar,
            COALESCE(d.donor_mobile, d.donor_tel2, d.donor_tel1, '-') AS mobile,
            COALESCE(b.bank_e_desc, b.bank_desc) AS bank_name,
            i.monthly_pay,
            TO_CHAR(lp.last_paid_month, 'YYYY-MM') AS last_paid_month,
            GREATEST(0, (
                EXTRACT(YEAR FROM AGE(DATE_TRUNC('month', CAST(:ref_month AS DATE)), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date)))) * 12 +
                EXTRACT(MONTH FROM AGE(DATE_TRUNC('month', CAST(:ref_month AS DATE)), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))))
            )::int) AS delay_months,
            TO_CHAR(lf.call_date, 'YYYY-MM-DD') AS last_call_date,
            COALESCE(lf.result_enm, lf.result_nm, 'No Follow-up') AS last_followup_result
        FROM donor_item i
        JOIN donor_master d ON i.donor_no = d.donor_no
        LEFT JOIN lkp_banks b ON i.bank2_cd = b.bank_cd
        LEFT JOIN so_payment_summary lp ON i.so_id = lp.so_id
        LEFT JOIN (
            SELECT DISTINCT ON (f.donor_no) f.donor_no, f.call_date, r.result_nm, r.result_enm
            FROM donor_followup f
            LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
            ORDER BY f.donor_no, f.call_date DESC, f.trans_id DESC
        ) lf ON i.donor_no = lf.donor_no
        WHERE i.status_no = 1 AND {di_where}
          AND GREATEST(0, (
                EXTRACT(YEAR FROM AGE(DATE_TRUNC('month', CAST(:ref_month AS DATE)), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date)))) * 12 +
                EXTRACT(MONTH FROM AGE(DATE_TRUNC('month', CAST(:ref_month AS DATE)), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))))
              )::int) >= 2
        ORDER BY i.monthly_pay DESC, delay_months DESC
        LIMIT 25
    """), params)

    high_value_at_risk = [
        {
            "so_id": int(r.so_id),
            "donor_no": int(r.donor_no),
            "donor_name_en": r.donor_name_en,
            "donor_name_ar": r.donor_name_ar,
            "mobile": r.mobile,
            "bank_name": r.bank_name,
            "monthly_pay": round(float(r.monthly_pay or 0), 3),
            "last_paid_month": r.last_paid_month or "Never Paid",
            "delay_months": int(r.delay_months or 0),
            "at_risk_bhd": round(float(r.monthly_pay or 0) * int(r.delay_months or 0), 3),
            "last_call_date": r.last_call_date or "-",
            "last_followup_result": r.last_followup_result
        }
        for r in watchlist_res
    ]

    # 8. Follow-up Outcomes & Delay Reasons Intelligence
    outcomes_res = await db.execute(text("""
        SELECT
            r.result_cd,
            r.result_nm,
            COALESCE(r.result_enm, r.result_nm) AS result_enm,
            COALESCE(df.cnt, 0) + COALESCE(dif.cnt, 0) AS total_calls
        FROM lkp_follow_results r
        LEFT JOIN (SELECT call_result_cd, COUNT(*) AS cnt FROM donor_followup GROUP BY call_result_cd) df ON r.result_cd = df.call_result_cd
        LEFT JOIN (SELECT call_result_cd, COUNT(*) AS cnt FROM donor_item_followup GROUP BY call_result_cd) dif ON r.result_cd = dif.call_result_cd
        ORDER BY total_calls DESC
    """))
    followup_outcomes = [
        {
            "result_cd": int(r.result_cd),
            "result_ar": r.result_nm,
            "result_en": r.result_enm,
            "total_calls": int(r.total_calls or 0)
        }
        for r in outcomes_res
    ]

    reasons_res = await db.execute(text("""
        SELECT
            dr.reason_cd,
            dr.reason_nm,
            COALESCE(dr.reason_enm, dr.reason_nm) AS reason_enm,
            COALESCE(dif.cnt, 0) AS cases_count
        FROM lkp_delay_reasons dr
        LEFT JOIN (SELECT delay_reason_cd, COUNT(*) AS cnt FROM donor_item_followup WHERE delay_reason_cd IS NOT NULL GROUP BY delay_reason_cd) dif ON dr.reason_cd = dif.delay_reason_cd
        ORDER BY cases_count DESC
    """))
    delay_reasons = [
        {
            "reason_cd": int(r.reason_cd),
            "reason_ar": r.reason_nm,
            "reason_en": r.reason_enm,
            "cases_count": int(r.cases_count or 0)
        }
        for r in reasons_res
    ]

    delayed_over_2_count = aging_map["followup_needed"]["count"] + aging_map["critical_risk"]["count"]
    delayed_over_2_bhd = round(aging_map["followup_needed"]["monthly_bhd"] + aging_map["critical_risk"]["monthly_bhd"], 3)

    return {
        "meta": {
            "year": year,
            "prev_year": prev_year,
            "reference_billing_month": str(ref_month)[:7],
            "accepted_delayed_months": accepted_delay,
            "grace_period_months": grace_months,
            "available_years": list(range(2026, 2014, -1)),
            "banks": all_banks,
            "charity_items": all_items
        },
        "kpis": {
            "active_donors": int(d_row.active_donors or 0),
            "inactive_donors": int(d_row.inactive_donors or 0),
            "total_donors": int(d_row.total_donors or 0),
            "active_so_donors": int(p_row.active_so_donors or 0),
            "active_so_count": active_so_count,
            "inactive_so_count": inactive_so_count,
            "expected_monthly_bhd": expected_monthly_bhd,
            "expected_annual_bhd": round(expected_monthly_bhd * 12, 3),
            "avg_so_bhd": avg_so_bhd,
            "ytd_collected_bhd": ytd_collected_bhd,
            "ytd_paid_installments": ytd_paid_installments,
            "ytd_unpaid_bhd": ytd_unpaid_bhd,
            "ytd_unpaid_installments": ytd_unpaid_installments,
            "collection_efficiency_pct": collection_efficiency_pct,
            "prev_year_collected_bhd": cmp_base,
            "yoy_growth_pct": yoy_growth_pct,
            "ytd_general_bank_bhd": ytd_general_bank_bhd,
            "ytd_total_inflow_bhd": round(ytd_collected_bhd + ytd_general_bank_bhd, 3),
            "delayed_over_grace_count": delayed_over_2_count,
            "delayed_over_grace_monthly_bhd": delayed_over_2_bhd,
            "critical_risk_count": aging_map["critical_risk"]["count"],
            "critical_risk_monthly_bhd": aging_map["critical_risk"]["monthly_bhd"],
            "new_so_in_year_count": int(p_row.new_so_count or 0),
            "new_so_in_year_bhd": round(float(p_row.new_so_bhd or 0), 3),
            "deactivated_in_year_count": deact_count,
            "deactivated_in_year_bhd": deact_bhd,
            "net_so_movement_count": int(p_row.new_so_count or 0) - deact_count,
            "net_so_movement_bhd": round(float(p_row.new_so_bhd or 0) - deact_bhd, 3),
            "stmnt_total_rows": stmnt_total_rows,
            "stmnt_matched_rows": stmnt_matched_rows,
            "stmnt_unmatched_rows": stmnt_unmatched_rows,
            "stmnt_match_rate_pct": stmnt_match_rate_pct,
            "latest_stmnt_month": latest_overall_stmnt or "N/A"
        },
        "monthly_trend": monthly_trend,
        "banks_performance": banks_performance,
        "delinquency_aging": aging_map,
        "charity_funds": charity_funds,
        "watchlists": {
            "high_value_at_risk": high_value_at_risk,
            "followup_outcomes": followup_outcomes,
            "delay_reasons": delay_reasons
        }
    }

# ----------------- Data Views & Export Center (/reports-views) -----------------
@app.get("/reports-views", response_class=HTMLResponse)
async def data_views_export_page(request: Request):
    return templates.TemplateResponse("data_views_export.html", {"request": request})

def _paginate_view_response(payload: dict, page: int, page_size: int, export_all: bool) -> dict:
    all_rows = payload.get("rows") or []
    total_rows = len(all_rows)
    eff_page_size = max(1, int(page_size or 100))
    total_pages = max(1, (total_rows + eff_page_size - 1) // eff_page_size)
    cur_page = max(1, min(int(page or 1), total_pages))
    offset = (cur_page - 1) * eff_page_size
    if not export_all:
        payload["rows"] = all_rows[offset : offset + eff_page_size]
    payload["pagination"] = {
        "page": cur_page,
        "page_size": eff_page_size,
        "total_rows": total_rows,
        "total_pages": total_pages,
        "offset": 0 if export_all else offset
    }
    return payload

@app.get("/api/reports/views")
async def get_data_view_export_api(
    view_key: str = "ACTIVE_DON_ADDRESS",
    search_q: Optional[str] = None,
    min_amt: Optional[float] = None,
    status_filter: Optional[str] = "ACTIVE",
    contact_only: Optional[bool] = False,
    page: int = 1,
    page_size: int = 100,
    export_all: bool = False,
    db: AsyncSession = Depends(get_db)
):
    setup_res = await db.execute(text("SELECT so_min_amt FROM sys_donor_setup LIMIT 1"))
    setup_row = setup_res.first()
    default_min_amt = float(setup_row.so_min_amt or 10.0) if setup_row else 10.0

    vk = (view_key or "ACTIVE_DON_ADDRESS").strip().upper()
    params: dict[str, Any] = {}
    q_str = (search_q or "").strip()

    if vk == "ACTIVE_DON_ADDRESS":
        where_parts = ["1=1"]
        if q_str:
            where_parts.append("(CAST(donor_no AS TEXT) ILIKE :q OR donor_name ILIKE :q OR donor_ename ILIKE :q OR address ILIKE :q OR donor_tel2 ILIKE :q)")
            params["q"] = f"%{q_str}%"
        sql = text(f"""
            SELECT donor_no, prefix_name, COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name) AS donor_ename, carenm, address, sumpay, st_no, donor_tel2
            FROM vw_active_don_address
            WHERE {' AND '.join(where_parts)}
            ORDER BY sumpay DESC, donor_no ASC
        """)
        res = await db.execute(sql, params)
        rows = []
        total_amt = 0.0
        for r in res:
            m = dict(r._mapping)
            m["sumpay"] = round(float(m["sumpay"] or 0), 3)
            total_amt = round(total_amt + m["sumpay"], 3)
            rows.append(m)
        return _paginate_view_response({
            "view_key": vk,
            "view_title_en": "Active Donors — Street Address Mailing List (ACTIVE_DON_ADDRESS)",
            "view_title_ar": "Active Donors with Street Addresses & Monthly Standing Orders",
            "db_view_name": "vw_active_don_address",
            "default_min_amt": default_min_amt,
            "columns": ["donor_no", "prefix_name", "donor_ename", "carenm", "address", "sumpay", "st_no", "donor_tel2"],
            "headers": ["Donor No", "Prefix", "Donor Name", "Care / Salutation", "Street Address", "Total Monthly (BHD)", "SO Count", "Mobile / Tel 2"],
            "rows": rows,
            "summary": {"total_rows": len(rows), "total_amount": total_amt}
        }, page, page_size, export_all)

    elif vk == "ACTIVE_DON_PBOX":
        where_parts = ["1=1"]
        if status_filter == "ACTIVE":
            where_parts.append("so_status_group = 1")
        elif status_filter == "INACTIVE":
            where_parts.append("so_status_group = 2")
        if q_str:
            where_parts.append("(CAST(donor_no AS TEXT) ILIKE :q OR donor_name ILIKE :q OR donor_ename ILIKE :q OR p_box ILIKE :q OR donor_tel2 ILIKE :q)")
            params["q"] = f"%{q_str}%"
        sql = text(f"""
            SELECT donor_no, prefix_name, COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name) AS donor_ename, carenm, p_box, sumpay, st_no, donor_tel2,
                   CASE WHEN so_status_group = 1 THEN 'Active' ELSE 'Inactive' END AS status_label
            FROM vw_active_don_pbox
            WHERE {' AND '.join(where_parts)}
            ORDER BY sumpay DESC, donor_no ASC
        """)
        res = await db.execute(sql, params)
        rows = []
        total_amt = 0.0
        for r in res:
            m = dict(r._mapping)
            m["sumpay"] = round(float(m["sumpay"] or 0), 3)
            total_amt = round(total_amt + m["sumpay"], 3)
            rows.append(m)
        return _paginate_view_response({
            "view_key": vk,
            "view_title_en": "Donors — P.O. Box Mailing List (ACTIVE_DON_PBOX)",
            "view_title_ar": "Donors Mailing List with Registered P.O. Box",
            "db_view_name": "vw_active_don_pbox",
            "default_min_amt": default_min_amt,
            "columns": ["donor_no", "prefix_name", "donor_ename", "carenm", "p_box", "sumpay", "st_no", "donor_tel2", "status_label"],
            "headers": ["Donor No", "Prefix", "Donor Name", "Care / Salutation", "P.O. Box", "Total Monthly (BHD)", "SO Count", "Mobile / Tel 2", "SO Status"],
            "rows": rows,
            "summary": {"total_rows": len(rows), "total_amount": total_amt}
        }, page, page_size, export_all)

    elif vk == "SMS_SUBSCRIPTIONS":
        where_parts = ["1=1"]
        if status_filter == "ACTIVE":
            where_parts.append("status_no = 1")
        elif status_filter == "INACTIVE":
            where_parts.append("status_no <> 1")
        if contact_only:
            where_parts.append("donor_contact = 1")
        if q_str:
            where_parts.append("(CAST(donor_no AS TEXT) ILIKE :q OR donor_name ILIKE :q OR donor_ename ILIKE :q OR donor_mobile ILIKE :q OR donor_tel1 ILIKE :q OR donor_tel2 ILIKE :q)")
            params["q"] = f"%{q_str}%"
        sql = text(f"""
            SELECT donor_no, COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name) AS donor_ename, donor_mobile, donor_tel1, donor_tel2,
                   CASE WHEN status_no = 1 THEN 'Active' ELSE 'Inactive' END AS donor_status
            FROM vw_sms_subscriptions
            WHERE {' AND '.join(where_parts)}
            ORDER BY donor_no ASC
        """)
        res = await db.execute(sql, params)
        rows = [dict(r._mapping) for r in res]
        return _paginate_view_response({
            "view_key": vk,
            "view_title_en": "Donor SMS & Phone Subscriptions List (SMS_SUBSCRIPTIONS)",
            "view_title_ar": "Donor Mobile & Telephone Directory for SMS Campaigns",
            "db_view_name": "vw_sms_subscriptions",
            "default_min_amt": default_min_amt,
            "columns": ["donor_no", "donor_ename", "donor_mobile", "donor_tel1", "donor_tel2", "donor_status"],
            "headers": ["Donor No", "Donor Name", "Mobile", "Tel 1 (Home/Office)", "Tel 2 (Mobile 2)", "Status"],
            "rows": rows,
            "summary": {"total_rows": len(rows), "total_amount": None}
        }, page, page_size, export_all)

    elif vk == "UPTO_SPECIFIC_AMT":
        eff_min = float(min_amt) if (min_amt is not None and min_amt >= 0) else default_min_amt
        params["min_amt"] = eff_min
        where_parts = ["a.status_no = 1", "a.monthly_pay >= :min_amt"]
        if contact_only:
            where_parts.append("COALESCE(b.donor_contact, 1) = 1")
        if q_str:
            where_parts.append("(CAST(a.donor_no AS TEXT) ILIKE :q OR CAST(a.so_id AS TEXT) ILIKE :q OR b.donor_name ILIKE :q OR COALESCE(b.donor_ename, '') ILIKE :q OR COALESCE(b.donor_tel2, '') ILIKE :q)")
            params["q"] = f"%{q_str}%"
        sql = text(f"""
            SELECT
                a.donor_no,
                a.so_id,
                a.monthly_pay,
                COALESCE(NULLIF(TRIM(b.donor_ename), ''), b.donor_name) AS donor_ename,
                COALESCE(b.donor_tel2, b.donor_mobile, '') AS mobile,
                CASE WHEN b.donor_p_box IS NOT NULL THEN 'P.BOX: ' || b.donor_p_box::text ELSE '' END AS p_box,
                'FLAT:' || COALESCE(b.donor_flat::text, '') ||
                ' BLD: ' || COALESCE(b.donor_building, '') ||
                ' ROAD: ' || COALESCE(b.donor_road, '') ||
                ' BLOCK: ' || COALESCE(b.donor_block::text, '') AS address
            FROM donor_item a
            JOIN donor_master b ON a.donor_no = b.donor_no
            WHERE {' AND '.join(where_parts)}
            ORDER BY a.monthly_pay DESC, a.donor_no ASC
        """)
        res = await db.execute(sql, params)
        rows = []
        total_amt = 0.0
        for r in res:
            m = dict(r._mapping)
            m["monthly_pay"] = round(float(m["monthly_pay"] or 0), 3)
            total_amt = round(total_amt + m["monthly_pay"], 3)
            rows.append(m)
        return _paginate_view_response({
            "view_key": vk,
            "view_title_en": f"Active Standing Orders >= {eff_min:.3f} BHD (UPTO_SPECIFIC_AMT / UPTO5 / UPTO10 / UPTO25)",
            "view_title_ar": f"Active Standing Orders with Monthly Commitment >= {eff_min:.3f} BHD",
            "db_view_name": "vw_upto_specific_amt",
            "default_min_amt": default_min_amt,
            "applied_min_amt": eff_min,
            "columns": ["donor_no", "so_id", "monthly_pay", "donor_ename", "mobile", "p_box", "address"],
            "headers": ["Donor No", "SO ID", "Monthly Pay (BHD)", "Donor Name", "Mobile / Tel 2", "P.O. Box", "Street Address"],
            "rows": rows,
            "summary": {"total_rows": len(rows), "total_amount": total_amt}
        }, page, page_size, export_all)

    elif vk == "VW_STANDING_ORDERS_SUMMARY":
        where_parts = ["1=1"]
        if status_filter == "ACTIVE":
            where_parts.append("status_no = 1")
        elif status_filter == "INACTIVE":
            where_parts.append("status_no <> 1")
        if q_str:
            where_parts.append("(CAST(so_id AS TEXT) ILIKE :q OR CAST(donor_no AS TEXT) ILIKE :q OR donor_name ILIKE :q OR COALESCE(donor_ename, '') ILIKE :q OR COALESCE(bank_e_desc, '') ILIKE :q OR COALESCE(sort_field, '') ILIKE :q)")
            params["q"] = f"%{q_str}%"
        sql = text(f"""
            SELECT
                so_id, donor_no, COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name) AS donor_ename,
                COALESCE(donor_mobile, donor_tel2, donor_tel1, '') AS mobile,
                COALESCE(bank_e_desc, bank_desc, '') AS bank_name,
                COALESCE(sort_field, '') AS sort_field,
                monthly_pay,
                TO_CHAR(donation_start_date, 'YYYY-MM-DD') AS start_date,
                COALESCE(TO_CHAR(last_paid_month, 'YYYY-MM'), 'Never Paid') AS last_paid_month,
                actual_delay_months,
                CASE WHEN status_no = 1 THEN 'Active' ELSE 'Inactive' END AS so_status,
                last_followup_summary
            FROM vw_standing_orders_summary
            WHERE {' AND '.join(where_parts)}
            ORDER BY monthly_pay DESC, so_id ASC
        """)
        res = await db.execute(sql, params)
        rows = []
        total_amt = 0.0
        for r in res:
            m = dict(r._mapping)
            m["monthly_pay"] = round(float(m["monthly_pay"] or 0), 3)
            total_amt = round(total_amt + m["monthly_pay"], 3)
            rows.append(m)
        return _paginate_view_response({
            "view_key": vk,
            "view_title_en": "Unified Standing Orders & Delay Summary (vw_standing_orders_summary)",
            "view_title_ar": "Unified View of Standing Orders, Delay Months, and Follow-up Summary",
            "db_view_name": "vw_standing_orders_summary",
            "default_min_amt": default_min_amt,
            "columns": ["so_id", "donor_no", "donor_ename", "mobile", "bank_name", "sort_field", "monthly_pay", "start_date", "last_paid_month", "actual_delay_months", "so_status", "last_followup_summary"],
            "headers": ["SO ID", "Donor No", "Donor Name", "Mobile", "Bank", "Bank Code", "Monthly (BHD)", "Start Date", "Last Paid", "Delay (Mo)", "Status", "Last Follow-up"],
            "rows": rows,
            "summary": {"total_rows": len(rows), "total_amount": total_amt}
        }, page, page_size, export_all)

    raise HTTPException(status_code=400, detail=f"Unknown view_key: {view_key}")


# =================================================================================
# MODULE 2: CASH DONATIONS & VOUCHERS (Cash Donors, Receipt Master, Voucher Control)
# =================================================================================

_ONES = ("Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
         "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
         "Seventeen", "Eighteen", "Nineteen")
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")

def _int_to_en_words(n: int) -> str:
    if n < 0:
        return "Minus " + _int_to_en_words(-n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        q, r = divmod(n, 10)
        return _TENS[q] + (f"-{_ONES[r]}" if r else "")
    if n < 1000:
        q, r = divmod(n, 100)
        return f"{_ONES[q]} Hundred" + (f" {_int_to_en_words(r)}" if r else "")
    if n < 1_000_000:
        q, r = divmod(n, 1000)
        return f"{_int_to_en_words(q)} Thousand" + (f", {_int_to_en_words(r)}" if r else "")
    q, r = divmod(n, 1_000_000)
    return f"{_int_to_en_words(q)} Million" + (f", {_int_to_en_words(r)}" if r else "")

def bhd_amount_to_words(amount: float) -> str:
    val = round(max(float(amount or 0.0), 0.0), 3)
    dinars = int(val)
    fils = int(round((val - dinars) * 1000))
    return f"{_int_to_en_words(dinars)} Dinar, {_int_to_en_words(fils)} Fils"


class CashDonorSaveSchema(BaseModel):
    donor_cd: Optional[int] = None
    is_new: Optional[bool] = False
    donor_name: Optional[str] = ""
    donor_ename: Optional[str] = ""
    donor_address: Optional[str] = ""
    tel_home: Optional[str] = ""
    tel_office: Optional[str] = ""
    mobile: Optional[str] = ""
    donor_status: int = 1
    profession: Optional[str] = ""
    dic_representitive: Optional[str] = ""
    don_fax: Optional[str] = ""
    prefix: Optional[int] = 1
    don_reayet: Optional[str] = "1"
    donor_type: int = 1
    bahrain_status: int = 1
    data_status: Optional[int] = 4
    sex_cd: int = 1
    block_no: Optional[str] = ""
    donor_importancy_lvl: int = 1


class VoucherSaveSchema(BaseModel):
    is_new: Optional[bool] = True
    vouch_no: Optional[int] = None
    trns_year: int
    donor_type: int = 1
    donor_code: int
    band_det_cd: int = 1
    trans_date: date
    trans_val: float
    don_req_desc: Optional[str] = ""
    req_reason: Optional[str] = ""
    attachments: Optional[str] = ""
    trans_pay_type: int = 1
    cheq_visa_no: Optional[str] = ""
    bank_cd: Optional[int] = None
    visa_ex_date: Optional[date] = None
    amt_txt: Optional[str] = ""
    chk_ser: Optional[str] = ""
    addresss_tel: Optional[str] = ""
    tel: Optional[str] = ""
    vouch_no2: Optional[int] = None
    auto_num: int = 1
    dic_bank: Optional[int] = None
    dic_account: Optional[str] = ""
    mark_printed: Optional[bool] = False


class VoucherModifySchema(BaseModel):
    vouch_no: int
    trns_year: int
    donor_type: int = 1
    donor_code: int
    band_det_cd: int
    trans_date: date
    trans_val: float
    don_req_desc: Optional[str] = ""
    req_reason: Optional[str] = ""
    attachments: Optional[str] = ""
    trans_pay_type: int = 1
    cheq_visa_no: Optional[str] = ""
    bank_cd: Optional[int] = None
    visa_ex_date: Optional[date] = None
    amt_txt: Optional[str] = ""
    chk_ser: Optional[str] = ""
    addresss_tel: Optional[str] = ""
    tel: Optional[str] = ""
    modify_reason: str


class VoucherCancelSchema(BaseModel):
    vouch_no: int
    trns_year: int
    donor_type: int = 1
    cancel_replace_notes: str


@app.get("/cash-donors", response_class=HTMLResponse)
async def cash_donors_page(request: Request):
    return templates.TemplateResponse("cash_donors.html", {"request": request})

@app.get("/voucher-receipts", response_class=HTMLResponse)
async def voucher_receipts_page(request: Request):
    return templates.TemplateResponse("voucher_receipts.html", {"request": request})

@app.get("/voucher-control", response_class=HTMLResponse)
async def voucher_control_page(request: Request):
    return templates.TemplateResponse("voucher_control.html", {"request": request})


@app.get("/api/cash-donations/lookups")
async def get_cash_donations_lookups(request: Request, db: AsyncSession = Depends(get_db)):
    prefixes_res = await db.execute(text("""
        SELECT prefix_cd, prefix_name, COALESCE(NULLIF(TRIM(prefix_ename), ''), prefix_name) AS prefix_ename
        FROM lkp_name_prefixes ORDER BY prefix_cd
    """))
    cares_res = await db.execute(text("""
        SELECT care_cd, care_nm, COALESCE(NULLIF(TRIM(care_enm), ''), care_nm) AS care_enm
        FROM lkp_cares ORDER BY care_cd
    """))
    banks_res = await db.execute(text("""
        SELECT bank_cd, bank_desc, COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc) AS bank_e_desc
        FROM lkp_banks ORDER BY bank_cd
    """))
    dic_acc_res = await db.execute(text("""
        SELECT a.bank_cd, b.bank_e_desc, a.bank_acc_no, COALESCE(a.iban, '') AS iban, COALESCE(a.account_name, '') AS account_name
        FROM lkp_bank_accounts a
        JOIN lkp_banks b ON a.bank_cd = b.bank_cd
        WHERE a.account_status = 1
        ORDER BY a.bank_cd, a.bank_acc_no
    """))
    bands_res = await db.execute(text("""
        SELECT d.band_det_cd, d.band_cd, d.band_det_desc,
               COALESCE(NULLIF(TRIM(d.band_det_edesc), ''), d.band_det_desc) AS band_det_edesc,
               COALESCE(m.band_edesc, m.band_desc, '') AS band_group_name
        FROM lkp_band_details d
        LEFT JOIN lkp_band_master m ON d.band_cd = m.band_cd
        ORDER BY d.band_det_cd
    """))
    pay_types_res = await db.execute(text("""
        SELECT type_cd, type_desc, type_edesc
        FROM lkp_payment_types ORDER BY type_cd
    """))
    years_res = await db.execute(text("""
        SELECT DISTINCT trns_year FROM vouch_mstr WHERE trns_year IS NOT NULL ORDER BY trns_year DESC
    """))
    cashiers_res = await db.execute(text("""
        SELECT DISTINCT UPPER(TRIM(user_name)) AS user_name
        FROM vouch_mstr
        WHERE user_name IS NOT NULL AND TRIM(user_name) <> ''
        ORDER BY 1
    """))
    years = [int(r.trns_year) for r in years_res]
    cur_yr = date.today().year
    if cur_yr not in years:
        years.insert(0, cur_yr)

    cur_user = (request.state.user or {}).get("username", "SAJJAD")
    return {
        "prefixes": [dict(r._mapping) for r in prefixes_res],
        "cares": [dict(r._mapping) for r in cares_res],
        "banks": [dict(r._mapping) for r in banks_res],
        "dic_bank_accounts": [dict(r._mapping) for r in dic_acc_res],
        "band_details": [dict(r._mapping) for r in bands_res],
        "payment_types": [dict(r._mapping) for r in pay_types_res],
        "years": years,
        "cashiers": [r.user_name for r in cashiers_res],
        "current_user": cur_user,
        "current_year": cur_yr,
        "today": date.today().isoformat()
    }


@app.get("/api/cash-donors/list")
async def list_cash_donors_api(
    q: str = "",
    delay_filter: str = "ALL",
    importancy: str = "ALL",
    page: int = 1,
    page_size: int = 50,
    db: AsyncSession = Depends(get_db)
):
    kpi_res = await db.execute(text("""
        WITH donor_delay AS (
            SELECT
                d.donor_cd,
                v.last_don_date,
                CASE
                    WHEN v.last_don_date IS NULL THEN NULL
                    ELSE GREATEST(0,
                        (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM v.last_don_date)::int) * 12
                        + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM v.last_don_date)::int)
                    )
                END AS delay_months
            FROM cash_donors d
            LEFT JOIN (
                SELECT donor_code, MAX(trans_date) FILTER (WHERE receipt_status = 1) AS last_don_date
                FROM vouch_mstr
                GROUP BY donor_code
            ) v ON v.donor_code = d.donor_cd
        )
        SELECT
            COUNT(*) AS total_all,
            COUNT(*) FILTER (WHERE delay_months IS NOT NULL AND delay_months <= 12) AS recent_12m,
            COUNT(*) FILTER (WHERE delay_months BETWEEN 13 AND 24) AS delayed_13_24m,
            COUNT(*) FILTER (WHERE delay_months > 24) AS delayed_over_24m,
            COUNT(*) FILTER (WHERE delay_months IS NULL) AS no_receipts,
            COALESCE(MAX(donor_cd), 0) AS max_donor_cd
        FROM donor_delay
    """))
    kpis = dict(kpi_res.first()._mapping)

    where_clauses = ["1=1"]
    params: dict[str, Any] = {}
    if delay_filter == "0_12":
        where_clauses.append("(v.delay_months IS NOT NULL AND v.delay_months <= 12)")
    elif delay_filter == "13_24":
        where_clauses.append("(v.delay_months BETWEEN 13 AND 24)")
    elif delay_filter == "OVER_24":
        where_clauses.append("(v.delay_months > 24)")
    elif delay_filter == "NEVER":
        where_clauses.append("(v.delay_months IS NULL)")

    if importancy in ("1", "2", "3"):
        where_clauses.append("d.donor_importancy_lvl = :imp")
        params["imp"] = int(importancy)
    q_clean = (q or "").strip()
    if q_clean:
        where_clauses.append("""(
            CAST(d.donor_cd AS TEXT) ILIKE :q
            OR COALESCE(d.donor_name, '') ILIKE :q
            OR COALESCE(d.donor_ename, '') ILIKE :q
            OR COALESCE(d.mobile, '') ILIKE :q
            OR COALESCE(d.tel_home, '') ILIKE :q
            OR COALESCE(d.tel_office, '') ILIKE :q
            OR COALESCE(d.donor_address, '') ILIKE :q
        )""")
        params["q"] = f"%{q_clean}%"

    where_sql = " AND ".join(where_clauses)
    v_subquery = """
        SELECT donor_code,
               COUNT(*) FILTER (WHERE receipt_status = 1) AS vouch_cnt,
               SUM(trans_val) FILTER (WHERE receipt_status = 1) AS total_donated,
               MAX(trans_date) FILTER (WHERE receipt_status = 1) AS last_don_date,
               CASE
                   WHEN MAX(trans_date) FILTER (WHERE receipt_status = 1) IS NULL THEN NULL
                   ELSE GREATEST(0,
                       (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM MAX(trans_date) FILTER (WHERE receipt_status = 1))::int) * 12
                       + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM MAX(trans_date) FILTER (WHERE receipt_status = 1))::int)
                   )
               END AS delay_months
        FROM vouch_mstr
        GROUP BY donor_code
    """
    cnt_res = await db.execute(text(f"""
        SELECT COUNT(*)
        FROM cash_donors d
        LEFT JOIN ({v_subquery}) v ON v.donor_code = d.donor_cd
        WHERE {where_sql}
    """), params)
    total_filtered = int(cnt_res.scalar() or 0)

    p = max(int(page or 1), 1)
    ps = min(max(int(page_size or 50), 10), 200)
    total_pages = max((total_filtered + ps - 1) // ps, 1)
    if p > total_pages:
        p = total_pages
    params["limit"] = ps
    params["offset"] = (p - 1) * ps

    rows_res = await db.execute(text(f"""
        SELECT
            d.donor_cd,
            COALESCE(d.donor_name, '') AS donor_name,
            COALESCE(d.donor_ename, '') AS donor_ename,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), NULLIF(TRIM(d.donor_name), ''), 'Donor #' || d.donor_cd::text) AS display_name,
            COALESCE(d.donor_address, '') AS donor_address,
            COALESCE(d.mobile, '') AS mobile,
            COALESCE(d.tel_home, '') AS tel_home,
            COALESCE(d.tel_office, '') AS tel_office,
            d.donor_type,
            COALESCE(d.bahrain_status, 1) AS bahrain_status,
            COALESCE(d.donor_importancy_lvl, 1) AS donor_importancy_lvl,
            COALESCE(d.prefix, 1) AS prefix,
            COALESCE(p.prefix_ename, p.prefix_name, '') AS prefix_ename,
            COALESCE(d.block_no, '') AS block_no,
            COALESCE(d.user_name, '') AS user_name,
            COALESCE(TO_CHAR(d.append_date, 'YYYY-MM-DD'), '') AS append_date,
            COALESCE(v.vouch_cnt, 0) AS vouch_count,
            COALESCE(v.total_donated, 0)::float8 AS total_donated,
            COALESCE(TO_CHAR(v.last_don_date, 'YYYY-MM-DD'), '') AS last_donation_date,
            v.delay_months,
            COALESCE(fu.fu_cnt, 0) AS followup_count,
            COALESCE(TO_CHAR(fu.last_call_date, 'YYYY-MM-DD'), '') AS last_followup_date
        FROM cash_donors d
        LEFT JOIN lkp_name_prefixes p ON d.prefix = p.prefix_cd
        LEFT JOIN ({v_subquery}) v ON v.donor_code = d.donor_cd
        LEFT JOIN (
            SELECT donor_cd, COUNT(*) AS fu_cnt, MAX(call_date) AS last_call_date
            FROM cash_donor_followup
            GROUP BY donor_cd
        ) fu ON fu.donor_cd = d.donor_cd
        WHERE {where_sql}
        ORDER BY d.donor_cd DESC
        LIMIT :limit OFFSET :offset
    """), params)

    risk_cfg = await _fetch_cash_risk_config(db)
    return {
        "kpis": kpis,
        "risk_config": risk_cfg,
        "rows": [dict(r._mapping) for r in rows_res],
        "pagination": {
            "page": p,
            "page_size": ps,
            "total_rows": total_filtered,
            "total_pages": total_pages
        }
    }


@app.get("/api/cash-donors/record")
async def get_cash_donor_record_api(donor_cd: int, db: AsyncSession = Depends(get_db)):
    d_res = await db.execute(text("""
        SELECT
            d.donor_cd,
            COALESCE(d.donor_name, '') AS donor_name,
            COALESCE(d.donor_ename, '') AS donor_ename,
            COALESCE(d.donor_address, '') AS donor_address,
            COALESCE(d.tel_home, '') AS tel_home,
            COALESCE(d.tel_office, '') AS tel_office,
            COALESCE(d.mobile, '') AS mobile,
            COALESCE(d.donor_status, 1) AS donor_status,
            COALESCE(d.profession, '') AS profession,
            COALESCE(d.dic_representitive, '') AS dic_representitive,
            COALESCE(d.don_fax, '') AS don_fax,
            COALESCE(d.prefix, 1) AS prefix,
            COALESCE(p.prefix_ename, p.prefix_name, '') AS prefix_ename,
            COALESCE(d.don_reayet, '1') AS don_reayet,
            COALESCE(d.user_name, '') AS user_name,
            COALESCE(TO_CHAR(d.append_date, 'YYYY-MM-DD'), '') AS append_date,
            COALESCE(d.donor_type, 1) AS donor_type,
            COALESCE(d.bahrain_status, 1) AS bahrain_status,
            COALESCE(d.data_status, 4) AS data_status,
            COALESCE(d.sex_cd, 1) AS sex_cd,
            COALESCE(d.block_no, '') AS block_no,
            COALESCE(d.donor_importancy_lvl, 1) AS donor_importancy_lvl
        FROM cash_donors d
        LEFT JOIN lkp_name_prefixes p ON d.prefix = p.prefix_cd
        WHERE d.donor_cd = :dcd
    """), {"dcd": int(donor_cd)})
    d_row = d_res.first()
    if not d_row:
        raise HTTPException(status_code=404, detail=f"Cash Donor #{donor_cd} not found")
    donor = dict(d_row._mapping)

    v_res = await db.execute(text("""
        SELECT
            v.vouch_no,
            v.trns_year,
            v.donor_type,
            v.donor_code,
            v.band_det_cd,
            COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
            COALESCE(TO_CHAR(v.trans_date, 'YYYY-MM-DD'), '') AS trans_date,
            COALESCE(v.trans_val, 0)::float8 AS trans_val,
            COALESCE(v.don_req_desc, '') AS don_req_desc,
            COALESCE(v.req_reason, '') AS req_reason,
            COALESCE(v.attachments, '') AS attachments,
            v.trans_pay_type,
            COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_type_name,
            COALESCE(v.cheq_visa_no, '') AS cheq_visa_no,
            v.bank_cd,
            COALESCE(bk.bank_e_desc, bk.bank_desc, '') AS bank_name,
            COALESCE(TO_CHAR(v.visa_ex_date, 'YYYY-MM-DD'), '') AS visa_ex_date,
            COALESCE(v.user_name, '') AS user_name,
            COALESCE(v.amt_txt, '') AS amt_txt,
            COALESCE(v.chk_ser, '') AS chk_ser,
            COALESCE(v.addresss_tel, '') AS addresss_tel,
            COALESCE(v.tel, '') AS tel,
            COALESCE(v.print_flag, 2) AS print_flag,
            COALESCE(TO_CHAR(v.print_date, 'YYYY-MM-DD'), '') AS print_date,
            COALESCE(v.print_counter, 0) AS print_counter,
            v.vouch_no2,
            COALESCE(v.auto_num, 1) AS auto_num,
            COALESCE(v.cancel_replace_notes, '') AS cancel_replace_notes,
            COALESCE(v.receipt_status, 1) AS receipt_status,
            COALESCE(v.cancelled_by, '') AS cancelled_by,
            v.dic_bank,
            COALESCE(v.dic_account, '') AS dic_account
        FROM vouch_mstr v
        LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
        LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
        LEFT JOIN lkp_banks bk ON v.bank_cd = bk.bank_cd
        WHERE v.donor_code = :dcd
        ORDER BY v.trans_date DESC, v.trns_year DESC, v.vouch_no DESC
    """), {"dcd": int(donor_cd)})
    vouchers = [dict(r._mapping) for r in v_res]
    valid_vouchers = [x for x in vouchers if x["receipt_status"] == 1]
    donor["vouchers"] = vouchers
    donor["total_valid_bhd"] = round(sum(x["trans_val"] for x in valid_vouchers), 3)
    donor["valid_vouchers_count"] = len(valid_vouchers)
    if valid_vouchers:
        last_dt_str = max(x["trans_date"] for x in valid_vouchers if x["trans_date"])
        donor["last_donation_date"] = last_dt_str
        try:
            ldt = date.fromisoformat(last_dt_str)
            tdy = date.today()
            donor["delay_months"] = max(0, (tdy.year - ldt.year) * 12 + (tdy.month - ldt.month))
        except Exception:
            donor["delay_months"] = None
    else:
        donor["last_donation_date"] = ""
        donor["delay_months"] = None
    return {"donor": donor}


@app.post("/api/cash-donors/save")
async def save_cash_donor_api(payload: CashDonorSaveSchema, request: Request, db: AsyncSession = Depends(get_db)):
    cur_user = (request.state.user or {}).get("username", "SAJJAD")
    ar_name = (payload.donor_name or "").strip()
    en_name = (payload.donor_ename or "").strip()
    if not en_name:
        raise HTTPException(status_code=400, detail="Donor English Name (DONOR_ENAME) is required and cannot be empty.")
    if payload.sex_cd not in (1, 2):
        raise HTTPException(status_code=400, detail="Donor Sex/Gender (SEX_CD) is required and must be 1 (Male) or 2 (Female).")
    if payload.donor_status not in (1, 2):
        raise HTTPException(status_code=400, detail="Donor Status (DONOR_STATUS) is required and must be 1 (Active) or 2 (Non-Active).")
    if payload.donor_importancy_lvl not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Donor Importance Level (DONOR_IMPORTANCY_LVL) is required.")

    if not payload.donor_cd or payload.is_new:
        if payload.donor_cd:
            chk = await db.execute(text("SELECT 1 FROM cash_donors WHERE donor_cd = :dcd"), {"dcd": payload.donor_cd})
            if chk.first():
                raise HTTPException(status_code=400, detail=f"Donor Code #{payload.donor_cd} already exists.")
            target_cd = int(payload.donor_cd)
        else:
            mx = await db.execute(text("SELECT COALESCE(MAX(donor_cd), 0) + 1 FROM cash_donors"))
            target_cd = int(mx.scalar() or 1)

        await db.execute(text("""
            INSERT INTO cash_donors (
                donor_cd, donor_name, donor_ename, donor_address, tel_home, tel_office, mobile,
                donor_status, profession, dic_representitive, don_fax, prefix, don_reayet,
                user_name, append_date, donor_type, bahrain_status, data_status, sex_cd,
                block_no, donor_importancy_lvl
            ) VALUES (
                :donor_cd, :donor_name, :donor_ename, :donor_address, :tel_home, :tel_office, :mobile,
                :donor_status, :profession, :dic_representitive, :don_fax, :prefix, :don_reayet,
                :user_name, CURRENT_DATE, :donor_type, :bahrain_status, :data_status, :sex_cd,
                :block_no, :donor_importancy_lvl
            )
        """), {
            "donor_cd": target_cd,
            "donor_name": ar_name or en_name,
            "donor_ename": en_name or ar_name,
            "donor_address": (payload.donor_address or "").strip(),
            "tel_home": (payload.tel_home or "").strip(),
            "tel_office": (payload.tel_office or "").strip(),
            "mobile": (payload.mobile or "").strip(),
            "donor_status": int(payload.donor_status or 1),
            "profession": (payload.profession or "").strip(),
            "dic_representitive": (payload.dic_representitive or "").strip(),
            "don_fax": (payload.don_fax or "").strip(),
            "prefix": int(payload.prefix or 1),
            "don_reayet": (payload.don_reayet or "1").strip(),
            "user_name": cur_user,
            "donor_type": int(payload.donor_type or 1),
            "bahrain_status": int(payload.bahrain_status or 1),
            "data_status": int(payload.data_status or 4),
            "sex_cd": int(payload.sex_cd or 1),
            "block_no": (payload.block_no or "").strip(),
            "donor_importancy_lvl": int(payload.donor_importancy_lvl or 1)
        })
        await db.commit()
        return {"status": "success", "donor_cd": target_cd, "message": f"Cash Donor #{target_cd} created successfully."}
    else:
        target_cd = int(payload.donor_cd)
        await db.execute(text("""
            UPDATE cash_donors SET
                donor_name = :donor_name,
                donor_ename = :donor_ename,
                donor_address = :donor_address,
                tel_home = :tel_home,
                tel_office = :tel_office,
                mobile = :mobile,
                donor_status = :donor_status,
                profession = :profession,
                dic_representitive = :dic_representitive,
                don_fax = :don_fax,
                prefix = :prefix,
                don_reayet = :don_reayet,
                donor_type = :donor_type,
                bahrain_status = :bahrain_status,
                data_status = :data_status,
                sex_cd = :sex_cd,
                block_no = :block_no,
                donor_importancy_lvl = :donor_importancy_lvl
            WHERE donor_cd = :donor_cd
        """), {
            "donor_cd": target_cd,
            "donor_name": ar_name or en_name,
            "donor_ename": en_name or ar_name,
            "donor_address": (payload.donor_address or "").strip(),
            "tel_home": (payload.tel_home or "").strip(),
            "tel_office": (payload.tel_office or "").strip(),
            "mobile": (payload.mobile or "").strip(),
            "donor_status": int(payload.donor_status or 1),
            "profession": (payload.profession or "").strip(),
            "dic_representitive": (payload.dic_representitive or "").strip(),
            "don_fax": (payload.don_fax or "").strip(),
            "prefix": int(payload.prefix or 1),
            "don_reayet": (payload.don_reayet or "1").strip(),
            "donor_type": int(payload.donor_type or 1),
            "bahrain_status": int(payload.bahrain_status or 1),
            "data_status": int(payload.data_status or 4),
            "sex_cd": int(payload.sex_cd or 1),
            "block_no": (payload.block_no or "").strip(),
            "donor_importancy_lvl": int(payload.donor_importancy_lvl or 1)
        })
        await db.commit()
        return {"status": "success", "donor_cd": target_cd, "message": f"Cash Donor #{target_cd} updated successfully."}


@app.get("/api/voucher-receipts/amount-words")
async def convert_bhd_amount_to_words_api(amount: float = 0.0):
    return {"amount": round(float(amount or 0.0), 3), "amt_txt": bhd_amount_to_words(amount)}


@app.get("/api/voucher-receipts/next-no")
async def get_next_voucher_no_api(trns_year: int = 2026, donor_type: int = 1, db: AsyncSession = Depends(get_db)):
    res = await db.execute(text("""
        SELECT COALESCE(MAX(vouch_no), 0) + 1 AS next_no
        FROM vouch_mstr
        WHERE trns_year = :yr AND donor_type = :dtype
    """), {"yr": int(trns_year), "dtype": int(donor_type)})
    return {"trns_year": int(trns_year), "donor_type": int(donor_type), "next_vouch_no": int(res.scalar() or 1)}


@app.get("/api/voucher-receipts/list")
async def list_voucher_receipts_api(
    trns_year: str = "ALL",
    pay_type: str = "ALL",
    band_det_cd: str = "ALL",
    receipt_status: str = "ALL",
    user_name: str = "ALL",
    q: str = "",
    page: int = 1,
    page_size: int = 50,
    db: AsyncSession = Depends(get_db)
):
    where_clauses = ["1=1"]
    params: dict[str, Any] = {}
    if trns_year and trns_year != "ALL":
        where_clauses.append("v.trns_year = :yr")
        params["yr"] = int(trns_year)
    if pay_type and pay_type != "ALL":
        where_clauses.append("v.trans_pay_type = :ptype")
        params["ptype"] = int(pay_type)
    if band_det_cd and band_det_cd != "ALL":
        where_clauses.append("v.band_det_cd = :bdet")
        params["bdet"] = int(band_det_cd)
    if receipt_status in ("1", "2"):
        where_clauses.append("v.receipt_status = :rstat")
        params["rstat"] = int(receipt_status)
    if user_name and user_name != "ALL":
        where_clauses.append("UPPER(TRIM(v.user_name)) = :unm")
        params["unm"] = user_name.strip().upper()
    q_clean = (q or "").strip()
    if q_clean:
        where_clauses.append("""(
            CAST(v.vouch_no AS TEXT) ILIKE :q
            OR CAST(v.donor_code AS TEXT) ILIKE :q
            OR COALESCE(v.don_req_desc, '') ILIKE :q
            OR COALESCE(d.donor_ename, '') ILIKE :q
            OR COALESCE(d.donor_name, '') ILIKE :q
            OR COALESCE(v.cheq_visa_no, '') ILIKE :q
            OR COALESCE(v.attachments, '') ILIKE :q
        )""")
        params["q"] = f"%{q_clean}%"

    where_sql = " AND ".join(where_clauses)
    sum_res = await db.execute(text(f"""
        SELECT
            COUNT(*) AS total_rows,
            COUNT(*) FILTER (WHERE v.receipt_status = 1) AS active_count,
            COUNT(*) FILTER (WHERE v.receipt_status = 2) AS cancelled_count,
            COALESCE(SUM(v.trans_val) FILTER (WHERE v.receipt_status = 1), 0)::float8 AS total_active_bhd
        FROM vouch_mstr v
        LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
        WHERE {where_sql}
    """), params)
    summary = dict(sum_res.first()._mapping)
    total_filtered = int(summary["total_rows"] or 0)

    p = max(int(page or 1), 1)
    ps = min(max(int(page_size or 50), 10), 200)
    total_pages = max((total_filtered + ps - 1) // ps, 1)
    if p > total_pages:
        p = total_pages
    params["limit"] = ps
    params["offset"] = (p - 1) * ps

    rows_res = await db.execute(text(f"""
        SELECT
            v.vouch_no,
            v.trns_year,
            v.donor_type,
            v.donor_code,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_display_name,
            COALESCE(d.donor_name, '') AS donor_name_ar,
            COALESCE(d.donor_ename, '') AS donor_name_en,
            COALESCE(d.mobile, d.tel_home, d.tel_office, '') AS donor_mobile,
            COALESCE(d.donor_address, '') AS donor_address,
            v.band_det_cd,
            COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
            COALESCE(TO_CHAR(v.trans_date, 'YYYY-MM-DD'), '') AS trans_date,
            COALESCE(v.trans_val, 0)::float8 AS trans_val,
            COALESCE(v.don_req_desc, '') AS don_req_desc,
            COALESCE(v.req_reason, '') AS req_reason,
            COALESCE(v.attachments, '') AS attachments,
            v.trans_pay_type,
            COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_type_name,
            COALESCE(v.cheq_visa_no, '') AS cheq_visa_no,
            v.bank_cd,
            COALESCE(bk.bank_e_desc, bk.bank_desc, '') AS bank_name,
            COALESCE(TO_CHAR(v.visa_ex_date, 'YYYY-MM-DD'), '') AS visa_ex_date,
            COALESCE(v.user_name, '') AS user_name,
            COALESCE(v.amt_txt, '') AS amt_txt,
            COALESCE(v.chk_ser, '') AS chk_ser,
            COALESCE(v.addresss_tel, '') AS addresss_tel,
            COALESCE(v.tel, '') AS tel,
            COALESCE(v.print_flag, 2) AS print_flag,
            COALESCE(TO_CHAR(v.print_date, 'YYYY-MM-DD'), '') AS print_date,
            COALESCE(v.print_counter, 0) AS print_counter,
            v.vouch_no2,
            COALESCE(v.auto_num, 1) AS auto_num,
            COALESCE(v.cancel_replace_notes, '') AS cancel_replace_notes,
            COALESCE(v.receipt_status, 1) AS receipt_status,
            COALESCE(v.cancelled_by, '') AS cancelled_by,
            v.dic_bank,
            COALESCE(dbk.bank_e_desc, '') AS dic_bank_name,
            COALESCE(v.dic_account, '') AS dic_account
        FROM vouch_mstr v
        LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
        LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
        LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
        LEFT JOIN lkp_banks bk ON v.bank_cd = bk.bank_cd
        LEFT JOIN lkp_banks dbk ON v.dic_bank = dbk.bank_cd
        WHERE {where_sql}
        ORDER BY v.trns_year DESC, v.vouch_no DESC
        LIMIT :limit OFFSET :offset
    """), params)

    return {
        "summary": summary,
        "rows": [dict(r._mapping) for r in rows_res],
        "pagination": {
            "page": p,
            "page_size": ps,
            "total_rows": total_filtered,
            "total_pages": total_pages
        }
    }


@app.get("/api/voucher-receipts/record")
async def get_single_voucher_receipt_api(vouch_no: int, trns_year: int, donor_type: int = 1, db: AsyncSession = Depends(get_db)):
    res = await db.execute(text("""
        SELECT
            v.vouch_no,
            v.trns_year,
            v.donor_type,
            v.donor_code,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_display_name,
            COALESCE(d.donor_name, '') AS donor_name_ar,
            COALESCE(d.donor_ename, '') AS donor_name_en,
            COALESCE(d.mobile, d.tel_home, d.tel_office, '') AS donor_mobile,
            COALESCE(d.donor_address, '') AS donor_address,
            v.band_det_cd,
            COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
            COALESCE(TO_CHAR(v.trans_date, 'YYYY-MM-DD'), '') AS trans_date,
            COALESCE(v.trans_val, 0)::float8 AS trans_val,
            COALESCE(v.don_req_desc, '') AS don_req_desc,
            COALESCE(v.req_reason, '') AS req_reason,
            COALESCE(v.attachments, '') AS attachments,
            v.trans_pay_type,
            COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_type_name,
            COALESCE(v.cheq_visa_no, '') AS cheq_visa_no,
            v.bank_cd,
            COALESCE(bk.bank_e_desc, bk.bank_desc, '') AS bank_name,
            COALESCE(TO_CHAR(v.visa_ex_date, 'YYYY-MM-DD'), '') AS visa_ex_date,
            COALESCE(v.user_name, '') AS user_name,
            COALESCE(v.amt_txt, '') AS amt_txt,
            COALESCE(v.chk_ser, '') AS chk_ser,
            COALESCE(v.addresss_tel, '') AS addresss_tel,
            COALESCE(v.tel, '') AS tel,
            COALESCE(v.print_flag, 2) AS print_flag,
            COALESCE(TO_CHAR(v.print_date, 'YYYY-MM-DD'), '') AS print_date,
            COALESCE(v.print_counter, 0) AS print_counter,
            v.vouch_no2,
            COALESCE(v.auto_num, 1) AS auto_num,
            COALESCE(v.cancel_replace_notes, '') AS cancel_replace_notes,
            COALESCE(v.receipt_status, 1) AS receipt_status,
            COALESCE(v.cancelled_by, '') AS cancelled_by,
            v.dic_bank,
            COALESCE(dbk.bank_e_desc, '') AS dic_bank_name,
            COALESCE(v.dic_account, '') AS dic_account
        FROM vouch_mstr v
        LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
        LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
        LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
        LEFT JOIN lkp_banks bk ON v.bank_cd = bk.bank_cd
        LEFT JOIN lkp_banks dbk ON v.dic_bank = dbk.bank_cd
        WHERE v.vouch_no = :vno AND v.trns_year = :yr AND v.donor_type = :dtype
    """), {"vno": int(vouch_no), "yr": int(trns_year), "dtype": int(donor_type)})
    row = res.first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Receipt Voucher #{vouch_no}/{trns_year} not found.")
    return {"voucher": dict(row._mapping)}


@app.post("/api/voucher-receipts/save")
async def save_voucher_receipt_api(payload: VoucherSaveSchema, request: Request, db: AsyncSession = Depends(get_db)):
    cur_user = (request.state.user or {}).get("username", "SAJJAD")
    if payload.trans_val <= 0:
        raise HTTPException(status_code=400, detail="Receipt amount (trans_val) must be greater than 0.000 BHD.")
    if int(payload.trans_pay_type or 1) in (2, 3):
        pay_label = "Cheque" if int(payload.trans_pay_type) == 2 else "Visa / Card"
        if not (payload.cheq_visa_no or "").strip():
            raise HTTPException(status_code=400, detail=f"{pay_label} Number (CHEQ_VISA_NO) is mandatory when payment method is {pay_label}.")
        if not payload.bank_cd:
            raise HTTPException(status_code=400, detail=f"Bank Name (BANK_CD) is mandatory when payment method is {pay_label}.")

    d_res = await db.execute(text("SELECT donor_cd, donor_name, donor_ename, donor_address, mobile, tel_home FROM cash_donors WHERE donor_cd = :dcd"), {"dcd": payload.donor_code})
    d_row = d_res.first()
    if not d_row:
        raise HTTPException(status_code=400, detail=f"Cash Donor #{payload.donor_code} does not exist.")

    amt_words = (payload.amt_txt or "").strip() or bhd_amount_to_words(payload.trans_val)
    don_req = (payload.don_req_desc or "").strip() or (d_row.donor_ename or d_row.donor_name or "")
    tel_val = (payload.tel or "").strip() or (d_row.mobile or d_row.tel_home or "")
    addr_val = (payload.addresss_tel or "").strip() or (d_row.donor_address or "")[:80]

    if payload.is_new:
        # Voucher year and receipt number are ALWAYS locked to current server year & auto-sequence
        locked_year = date.today().year
        nx = await db.execute(text("""
            SELECT COALESCE(MAX(vouch_no), 0) + 1
            FROM vouch_mstr
            WHERE trns_year = :yr AND donor_type = 1
        """), {"yr": locked_year})
        target_vno = int(nx.scalar() or 1)
        payload.trns_year = locked_year

        p_flag = 1 if payload.mark_printed else 2
        p_date = date.today() if payload.mark_printed else None
        p_cnt = 1 if payload.mark_printed else 0

        await db.execute(text("""
            INSERT INTO vouch_mstr (
                vouch_no, donor_type, donor_code, band_det_cd, trans_date, trans_val,
                don_req_desc, req_reason, attachments, trans_pay_type, cheq_visa_no,
                bank_cd, visa_ex_date, trns_year, user_name, amt_txt, chk_ser,
                addresss_tel, tel, print_flag, print_date, print_counter,
                vouch_no2, auto_num, receipt_status, dic_bank, dic_account
            ) VALUES (
                :vouch_no, 1, :donor_code, :band_det_cd, :trans_date, :trans_val,
                :don_req_desc, :req_reason, :attachments, :trans_pay_type, :cheq_visa_no,
                :bank_cd, :visa_ex_date, :trns_year, :user_name, :amt_txt, :chk_ser,
                :addresss_tel, :tel, :print_flag, :print_date, :print_counter,
                NULL, 1, 1, :dic_bank, :dic_account
            )
        """), {
            "vouch_no": target_vno,
            "donor_code": int(payload.donor_code),
            "band_det_cd": int(payload.band_det_cd),
            "trans_date": payload.trans_date,
            "trans_val": round(float(payload.trans_val), 3),
            "don_req_desc": don_req,
            "req_reason": (payload.req_reason or "").strip(),
            "attachments": (payload.attachments or "").strip(),
            "trans_pay_type": int(payload.trans_pay_type or 1),
            "cheq_visa_no": (payload.cheq_visa_no or "").strip(),
            "bank_cd": int(payload.bank_cd) if payload.bank_cd else None,
            "visa_ex_date": payload.visa_ex_date,
            "trns_year": int(payload.trns_year),
            "user_name": cur_user,
            "amt_txt": amt_words,
            "chk_ser": (payload.chk_ser or "").strip(),
            "addresss_tel": addr_val,
            "tel": tel_val,
            "print_flag": p_flag,
            "print_date": p_date,
            "print_counter": p_cnt,
            "dic_bank": int(payload.dic_bank) if payload.dic_bank else None,
            "dic_account": (payload.dic_account or "").strip()
        })
        await db.commit()
    else:
        raise HTTPException(
            status_code=400,
            detail="To modify or cancel an existing receipt, please use Voucher Control (/voucher-control) so the old receipt snapshot and reason are logged in VOUCH_HISTORY."
        )

    saved = await get_single_voucher_receipt_api(target_vno, int(payload.trns_year), int(payload.donor_type or 1), db)
    return {
        "status": "success",
        "vouch_no": target_vno,
        "trns_year": int(payload.trns_year),
        "voucher": saved["voucher"],
        "message": f"Receipt Voucher #{target_vno}/{payload.trns_year} saved successfully."
    }


@app.post("/api/voucher-receipts/mark-printed")
async def mark_voucher_printed_api(vouch_no: int, trns_year: int, donor_type: int = 1, db: AsyncSession = Depends(get_db)):
    await db.execute(text("""
        UPDATE vouch_mstr
        SET print_flag = 1,
            print_date = CURRENT_DATE,
            print_counter = COALESCE(print_counter, 0) + 1
        WHERE vouch_no = :vno AND trns_year = :yr AND donor_type = :dtype
    """), {"vno": int(vouch_no), "yr": int(trns_year), "dtype": int(donor_type)})
    await db.commit()
    saved = await get_single_voucher_receipt_api(int(vouch_no), int(trns_year), int(donor_type), db)
    return {"status": "success", "voucher": saved["voucher"]}


@app.get("/api/voucher-control/overview")
async def get_voucher_control_overview_api(
    trns_year: int = 2026,
    db: AsyncSession = Depends(get_db)
):
    cancelled_res = await db.execute(text("""
        SELECT
            v.vouch_no, v.trns_year, v.donor_type, v.donor_code,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_display_name,
            v.band_det_cd,
            COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
            COALESCE(TO_CHAR(v.trans_date, 'YYYY-MM-DD'), '') AS trans_date,
            COALESCE(v.trans_val, 0)::float8 AS trans_val,
            COALESCE(v.don_req_desc, '') AS don_req_desc,
            COALESCE(v.attachments, '') AS attachments,
            v.trans_pay_type,
            COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_type_name,
            COALESCE(v.cheq_visa_no, '') AS cheq_visa_no,
            COALESCE(v.user_name, '') AS user_name,
            COALESCE(v.amt_txt, '') AS amt_txt,
            COALESCE(v.cancel_replace_notes, '') AS cancel_replace_notes,
            COALESCE(v.cancelled_by, '') AS cancelled_by,
            COALESCE(v.print_counter, 0) AS print_counter
        FROM vouch_mstr v
        LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
        LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
        LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
        WHERE v.receipt_status = 2
        ORDER BY v.trns_year DESC, v.vouch_no DESC
    """))

    hist_res = await db.execute(text("""
        SELECT
            h.hist_id, h.vouch_no, h.trns_year, h.donor_code,
            h.band_det_cd,
            COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
            COALESCE(TO_CHAR(h.trans_date, 'YYYY-MM-DD'), '') AS trans_date,
            COALESCE(h.trans_val, 0)::float8 AS trans_val,
            COALESCE(h.don_req_desc, '') AS don_req_desc,
            COALESCE(h.attachments, '') AS attachments,
            h.trans_pay_type,
            COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_type_name,
            COALESCE(h.cheq_visa_no, '') AS cheq_visa_no,
            COALESCE(h.user_name, '') AS user_name,
            COALESCE(h.amt_txt, '') AS amt_txt,
            COALESCE(TO_CHAR(h.delete_date, 'YYYY-MM-DD'), '') AS delete_date,
            COALESCE(h.action_type, 'CANCEL') AS action_type,
            COALESCE(h.action_by, h.user_name, '') AS action_by,
            COALESCE(h.action_reason, '') AS action_reason
        FROM vouch_history h
        LEFT JOIN lkp_band_details b ON h.band_det_cd = b.band_det_cd
        LEFT JOIN lkp_payment_types pt ON h.trans_pay_type = pt.type_cd
        ORDER BY h.hist_id DESC
    """))

    seq_res = await db.execute(text("""
        SELECT vouch_no FROM vouch_mstr WHERE trns_year = :yr ORDER BY vouch_no ASC
    """), {"yr": int(trns_year)})
    vnos = [int(r.vouch_no) for r in seq_res]

    return {
        "cancelled_vouchers": [dict(r._mapping) for r in cancelled_res],
        "voucher_history": [dict(r._mapping) for r in hist_res],
        "sequence_audit": {
            "trns_year": int(trns_year),
            "count": len(vnos),
            "min_vouch_no": vnos[0] if vnos else 0,
            "max_vouch_no": vnos[-1] if vnos else 0
        }
    }


async def _archive_voucher_to_history(db: AsyncSession, orig: Any, action_type: str, action_by: str, action_reason: str):
    await db.execute(text("""
        INSERT INTO vouch_history (
            vouch_no, donor_type, donor_code, band_det_cd, trans_date, trans_val,
            don_req_desc, req_reason, attachments, trans_pay_type, cheq_visa_no,
            bank_cd, visa_ex_date, nation_cd, trns_year, user_name, amt_txt,
            chk_ser, addresss_tel, tel, print_flag, print_date, print_counter,
            delete_date, action_type, action_by, action_reason, action_at
        ) VALUES (
            :vouch_no, :donor_type, :donor_code, :band_det_cd, :trans_date, :trans_val,
            :don_req_desc, :req_reason, :attachments, :trans_pay_type, :cheq_visa_no,
            :bank_cd, :visa_ex_date, :nation_cd, :trns_year, :user_name, :amt_txt,
            :chk_ser, :addresss_tel, :tel, :print_flag, :print_date, :print_counter,
            CURRENT_DATE, :action_type, :action_by, :action_reason, CURRENT_TIMESTAMP
        )
    """), {
        "vouch_no": orig.vouch_no,
        "donor_type": orig.donor_type,
        "donor_code": str(orig.donor_code),
        "band_det_cd": orig.band_det_cd,
        "trans_date": orig.trans_date,
        "trans_val": orig.trans_val,
        "don_req_desc": orig.don_req_desc,
        "req_reason": orig.req_reason,
        "attachments": orig.attachments,
        "trans_pay_type": orig.trans_pay_type,
        "cheq_visa_no": orig.cheq_visa_no,
        "bank_cd": orig.bank_cd,
        "visa_ex_date": orig.visa_ex_date,
        "nation_cd": orig.nation_cd,
        "trns_year": orig.trns_year,
        "user_name": orig.user_name,
        "amt_txt": orig.amt_txt,
        "chk_ser": orig.chk_ser,
        "addresss_tel": orig.addresss_tel,
        "tel": orig.tel,
        "print_flag": orig.print_flag,
        "print_date": orig.print_date,
        "print_counter": orig.print_counter,
        "action_type": action_type,
        "action_by": action_by,
        "action_reason": action_reason[:250]
    })


@app.post("/api/voucher-control/cancel")
async def cancel_voucher_api(payload: VoucherCancelSchema, request: Request, db: AsyncSession = Depends(get_db)):
    cur_user = (request.state.user or {}).get("username", "SAJJAD")
    reason = (payload.cancel_replace_notes or "").strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="Please enter the reason for cancellation before confirming.")

    v_res = await db.execute(text("""
        SELECT * FROM vouch_mstr
        WHERE vouch_no = :vno AND trns_year = :yr AND donor_type = :dtype
    """), {"vno": int(payload.vouch_no), "yr": int(payload.trns_year), "dtype": int(payload.donor_type or 1)})
    orig = v_res.first()
    if not orig:
        raise HTTPException(status_code=404, detail=f"Receipt #{payload.vouch_no}/{payload.trns_year} not found.")
    if orig.receipt_status == 2:
        raise HTTPException(status_code=400, detail=f"Receipt #{payload.vouch_no}/{payload.trns_year} is already cancelled.")

    # 1. Save old receipt snapshot with its original values & responsible user into vouch_history
    await _archive_voucher_to_history(db, orig, "CANCEL", cur_user, reason)

    # 2. Mark voucher as Cancelled in vouch_mstr
    await db.execute(text("""
        UPDATE vouch_mstr
        SET receipt_status = 2,
            trans_val = 0,
            cancelled_by = :cby,
            cancel_replace_notes = :notes
        WHERE vouch_no = :vno AND trns_year = :yr AND donor_type = :dtype
    """), {
        "cby": cur_user,
        "notes": reason[:250],
        "vno": orig.vouch_no,
        "yr": orig.trns_year,
        "dtype": orig.donor_type
    })
    await db.commit()

    return {
        "status": "success",
        "cancelled_vouch_no": orig.vouch_no,
        "trns_year": orig.trns_year,
        "message": f"Receipt #{orig.vouch_no}/{orig.trns_year} cancelled. Old receipt snapshot archived to VOUCH_HISTORY by {cur_user}."
    }


@app.post("/api/voucher-control/modify")
async def modify_voucher_api(payload: VoucherModifySchema, request: Request, db: AsyncSession = Depends(get_db)):
    cur_user = (request.state.user or {}).get("username", "SAJJAD")
    reason = (payload.modify_reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="Please enter the reason for modification before confirming.")
    if payload.trans_val <= 0:
        raise HTTPException(status_code=400, detail="Modified receipt amount must be greater than 0.000 BHD.")
    if int(payload.trans_pay_type or 1) in (2, 3):
        pay_label = "Cheque" if int(payload.trans_pay_type) == 2 else "Visa / Card"
        if not (payload.cheq_visa_no or "").strip():
            raise HTTPException(status_code=400, detail=f"{pay_label} Number (CHEQ_VISA_NO) is mandatory when payment method is {pay_label}.")
        if not payload.bank_cd:
            raise HTTPException(status_code=400, detail=f"Bank Name (BANK_CD) is mandatory when payment method is {pay_label}.")

    v_res = await db.execute(text("""
        SELECT * FROM vouch_mstr
        WHERE vouch_no = :vno AND trns_year = :yr AND donor_type = :dtype
    """), {"vno": int(payload.vouch_no), "yr": int(payload.trns_year), "dtype": int(payload.donor_type or 1)})
    orig = v_res.first()
    if not orig:
        raise HTTPException(status_code=404, detail=f"Receipt #{payload.vouch_no}/{payload.trns_year} not found.")
    if orig.receipt_status == 2:
        raise HTTPException(status_code=400, detail="Cannot modify a cancelled receipt.")

    d_res = await db.execute(text("SELECT donor_cd, donor_name, donor_ename, donor_address, mobile, tel_home FROM cash_donors WHERE donor_cd = :dcd"), {"dcd": payload.donor_code})
    d_row = d_res.first()
    if not d_row:
        raise HTTPException(status_code=400, detail=f"Cash Donor #{payload.donor_code} does not exist.")

    # 1. Save old receipt snapshot with all its old values & responsible user into vouch_history
    await _archive_voucher_to_history(db, orig, "MODIFY", cur_user, reason)

    # 2. Update receipt in vouch_mstr with new values
    new_val = round(float(payload.trans_val), 3)
    amt_words = bhd_amount_to_words(new_val)
    don_req = (payload.don_req_desc or "").strip() or (d_row.donor_ename or d_row.donor_name or "")
    tel_val = (payload.tel or "").strip() or (d_row.mobile or d_row.tel_home or "")
    addr_val = (payload.addresss_tel or "").strip() or (d_row.donor_address or "")[:80]
    mod_note = f"Modified by {cur_user} ({date.today().isoformat()}): {reason}"[:250]

    await db.execute(text("""
        UPDATE vouch_mstr SET
            donor_code = :donor_code,
            band_det_cd = :band_det_cd,
            trans_date = :trans_date,
            trans_val = :trans_val,
            don_req_desc = :don_req_desc,
            req_reason = :req_reason,
            attachments = :attachments,
            trans_pay_type = :trans_pay_type,
            cheq_visa_no = :cheq_visa_no,
            bank_cd = :bank_cd,
            visa_ex_date = :visa_ex_date,
            amt_txt = :amt_txt,
            chk_ser = :chk_ser,
            addresss_tel = :addresss_tel,
            tel = :tel,
            cancel_replace_notes = :mod_note
        WHERE vouch_no = :vno AND trns_year = :yr AND donor_type = :dtype
    """), {
        "donor_code": int(payload.donor_code),
        "band_det_cd": int(payload.band_det_cd),
        "trans_date": payload.trans_date,
        "trans_val": new_val,
        "don_req_desc": don_req,
        "req_reason": (payload.req_reason or "").strip(),
        "attachments": (payload.attachments or "").strip(),
        "trans_pay_type": int(payload.trans_pay_type or 1),
        "cheq_visa_no": (payload.cheq_visa_no or "").strip(),
        "bank_cd": int(payload.bank_cd) if payload.bank_cd else None,
        "visa_ex_date": payload.visa_ex_date,
        "amt_txt": amt_words,
        "chk_ser": (payload.chk_ser or "").strip(),
        "addresss_tel": addr_val,
        "tel": tel_val,
        "mod_note": mod_note,
        "vno": orig.vouch_no,
        "yr": orig.trns_year,
        "dtype": orig.donor_type
    })
    await db.commit()

    saved = await get_single_voucher_receipt_api(orig.vouch_no, orig.trns_year, orig.donor_type, db)
    return {
        "status": "success",
        "vouch_no": orig.vouch_no,
        "trns_year": orig.trns_year,
        "voucher": saved["voucher"],
        "message": f"Receipt #{orig.vouch_no}/{orig.trns_year} modified. Previous values archived to VOUCH_HISTORY by {cur_user}."
    }


@app.get("/cash-dashboard", response_class=HTMLResponse)
async def cash_dashboard_page(request: Request):
    return templates.TemplateResponse("cash_dashboard.html", {"request": request})


@app.get("/api/cash-dashboard/data")
async def get_cash_dashboard_data_api(
    trns_year: int = 2026,
    band_det_cd: str = "ALL",
    pay_type: str = "ALL",
    db: AsyncSession = Depends(get_db)
):
    sel_yr = int(trns_year or date.today().year)
    prev_yr = sel_yr - 1
    today_dt = date.today()
    ytd_cutoff_sel = today_dt if sel_yr == today_dt.year else date(sel_yr, 12, 31)
    try:
        ytd_cutoff_prev = date(prev_yr, ytd_cutoff_sel.month, ytd_cutoff_sel.day)
    except ValueError:
        ytd_cutoff_prev = date(prev_yr, ytd_cutoff_sel.month, 28)

    extra_clauses = ["v.receipt_status = 1", "v.donor_type = 1"]
    params: dict[str, Any] = {
        "sel_yr": sel_yr,
        "prev_yr": prev_yr,
        "ytd_sel": ytd_cutoff_sel,
        "ytd_prev": ytd_cutoff_prev
    }
    if band_det_cd and band_det_cd != "ALL":
        extra_clauses.append("v.band_det_cd = :bdet")
        params["bdet"] = int(band_det_cd)
    if pay_type and pay_type != "ALL":
        extra_clauses.append("v.trans_pay_type = :ptype")
        params["ptype"] = int(pay_type)
    base_where = " AND ".join(extra_clauses)

    # 1. Year KPIs + Same-Period YTD Comparison + New vs Repeat Donors
    kpi_sql = text(f"""
        WITH first_don AS (
            SELECT donor_code, MIN(trns_year) AS first_year
            FROM vouch_mstr
            WHERE receipt_status = 1 AND donor_type = 1
            GROUP BY donor_code
        ),
        sel_rows AS (
            SELECT v.trans_val, v.donor_code, v.trans_date, fd.first_year
            FROM vouch_mstr v
            LEFT JOIN first_don fd ON v.donor_code = fd.donor_code
            WHERE {base_where} AND v.trns_year = :sel_yr
        ),
        prev_rows AS (
            SELECT v.trans_val, v.donor_code, v.trans_date
            FROM vouch_mstr v
            WHERE {base_where} AND v.trns_year = :prev_yr
        )
        SELECT
            COALESCE((SELECT SUM(trans_val) FROM sel_rows), 0)::float8 AS year_total_bhd,
            COALESCE((SELECT SUM(trans_val) FROM prev_rows), 0)::float8 AS prev_year_total_bhd,
            COALESCE((SELECT SUM(trans_val) FROM sel_rows WHERE trans_date <= :ytd_sel), 0)::float8 AS ytd_total_bhd,
            COALESCE((SELECT SUM(trans_val) FROM prev_rows WHERE trans_date <= :ytd_prev), 0)::float8 AS prev_ytd_total_bhd,
            (SELECT COUNT(*) FROM sel_rows) AS receipts_count,
            COALESCE((SELECT AVG(trans_val) FROM sel_rows), 0)::float8 AS avg_receipt_bhd,
            COALESCE((SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY trans_val) FROM sel_rows), 0)::float8 AS median_receipt_bhd,
            (SELECT COUNT(DISTINCT donor_code) FROM sel_rows) AS unique_donors_year,
            (SELECT COUNT(DISTINCT donor_code) FROM sel_rows WHERE first_year = :sel_yr) AS new_donors_year,
            (SELECT COUNT(DISTINCT donor_code) FROM sel_rows WHERE first_year < :sel_yr) AS repeat_donors_year
    """)
    kpi_row = dict((await db.execute(kpi_sql, params)).first()._mapping)

    def _pct(cur_v: float, old_v: float) -> Optional[float]:
        if not old_v:
            return None
        return round(((cur_v - old_v) / old_v) * 100.0, 1)

    kpi_row["selected_year"] = sel_yr
    kpi_row["prev_year"] = prev_yr
    kpi_row["ytd_label"] = ytd_cutoff_sel.strftime("%b %d")
    kpi_row["yoy_pct"] = _pct(kpi_row["year_total_bhd"], kpi_row["prev_year_total_bhd"])
    kpi_row["ytd_pct"] = _pct(kpi_row["ytd_total_bhd"], kpi_row["prev_ytd_total_bhd"])

    # 2. Donor Recency Health (All-Time Base)
    recency_res = await db.execute(text("""
        WITH donor_delay AS (
            SELECT
                d.donor_cd,
                CASE
                    WHEN MAX(v.trans_date) FILTER (WHERE v.receipt_status = 1) IS NULL THEN NULL
                    ELSE GREATEST(0,
                        (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM MAX(v.trans_date) FILTER (WHERE v.receipt_status = 1))::int) * 12
                        + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM MAX(v.trans_date) FILTER (WHERE v.receipt_status = 1))::int)
                    )
                END AS delay_months
            FROM cash_donors d
            LEFT JOIN vouch_mstr v ON v.donor_code = d.donor_cd
            GROUP BY d.donor_cd
        )
        SELECT
            COUNT(*) AS total_all,
            COUNT(*) FILTER (WHERE delay_months IS NOT NULL AND delay_months <= 12) AS recent_12m,
            COUNT(*) FILTER (WHERE delay_months BETWEEN 13 AND 24) AS delayed_13_24m,
            COUNT(*) FILTER (WHERE delay_months > 24) AS delayed_over_24m,
            COUNT(*) FILTER (WHERE delay_months IS NULL) AS no_receipts
        FROM donor_delay
    """))
    recency = dict(recency_res.first()._mapping)

    # 3. Audit & Control Counts for Selected Year
    audit_cnt_res = await db.execute(text("""
        SELECT
            (SELECT COUNT(*) FROM vouch_mstr WHERE trns_year = :sel_yr AND receipt_status = 2) AS cancelled_in_year,
            (SELECT COUNT(*) FROM vouch_history WHERE trns_year = :sel_yr AND action_type = 'MODIFY') AS modified_in_year,
            (SELECT COUNT(*) FROM vouch_history WHERE trns_year = :sel_yr) AS history_in_year
    """), {"sel_yr": sel_yr})
    audit_counts = dict(audit_cnt_res.first()._mapping)

    # 4. Monthly Collection Trend (Selected Year vs Previous Year, Jan-Dec)
    monthly_res = await db.execute(text(f"""
        WITH months AS (SELECT generate_series(1, 12) AS m_num)
        SELECT
            m.m_num,
            TO_CHAR(TO_DATE(m.m_num::text, 'MM'), 'Mon') AS month_label,
            COALESCE(SUM(v.trans_val) FILTER (WHERE v.trns_year = :sel_yr), 0)::float8 AS cur_bhd,
            COUNT(v.vouch_no) FILTER (WHERE v.trns_year = :sel_yr) AS cur_cnt,
            COALESCE(SUM(v.trans_val) FILTER (WHERE v.trns_year = :prev_yr), 0)::float8 AS prev_bhd,
            COUNT(v.vouch_no) FILTER (WHERE v.trns_year = :prev_yr) AS prev_cnt
        FROM months m
        LEFT JOIN vouch_mstr v ON EXTRACT(MONTH FROM v.trans_date)::int = m.m_num
            AND v.trns_year IN (:sel_yr, :prev_yr)
            AND {base_where}
        GROUP BY m.m_num
        ORDER BY m.m_num
    """), params)
    monthly_trend = [dict(r._mapping) for r in monthly_res]

    # 5. Breakdown by Donation Band / Purpose (Selected Year)
    band_res = await db.execute(text(f"""
        SELECT
            v.band_det_cd,
            COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, 'Band #' || v.band_det_cd::text) AS band_name,
            COUNT(*) AS receipts,
            COALESCE(SUM(v.trans_val), 0)::float8 AS total_bhd
        FROM vouch_mstr v
        LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
        WHERE {base_where} AND v.trns_year = :sel_yr
        GROUP BY v.band_det_cd, band_name
        ORDER BY total_bhd DESC
    """), params)
    by_band = [dict(r._mapping) for r in band_res]
    band_sum = sum(x["total_bhd"] for x in by_band) or 1.0
    for x in by_band:
        x["pct"] = round((x["total_bhd"] / band_sum) * 100.0, 1)

    # 6. Breakdown by Payment Method (Selected Year)
    pay_res = await db.execute(text(f"""
        SELECT
            v.trans_pay_type AS type_cd,
            COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_type_name,
            COUNT(*) AS receipts,
            COALESCE(SUM(v.trans_val), 0)::float8 AS total_bhd
        FROM vouch_mstr v
        LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
        WHERE {base_where} AND v.trns_year = :sel_yr
        GROUP BY v.trans_pay_type, pay_type_name
        ORDER BY total_bhd DESC
    """), params)
    by_pay_type = [dict(r._mapping) for r in pay_res]
    pay_sum = sum(x["total_bhd"] for x in by_pay_type) or 1.0
    for x in by_pay_type:
        x["pct"] = round((x["total_bhd"] / pay_sum) * 100.0, 1)

    # 7. Multi-Year Annual Trajectory (Last 10 Years up to sel_yr)
    annual_res = await db.execute(text(f"""
        SELECT
            v.trns_year,
            COUNT(*) AS receipts,
            COUNT(DISTINCT v.donor_code) AS unique_donors,
            COALESCE(SUM(v.trans_val), 0)::float8 AS total_bhd
        FROM vouch_mstr v
        WHERE {base_where} AND v.trns_year BETWEEN :yr_start AND :sel_yr
        GROUP BY v.trns_year
        ORDER BY v.trns_year ASC
    """), {**params, "yr_start": sel_yr - 9})
    annual_trajectory = [dict(r._mapping) for r in annual_res]

    # 8. Top 15 Cash Donors (Selected Year + Lifetime Total & Recency)
    top_donors_res = await db.execute(text(f"""
        WITH lt AS (
            SELECT
                donor_code,
                SUM(trans_val) AS lifetime_bhd,
                MAX(trans_date) AS last_don_date
            FROM vouch_mstr
            WHERE receipt_status = 1 AND donor_type = 1
            GROUP BY donor_code
        )
        SELECT
            v.donor_code AS donor_cd,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, 'Donor #' || v.donor_code::text) AS donor_name,
            COALESCE(d.mobile, d.tel_home, d.tel_office, '') AS mobile,
            COALESCE(d.donor_importancy_lvl, 1) AS importancy_lvl,
            COUNT(*) AS year_receipts,
            COALESCE(SUM(v.trans_val), 0)::float8 AS year_total_bhd,
            COALESCE(lt.lifetime_bhd, 0)::float8 AS lifetime_bhd,
            COALESCE(TO_CHAR(lt.last_don_date, 'YYYY-MM-DD'), '') AS last_donation_date,
            GREATEST(0,
                (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM lt.last_don_date)::int) * 12
                + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM lt.last_don_date)::int)
            ) AS delay_months,
            COALESCE(fu.fu_cnt, 0) AS followup_count,
            COALESCE(TO_CHAR(fu.last_call_date, 'YYYY-MM-DD'), '') AS last_followup_date
        FROM vouch_mstr v
        LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
        LEFT JOIN lt ON v.donor_code = lt.donor_code
        LEFT JOIN (
            SELECT donor_cd, COUNT(*) AS fu_cnt, MAX(call_date) AS last_call_date
            FROM cash_donor_followup
            GROUP BY donor_cd
        ) fu ON fu.donor_cd = v.donor_code
        WHERE {base_where} AND v.trns_year = :sel_yr
        GROUP BY v.donor_code, d.donor_ename, d.donor_name, d.mobile, d.tel_home, d.tel_office, d.donor_importancy_lvl, lt.lifetime_bhd, lt.last_don_date, fu.fu_cnt, fu.last_call_date
        ORDER BY year_total_bhd DESC
        LIMIT 15
    """), params)
    top_donors = [dict(r._mapping) for r in top_donors_res]

    # 9. Lapsed High-Value Donors Alert ("Win-Back List": >= 500 BHD lifetime, 13-36 months since last donation)
    winback_res = await db.execute(text("""
        WITH donor_stats AS (
            SELECT
                d.donor_cd,
                COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, 'Donor #' || d.donor_cd::text) AS donor_name,
                COALESCE(d.mobile, d.tel_home, d.tel_office, '') AS mobile,
                COALESCE(d.donor_importancy_lvl, 1) AS importancy_lvl,
                COUNT(v.vouch_no) AS total_receipts,
                COALESCE(SUM(v.trans_val), 0)::float8 AS lifetime_bhd,
                MAX(v.trans_date) AS last_don_date,
                GREATEST(0,
                    (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM MAX(v.trans_date))::int) * 12
                    + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM MAX(v.trans_date))::int)
                ) AS delay_months
            FROM cash_donors d
            JOIN vouch_mstr v ON v.donor_code = d.donor_cd AND v.receipt_status = 1 AND v.donor_type = 1
            GROUP BY d.donor_cd, d.donor_ename, d.donor_name, d.mobile, d.tel_home, d.tel_office, d.donor_importancy_lvl
        )
        SELECT
            ds.*,
            COALESCE(TO_CHAR(ds.last_don_date, 'YYYY-MM-DD'), '') AS last_donation_date,
            COALESCE(fu.fu_cnt, 0) AS followup_count,
            COALESCE(TO_CHAR(fu.last_call_date, 'YYYY-MM-DD'), '') AS last_followup_date
        FROM donor_stats ds
        LEFT JOIN (
            SELECT donor_cd, COUNT(*) AS fu_cnt, MAX(call_date) AS last_call_date
            FROM cash_donor_followup
            GROUP BY donor_cd
        ) fu ON fu.donor_cd = ds.donor_cd
        WHERE ds.lifetime_bhd >= 500 AND ds.delay_months BETWEEN 13 AND 36
        ORDER BY ds.lifetime_bhd DESC
        LIMIT 15
    """))
    winback_donors = [dict(r._mapping) for r in winback_res]

    # 10. Recent Control & Audit Feed (vouch_history & cancelled receipts — no cashier counter table)
    audit_feed_res = await db.execute(text("""
        SELECT
            h.hist_id,
            h.vouch_no,
            h.trns_year,
            COALESCE(h.action_type, 'CANCEL') AS action_type,
            COALESCE(h.action_by, h.user_name, '') AS action_by,
            COALESCE(h.action_reason, '') AS action_reason,
            COALESCE(TO_CHAR(h.delete_date, 'YYYY-MM-DD'), '') AS action_date,
            COALESCE(h.don_req_desc, 'Donor #' || COALESCE(h.donor_code, '')) AS donor_name,
            COALESCE(h.trans_val, 0)::float8 AS old_val_bhd,
            COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name
        FROM vouch_history h
        LEFT JOIN lkp_band_details b ON h.band_det_cd = b.band_det_cd
        ORDER BY h.hist_id DESC
        LIMIT 12
    """))
    audit_feed = [dict(r._mapping) for r in audit_feed_res]

    return {
        "kpis": kpi_row,
        "recency": recency,
        "audit_counts": audit_counts,
        "monthly_trend": monthly_trend,
        "by_band": by_band,
        "by_pay_type": by_pay_type,
        "annual_trajectory": annual_trajectory,
        "top_donors": top_donors,
        "winback_donors": winback_donors,
        "audit_feed": audit_feed
    }





# =================================================================================
# CASH DONORS FOLLOW-UP MODULE (Dedicated Page + Quick Modal APIs)
# =================================================================================

class CashFollowupCreateSchema(BaseModel):
    donor_cd: int
    delay_reason_cd: int
    call_result_cd: int
    call_date: date
    call_time: time
    contact_method: int = 1
    next_followup_date: Optional[date] = None
    call_result_notes: Optional[str] = ""
    extra_notes: Optional[str] = ""

    @field_validator("next_followup_date", mode="before")
    @classmethod
    def empty_to_none(cls, v: Any):
        if v == "" or v is None:
            return None
        return v

    @field_validator("call_time", mode="before")
    @classmethod
    def parse_call_time(cls, v: Any):
        if isinstance(v, time):
            return v
        if isinstance(v, str):
            s = v.strip()
            for fmt in ("%H:%M", "%H:%M:%S"):
                try:
                    return datetime.strptime(s, fmt).time()
                except ValueError:
                    continue
        raise ValueError("Invalid call_time format. Expected HH:MM (24-hour time format).")


@app.get("/cash-followup", response_class=HTMLResponse)
async def cash_followup_page(request: Request):
    return templates.TemplateResponse("cash_followup.html", {"request": request})


@app.get("/api/cash-followup/lookups")
async def cash_followup_lookups_api(db: AsyncSession = Depends(get_db)):
    res_reasons = await db.execute(text("SELECT reason_cd, reason_nm, COALESCE(reason_enm, reason_nm) AS reason_enm FROM lkp_delay_reasons ORDER BY reason_cd"))
    res_results = await db.execute(text("SELECT result_cd, result_nm, COALESCE(result_enm, result_nm) AS result_enm FROM lkp_follow_results ORDER BY result_cd"))
    return {
        "delay_reasons": [dict(r._mapping) for r in res_reasons],
        "follow_results": [dict(r._mapping) for r in res_results],
        "contact_methods": [
            {"id": 1, "name_en": "Phone Call", "name_ar": "اتصال هاتفي"},
            {"id": 2, "name_en": "WhatsApp / SMS", "name_ar": "واتساب / رسالة"},
            {"id": 3, "name_en": "Email", "name_ar": "بريد إلكتروني"},
            {"id": 4, "name_en": "In-Person Visit", "name_ar": "زيارة شخصية"},
        ]
    }


@app.get("/api/cash-followup/donor/{donor_cd}")
async def get_cash_donor_followups_api(donor_cd: int, db: AsyncSession = Depends(get_db)):
    d_res = await db.execute(text("""
        SELECT
            d.donor_cd,
            COALESCE(d.donor_name, '') AS donor_name,
            COALESCE(d.donor_ename, '') AS donor_ename,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), NULLIF(TRIM(d.donor_name), ''), 'Donor #' || d.donor_cd::text) AS display_name,
            COALESCE(d.mobile, '') AS mobile,
            COALESCE(d.tel_home, '') AS tel_home,
            COALESCE(d.tel_office, '') AS tel_office,
            COALESCE(d.donor_address, '') AS donor_address,
            COALESCE(v.vouch_cnt, 0) AS vouch_count,
            COALESCE(v.total_donated, 0)::float8 AS total_donated,
            COALESCE(TO_CHAR(v.last_don_date, 'YYYY-MM-DD'), '') AS last_donation_date,
            CASE
                WHEN v.last_don_date IS NULL THEN NULL
                ELSE GREATEST(0,
                    (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM v.last_don_date)::int) * 12
                    + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM v.last_don_date)::int)
                )
            END AS delay_months
        FROM cash_donors d
        LEFT JOIN (
            SELECT donor_code,
                   COUNT(*) FILTER (WHERE receipt_status = 1) AS vouch_cnt,
                   SUM(trans_val) FILTER (WHERE receipt_status = 1) AS total_donated,
                   MAX(trans_date) FILTER (WHERE receipt_status = 1) AS last_don_date
            FROM vouch_mstr
            WHERE donor_code = :dcd
            GROUP BY donor_code
        ) v ON v.donor_code = d.donor_cd
        WHERE d.donor_cd = :dcd
    """), {"dcd": donor_cd})
    donor_row = d_res.first()
    if not donor_row:
        raise HTTPException(status_code=404, detail=f"Cash donor #{donor_cd} not found.")

    fu_res = await db.execute(text("""
        SELECT
            f.followup_id,
            f.donor_cd,
            f.delay_reason_cd,
            COALESCE(dr.reason_enm, dr.reason_nm, '-') AS delay_reason_en,
            COALESCE(dr.reason_nm, '-') AS delay_reason_ar,
            f.call_result_cd,
            COALESCE(r.result_enm, r.result_nm, '-') AS result_en,
            COALESCE(r.result_nm, '-') AS result_ar,
            TO_CHAR(f.call_date, 'YYYY-MM-DD') AS call_date,
            TO_CHAR(f.call_time, 'HH24:MI') AS call_time,
            f.call_by,
            f.contact_method,
            CASE f.contact_method
                WHEN 1 THEN 'Phone Call'
                WHEN 2 THEN 'WhatsApp / SMS'
                WHEN 3 THEN 'Email'
                WHEN 4 THEN 'In-Person Visit'
                ELSE 'Phone Call'
            END AS contact_method_label,
            COALESCE(TO_CHAR(f.next_followup_date, 'YYYY-MM-DD'), '') AS next_followup_date,
            COALESCE(f.call_result_notes, '') AS call_result_notes,
            COALESCE(f.extra_notes, '') AS extra_notes,
            f.delay_months_snap,
            COALESCE(TO_CHAR(f.last_don_date_snap, 'YYYY-MM-DD'), '') AS last_don_date_snap
        FROM cash_donor_followup f
        LEFT JOIN lkp_delay_reasons dr ON f.delay_reason_cd = dr.reason_cd
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        WHERE f.donor_cd = :dcd
        ORDER BY f.call_date DESC, f.call_time DESC, f.followup_id DESC
    """), {"dcd": donor_cd})

    return {
        "donor": dict(donor_row._mapping),
        "followups": [dict(r._mapping) for r in fu_res]
    }


@app.post("/api/cash-followup/add")
async def add_cash_donor_followup_api(payload: CashFollowupCreateSchema, request: Request, db: AsyncSession = Depends(get_db)):
    current_user = (request.state.user or {}).get("username") or "ADMIN"
    snap_res = await db.execute(text("""
        SELECT
            MAX(trans_date) FILTER (WHERE receipt_status = 1) AS last_don_date,
            CASE
                WHEN MAX(trans_date) FILTER (WHERE receipt_status = 1) IS NULL THEN NULL
                ELSE GREATEST(0,
                    (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM MAX(trans_date) FILTER (WHERE receipt_status = 1))::int) * 12
                    + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM MAX(trans_date) FILTER (WHERE receipt_status = 1))::int)
                )
            END AS delay_months
        FROM vouch_mstr
        WHERE donor_code = :dcd
    """), {"dcd": payload.donor_cd})
    snap = snap_res.first()
    last_don_date_snap = snap._mapping["last_don_date"] if snap else None
    delay_months_snap = snap._mapping["delay_months"] if snap else None

    ins = await db.execute(text("""
        INSERT INTO cash_donor_followup (
            donor_cd, delay_reason_cd, call_result_cd, call_date, call_time,
            call_by, contact_method, next_followup_date, call_result_notes, extra_notes,
            delay_months_snap, last_don_date_snap
        ) VALUES (
            :donor_cd, :delay_reason_cd, :call_result_cd, :call_date, :call_time,
            :call_by, :contact_method, :next_followup_date, :call_result_notes, :extra_notes,
            :delay_months_snap, :last_don_date_snap
        )
        RETURNING followup_id
    """), {
        "donor_cd": payload.donor_cd,
        "delay_reason_cd": payload.delay_reason_cd,
        "call_result_cd": payload.call_result_cd,
        "call_date": payload.call_date,
        "call_time": payload.call_time,
        "call_by": current_user,
        "contact_method": int(payload.contact_method or 1),
        "next_followup_date": payload.next_followup_date,
        "call_result_notes": (payload.call_result_notes or "").strip(),
        "extra_notes": (payload.extra_notes or "").strip(),
        "delay_months_snap": delay_months_snap,
        "last_don_date_snap": last_don_date_snap
    })
    new_id = ins.scalar()
    await db.commit()
    return {"status": "success", "followup_id": new_id, "message": "Follow-up logged successfully."}


CASH_RISK_SCORE_CTE = """
    WITH cfg AS (
        SELECT
            COALESCE(weight_monetary, 35)::numeric AS w_mon,
            COALESCE(weight_frequency, 25)::numeric AS w_frq,
            COALESCE(weight_recency, 25)::numeric AS w_rec,
            COALESCE(weight_followup, 15)::numeric AS w_fu,
            COALESCE(tier_critical_min, 75)::int AS t_crit,
            COALESCE(tier_high_min, 55)::int AS t_high,
            COALESCE(tier_medium_min, 35)::int AS t_med,
            COALESCE(followup_stale_days, 60)::int AS stale_days
        FROM cash_risk_config
        WHERE config_id = 1
        UNION ALL
        SELECT 35::numeric, 25::numeric, 25::numeric, 15::numeric, 75, 55, 35, 60
        LIMIT 1
    ),
    v_stats AS (
        SELECT
            donor_code,
            COUNT(*) FILTER (WHERE receipt_status = 1) AS vouch_cnt,
            COUNT(DISTINCT trns_year) FILTER (WHERE receipt_status = 1) AS active_years,
            COALESCE(SUM(trans_val) FILTER (WHERE receipt_status = 1), 0)::float8 AS lifetime_bhd,
            MAX(trans_date) FILTER (WHERE receipt_status = 1) AS last_don_date,
            CASE
                WHEN MAX(trans_date) FILTER (WHERE receipt_status = 1) IS NULL THEN NULL
                ELSE GREATEST(0,
                    (EXTRACT(YEAR FROM CURRENT_DATE)::int - EXTRACT(YEAR FROM MAX(trans_date) FILTER (WHERE receipt_status = 1))::int) * 12
                    + (EXTRACT(MONTH FROM CURRENT_DATE)::int - EXTRACT(MONTH FROM MAX(trans_date) FILTER (WHERE receipt_status = 1))::int)
                )
            END AS delay_months
        FROM vouch_mstr
        GROUP BY donor_code
    ),
    fu_latest AS (
        SELECT DISTINCT ON (f.donor_cd)
            f.donor_cd,
            f.call_date AS last_call_date,
            TO_CHAR(f.call_time, 'HH24:MI') AS last_call_time,
            f.call_by AS last_call_by,
            COALESCE(dr.reason_enm, dr.reason_nm, '-') AS last_delay_reason,
            COALESCE(r.result_enm, r.result_nm, '-') AS last_result,
            f.next_followup_date,
            COUNT(*) OVER (PARTITION BY f.donor_cd) AS followup_count
        FROM cash_donor_followup f
        LEFT JOIN lkp_delay_reasons dr ON f.delay_reason_cd = dr.reason_cd
        LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
        ORDER BY f.donor_cd, f.call_date DESC, f.call_time DESC, f.followup_id DESC
    ),
    scored_parts AS (
        SELECT
            d.donor_cd,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), NULLIF(TRIM(d.donor_name), ''), 'Donor #' || d.donor_cd::text) AS display_name,
            COALESCE(d.donor_name, '') AS donor_name,
            COALESCE(d.mobile, d.tel_home, d.tel_office, '') AS mobile,
            COALESCE(v.vouch_cnt, 0) AS vouch_count,
            COALESCE(v.active_years, 0) AS active_years,
            COALESCE(v.lifetime_bhd, 0)::float8 AS lifetime_bhd,
            ROUND((COALESCE(v.lifetime_bhd, 0) / GREATEST(COALESCE(v.active_years, 1), 1))::numeric, 3)::float8 AS annual_value_at_risk,
            v.last_don_date,
            COALESCE(TO_CHAR(v.last_don_date, 'YYYY-MM-DD'), '') AS last_donation_date,
            v.delay_months,
            COALESCE(fl.followup_count, 0) AS followup_count,
            fl.last_call_date,
            COALESCE(TO_CHAR(fl.last_call_date, 'YYYY-MM-DD'), '') AS last_followup_date,
            COALESCE(fl.last_call_time, '') AS last_followup_time,
            COALESCE(fl.last_call_by, '') AS last_call_by,
            COALESCE(fl.last_delay_reason, '') AS last_delay_reason,
            COALESCE(fl.last_result, '') AS last_result,
            fl.next_followup_date AS next_followup_date_raw,
            COALESCE(TO_CHAR(fl.next_followup_date, 'YYYY-MM-DD'), '') AS next_followup_date,
            cfg.t_crit, cfg.t_high, cfg.t_med,
            ROUND(cfg.w_mon * CASE
                WHEN COALESCE(v.lifetime_bhd, 0) >= 5000 THEN 1.00
                WHEN COALESCE(v.lifetime_bhd, 0) >= 2000 THEN 0.80
                WHEN COALESCE(v.lifetime_bhd, 0) >= 500  THEN 0.57
                WHEN COALESCE(v.lifetime_bhd, 0) >= 100  THEN 0.34
                WHEN COALESCE(v.lifetime_bhd, 0) > 0     THEN 0.14
                ELSE 0.00
            END)::int AS monetary_pts,
            ROUND(cfg.w_frq * CASE
                WHEN COALESCE(v.vouch_cnt, 0) >= 10 THEN 1.00
                WHEN COALESCE(v.vouch_cnt, 0) >= 5  THEN 0.72
                WHEN COALESCE(v.vouch_cnt, 0) >= 2  THEN 0.48
                WHEN COALESCE(v.vouch_cnt, 0) = 1   THEN 0.16
                ELSE 0.00
            END)::int AS freq_pts,
            ROUND(cfg.w_rec * CASE
                WHEN v.delay_months BETWEEN 13 AND 24 THEN 1.00
                WHEN v.delay_months BETWEEN 25 AND 36 THEN 0.88
                WHEN v.delay_months BETWEEN 7  AND 12 THEN 0.60
                WHEN v.delay_months BETWEEN 37 AND 60 THEN 0.48
                WHEN v.delay_months > 60              THEN 0.24
                ELSE 0.00
            END)::int AS recency_pts,
            ROUND(cfg.w_fu * CASE
                WHEN COALESCE(fl.followup_count, 0) = 0 THEN 1.00
                WHEN (fl.next_followup_date IS NOT NULL AND fl.next_followup_date <= CURRENT_DATE)
                     OR (fl.last_call_date < CURRENT_DATE - (cfg.stale_days || ' days')::interval) THEN 0.80
                ELSE 0.20
            END)::int AS followup_pts
        FROM cash_donors d
        CROSS JOIN cfg
        LEFT JOIN v_stats v ON v.donor_code = d.donor_cd
        LEFT JOIN fu_latest fl ON fl.donor_cd = d.donor_cd
    ),
    scored AS (
        SELECT
            sp.*,
            (sp.monetary_pts + sp.freq_pts + sp.recency_pts + sp.followup_pts) AS risk_score,
            CASE
                WHEN (sp.monetary_pts + sp.freq_pts + sp.recency_pts + sp.followup_pts) >= sp.t_crit THEN 'CRITICAL'
                WHEN (sp.monetary_pts + sp.freq_pts + sp.recency_pts + sp.followup_pts) >= sp.t_high THEN 'HIGH'
                WHEN (sp.monetary_pts + sp.freq_pts + sp.recency_pts + sp.followup_pts) >= sp.t_med  THEN 'MEDIUM'
                ELSE 'LOW'
            END AS risk_tier
        FROM scored_parts sp
    )
"""


async def _fetch_cash_risk_config(db: AsyncSession) -> dict:
    res = await db.execute(text("""
        SELECT weight_monetary, weight_frequency, weight_recency, weight_followup,
               tier_critical_min, tier_high_min, tier_medium_min, followup_stale_days,
               COALESCE(updated_by, 'SYSTEM') AS updated_by,
               COALESCE(TO_CHAR(updated_at, 'YYYY-MM-DD HH24:MI'), '') AS updated_at
        FROM cash_risk_config WHERE config_id = 1
    """))
    row = res.first()
    if row:
        return dict(row._mapping)
    return {
        "weight_monetary": 35, "weight_frequency": 25, "weight_recency": 25, "weight_followup": 15,
        "tier_critical_min": 75, "tier_high_min": 55, "tier_medium_min": 35, "followup_stale_days": 60,
        "updated_by": "SYSTEM", "updated_at": ""
    }


@app.get("/api/cash-followup/queue")
async def cash_followup_queue_api(
    q: str = "",
    delay_filter: str = "OVER_12",
    followup_status: str = "ALL",
    risk_tier: str = "ALL",
    min_lifetime: float = 0.0,
    page: int = 1,
    page_size: int = 50,
    db: AsyncSession = Depends(get_db)
):
    kpi_res = await db.execute(text(f"""
        {CASH_RISK_SCORE_CTE}
        SELECT
            COUNT(*) FILTER (WHERE delay_months > 12) AS delayed_over_12m,
            COUNT(*) FILTER (WHERE delay_months > 12 AND followup_count = 0) AS delayed_never_followed,
            COUNT(*) FILTER (WHERE followup_count > 0) AS donors_followed,
            COUNT(*) FILTER (WHERE next_followup_date_raw IS NOT NULL AND next_followup_date_raw <= CURRENT_DATE + INTERVAL '7 days') AS due_within_7d,
            COUNT(*) FILTER (WHERE delay_months > 12 AND risk_tier = 'CRITICAL') AS critical_risk_cnt,
            (SELECT COUNT(*) FROM cash_donor_followup) AS total_logs
        FROM scored
    """))
    kpis = dict(kpi_res.first()._mapping)

    where_clauses = ["1=1"]
    params: dict[str, Any] = {}
    if delay_filter == "OVER_12":
        where_clauses.append("(delay_months > 12)")
    elif delay_filter == "13_24":
        where_clauses.append("(delay_months BETWEEN 13 AND 24)")
    elif delay_filter == "OVER_24":
        where_clauses.append("(delay_months > 24)")
    elif delay_filter == "0_12":
        where_clauses.append("(delay_months IS NOT NULL AND delay_months <= 12)")
    elif delay_filter == "NEVER":
        where_clauses.append("(delay_months IS NULL)")

    if followup_status == "NEVER_FOLLOWED":
        where_clauses.append("(followup_count = 0)")
    elif followup_status == "FOLLOWED":
        where_clauses.append("(followup_count > 0)")
    elif followup_status == "DUE_SOON":
        where_clauses.append("(next_followup_date_raw IS NOT NULL AND next_followup_date_raw <= CURRENT_DATE + INTERVAL '7 days')")

    rt = (risk_tier or "ALL").upper()
    if rt in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
        where_clauses.append("(risk_tier = :rt)")
        params["rt"] = rt

    if min_lifetime and float(min_lifetime) > 0:
        where_clauses.append("(lifetime_bhd >= :min_lt)")
        params["min_lt"] = float(min_lifetime)

    q_clean = (q or "").strip()
    if q_clean:
        where_clauses.append("""(
            CAST(donor_cd AS TEXT) ILIKE :q
            OR donor_name ILIKE :q
            OR display_name ILIKE :q
            OR mobile ILIKE :q
        )""")
        params["q"] = f"%{q_clean}%"

    where_sql = " AND ".join(where_clauses)

    cnt_res = await db.execute(text(f"{CASH_RISK_SCORE_CTE} SELECT COUNT(*) FROM scored WHERE {where_sql}"), params)
    total_rows = int(cnt_res.scalar() or 0)

    p = max(int(page or 1), 1)
    ps = min(max(int(page_size or 50), 10), 200)
    total_pages = max((total_rows + ps - 1) // ps, 1)
    if p > total_pages:
        p = total_pages
    params["limit"] = ps
    params["offset"] = (p - 1) * ps

    rows_res = await db.execute(text(f"""
        {CASH_RISK_SCORE_CTE}
        SELECT
            donor_cd, display_name, donor_name, mobile, vouch_count, active_years,
            lifetime_bhd, annual_value_at_risk, last_donation_date, delay_months,
            followup_count, last_followup_date, last_followup_time, last_call_by,
            last_delay_reason, last_result, next_followup_date,
            monetary_pts, freq_pts, recency_pts, followup_pts, risk_score, risk_tier
        FROM scored
        WHERE {where_sql}
        ORDER BY risk_score DESC, lifetime_bhd DESC, COALESCE(delay_months, 0) DESC, donor_cd ASC
        LIMIT :limit OFFSET :offset
    """), params)

    risk_cfg = await _fetch_cash_risk_config(db)
    return {
        "kpis": kpis,
        "risk_config": risk_cfg,
        "rows": [dict(r._mapping) for r in rows_res],
        "pagination": {
            "page": p,
            "page_size": ps,
            "total_rows": total_rows,
            "total_pages": total_pages
        }
    }


@app.get("/api/donors/browse")
async def browse_so_donors_api(
    filter_mode: str = "ALL",
    q: str = "",
    page: int = 1,
    page_size: int = 40,
    db: AsyncSession = Depends(get_db)
):
    where_clauses = ["1=1"]
    params: dict[str, Any] = {}

    fm = (filter_mode or "ALL").upper()
    if fm == "ACTIVE":
        where_clauses.append("EXISTS (SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no AND i.status_no = 1)")
    elif fm == "INACTIVE":
        where_clauses.append("EXISTS (SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no) AND NOT EXISTS (SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no AND i.status_no = 1)")
    elif fm == "NO_ITEMS":
        where_clauses.append("NOT EXISTS (SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no)")

    q_clean = (q or "").strip()
    if q_clean:
        where_clauses.append("""(
            CAST(d.donor_no AS TEXT) ILIKE :q
            OR COALESCE(d.donor_name, '') ILIKE :q
            OR COALESCE(d.donor_ename, '') ILIKE :q
            OR COALESCE(d.donor_cpr, '') ILIKE :q
            OR COALESCE(d.donor_mobile, '') ILIKE :q
            OR COALESCE(d.donor_tel1, '') ILIKE :q
            OR COALESCE(d.donor_tel2, '') ILIKE :q
        )""")
        params["q"] = f"%{q_clean}%"

    where_sql = " AND ".join(where_clauses)

    cnt_res = await db.execute(text(f"SELECT COUNT(*) FROM donor_master d WHERE {where_sql}"), params)
    total_rows = int(cnt_res.scalar() or 0)

    p = max(int(page or 1), 1)
    ps = min(max(int(page_size or 40), 10), 100)
    total_pages = max((total_rows + ps - 1) // ps, 1)
    if p > total_pages:
        p = total_pages
    params["limit"] = ps
    params["offset"] = (p - 1) * ps

    rows_res = await db.execute(text(f"""
        SELECT
            d.donor_no,
            COALESCE(d.donor_name, '') AS donor_name,
            COALESCE(d.donor_ename, '') AS donor_ename,
            COALESCE(NULLIF(TRIM(d.donor_ename), ''), NULLIF(TRIM(d.donor_name), ''), 'Donor #' || d.donor_no::text) AS display_name,
            COALESCE(d.donor_mobile, d.donor_tel2, d.donor_tel1, '') AS mobile,
            COALESCE(d.donor_cpr, '') AS donor_cpr,
            COALESCE(d.status_no, 1) AS status_no,
            COALESCE(s.total_so, 0) AS total_so_count,
            COALESCE(s.active_so, 0) AS active_so_count,
            COALESCE(s.active_monthly, 0)::float8 AS active_monthly_bhd
        FROM donor_master d
        LEFT JOIN (
            SELECT donor_no,
                   COUNT(*) AS total_so,
                   COUNT(*) FILTER (WHERE status_no = 1) AS active_so,
                   COALESCE(SUM(monthly_pay) FILTER (WHERE status_no = 1), 0) AS active_monthly
            FROM donor_item
            GROUP BY donor_no
        ) s ON s.donor_no = d.donor_no
        WHERE {where_sql}
        ORDER BY d.donor_no ASC
        LIMIT :limit OFFSET :offset
    """), params)

    return {
        "rows": [dict(r._mapping) for r in rows_res],
        "pagination": {
            "page": p,
            "page_size": ps,
            "total_rows": total_rows,
            "total_pages": total_pages
        }
    }


# =================================================================================
# CASH DONATIONS ANALYTICAL REPORTS CENTER (/cash-reports)
# =================================================================================

@app.get("/cash-reports", response_class=HTMLResponse)
async def cash_reports_page(request: Request):
    return templates.TemplateResponse("cash_reports.html", {"request": request})


async def _run_cash_report_query(
    db: AsyncSession,
    report_type: str,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    years: str = "",
    band_det_cd: str = "ALL",
    pay_type: str = "ALL",
    user_name: str = "ALL",
    receipt_status: str = "VALID",
    risk_tier: str = "ALL",
    delay_filter: str = "OVER_12",
    followup_status: str = "ALL",
    donor_cd: Optional[str] = None,
    q: str = "",
):
    today_dt = date.today()
    d_from = datetime.strptime(from_date[:10], "%Y-%m-%d").date() if from_date else date(today_dt.year, 1, 1)
    d_to = datetime.strptime(to_date[:10], "%Y-%m-%d").date() if to_date else today_dt
    years_list = sorted({int(y.strip()) for y in (years or "").split(",") if y.strip().isdigit()})
    period_label = f"Years: {', '.join(str(y) for y in years_list)}" if years_list else f"{d_from} to {d_to}"

    rt = (report_type or "high_risk_missed").strip().lower()

    # 1. HIGH-RISK MISSED DONATIONS (Composite Risk Score 0-100)
    if rt == "high_risk_missed":
        where_clauses = ["vouch_count > 0"]
        params: dict[str, Any] = {}

        if delay_filter == "OVER_6":
            where_clauses.append("(delay_months >= 7)")
        elif delay_filter == "OVER_12":
            where_clauses.append("(delay_months > 12)")
        elif delay_filter == "13_24":
            where_clauses.append("(delay_months BETWEEN 13 AND 24)")
        elif delay_filter == "13_36":
            where_clauses.append("(delay_months BETWEEN 13 AND 36)")
        elif delay_filter == "OVER_24":
            where_clauses.append("(delay_months > 24)")

        if risk_tier and risk_tier.upper() in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            where_clauses.append("(risk_tier = :rtier)")
            params["rtier"] = risk_tier.upper()

        if followup_status == "NEVER_FOLLOWED":
            where_clauses.append("(followup_count = 0)")
        elif followup_status == "FOLLOWED":
            where_clauses.append("(followup_count > 0)")
        elif followup_status == "DUE_SOON":
            where_clauses.append("(next_followup_date_raw IS NOT NULL AND next_followup_date_raw <= CURRENT_DATE + INTERVAL '7 days')")

        q_clean = (q or "").strip()
        if q_clean:
            where_clauses.append("(CAST(donor_cd AS TEXT) ILIKE :q OR display_name ILIKE :q OR donor_name ILIKE :q OR mobile ILIKE :q)")
            params["q"] = f"%{q_clean}%"

        wsql = " AND ".join(where_clauses)
        res = await db.execute(text(f"""
            {CASH_RISK_SCORE_CTE}
            SELECT
                donor_cd, display_name, mobile, risk_score, risk_tier,
                monetary_pts, freq_pts, recency_pts, followup_pts,
                lifetime_bhd, annual_value_at_risk, vouch_count, active_years,
                last_donation_date, delay_months,
                followup_count, last_followup_date, last_result, next_followup_date
            FROM scored
            WHERE {wsql}
            ORDER BY risk_score DESC, lifetime_bhd DESC, COALESCE(delay_months, 0) DESC, donor_cd ASC
        """), params)
        rows = [dict(r._mapping) for r in res]
        total_at_risk = round(sum(float(x.get("annual_value_at_risk") or 0) for x in rows), 3)
        total_lifetime = round(sum(float(x.get("lifetime_bhd") or 0) for x in rows), 3)
        crit_cnt = sum(1 for x in rows if x.get("risk_tier") == "CRITICAL")
        high_cnt = sum(1 for x in rows if x.get("risk_tier") == "HIGH")
        risk_cfg = await _fetch_cash_risk_config(db)
        return {
            "title": "High-Risk Missed Cash Donations (Composite Risk Score 0–100)",
            "subtitle": f"Dynamic Rule: Monetary ({risk_cfg['weight_monetary']}) + Frequency ({risk_cfg['weight_frequency']}) + Recency ({risk_cfg['weight_recency']}) + Follow-up Gap ({risk_cfg['weight_followup']})",
            "supports_followup_action": True,
            "risk_config": risk_cfg,
            "summary": [
                {"label": "Matching Delayed Donors", "value": f"{len(rows):,}", "tone": "navy"},
                {"label": "Critical / High Risk", "value": f"{crit_cnt:,} Critical • {high_cnt:,} High", "tone": "rose"},
                {"label": "Est. Annual Value at Risk", "value": f"{total_at_risk:,.3f} BHD/yr", "tone": "amber"},
                {"label": "Combined Lifetime Value", "value": f"{total_lifetime:,.3f} BHD", "tone": "emerald"},
            ],
            "columns": [
                {"key": "risk_score", "label": "Risk Score", "type": "risk"},
                {"key": "donor_cd", "label": "Donor #", "type": "mono"},
                {"key": "display_name", "label": "Donor Name", "type": "text"},
                {"key": "mobile", "label": "Mobile", "type": "mono"},
                {"key": "lifetime_bhd", "label": "Lifetime (BHD)", "type": "bhd"},
                {"key": "annual_value_at_risk", "label": "Est. Annual (BHD)", "type": "bhd"},
                {"key": "vouch_count", "label": "RVs", "type": "num"},
                {"key": "last_donation_date", "label": "Last Donation", "type": "mono"},
                {"key": "delay_months", "label": "Delay (m)", "type": "delay"},
                {"key": "last_followup_date", "label": "Last Follow-up", "type": "mono"},
                {"key": "last_result", "label": "Last Outcome", "type": "text"},
            ],
            "rows": rows
        }

    # Shared voucher filter builder for receipt-based reports
    def _vouch_where(extra=None):
        if years_list:
            wc = ["v.donor_type = 1", "v.trns_year = ANY(:yrs)"]
            p: dict[str, Any] = {"yrs": years_list}
        else:
            wc = ["v.donor_type = 1", "v.trans_date >= :d_from", "v.trans_date <= :d_to"]
            p = {"d_from": d_from, "d_to": d_to}
        if receipt_status == "VALID":
            wc.append("v.receipt_status = 1")
        elif receipt_status == "CANCELLED":
            wc.append("v.receipt_status <> 1")
        if band_det_cd and band_det_cd != "ALL":
            wc.append("v.band_det_cd = :band")
            p["band"] = int(band_det_cd)
        if pay_type and pay_type != "ALL":
            wc.append("v.trans_pay_type = :pt")
            p["pt"] = int(pay_type)
        if user_name and user_name != "ALL":
            wc.append("UPPER(COALESCE(v.user_name, '')) = UPPER(:uname)")
            p["uname"] = user_name.strip()
        if extra:
            wc.extend(extra)
        q_clean = (q or "").strip()
        if q_clean:
            wc.append("(CAST(v.vouch_no AS TEXT) ILIKE :q OR CAST(v.donor_code AS TEXT) ILIKE :q OR COALESCE(d.donor_ename, '') ILIKE :q OR COALESCE(d.donor_name, '') ILIKE :q OR COALESCE(v.cheq_visa_no, '') ILIKE :q)")
            p["q"] = f"%{q_clean}%"
        return " AND ".join(wc), p

    # 2. DETAILED RECEIPTS REGISTER
    if rt == "detailed_receipts":
        wsql, params = _vouch_where()
        res = await db.execute(text(f"""
            SELECT
                v.vouch_no,
                v.trns_year,
                TO_CHAR(v.trans_date, 'YYYY-MM-DD') AS trans_date,
                v.donor_code AS donor_cd,
                COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, 'Donor #' || v.donor_code::text) AS donor_name,
                COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
                COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_method,
                COALESCE(v.cheq_visa_no, '') AS ref_no,
                COALESCE(v.trans_val, 0)::float8 AS amount_bhd,
                COALESCE(v.user_name, '') AS cashier,
                CASE WHEN v.receipt_status = 1 THEN 'Valid' ELSE 'Cancelled' END AS status_label
            FROM vouch_mstr v
            LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
            LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
            LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
            WHERE {wsql}
            ORDER BY v.trans_date DESC, v.vouch_no DESC
            LIMIT 5000
        """), params)
        rows = [dict(r._mapping) for r in res]
        valid_rows = [x for x in rows if x["status_label"] == "Valid"]
        total_bhd = round(sum(float(x["amount_bhd"]) for x in valid_rows), 3)
        uniq_donors = len({x["donor_cd"] for x in valid_rows})
        avg_bhd = round(total_bhd / len(valid_rows), 3) if valid_rows else 0.0
        return {
            "title": f"Detailed Cash Receipts Register ({period_label})",
            "subtitle": "Complete transaction ledger with purpose, payment method, cashier, and status",
            "supports_followup_action": False,
            "summary": [
                {"label": "Total Receipts", "value": f"{len(rows):,}", "tone": "navy"},
                {"label": "Valid Collected (BHD)", "value": f"{total_bhd:,.3f} BHD", "tone": "emerald"},
                {"label": "Unique Donors", "value": f"{uniq_donors:,}", "tone": "amber"},
                {"label": "Average Receipt", "value": f"{avg_bhd:,.3f} BHD", "tone": "navy"},
            ],
            "columns": [
                {"key": "vouch_no", "label": "RV #", "type": "mono"},
                {"key": "trns_year", "label": "Year", "type": "mono"},
                {"key": "trans_date", "label": "Date", "type": "mono"},
                {"key": "donor_cd", "label": "Donor #", "type": "mono"},
                {"key": "donor_name", "label": "Donor Name", "type": "text"},
                {"key": "band_name", "label": "Purpose / Band", "type": "text"},
                {"key": "pay_method", "label": "Method", "type": "text"},
                {"key": "ref_no", "label": "Cheque / Ref", "type": "mono"},
                {"key": "amount_bhd", "label": "Amount (BHD)", "type": "bhd"},
                {"key": "cashier", "label": "Cashier", "type": "mono"},
                {"key": "status_label", "label": "Status", "type": "status"},
            ],
            "rows": rows
        }

    # 3. REVENUES SUMMARY BY PURPOSE / BAND & PAYMENT METHOD
    if rt == "revenues_by_band":
        wsql, params = _vouch_where()
        res = await db.execute(text(f"""
            SELECT
                v.band_det_cd,
                COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, 'Band #' || v.band_det_cd::text) AS band_name,
                COUNT(*) AS receipts_cnt,
                COUNT(DISTINCT v.donor_code) AS unique_donors,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.trans_pay_type = 1), 0)::float8 AS cash_bhd,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.trans_pay_type = 2), 0)::float8 AS cheque_bhd,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.trans_pay_type = 3), 0)::float8 AS visa_bhd,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.trans_pay_type = 4), 0)::float8 AS transfer_bhd,
                COALESCE(SUM(v.trans_val), 0)::float8 AS total_bhd
            FROM vouch_mstr v
            LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
            LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
            WHERE {wsql}
            GROUP BY v.band_det_cd, band_name
            ORDER BY total_bhd DESC
        """), params)
        rows = [dict(r._mapping) for r in res]
        grand_total = round(sum(float(x["total_bhd"]) for x in rows), 3)
        total_rvs = sum(int(x["receipts_cnt"]) for x in rows)
        for x in rows:
            x["share_pct"] = round((float(x["total_bhd"]) / grand_total) * 100.0, 1) if grand_total > 0 else 0.0
        return {
            "title": f"Revenues Summary by Purpose / Band ({period_label})",
            "subtitle": "Breakdown of collections by charity purpose and payment method",
            "supports_followup_action": False,
            "summary": [
                {"label": "Active Purposes", "value": f"{len(rows):,}", "tone": "navy"},
                {"label": "Total Receipts", "value": f"{total_rvs:,}", "tone": "amber"},
                {"label": "Grand Total Collected", "value": f"{grand_total:,.3f} BHD", "tone": "emerald"},
                {"label": "Top Purpose Share", "value": f"{rows[0]['share_pct']}%" if rows else "0%", "tone": "navy"},
            ],
            "columns": [
                {"key": "band_name", "label": "Donation Purpose / Band", "type": "text"},
                {"key": "receipts_cnt", "label": "Receipts", "type": "num"},
                {"key": "unique_donors", "label": "Donors", "type": "num"},
                {"key": "cash_bhd", "label": "Cash (BHD)", "type": "bhd"},
                {"key": "cheque_bhd", "label": "Cheque (BHD)", "type": "bhd"},
                {"key": "visa_bhd", "label": "Visa/Card (BHD)", "type": "bhd"},
                {"key": "transfer_bhd", "label": "Fawri+/Bank (BHD)", "type": "bhd"},
                {"key": "total_bhd", "label": "Total (BHD)", "type": "bhd"},
                {"key": "share_pct", "label": "Share %", "type": "pct"},
            ],
            "rows": rows
        }

    # 4. DAILY / CASHIER COLLECTION SUMMARY
    if rt == "cashier_summary":
        wsql, params = _vouch_where()
        res = await db.execute(text(f"""
            SELECT
                COALESCE(NULLIF(TRIM(v.user_name), ''), 'UNKNOWN') AS cashier,
                COUNT(*) FILTER (WHERE v.receipt_status = 1) AS valid_rvs,
                COUNT(*) FILTER (WHERE v.receipt_status <> 1) AS cancelled_rvs,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.receipt_status = 1 AND v.trans_pay_type = 1), 0)::float8 AS cash_bhd,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.receipt_status = 1 AND v.trans_pay_type = 2), 0)::float8 AS cheque_bhd,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.receipt_status = 1 AND v.trans_pay_type = 3), 0)::float8 AS visa_bhd,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.receipt_status = 1 AND v.trans_pay_type = 4), 0)::float8 AS transfer_bhd,
                COALESCE(SUM(v.trans_val) FILTER (WHERE v.receipt_status = 1), 0)::float8 AS total_bhd
            FROM vouch_mstr v
            LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
            WHERE {wsql}
            GROUP BY cashier
            ORDER BY total_bhd DESC
        """), params)
        rows = [dict(r._mapping) for r in res]
        grand_total = round(sum(float(x["total_bhd"]) for x in rows), 3)
        cash_total = round(sum(float(x["cash_bhd"]) for x in rows), 3)
        non_cash = round(grand_total - cash_total, 3)
        return {
            "title": f"Cashier & Drawer Settlement Summary ({period_label})",
            "subtitle": "Collections grouped by cashier user, split by Cash, Cheque, Visa, and Bank Transfer",
            "supports_followup_action": False,
            "summary": [
                {"label": "Active Cashiers", "value": f"{len(rows):,}", "tone": "navy"},
                {"label": "Cash in Drawer", "value": f"{cash_total:,.3f} BHD", "tone": "amber"},
                {"label": "Non-Cash (Cheque/Card/Bank)", "value": f"{non_cash:,.3f} BHD", "tone": "navy"},
                {"label": "Total Settled", "value": f"{grand_total:,.3f} BHD", "tone": "emerald"},
            ],
            "columns": [
                {"key": "cashier", "label": "Cashier / User", "type": "mono"},
                {"key": "valid_rvs", "label": "Valid RVs", "type": "num"},
                {"key": "cancelled_rvs", "label": "Cancelled", "type": "num"},
                {"key": "cash_bhd", "label": "Cash (BHD)", "type": "bhd"},
                {"key": "cheque_bhd", "label": "Cheque (BHD)", "type": "bhd"},
                {"key": "visa_bhd", "label": "Visa/Card (BHD)", "type": "bhd"},
                {"key": "transfer_bhd", "label": "Fawri+/Bank (BHD)", "type": "bhd"},
                {"key": "total_bhd", "label": "Total (BHD)", "type": "bhd"},
            ],
            "rows": rows
        }

    # 5. NON-CASH PAYMENTS & BANK DEPOSIT REGISTER (Cheques, Visa, Bank Transfers)
    if rt == "non_cash_register":
        wsql, params = _vouch_where(extra=["v.trans_pay_type IN (2, 3, 4)"])
        res = await db.execute(text(f"""
            SELECT
                v.vouch_no,
                v.trns_year,
                TO_CHAR(v.trans_date, 'YYYY-MM-DD') AS trans_date,
                COALESCE(pt.type_edesc, pt.type_desc, '') AS pay_method,
                COALESCE(v.cheq_visa_no, '') AS ref_no,
                COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, 'Donor #' || v.donor_code::text) AS donor_name,
                COALESCE(bk.bank_e_desc, bk.bank_desc, '-') AS donor_bank,
                COALESCE(dbk.bank_e_desc, dbk.bank_desc, '-') AS dic_bank,
                COALESCE(v.dic_account, '-') AS dic_account,
                COALESCE(v.trans_val, 0)::float8 AS amount_bhd,
                COALESCE(v.user_name, '') AS cashier
            FROM vouch_mstr v
            LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
            LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
            LEFT JOIN lkp_banks bk ON v.bank_cd = bk.bank_cd
            LEFT JOIN lkp_banks dbk ON v.dic_bank = dbk.bank_cd
            WHERE {wsql}
            ORDER BY v.trans_date DESC, v.vouch_no DESC
            LIMIT 5000
        """), params)
        rows = [dict(r._mapping) for r in res]
        total_bhd = round(sum(float(x["amount_bhd"]) for x in rows), 3)
        return {
            "title": f"Cheques, Visa & Bank Transfers Register ({period_label})",
            "subtitle": "Non-cash receipts with reference numbers, donor banks, and DIC deposit accounts",
            "supports_followup_action": False,
            "summary": [
                {"label": "Non-Cash Receipts", "value": f"{len(rows):,}", "tone": "navy"},
                {"label": "Total Non-Cash Value", "value": f"{total_bhd:,.3f} BHD", "tone": "emerald"},
            ],
            "columns": [
                {"key": "vouch_no", "label": "RV #", "type": "mono"},
                {"key": "trans_date", "label": "Date", "type": "mono"},
                {"key": "pay_method", "label": "Method", "type": "text"},
                {"key": "ref_no", "label": "Cheque / Ref #", "type": "mono"},
                {"key": "donor_name", "label": "Donor", "type": "text"},
                {"key": "donor_bank", "label": "Donor Bank", "type": "text"},
                {"key": "dic_bank", "label": "DIC Deposit Bank", "type": "text"},
                {"key": "dic_account", "label": "DIC Account", "type": "mono"},
                {"key": "amount_bhd", "label": "Amount (BHD)", "type": "bhd"},
                {"key": "cashier", "label": "Cashier", "type": "mono"},
            ],
            "rows": rows
        }

    # 6. AUDIT, CANCELLATIONS & MODIFICATIONS LOG
    if rt == "audit_cancellations":
        if years_list:
            params = {"yrs": years_list}
            wc = ["h.trns_year = ANY(:yrs)"]
        else:
            params = {"d_from": d_from, "d_to": d_to}
            wc = ["COALESCE(h.delete_date, h.trans_date) >= :d_from", "COALESCE(h.delete_date, h.trans_date) <= :d_to"]
        if user_name and user_name != "ALL":
            wc.append("UPPER(COALESCE(h.action_by, h.user_name, '')) = UPPER(:uname)")
            params["uname"] = user_name.strip()
        q_clean = (q or "").strip()
        if q_clean:
            wc.append("(CAST(h.vouch_no AS TEXT) ILIKE :q OR COALESCE(h.don_req_desc, '') ILIKE :q OR COALESCE(h.action_reason, '') ILIKE :q)")
            params["q"] = f"%{q_clean}%"
        res = await db.execute(text(f"""
            SELECT
                h.vouch_no,
                h.trns_year,
                COALESCE(h.action_type, 'CANCEL') AS action_type,
                COALESCE(TO_CHAR(COALESCE(h.delete_date, h.trans_date), 'YYYY-MM-DD'), '') AS action_date,
                COALESCE(h.action_by, h.user_name, '') AS action_by,
                COALESCE(h.don_req_desc, 'Donor #' || COALESCE(h.donor_code, '')) AS donor_name,
                COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
                COALESCE(h.trans_val, 0)::float8 AS old_val_bhd,
                COALESCE(h.action_reason, '') AS action_reason
            FROM vouch_history h
            LEFT JOIN lkp_band_details b ON h.band_det_cd = b.band_det_cd
            WHERE {' AND '.join(wc)}
            ORDER BY h.hist_id DESC
            LIMIT 3000
        """), params)
        rows = [dict(r._mapping) for r in res]
        canc_cnt = sum(1 for x in rows if x["action_type"] != "MODIFY")
        mod_cnt = sum(1 for x in rows if x["action_type"] == "MODIFY")
        tot_val = round(sum(float(x["old_val_bhd"]) for x in rows), 3)
        return {
            "title": f"Audit, Cancellations & Modifications Log ({period_label})",
            "subtitle": "Complete governance trail from VOUCH_HISTORY for internal & external audit",
            "supports_followup_action": False,
            "summary": [
                {"label": "Total Audit Events", "value": f"{len(rows):,}", "tone": "navy"},
                {"label": "Cancellations", "value": f"{canc_cnt:,}", "tone": "rose"},
                {"label": "Modifications", "value": f"{mod_cnt:,}", "tone": "amber"},
                {"label": "Total Affected Value", "value": f"{tot_val:,.3f} BHD", "tone": "navy"},
            ],
            "columns": [
                {"key": "vouch_no", "label": "RV #", "type": "mono"},
                {"key": "trns_year", "label": "Year", "type": "mono"},
                {"key": "action_type", "label": "Action", "type": "status"},
                {"key": "action_date", "label": "Action Date", "type": "mono"},
                {"key": "action_by", "label": "By User", "type": "mono"},
                {"key": "donor_name", "label": "Donor", "type": "text"},
                {"key": "band_name", "label": "Purpose / Band", "type": "text"},
                {"key": "old_val_bhd", "label": "Previous Val (BHD)", "type": "bhd"},
                {"key": "action_reason", "label": "Reason", "type": "text"},
            ],
            "rows": rows
        }

    # 7. SINGLE CASH DONOR STATEMENT
    if rt == "donor_statement":
        dcd = int(str(donor_cd).strip()) if donor_cd and str(donor_cd).strip().isdigit() else 0
        if dcd <= 0:
            return {
                "title": "Single Cash Donor Statement",
                "subtitle": "Enter a Cash Donor Code (#) above and click Run Report to generate a printable donor statement",
                "supports_followup_action": False,
                "summary": [],
                "columns": [
                    {"key": "vouch_no", "label": "RV #", "type": "mono"},
                    {"key": "trans_date", "label": "Date", "type": "mono"},
                    {"key": "band_name", "label": "Purpose / Band", "type": "text"},
                    {"key": "pay_method", "label": "Method", "type": "text"},
                    {"key": "amount_bhd", "label": "Amount (BHD)", "type": "bhd"},
                    {"key": "status_label", "label": "Status", "type": "status"},
                ],
                "rows": []
            }
        d_res = await db.execute(text("""
            SELECT donor_cd, COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name, 'Donor #' || donor_cd::text) AS ename,
                   COALESCE(donor_name, '') AS aname, COALESCE(mobile, tel_home, '') AS mobile
            FROM cash_donors WHERE donor_cd = :dcd
        """), {"dcd": dcd})
        drow = d_res.first()
        d_title = f"#{dcd} — {drow._mapping['ename']}" if drow else f"Donor #{dcd} (Not Found)"
        res = await db.execute(text("""
            SELECT
                v.vouch_no,
                v.trns_year,
                TO_CHAR(v.trans_date, 'YYYY-MM-DD') AS trans_date,
                COALESCE(NULLIF(TRIM(b.band_det_edesc), ''), b.band_det_desc, '') AS band_name,
                COALESCE(pt.type_edesc, pt.type_desc, 'Cash') AS pay_method,
                COALESCE(v.cheq_visa_no, '') AS ref_no,
                COALESCE(v.trans_val, 0)::float8 AS amount_bhd,
                COALESCE(v.user_name, '') AS cashier,
                CASE WHEN v.receipt_status = 1 THEN 'Valid' ELSE 'Cancelled' END AS status_label
            FROM vouch_mstr v
            LEFT JOIN lkp_band_details b ON v.band_det_cd = b.band_det_cd
            LEFT JOIN lkp_payment_types pt ON v.trans_pay_type = pt.type_cd
            WHERE v.donor_code = :dcd AND v.donor_type = 1
            ORDER BY v.trans_date DESC, v.vouch_no DESC
        """), {"dcd": dcd})
        rows = [dict(r._mapping) for r in res]
        valid_rows = [x for x in rows if x["status_label"] == "Valid"]
        total_bhd = round(sum(float(x["amount_bhd"]) for x in valid_rows), 3)
        return {
            "title": f"Cash Donor Statement — {d_title}",
            "subtitle": f"Mobile: {drow._mapping['mobile'] if drow else '-'} • Complete historical receipt statement",
            "supports_followup_action": False,
            "summary": [
                {"label": "Donor Code", "value": f"#{dcd}", "tone": "navy"},
                {"label": "Valid Receipts", "value": f"{len(valid_rows):,}", "tone": "amber"},
                {"label": "Lifetime Donated", "value": f"{total_bhd:,.3f} BHD", "tone": "emerald"},
                {"label": "Latest Receipt", "value": valid_rows[0]["trans_date"] if valid_rows else "None", "tone": "navy"},
            ],
            "columns": [
                {"key": "vouch_no", "label": "RV #", "type": "mono"},
                {"key": "trns_year", "label": "Year", "type": "mono"},
                {"key": "trans_date", "label": "Date", "type": "mono"},
                {"key": "band_name", "label": "Purpose / Band", "type": "text"},
                {"key": "pay_method", "label": "Method", "type": "text"},
                {"key": "ref_no", "label": "Cheque / Ref", "type": "mono"},
                {"key": "amount_bhd", "label": "Amount (BHD)", "type": "bhd"},
                {"key": "cashier", "label": "Cashier", "type": "mono"},
                {"key": "status_label", "label": "Status", "type": "status"},
            ],
            "rows": rows
        }

    raise HTTPException(status_code=400, detail=f"Unknown report_type: {report_type}")


@app.get("/api/cash-reports/run")
async def run_cash_report_api(
    report_type: str = "high_risk_missed",
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    years: str = "",
    band_det_cd: str = "ALL",
    pay_type: str = "ALL",
    user_name: str = "ALL",
    receipt_status: str = "VALID",
    risk_tier: str = "ALL",
    delay_filter: str = "OVER_12",
    followup_status: str = "ALL",
    donor_cd: Optional[str] = None,
    q: str = "",
    db: AsyncSession = Depends(get_db)
):
    return await _run_cash_report_query(
        db=db, report_type=report_type, from_date=from_date, to_date=to_date, years=years,
        band_det_cd=band_det_cd, pay_type=pay_type, user_name=user_name,
        receipt_status=receipt_status, risk_tier=risk_tier, delay_filter=delay_filter,
        followup_status=followup_status, donor_cd=donor_cd, q=q
    )


@app.get("/api/cash-reports/export-csv")
async def export_cash_report_csv_api(
    report_type: str = "high_risk_missed",
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    years: str = "",
    band_det_cd: str = "ALL",
    pay_type: str = "ALL",
    user_name: str = "ALL",
    receipt_status: str = "VALID",
    risk_tier: str = "ALL",
    delay_filter: str = "OVER_12",
    followup_status: str = "ALL",
    donor_cd: Optional[str] = None,
    q: str = "",
    db: AsyncSession = Depends(get_db)
):
    import csv, io
    from fastapi.responses import StreamingResponse

    data = await _run_cash_report_query(
        db=db, report_type=report_type, from_date=from_date, to_date=to_date, years=years,
        band_det_cd=band_det_cd, pay_type=pay_type, user_name=user_name,
        receipt_status=receipt_status, risk_tier=risk_tier, delay_filter=delay_filter,
        followup_status=followup_status, donor_cd=donor_cd, q=q
    )
    buf = io.StringIO()
    buf.write("\ufeff")  # UTF-8 BOM for Arabic Excel compatibility
    writer = csv.writer(buf)
    cols = data["columns"]
    writer.writerow([c["label"] for c in cols])
    for row in data["rows"]:
        writer.writerow([row.get(c["key"], "") for c in cols])
    buf.seek(0)
    filename = f"cash_report_{report_type}_{date.today().isoformat()}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


async def _query_cash_donor_monthly_matrix(db: AsyncSession, year: int, q: str = "") -> dict[str, Any]:
    where_parts = [
        "v.donor_type = 1",
        "v.receipt_status = 1",
        "v.trns_year = :yr",
    ]
    params: dict[str, Any] = {"yr": int(year)}
    q_clean = (q or "").strip()
    if q_clean:
        where_parts.append("""(
            CAST(v.donor_code AS TEXT) ILIKE :q
            OR COALESCE(d.donor_ename, '') ILIKE :q
            OR COALESCE(d.donor_name, '') ILIKE :q
            OR COALESCE(v.don_req_desc, '') ILIKE :q
            OR COALESCE(d.mobile, '') ILIKE :q
        )""")
        params["q"] = f"%{q_clean}%"

    where_sql = " AND ".join(where_parts)
    res = await db.execute(text(f"""
        SELECT
            v.donor_code AS donor_cd,
            COALESCE(
                NULLIF(TRIM(d.donor_ename), ''),
                NULLIF(TRIM(d.donor_name), ''),
                NULLIF(TRIM(MAX(v.don_req_desc)), ''),
                'Donor #' || v.donor_code
            ) AS display_name,
            COALESCE(TRIM(d.donor_name), '') AS donor_name_ar,
            COALESCE(d.mobile, d.tel_home, d.tel_office, '') AS mobile,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 1  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m1,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 2  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m2,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 3  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m3,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 4  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m4,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 5  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m5,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 6  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m6,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 7  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m7,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 8  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m8,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 9  THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m9,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 10 THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m10,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 11 THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m11,
            SUM(CASE WHEN EXTRACT(MONTH FROM v.trans_date)::int = 12 THEN COALESCE(v.trans_val, 0) ELSE 0 END)::float8 AS m12,
            SUM(COALESCE(v.trans_val, 0))::float8 AS total_bhd,
            COUNT(*)::int AS receipt_count
        FROM vouch_mstr v
        LEFT JOIN cash_donors d ON v.donor_code = d.donor_cd
        WHERE {where_sql}
        GROUP BY v.donor_code, d.donor_ename, d.donor_name, d.mobile, d.tel_home, d.tel_office
        ORDER BY total_bhd DESC, display_name ASC
    """), params)

    rows = [dict(r._mapping) for r in res]
    month_totals = {f"m{i}": 0.0 for i in range(1, 13)}
    grand_total = 0.0
    total_receipts = 0
    for r in rows:
        for i in range(1, 13):
            k = f"m{i}"
            val = round(float(r.get(k) or 0.0), 3)
            r[k] = val
            month_totals[k] = round(month_totals[k] + val, 3)
        r["total_bhd"] = round(float(r.get("total_bhd") or 0.0), 3)
        grand_total = round(grand_total + r["total_bhd"], 3)
        total_receipts += int(r.get("receipt_count") or 0)

    return {
        "year": int(year),
        "total_donors": len(rows),
        "total_receipts": total_receipts,
        "grand_total_bhd": grand_total,
        "month_totals": month_totals,
        "rows": rows,
    }


@app.get("/api/cash-reports/donor-monthly-matrix")
async def cash_donor_monthly_matrix_api(
    year: int,
    q: str = "",
    db: AsyncSession = Depends(get_db)
):
    return await _query_cash_donor_monthly_matrix(db=db, year=year, q=q)


@app.get("/api/cash-reports/donor-monthly-matrix/export-xlsx")
async def export_cash_donor_monthly_matrix_xlsx_api(
    year: int,
    q: str = "",
    db: AsyncSession = Depends(get_db)
):
    data = await _query_cash_donor_monthly_matrix(db=db, year=year, q=q)
    headers = [
        "#", "Donor Code", "Donor Name", "Arabic Name",
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        "Annual Total (BHD)", "Receipts"
    ]
    excel_rows: list[list[Any]] = []
    for idx, r in enumerate(data["rows"], start=1):
        excel_rows.append([
            idx,
            r["donor_cd"],
            r["display_name"],
            r["donor_name_ar"],
            r["m1"], r["m2"], r["m3"], r["m4"], r["m5"], r["m6"],
            r["m7"], r["m8"], r["m9"], r["m10"], r["m11"], r["m12"],
            r["total_bhd"],
            r["receipt_count"],
        ])
    mt = data["month_totals"]
    excel_rows.append([
        "", "", "GRAND TOTAL (BHD)", "",
        mt["m1"], mt["m2"], mt["m3"], mt["m4"], mt["m5"], mt["m6"],
        mt["m7"], mt["m8"], mt["m9"], mt["m10"], mt["m11"], mt["m12"],
        data["grand_total_bhd"],
        data["total_receipts"],
    ])
    return _build_excel_response(
        sheet_title=f"Cash Matrix {year}",
        headers=headers,
        rows=excel_rows,
        filename=f"cash_donor_monthly_matrix_{year}.xlsx",
    )


# =================================================================================
# GENERAL SYSTEM SETTINGS (/settings) — Modular ERP Configuration
# =================================================================================

class CashRiskConfigSchema(BaseModel):
    weight_monetary: int
    weight_frequency: int
    weight_recency: int
    weight_followup: int
    tier_critical_min: int
    tier_high_min: int
    tier_medium_min: int
    followup_stale_days: int


@app.get("/settings", response_class=HTMLResponse)
async def system_settings_page(request: Request):
    return templates.TemplateResponse("system_settings.html", {"request": request})


@app.get("/api/settings/risk-config")
async def get_cash_risk_config_api(db: AsyncSession = Depends(get_db)):
    return await _fetch_cash_risk_config(db)


class SoBulkDeactivateSchema(BaseModel):
    so_ids: list[int]
    reason: str = "Exceeded bank maximum delay months limit"
    deactivate_empty_donors: bool = False


class DonorBulkStatusSchema(BaseModel):
    donor_nos: list[int]


async def _query_so_deactivation_candidates(
    db: AsyncSession,
    bank_cd: Optional[int] = None,
    override_months: Optional[int] = None,
    exclude_recent_fu_days: int = 0,
):
    where = [
        "s.status_no = 1",
        "b.run_deactivate_delayed_so = 1",
    ]
    params: dict[str, Any] = {}
    if bank_cd:
        where.append("s.bank2_cd = :bcd")
        params["bcd"] = int(bank_cd)

    if override_months is not None and int(override_months) > 0:
        where.append("s.actual_delay_months > :ovr_m")
        params["ovr_m"] = int(override_months)
    else:
        where.append("s.actual_delay_months > COALESCE(b.deactivate_delay_months, 6)")

    if exclude_recent_fu_days and int(exclude_recent_fu_days) > 0:
        params["fu_days"] = int(exclude_recent_fu_days)
        where.append("""
            NOT EXISTS (
                SELECT 1 FROM donor_item_followup f
                WHERE f.so_id = s.so_id AND f.call_date >= CURRENT_DATE - (:fu_days * INTERVAL '1 day')
            )
            AND NOT EXISTS (
                SELECT 1 FROM donor_followup df
                WHERE df.donor_no = s.donor_no AND df.call_date >= CURRENT_DATE - (:fu_days * INTERVAL '1 day')
            )
        """)

    sql = text(f"""
        WITH so_fu AS (
            SELECT DISTINCT ON (f.so_id)
                   f.so_id,
                   COALESCE(TO_CHAR(f.call_date, 'YYYY-MM-DD'), '') AS last_call_date,
                   COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS last_call_result
            FROM donor_item_followup f
            LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
            ORDER BY f.so_id, f.call_date DESC, f.trans_id DESC
        )
        SELECT s.so_id,
               s.donor_no,
               COALESCE(NULLIF(TRIM(s.donor_ename), ''), s.donor_name, '') AS donor_ename,
               COALESCE(s.donor_name, '') AS donor_name,
               COALESCE(NULLIF(TRIM(s.donor_tel2), ''), NULLIF(TRIM(s.donor_mobile), ''), NULLIF(TRIM(s.donor_tel1), ''), '') AS mobile,
               s.bank2_cd AS bank_cd,
               COALESCE(NULLIF(TRIM(b.bank_e_desc), ''), b.bank_desc, '') AS bank_name,
               COALESCE(b.deactivate_delay_months, 6) AS bank_limit_months,
               s.monthly_pay::float8 AS monthly_pay,
               s.actual_delay_months AS delay_months,
               COALESCE(TO_CHAR(s.last_paid_month, 'YYYY-MM'), '') AS last_paid_month,
               COALESCE(s.paid_installments_count, 0) AS paid_count,
               COALESCE(sf.last_call_date, TO_CHAR(s.last_call_date, 'YYYY-MM-DD'), '') AS last_call_date,
               COALESCE(NULLIF(sf.last_call_result, ''), NULLIF(s.last_followup_result, 'No Follow-up'), '') AS last_call_result
        FROM vw_standing_orders_summary s
        JOIN lkp_banks b ON b.bank_cd = s.bank2_cd
        LEFT JOIN so_fu sf ON sf.so_id = s.so_id
        WHERE {' AND '.join(where)}
        ORDER BY s.actual_delay_months DESC, s.monthly_pay DESC, s.so_id ASC
    """)
    res = await db.execute(sql, params)
    rows = []
    for r in res.fetchall():
        d = dict(r._mapping)
        d["monthly_pay"] = round(float(d["monthly_pay"] or 0), 3)
        rows.append(d)
    return rows


@app.get("/api/settings/so-deactivation/preview")
async def so_deactivation_preview_api(
    bank_cd: Optional[int] = None,
    override_months: Optional[int] = None,
    exclude_recent_fu_days: int = 0,
    db: AsyncSession = Depends(get_db),
):
    banks_res = await db.execute(text("""
        SELECT b.bank_cd,
               COALESCE(NULLIF(TRIM(b.bank_e_desc), ''), b.bank_desc) AS bank_name,
               COALESCE(b.deactivate_delay_months, 6) AS deactivate_delay_months,
               COUNT(s.so_id) FILTER (WHERE s.status_no = 1 AND s.actual_delay_months > COALESCE(b.deactivate_delay_months, 6)) AS eligible_count
        FROM lkp_banks b
        LEFT JOIN vw_standing_orders_summary s ON s.bank2_cd = b.bank_cd
        WHERE b.run_deactivate_delayed_so = 1
        GROUP BY b.bank_cd, b.bank_e_desc, b.bank_desc, b.deactivate_delay_months
        ORDER BY eligible_count DESC, b.bank_cd ASC
    """))
    banks = [dict(r._mapping) for r in banks_res.fetchall()]

    rows = await _query_so_deactivation_candidates(
        db,
        bank_cd=bank_cd,
        override_months=override_months,
        exclude_recent_fu_days=exclude_recent_fu_days,
    )
    unique_donors = len({r["donor_no"] for r in rows})
    unique_banks = len({r["bank_cd"] for r in rows})
    total_monthly = round(sum(float(r["monthly_pay"] or 0) for r in rows), 3)

    return {
        "banks": banks,
        "summary": {
            "total_sos": len(rows),
            "total_donors": unique_donors,
            "total_banks": unique_banks,
            "total_monthly_bhd": total_monthly,
        },
        "rows": rows,
    }


@app.get("/api/settings/so-deactivation/export-xlsx")
async def so_deactivation_export_xlsx_api(
    bank_cd: Optional[int] = None,
    override_months: Optional[int] = None,
    exclude_recent_fu_days: int = 0,
    db: AsyncSession = Depends(get_db),
):
    rows = await _query_so_deactivation_candidates(
        db,
        bank_cd=bank_cd,
        override_months=override_months,
        exclude_recent_fu_days=exclude_recent_fu_days,
    )
    headers = [
        "SO ID", "Donor No", "Donor Name", "Mobile", "Bank",
        "Bank Limit (Mos)", "Actual Delay (Mos)", "Monthly (BHD)",
        "Last Paid", "Paid Months", "Last Follow-up", "Last Result"
    ]
    excel_rows = [
        [
            r["so_id"], r["donor_no"], r["donor_ename"], r["mobile"], r["bank_name"],
            r["bank_limit_months"], r["delay_months"], r["monthly_pay"],
            r["last_paid_month"] or "Never", r["paid_count"],
            r["last_call_date"] or "Never", r["last_call_result"] or ""
        ]
        for r in rows
    ]
    return _build_excel_response(
        "SO Deactivation Preview",
        headers,
        excel_rows,
        f"so_deactivation_preview_{date.today().isoformat()}.xlsx",
    )


@app.post("/api/settings/so-deactivation/execute")
async def so_deactivation_execute_api(
    payload: SoBulkDeactivateSchema,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    clean_ids = sorted({int(x) for x in (payload.so_ids or []) if int(x) > 0})
    if not clean_ids:
        raise HTTPException(status_code=400, detail="Please select at least one Standing Order to deactivate.")
    uname = (request.state.user or {}).get("username") or "ADMIN"
    reason_txt = (payload.reason or "Exceeded bank maximum delay months limit").strip()
    full_reason = f"{reason_txt} [By: {uname}]"[:200]

    sel_res = await db.execute(text("""
        SELECT s.so_id, s.donor_no, s.item_no, s.donation_start_date, s.bank2_cd, s.actual_delay_months
        FROM vw_standing_orders_summary s
        WHERE s.so_id = ANY(:ids) AND s.status_no = 1
    """), {"ids": clean_ids})
    targets = [dict(r._mapping) for r in sel_res.fetchall()]
    if not targets:
        raise HTTPException(status_code=400, detail="None of the selected Standing Orders are currently Active.")

    for t in targets:
        sid = int(t["so_id"])
        await db.execute(text("UPDATE donor_item SET status_no = 2, deactive_date = CURRENT_DATE WHERE so_id = :sid AND status_no = 1"), {"sid": sid})
        await db.execute(text("""
            INSERT INTO donor_item_deactiv_hist (so_id, donor_no, item_no, donation_start_date, delay_month, deactive_date, bank_cd, deactive_reason)
            VALUES (:so_id, :donor_no, CAST(:item_no AS SMALLINT), :start_date, :delay_m, CURRENT_DATE, :bank_cd, :reason)
        """), {
            "so_id": sid,
            "donor_no": int(t["donor_no"]),
            "item_no": str(t["item_no"] or "1"),
            "start_date": t["donation_start_date"],
            "delay_m": int(t["actual_delay_months"] or 0),
            "bank_cd": int(t["bank2_cd"]),
            "reason": full_reason,
        })
        await db.execute(text("""
            INSERT INTO donor_item_actdeact_trns (so_id, donor_no, item_no, start_date, trans_type)
            VALUES (:so_id, :donor_no, CAST(:item_no AS INT), :start_date, 2)
        """), {
            "so_id": sid,
            "donor_no": int(t["donor_no"]),
            "item_no": str(t["item_no"] or "1"),
            "start_date": t["donation_start_date"],
        })

    deact_donors_cnt = 0
    if payload.deactivate_empty_donors:
        affected_donors = sorted({int(t["donor_no"]) for t in targets})
        dd_res = await db.execute(text("""
            UPDATE donor_master d
            SET status_no = 2, last_update = CURRENT_TIMESTAMP
            WHERE d.donor_no = ANY(:dnos)
              AND d.status_no = 1
              AND NOT EXISTS (
                  SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no AND i.status_no = 1
              )
        """), {"dnos": affected_donors})
        deact_donors_cnt = int(dd_res.rowcount or 0)

    await db.commit()
    extra = f" Also set {deact_donors_cnt} donor(s) with no remaining active SOs to Inactive." if deact_donors_cnt else ""
    return {
        "status": "success",
        "deactivated_count": len(targets),
        "deactivated_donors_count": deact_donors_cnt,
        "message": f"Successfully deactivated {len(targets)} delayed Standing Order(s) and archived in donor_item_deactiv_hist.{extra}"
    }


@app.get("/api/settings/so-status-audit/preview")
async def so_status_audit_preview_api(db: AsyncSession = Depends(get_db)):
    inact_res = await db.execute(text("""
        SELECT d.donor_no,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_ename,
               COALESCE(NULLIF(TRIM(d.donor_tel2), ''), NULLIF(TRIM(d.donor_mobile), ''), NULLIF(TRIM(d.donor_tel1), ''), '') AS mobile,
               COUNT(i.so_id) AS active_so_count,
               COALESCE(SUM(i.monthly_pay), 0)::float8 AS active_monthly,
               MIN(s.actual_delay_months) AS min_delay,
               COALESCE(TO_CHAR(MAX(s.last_paid_month), 'YYYY-MM'), '') AS latest_paid,
               ARRAY_AGG(i.so_id ORDER BY i.so_id) AS so_ids
        FROM donor_master d
        JOIN donor_item i ON i.donor_no = d.donor_no AND i.status_no = 1
        JOIN vw_standing_orders_summary s ON s.so_id = i.so_id
        WHERE d.status_no = 2
        GROUP BY d.donor_no, d.donor_ename, d.donor_name, d.donor_tel2, d.donor_mobile, d.donor_tel1
        ORDER BY min_delay ASC, active_monthly DESC
    """))
    inactive_with_active = []
    for r in inact_res.fetchall():
        m = dict(r._mapping)
        m["active_monthly"] = round(float(m["active_monthly"] or 0), 3)
        m["so_ids"] = [int(x) for x in (m["so_ids"] or [])]
        inactive_with_active.append(m)

    act_res = await db.execute(text("""
        SELECT d.donor_no,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_ename,
               COALESCE(NULLIF(TRIM(d.donor_tel2), ''), NULLIF(TRIM(d.donor_mobile), ''), NULLIF(TRIM(d.donor_tel1), ''), '') AS mobile,
               COUNT(i.so_id) AS inactive_so_count,
               COALESCE(SUM(i.monthly_pay), 0)::float8 AS inactive_monthly,
               COALESCE(TO_CHAR(MAX(s.last_paid_month), 'YYYY-MM'), '') AS latest_paid
        FROM donor_master d
        JOIN donor_item i ON i.donor_no = d.donor_no
        JOIN vw_standing_orders_summary s ON s.so_id = i.so_id
        WHERE d.status_no = 1
          AND NOT EXISTS (SELECT 1 FROM donor_item i2 WHERE i2.donor_no = d.donor_no AND i2.status_no = 1)
        GROUP BY d.donor_no, d.donor_ename, d.donor_name, d.donor_tel2, d.donor_mobile, d.donor_tel1
        ORDER BY d.donor_no ASC
    """))
    active_with_no_active_so = []
    for r in act_res.fetchall():
        m = dict(r._mapping)
        m["inactive_monthly"] = round(float(m["inactive_monthly"] or 0), 3)
        active_with_no_active_so.append(m)

    return {
        "inactive_with_active": inactive_with_active,
        "active_with_no_active_so": active_with_no_active_so,
    }


@app.post("/api/settings/so-status-audit/reactivate-donors")
async def so_status_audit_reactivate_donors_api(payload: DonorBulkStatusSchema, db: AsyncSession = Depends(get_db)):
    clean_ids = sorted({int(x) for x in (payload.donor_nos or []) if int(x) > 0})
    if not clean_ids:
        raise HTTPException(status_code=400, detail="Please select at least one donor to reactivate.")
    res = await db.execute(text("""
        UPDATE donor_master
        SET status_no = 1, last_update = CURRENT_TIMESTAMP
        WHERE donor_no = ANY(:ids) AND status_no = 2
    """), {"ids": clean_ids})
    await db.commit()
    cnt = int(res.rowcount or 0)
    return {"status": "success", "updated_count": cnt, "message": f"Reactivated {cnt} donor(s) to Active status."}


@app.post("/api/settings/so-status-audit/deactivate-donors")
async def so_status_audit_deactivate_donors_api(payload: DonorBulkStatusSchema, db: AsyncSession = Depends(get_db)):
    clean_ids = sorted({int(x) for x in (payload.donor_nos or []) if int(x) > 0})
    if not clean_ids:
        raise HTTPException(status_code=400, detail="Please select at least one donor to deactivate.")
    res = await db.execute(text("""
        UPDATE donor_master d
        SET status_no = 2, last_update = CURRENT_TIMESTAMP
        WHERE d.donor_no = ANY(:ids)
          AND d.status_no = 1
          AND NOT EXISTS (SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no AND i.status_no = 1)
    """), {"ids": clean_ids})
    await db.commit()
    cnt = int(res.rowcount or 0)
    return {"status": "success", "updated_count": cnt, "message": f"Set {cnt} donor(s) with no active SOs to Inactive status."}


# =================================================================================
# SELF-SERVICE DONOR CONTACT UPDATE (48h Single-Use Link -> Staging -> Manager Approval)
# =================================================================================

class PublicContactVerifySchema(BaseModel):
    code: str


class PublicContactSubmitSchema(BaseModel):
    code: str
    new_tel1: Optional[str] = ""
    new_tel2: Optional[str] = ""
    new_mobile: Optional[str] = ""
    new_cpr: Optional[str] = ""
    new_address_type: Optional[Any] = None
    new_flat: Optional[Any] = None
    new_building: Optional[str] = ""
    new_road: Optional[str] = ""
    new_block: Optional[Any] = None
    new_p_box: Optional[Any] = None
    donor_notes: Optional[str] = ""


class ContactUpdateRejectSchema(BaseModel):
    review_note: Optional[str] = ""


@app.post("/api/donors/{donor_no}/contact-update-link")
async def generate_contact_update_link_api(donor_no: int, request: Request, db: AsyncSession = Depends(get_db)):
    d_res = await db.execute(text("""
        SELECT donor_no,
               COALESCE(donor_name, '') AS donor_name,
               COALESCE(NULLIF(TRIM(donor_ename), ''), donor_name, '') AS donor_ename,
               COALESCE(donor_cpr, '') AS donor_cpr,
               COALESCE(donor_tel1, '') AS donor_tel1,
               COALESCE(donor_tel2, '') AS donor_tel2,
               COALESCE(donor_mobile, '') AS donor_mobile
        FROM donor_master
        WHERE donor_no = :dno
    """), {"dno": int(donor_no)})
    donor = d_res.first()
    if not donor:
        raise HTTPException(status_code=404, detail="Donor not found")
    d = dict(donor._mapping)

    cpr_digits = re.sub(r"\D", "", d["donor_cpr"] or "")
    if len(cpr_digits) >= 4:
        verify_mode = "cpr"
        pin_code = None
    else:
        verify_mode = "pin"
        pin_code = str(secrets.randbelow(9000) + 1000)

    token = secrets.token_urlsafe(24)
    uname = (request.state.user or {}).get("username") or "AGENT"

    ins_res = await db.execute(text("""
        INSERT INTO donor_contact_update_requests (
            donor_no, token, verify_mode, pin_code, status, expires_at, created_by
        ) VALUES (
            :dno, :tok, :vmode, :pin, 'LINK_SENT', CURRENT_TIMESTAMP + INTERVAL '48 hours', :uby
        )
        RETURNING request_id, TO_CHAR(expires_at, 'YYYY-MM-DD HH24:MI') AS expires_str
    """), {"dno": int(donor_no), "tok": token, "vmode": verify_mode, "pin": pin_code, "uby": uname})
    ins_row = ins_res.first()
    await db.commit()

    proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    link_url = f"{proto}://{host}/update-contact/{token}"

    display_name = d["donor_name"] or d["donor_ename"] or "المتبرع الكريم"
    if verify_mode == "cpr":
        verify_hint = "للتحقق، يرجى إدخال آخر 4 أرقام من الرقم الشخصي (CPR)."
    else:
        verify_hint = f"رمز التحقق الخاص بك هو: {pin_code}"

    ready_message = (
        f"السلام عليكم ورحمة الله وبركاته،\n"
        f"الأخ/الأخت الفاضل/ة {display_name} حفظكم الله،\n"
        f"نشكر لكم دعمكم الكريم لجمعية اكتشف الإسلام بالبحرين، ونأمل التكرم بتحديث بيانات التواصل الخاصة بكم عبر الرابط الآمن التالي (صالح لمدة 48 ساعة):\n"
        f"{link_url}\n\n"
        f"{verify_hint}\n"
        f"جزاكم الله خيراً."
    )

    return {
        "request_id": int(ins_row[0]),
        "donor_no": int(donor_no),
        "donor_name": display_name,
        "phones": [d["donor_tel2"], d["donor_mobile"], d["donor_tel1"]],
        "url": link_url,
        "verify_mode": verify_mode,
        "pin_code": pin_code,
        "expires_at": ins_row[1],
        "ready_message": ready_message,
    }


@app.get("/update-contact/{token}", response_class=HTMLResponse)
async def public_contact_update_page(token: str, request: Request, db: AsyncSession = Depends(get_db)):
    res = await db.execute(text("""
        SELECT r.request_id, r.donor_no, r.verify_mode, r.status,
               (r.expires_at < CURRENT_TIMESTAMP) AS is_expired,
               COALESCE(NULLIF(TRIM(d.f_nm), ''), SPLIT_PART(COALESCE(d.donor_name, d.donor_ename, ''), ' ', 1), 'المتبرع الكريم') AS first_name
        FROM donor_contact_update_requests r
        JOIN donor_master d ON d.donor_no = r.donor_no
        WHERE r.token = :tok
    """), {"tok": token})
    row = res.first()
    if not row:
        state = "invalid"
        verify_mode = "pin"
        greeting_name = ""
    else:
        m = row._mapping
        verify_mode = m["verify_mode"]
        greeting_name = f"الفاضل/ة {m['first_name']}"
        if m["status"] != "LINK_SENT":
            state = "used"
        elif m["is_expired"]:
            state = "expired"
        else:
            state = "active"

    return templates.TemplateResponse("public_contact_update.html", {
        "request": request,
        "token": token,
        "state": state,
        "verify_mode": verify_mode,
        "greeting_name": greeting_name,
    })


async def _validate_public_token_and_code(db: AsyncSession, token: str, code: str) -> dict:
    res = await db.execute(text("""
        SELECT r.request_id, r.donor_no, r.verify_mode, r.pin_code, r.failed_attempts, r.status,
               (r.expires_at < CURRENT_TIMESTAMP) AS is_expired,
               COALESCE(d.donor_cpr, '') AS donor_cpr
        FROM donor_contact_update_requests r
        JOIN donor_master d ON d.donor_no = r.donor_no
        WHERE r.token = :tok
    """), {"tok": token})
    row = res.first()
    if not row:
        raise HTTPException(status_code=404, detail="الرابط غير صالح.")
    m = dict(row._mapping)
    if m["status"] != "LINK_SENT":
        raise HTTPException(status_code=400, detail="تم استخدام هذا الرابط مسبقاً.")
    if m["is_expired"]:
        raise HTTPException(status_code=400, detail="انتهت صلاحية هذا الرابط (48 ساعة).")
    if int(m["failed_attempts"] or 0) >= 5:
        raise HTTPException(status_code=429, detail="تم إيقاف الرابط لتجاوز عدد المحاولات المسموح بها. يرجى طلب رابط جديد.")

    entered = re.sub(r"\D", "", code or "")
    if m["verify_mode"] == "cpr":
        expected = re.sub(r"\D", "", m["donor_cpr"] or "")[-4:]
    else:
        expected = re.sub(r"\D", "", m["pin_code"] or "")

    if not entered or entered != expected:
        await db.execute(text("UPDATE donor_contact_update_requests SET failed_attempts = failed_attempts + 1 WHERE request_id = :rid"), {"rid": m["request_id"]})
        await db.commit()
        raise HTTPException(status_code=400, detail="رمز التحقق غير صحيح. يرجى التأكد والمحاولة مرة أخرى.")

    return m


@app.post("/api/public/contact-update/{token}/verify")
async def public_contact_verify_api(token: str, payload: PublicContactVerifySchema, db: AsyncSession = Depends(get_db)):
    m = await _validate_public_token_and_code(db, token, payload.code)
    cpr_digits = re.sub(r"\D", "", m.get("donor_cpr") or "")
    return {"verified": True, "needs_cpr": len(cpr_digits) < 4}


@app.post("/api/public/contact-update/{token}/submit")
async def public_contact_submit_api(token: str, payload: PublicContactSubmitSchema, request: Request, db: AsyncSession = Depends(get_db)):
    m = await _validate_public_token_and_code(db, token, payload.code)
    client_ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else ""))[:64]

    await db.execute(text("""
        UPDATE donor_contact_update_requests
        SET status           = 'PENDING',
            submitted_at     = CURRENT_TIMESTAMP,
            submitted_ip     = :ip,
            new_tel1         = NULLIF(TRIM(:tel1), ''),
            new_tel2         = NULLIF(TRIM(:tel2), ''),
            new_mobile       = NULLIF(TRIM(:mob), ''),
            new_cpr          = NULLIF(TRIM(:cpr), ''),
            new_address_type = :atype,
            new_flat         = :flat,
            new_building     = NULLIF(TRIM(:bldg), ''),
            new_road         = NULLIF(TRIM(:road), ''),
            new_block        = :blk,
            new_p_box        = :pbox,
            donor_notes      = NULLIF(TRIM(:notes), '')
        WHERE request_id = :rid AND status = 'LINK_SENT'
    """), {
        "rid": m["request_id"],
        "ip": client_ip,
        "tel1": (payload.new_tel1 or "")[:30],
        "tel2": (payload.new_tel2 or "")[:30],
        "mob": (payload.new_mobile or "")[:30],
        "cpr": re.sub(r"\D", "", payload.new_cpr or "")[:9],
        "atype": _to_int_or_none(payload.new_address_type),
        "flat": _to_int_or_none(payload.new_flat),
        "bldg": (payload.new_building or "")[:30],
        "road": (payload.new_road or "")[:30],
        "blk": _to_int_or_none(payload.new_block),
        "pbox": _to_int_or_none(payload.new_p_box),
        "notes": (payload.donor_notes or "")[:300],
    })
    await db.commit()
    return {"status": "success"}


@app.get("/api/settings/contact-updates/list")
async def list_contact_update_requests_api(status_filter: str = "PENDING", db: AsyncSession = Depends(get_db)):
    sf = (status_filter or "PENDING").upper()
    if sf == "ALL":
        where_sql = "r.status IN ('PENDING', 'APPROVED', 'REJECTED')"
    elif sf in ("PENDING", "APPROVED", "REJECTED", "LINK_SENT"):
        where_sql = f"r.status = '{sf}'"
    else:
        where_sql = "r.status = 'PENDING'"

    res = await db.execute(text(f"""
        SELECT r.request_id, r.donor_no, r.verify_mode, r.status, r.created_by,
               TO_CHAR(r.created_at, 'YYYY-MM-DD HH24:MI') AS created_at,
               TO_CHAR(r.submitted_at, 'YYYY-MM-DD HH24:MI') AS submitted_at,
               TO_CHAR(r.reviewed_at, 'YYYY-MM-DD HH24:MI') AS reviewed_at,
               COALESCE(r.reviewed_by, '') AS reviewed_by,
               COALESCE(r.review_note, '') AS review_note,
               COALESCE(r.new_tel1, '') AS new_tel1,
               COALESCE(r.new_tel2, '') AS new_tel2,
               COALESCE(r.new_mobile, '') AS new_mobile,
               COALESCE(r.new_cpr, '') AS new_cpr,
               r.new_address_type, r.new_flat,
               COALESCE(r.new_building, '') AS new_building,
               COALESCE(r.new_road, '') AS new_road,
               r.new_block, r.new_p_box,
               COALESCE(r.donor_notes, '') AS donor_notes,
               COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_ename,
               COALESCE(d.donor_name, '') AS donor_name,
               COALESCE(d.donor_tel1, '') AS old_tel1,
               COALESCE(d.donor_tel2, '') AS old_tel2,
               COALESCE(d.donor_mobile, '') AS old_mobile,
               COALESCE(d.donor_cpr, '') AS old_cpr,
               d.address_type AS old_address_type,
               d.donor_flat AS old_flat,
               COALESCE(d.donor_building, '') AS old_building,
               COALESCE(d.donor_road, '') AS old_road,
               d.donor_block AS old_block,
               d.donor_p_box AS old_p_box
        FROM donor_contact_update_requests r
        JOIN donor_master d ON d.donor_no = r.donor_no
        WHERE {where_sql}
        ORDER BY COALESCE(r.submitted_at, r.created_at) DESC
        LIMIT 200
    """))
    rows = [dict(r._mapping) for r in res.fetchall()]
    cnt_res = await db.execute(text("SELECT COUNT(*) FROM donor_contact_update_requests WHERE status = 'PENDING'"))
    pending_count = int(cnt_res.scalar() or 0)
    return {"pending_count": pending_count, "rows": rows}


@app.post("/api/settings/contact-updates/{request_id}/approve")
async def approve_contact_update_api(request_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    uname = (request.state.user or {}).get("username") or "ADMIN"
    res = await db.execute(text("SELECT * FROM donor_contact_update_requests WHERE request_id = :rid"), {"rid": int(request_id)})
    req = res.first()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found.")
    m = dict(req._mapping)
    if m["status"] != "PENDING":
        raise HTTPException(status_code=400, detail="Only PENDING requests can be approved.")

    updates = []
    params: dict[str, Any] = {"dno": int(m["donor_no"])}
    field_map = [
        ("new_tel1", "donor_tel1"),
        ("new_tel2", "donor_tel2"),
        ("new_mobile", "donor_mobile"),
        ("new_cpr", "donor_cpr"),
        ("new_address_type", "address_type"),
        ("new_flat", "donor_flat"),
        ("new_building", "donor_building"),
        ("new_road", "donor_road"),
        ("new_block", "donor_block"),
        ("new_p_box", "donor_p_box"),
    ]
    for src, dst in field_map:
        val = m.get(src)
        if val is not None and str(val).strip() != "":
            updates.append(f"{dst} = :{dst}")
            params[dst] = val

    if updates:
        updates.append("last_update = CURRENT_TIMESTAMP")
        await db.execute(text(f"UPDATE donor_master SET {', '.join(updates)} WHERE donor_no = :dno"), params)

    await db.execute(text("""
        UPDATE donor_contact_update_requests
        SET status = 'APPROVED', reviewed_by = :uby, reviewed_at = CURRENT_TIMESTAMP
        WHERE request_id = :rid
    """), {"uby": uname, "rid": int(request_id)})
    await db.commit()
    return {"status": "success", "message": f"Approved and updated Donor #{m['donor_no']} contact details."}


@app.post("/api/settings/contact-updates/{request_id}/reject")
async def reject_contact_update_api(request_id: int, payload: ContactUpdateRejectSchema, request: Request, db: AsyncSession = Depends(get_db)):
    uname = (request.state.user or {}).get("username") or "ADMIN"
    res = await db.execute(text("""
        UPDATE donor_contact_update_requests
        SET status = 'REJECTED', reviewed_by = :uby, reviewed_at = CURRENT_TIMESTAMP, review_note = :note
        WHERE request_id = :rid AND status = 'PENDING'
    """), {"uby": uname, "note": (payload.review_note or "")[:250], "rid": int(request_id)})
    if not res.rowcount:
        raise HTTPException(status_code=400, detail="Request not found or not PENDING.")
    await db.commit()
    return {"status": "success", "message": "Contact update request rejected."}


@app.post("/api/settings/risk-config")
async def save_cash_risk_config_api(payload: CashRiskConfigSchema, request: Request, db: AsyncSession = Depends(get_db)):
    total_w = payload.weight_monetary + payload.weight_frequency + payload.weight_recency + payload.weight_followup
    if total_w != 100:
        raise HTTPException(status_code=400, detail=f"The 4 weights must sum to exactly 100 (currently {total_w}).")
    if not (1 <= payload.tier_medium_min < payload.tier_high_min < payload.tier_critical_min <= 100):
        raise HTTPException(status_code=400, detail="Thresholds must satisfy: 1 <= Medium < High < Critical <= 100.")
    if not (1 <= payload.followup_stale_days <= 365):
        raise HTTPException(status_code=400, detail="Follow-up stale days must be between 1 and 365.")

    uname = (request.state.user or {}).get("username") or "ADMIN"
    await db.execute(text("""
        INSERT INTO cash_risk_config (
            config_id, weight_monetary, weight_frequency, weight_recency, weight_followup,
            tier_critical_min, tier_high_min, tier_medium_min, followup_stale_days,
            updated_by, updated_at
        ) VALUES (
            1, :wm, :wf, :wr, :wfu, :tc, :th, :tm, :sd, :uby, CURRENT_TIMESTAMP
        )
        ON CONFLICT (config_id) DO UPDATE SET
            weight_monetary = EXCLUDED.weight_monetary,
            weight_frequency = EXCLUDED.weight_frequency,
            weight_recency = EXCLUDED.weight_recency,
            weight_followup = EXCLUDED.weight_followup,
            tier_critical_min = EXCLUDED.tier_critical_min,
            tier_high_min = EXCLUDED.tier_high_min,
            tier_medium_min = EXCLUDED.tier_medium_min,
            followup_stale_days = EXCLUDED.followup_stale_days,
            updated_by = EXCLUDED.updated_by,
            updated_at = CURRENT_TIMESTAMP
    """), {
        "wm": payload.weight_monetary,
        "wf": payload.weight_frequency,
        "wr": payload.weight_recency,
        "wfu": payload.weight_followup,
        "tc": payload.tier_critical_min,
        "th": payload.tier_high_min,
        "tm": payload.tier_medium_min,
        "sd": payload.followup_stale_days,
        "uby": uname
    })
    await db.commit()
    cfg = await _fetch_cash_risk_config(db)
    return {"status": "success", "message": "Risk scoring rule saved! Applied immediately to Cash Reports & Follow-up.", "config": cfg}


class FollowResultWeightItem(BaseModel):
    result_cd: int
    risk_subscore: int
    risk_multiplier: float = 1.0
    risk_escalates_on_stale: bool = True


class SoRiskConfigSchema(BaseModel):
    weight_monthly: int
    weight_delay: int
    weight_loyalty: int
    weight_followup: int
    tier_critical_min: int
    tier_high_min: int
    tier_medium_min: int
    followup_stale_days: int
    grace_delay_months: int = 2
    inactive_so_multiplier: float = 0.50
    healthy_so_max_discount_pct: int = 30
    follow_result_weights: Optional[list[FollowResultWeightItem]] = None


@app.get("/api/settings/so-risk-config")
async def get_so_risk_config_api(db: AsyncSession = Depends(get_db)):
    return await _fetch_so_risk_config(db)


@app.post("/api/settings/so-risk-config")
async def save_so_risk_config_api(payload: SoRiskConfigSchema, request: Request, db: AsyncSession = Depends(get_db)):
    total_w = payload.weight_monthly + payload.weight_delay + payload.weight_loyalty + payload.weight_followup
    if total_w != 100:
        raise HTTPException(status_code=400, detail=f"The 4 weights must sum to exactly 100 (currently {total_w}).")
    if not (1 <= payload.tier_medium_min < payload.tier_high_min < payload.tier_critical_min <= 100):
        raise HTTPException(status_code=400, detail="Thresholds must satisfy: 1 <= Medium < High < Critical <= 100.")
    if not (1 <= payload.followup_stale_days <= 365):
        raise HTTPException(status_code=400, detail="Follow-up stale days must be between 1 and 365.")
    if not (0 <= payload.grace_delay_months <= 12):
        raise HTTPException(status_code=400, detail="Grace delay months must be between 0 and 12.")
    if not (0.0 <= payload.inactive_so_multiplier <= 1.0):
        raise HTTPException(status_code=400, detail="Inactive SO multiplier must be between 0.00 and 1.00.")
    if not (0 <= payload.healthy_so_max_discount_pct <= 80):
        raise HTTPException(status_code=400, detail="Healthy SO max discount % must be between 0 and 80.")

    uname = (request.state.user or {}).get("username") or "ADMIN"
    await db.execute(text("""
        INSERT INTO so_risk_config (
            config_id, weight_monthly, weight_delay, weight_loyalty, weight_followup,
            tier_critical_min, tier_high_min, tier_medium_min, followup_stale_days,
            grace_delay_months, inactive_so_multiplier, healthy_so_max_discount_pct,
            updated_by, updated_at
        ) VALUES (
            1, :wm, :wd, :wl, :wf, :tc, :th, :tm, :sd, :gd, :im, :hd, :uby, CURRENT_TIMESTAMP
        )
        ON CONFLICT (config_id) DO UPDATE SET
            weight_monthly = EXCLUDED.weight_monthly,
            weight_delay = EXCLUDED.weight_delay,
            weight_loyalty = EXCLUDED.weight_loyalty,
            weight_followup = EXCLUDED.weight_followup,
            tier_critical_min = EXCLUDED.tier_critical_min,
            tier_high_min = EXCLUDED.tier_high_min,
            tier_medium_min = EXCLUDED.tier_medium_min,
            followup_stale_days = EXCLUDED.followup_stale_days,
            grace_delay_months = EXCLUDED.grace_delay_months,
            inactive_so_multiplier = EXCLUDED.inactive_so_multiplier,
            healthy_so_max_discount_pct = EXCLUDED.healthy_so_max_discount_pct,
            updated_by = EXCLUDED.updated_by,
            updated_at = CURRENT_TIMESTAMP
    """), {
        "wm": payload.weight_monthly,
        "wd": payload.weight_delay,
        "wl": payload.weight_loyalty,
        "wf": payload.weight_followup,
        "tc": payload.tier_critical_min,
        "th": payload.tier_high_min,
        "tm": payload.tier_medium_min,
        "sd": payload.followup_stale_days,
        "gd": payload.grace_delay_months,
        "im": round(float(payload.inactive_so_multiplier), 2),
        "hd": payload.healthy_so_max_discount_pct,
        "uby": uname
    })

    if payload.follow_result_weights:
        for fw in payload.follow_result_weights:
            if not (0 <= fw.risk_subscore <= 100):
                raise HTTPException(status_code=400, detail=f"Follow-up subscore for result {fw.result_cd} must be 0..100.")
            if not (0.0 <= fw.risk_multiplier <= 1.5):
                raise HTTPException(status_code=400, detail=f"Follow-up multiplier for result {fw.result_cd} must be 0.00..1.50.")
            await db.execute(text("""
                UPDATE lkp_follow_results
                SET risk_subscore = :sub,
                    risk_multiplier = :mult,
                    risk_escalates_on_stale = :esc
                WHERE result_cd = :rcd
            """), {
                "sub": fw.risk_subscore,
                "mult": round(float(fw.risk_multiplier), 2),
                "esc": bool(fw.risk_escalates_on_stale),
                "rcd": int(fw.result_cd),
            })

    await db.commit()
    cfg = await _fetch_so_risk_config(db)
    return {"status": "success", "message": "Standing Orders Risk Rule V2 saved! Applied immediately to SO Follow-up & Delayed Queue.", "config": cfg}


class SoDonorSetupSchema(BaseModel):
    not_paid_month: Optional[date] = None
    not_paid_month2: Optional[date] = None
    so_min_amt: float
    accepted_delayed_months: int
    grace_period_months: int
    auto_generate_monthly_so: bool = False

    @field_validator("not_paid_month", "not_paid_month2", mode="before")
    @classmethod
    def clean_opt_dates(cls, v: Any):
        if v == "" or v is None:
            return None
        return v


@app.get("/api/settings/so-setup")
async def get_so_donor_setup_api(db: AsyncSession = Depends(get_db)):
    res = await db.execute(text("""
        SELECT setup_id, not_paid_month, not_paid_month2, so_min_amt,
               accepted_delayed_months, grace_period_months,
               COALESCE(auto_generate_monthly_so, FALSE) AS auto_generate_monthly_so,
               COALESCE(TO_CHAR(updated_at, 'YYYY-MM-DD HH24:MI'), '') AS updated_at
        FROM sys_donor_setup
        WHERE setup_id = 1
    """))
    row = res.first()
    if not row:
        return {
            "setup_id": 1, "not_paid_month": "", "not_paid_month2": "",
            "so_min_amt": 10.0, "accepted_delayed_months": 6, "grace_period_months": 2,
            "auto_generate_monthly_so": False, "updated_at": ""
        }
    m = row._mapping
    return {
        "setup_id": 1,
        "not_paid_month": m["not_paid_month"].isoformat() if m["not_paid_month"] else "",
        "not_paid_month2": m["not_paid_month2"].isoformat() if m["not_paid_month2"] else "",
        "so_min_amt": round(float(m["so_min_amt"] or 0), 3),
        "accepted_delayed_months": int(m["accepted_delayed_months"] or 6),
        "grace_period_months": int(m["grace_period_months"] or 2),
        "auto_generate_monthly_so": bool(m["auto_generate_monthly_so"]),
        "updated_at": m["updated_at"],
    }


@app.post("/api/settings/so-setup")
async def save_so_donor_setup_api(payload: SoDonorSetupSchema, db: AsyncSession = Depends(get_db)):
    if payload.so_min_amt < 0:
        raise HTTPException(status_code=400, detail="SO Minimum Amount cannot be negative.")
    if not (0 <= payload.accepted_delayed_months <= 120):
        raise HTTPException(status_code=400, detail="Accepted Delayed Months must be between 0 and 120.")
    if not (0 <= payload.grace_period_months <= 60):
        raise HTTPException(status_code=400, detail="Grace Period Months must be between 0 and 60.")

    await db.execute(text("""
        INSERT INTO sys_donor_setup (
            setup_id, not_paid_month, not_paid_month2, so_min_amt,
            accepted_delayed_months, grace_period_months, auto_generate_monthly_so, updated_at
        ) VALUES (
            1, :m1, :m2, :min_amt, :acc_del, :grace, :auto_gen, CURRENT_TIMESTAMP
        )
        ON CONFLICT (setup_id) DO UPDATE SET
            not_paid_month = EXCLUDED.not_paid_month,
            not_paid_month2 = EXCLUDED.not_paid_month2,
            so_min_amt = EXCLUDED.so_min_amt,
            accepted_delayed_months = EXCLUDED.accepted_delayed_months,
            grace_period_months = EXCLUDED.grace_period_months,
            auto_generate_monthly_so = EXCLUDED.auto_generate_monthly_so,
            updated_at = CURRENT_TIMESTAMP
    """), {
        "m1": payload.not_paid_month,
        "m2": payload.not_paid_month2,
        "min_amt": payload.so_min_amt,
        "acc_del": payload.accepted_delayed_months,
        "grace": payload.grace_period_months,
        "auto_gen": bool(payload.auto_generate_monthly_so),
    })
    await db.commit()
    cfg = await get_so_donor_setup_api(db)
    return {"status": "success", "message": "SO Operational Setup saved successfully! / تم حفظ إعدادات تشغيل الاستقطاعات بنجاح.", "setup": cfg}


# =================================================================================
# INTERNAL MESSAGING, ACTION DIRECTIVES & SMART NOTIFICATIONS (/messages)
# =================================================================================

class MessageSendSchema(BaseModel):
    msg_type: str = "message"              # 'message' | 'directive'
    category: str = "general"              # 'delay_followup' | 'thank_you' | 'check_in' | 'data_update' | 'general'
    priority: str = "normal"               # 'normal' | 'high' | 'urgent'
    subject: str
    body: str
    recipient_user_ids: list[int]
    entity_type: Optional[str] = None      # 'so' | 'cash' | None
    entity_id: Optional[int] = None
    due_date: Optional[date] = None

    @field_validator("due_date", mode="before")
    @classmethod
    def clean_due_date(cls, v: Any):
        if v == "" or v is None:
            return None
        return v

    @field_validator("entity_type", mode="before")
    @classmethod
    def clean_entity_type(cls, v: Any):
        if v == "" or v is None:
            return None
        return str(v).strip().lower()

    @field_validator("entity_id", mode="before")
    @classmethod
    def clean_entity_id(cls, v: Any):
        if v == "" or v is None:
            return None
        return int(v)


class MessageReplySchema(BaseModel):
    body: str


class DirectiveStatusSchema(BaseModel):
    status: str                            # 'new' | 'in_progress' | 'done' | 'cancelled'
    note: Optional[str] = ""


async def _get_current_db_user(request: Request, db: AsyncSession) -> dict:
    sess = request.state.user or {}
    uid = sess.get("user_id")
    uname = (sess.get("username") or "").strip()
    if uid:
        res = await db.execute(text(
            "SELECT user_id, username, full_name_en, full_name_ar FROM sys_users WHERE user_id = :uid"
        ), {"uid": int(uid)})
        row = res.first()
        if row:
            return dict(row._mapping)
    if uname:
        res = await db.execute(text(
            "SELECT user_id, username, full_name_en, full_name_ar FROM sys_users WHERE UPPER(username) = UPPER(:u) LIMIT 1"
        ), {"u": uname})
        row = res.first()
        if row:
            return dict(row._mapping)
    raise HTTPException(status_code=401, detail="Authenticated user not found.")


async def _build_entity_snapshot(db: AsyncSession, entity_type: Optional[str], entity_id: Optional[int]) -> tuple[Optional[str], Optional[dict]]:
    if not entity_type or not entity_id:
        return None, None
    et = entity_type.strip().lower()
    eid = int(entity_id)

    if et == "so":
        res = await db.execute(text("""
            WITH so_agg AS (
                SELECT donor_no,
                       COUNT(*) FILTER (WHERE status_no = 1) AS active_so_count,
                       COUNT(*) AS total_so_count,
                       COALESCE(SUM(monthly_pay) FILTER (WHERE status_no = 1), 0) AS active_monthly_total,
                       STRING_AGG(DISTINCT COALESCE(NULLIF(TRIM(b.bank_e_desc), ''), b.bank_desc, ''), ', ')
                           FILTER (WHERE di.status_no = 1) AS active_banks
                FROM donor_item di
                LEFT JOIN lkp_banks b ON b.bank_cd = di.bank2_cd
                WHERE di.donor_no = :eid
                GROUP BY donor_no
            ),
            tx_agg AS (
                SELECT donor_no,
                       MAX(month_year) FILTER (WHERE status_no = 1) AS last_paid_month,
                       COUNT(*) FILTER (WHERE status_no = 1) AS paid_count,
                       COALESCE(SUM(paid_sum) FILTER (WHERE status_no = 1), 0) AS total_paid
                FROM money_trans
                WHERE donor_no = :eid
                GROUP BY donor_no
            ),
            fu_last AS (
                SELECT f.donor_no, f.call_date, f.call_by, f.call_result_notes, f.next_followup_date,
                       COALESCE(r.result_enm, r.result_nm, '') AS result_label,
                       COALESCE(dr.reason_enm, dr.reason_nm, '') AS reason_label
                FROM donor_followup f
                LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
                LEFT JOIN lkp_delay_reasons dr ON dr.reason_cd = f.delay_reason_cd
                WHERE f.donor_no = :eid
                ORDER BY f.call_date DESC, f.trans_id DESC
                LIMIT 1
            )
            SELECT d.donor_no,
                   COALESCE(d.donor_name, '') AS donor_name,
                   COALESCE(d.donor_ename, '') AS donor_ename,
                   COALESCE(NULLIF(TRIM(d.donor_mobile), ''), NULLIF(TRIM(d.donor_tel1), ''), '') AS mobile,
                   d.status_no,
                   COALESCE(s.active_so_count, 0) AS active_so_count,
                   COALESCE(s.total_so_count, 0) AS total_so_count,
                   COALESCE(s.active_monthly_total, 0) AS active_monthly_total,
                   COALESCE(s.active_banks, COALESCE(NULLIF(TRIM(mb.bank_e_desc), ''), mb.bank_desc, '')) AS bank_name,
                   t.last_paid_month,
                   COALESCE(t.paid_count, 0) AS paid_count,
                   COALESCE(t.total_paid, 0) AS total_paid,
                   fl.call_date AS last_fu_date,
                   fl.call_by AS last_fu_by,
                   fl.result_label AS last_fu_result,
                   fl.reason_label AS last_fu_reason,
                   fl.call_result_notes AS last_fu_notes,
                   fl.next_followup_date AS next_fu_date
            FROM donor_master d
            LEFT JOIN lkp_banks mb ON mb.bank_cd = d.bank2_cd
            LEFT JOIN so_agg s ON s.donor_no = d.donor_no
            LEFT JOIN tx_agg t ON t.donor_no = d.donor_no
            LEFT JOIN fu_last fl ON fl.donor_no = d.donor_no
            WHERE d.donor_no = :eid
        """), {"eid": eid})
        row = res.first()
        if not row:
            raise HTTPException(status_code=404, detail=f"Standing Order Donor #{eid} not found.")
        m = row._mapping
        today = date.today()
        last_paid = m["last_paid_month"]
        delay_months = None
        if last_paid:
            delay_months = max(0, (today.year - last_paid.year) * 12 + (today.month - last_paid.month))
        display_name = (m["donor_ename"] or m["donor_name"] or f"Donor #{eid}").strip()
        label = f"SO #{eid} — {display_name}"
        snap = {
            "entity_type": "so",
            "entity_id": eid,
            "captured_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "donor_name": m["donor_name"],
            "donor_ename": m["donor_ename"],
            "display_name": display_name,
            "mobile": m["mobile"],
            "status_label": "Active" if m["status_no"] == 1 else "Inactive",
            "bank_name": m["bank_name"] or "—",
            "active_so_count": int(m["active_so_count"] or 0),
            "monthly_total": round(float(m["active_monthly_total"] or 0), 3),
            "last_paid_month": last_paid.strftime("%Y-%m") if last_paid else None,
            "delay_months": delay_months,
            "paid_count": int(m["paid_count"] or 0),
            "total_paid": round(float(m["total_paid"] or 0), 3),
            "last_followup_date": m["last_fu_date"].isoformat() if m["last_fu_date"] else None,
            "last_followup_by": m["last_fu_by"] or None,
            "last_followup_result": m["last_fu_result"] or None,
            "last_followup_reason": m["last_fu_reason"] or None,
            "last_followup_notes": m["last_fu_notes"] or None,
            "next_followup_date": m["next_fu_date"].isoformat() if m["next_fu_date"] else None,
            "open_url": f"/?donor_no={eid}",
            "followup_url": "/followup",
        }
        return label, snap

    if et == "cash":
        res = await db.execute(text("""
            WITH v_agg AS (
                SELECT donor_code,
                       COUNT(*) AS receipt_count,
                       COALESCE(SUM(trans_val), 0) AS total_donated,
                       MAX(trans_date) AS last_receipt_date
                FROM vouch_mstr
                WHERE donor_code = :eid AND receipt_status = 1
                GROUP BY donor_code
            ),
            fu_last AS (
                SELECT f.donor_cd, f.call_date, f.call_by, f.call_result_notes, f.next_followup_date,
                       COALESCE(r.result_enm, r.result_nm, '') AS result_label,
                       COALESCE(dr.reason_enm, dr.reason_nm, '') AS reason_label
                FROM cash_donor_followup f
                LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
                LEFT JOIN lkp_delay_reasons dr ON dr.reason_cd = f.delay_reason_cd
                WHERE f.donor_cd = :eid
                ORDER BY f.call_date DESC, f.call_time DESC, f.followup_id DESC
                LIMIT 1
            )
            SELECT cd.donor_cd,
                   COALESCE(cd.donor_name, '') AS donor_name,
                   COALESCE(cd.donor_ename, '') AS donor_ename,
                   COALESCE(NULLIF(TRIM(cd.mobile), ''), NULLIF(TRIM(cd.tel_home), ''), NULLIF(TRIM(cd.tel_office), ''), '') AS mobile,
                   cd.donor_status,
                   cd.donor_importancy_lvl,
                   COALESCE(v.receipt_count, 0) AS receipt_count,
                   COALESCE(v.total_donated, 0) AS total_donated,
                   v.last_receipt_date,
                   fl.call_date AS last_fu_date,
                   fl.call_by AS last_fu_by,
                   fl.result_label AS last_fu_result,
                   fl.reason_label AS last_fu_reason,
                   fl.call_result_notes AS last_fu_notes,
                   fl.next_followup_date AS next_fu_date
            FROM cash_donors cd
            LEFT JOIN v_agg v ON v.donor_code = cd.donor_cd
            LEFT JOIN fu_last fl ON fl.donor_cd = cd.donor_cd
            WHERE cd.donor_cd = :eid
        """), {"eid": eid})
        row = res.first()
        if not row:
            raise HTTPException(status_code=404, detail=f"Cash Donor #{eid} not found.")
        m = row._mapping
        today = date.today()
        last_dt = m["last_receipt_date"]
        days_since = (today - last_dt).days if last_dt else None
        rc = int(m["receipt_count"] or 0)
        tot = float(m["total_donated"] or 0)
        imp_map = {1: "Normal", 2: "Important", 3: "VIP"}
        display_name = (m["donor_ename"] or m["donor_name"] or f"Cash Donor #{eid}").strip()
        label = f"Cash #{eid} — {display_name}"
        snap = {
            "entity_type": "cash",
            "entity_id": eid,
            "captured_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "donor_name": m["donor_name"],
            "donor_ename": m["donor_ename"],
            "display_name": display_name,
            "mobile": m["mobile"],
            "status_label": "Active" if m["donor_status"] == 1 else "Inactive",
            "importance_label": imp_map.get(int(m["donor_importancy_lvl"] or 1), "Normal"),
            "receipt_count": rc,
            "total_donated": round(tot, 3),
            "avg_receipt": round(tot / rc, 3) if rc > 0 else 0.0,
            "last_receipt_date": last_dt.isoformat() if last_dt else None,
            "days_since_last": days_since,
            "last_followup_date": m["last_fu_date"].isoformat() if m["last_fu_date"] else None,
            "last_followup_by": m["last_fu_by"] or None,
            "last_followup_result": m["last_fu_result"] or None,
            "last_followup_reason": m["last_fu_reason"] or None,
            "last_followup_notes": m["last_fu_notes"] or None,
            "next_followup_date": m["next_fu_date"].isoformat() if m["next_fu_date"] else None,
            "open_url": f"/cash-donors?donor_cd={eid}",
            "followup_url": "/cash-followup",
        }
        return label, snap

    raise HTTPException(status_code=400, detail="Invalid entity_type. Use 'so' or 'cash'.")


@app.get("/messages", response_class=HTMLResponse)
async def internal_messages_page(request: Request):
    return templates.TemplateResponse("messages.html", {"request": request})


@app.get("/api/messages/users")
async def messages_users_list(request: Request, db: AsyncSession = Depends(get_db)):
    cur_user = await _get_current_db_user(request, db)
    res = await db.execute(text("""
        SELECT u.user_id, u.username,
               COALESCE(u.full_name_en, u.username) AS full_name_en,
               COALESCE(u.full_name_ar, u.username) AS full_name_ar,
               COALESCE(r.role_code, '') AS role_code,
               COALESCE(r.role_name_en, '') AS role_name_en,
               EXISTS (
                   SELECT 1 FROM sys_user_permissions p
                   WHERE p.user_id = u.user_id
                     AND p.page_key IN ('donors', 'followup', 'so_delayed', 'so_dashboard', 'reports')
                     AND p.access_level <> 'none'
               ) AS has_so_access,
               EXISTS (
                   SELECT 1 FROM sys_user_permissions p
                   WHERE p.user_id = u.user_id
                     AND p.page_key IN ('cash_donors', 'cash_followup', 'cash_reports', 'cash_dashboard', 'voucher_receipt')
                     AND p.access_level <> 'none'
               ) AS has_cash_access
        FROM sys_users u
        LEFT JOIN sys_roles r ON r.role_id = u.role_id
        WHERE u.is_active = TRUE
        ORDER BY CASE WHEN UPPER(u.username) = 'DIRECTOR' THEN 0
                      WHEN UPPER(u.username) = 'ADMIN' THEN 1
                      ELSE 2 END, u.username
    """))
    users = []
    for r in res.fetchall():
        d = dict(r._mapping)
        d["is_self"] = (d["user_id"] == cur_user["user_id"])
        users.append(d)
    return {"current_user": cur_user, "users": users}


@app.get("/api/messages/donor-lookup")
async def messages_donor_lookup(entity_type: str = "so", q: str = "", db: AsyncSession = Depends(get_db)):
    et = (entity_type or "so").strip().lower()
    term = (q or "").strip()
    if len(term) < 1:
        return {"items": []}
    like = f"%{term}%"
    is_num = term.isdigit()
    num_val = int(term) if is_num else -1

    if et == "so":
        res = await db.execute(text("""
            SELECT d.donor_no AS id,
                   COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS name_en,
                   COALESCE(d.donor_name, '') AS name_ar,
                   COALESCE(NULLIF(TRIM(d.donor_mobile), ''), d.donor_tel1, '') AS mobile,
                   d.status_no
            FROM donor_master d
            WHERE (:is_num AND d.donor_no = :num_val)
               OR d.donor_ename ILIKE :like
               OR d.donor_name ILIKE :like
               OR d.donor_mobile ILIKE :like
            ORDER BY CASE WHEN (:is_num AND d.donor_no = :num_val) THEN 0 ELSE 1 END, d.donor_no DESC
            LIMIT 15
        """), {"is_num": is_num, "num_val": num_val, "like": like})
    else:
        res = await db.execute(text("""
            SELECT c.donor_cd AS id,
                   COALESCE(NULLIF(TRIM(c.donor_ename), ''), c.donor_name, '') AS name_en,
                   COALESCE(c.donor_name, '') AS name_ar,
                   COALESCE(NULLIF(TRIM(c.mobile), ''), c.tel_home, '') AS mobile,
                   c.donor_status AS status_no
            FROM cash_donors c
            WHERE (:is_num AND c.donor_cd = :num_val)
               OR c.donor_ename ILIKE :like
               OR c.donor_name ILIKE :like
               OR c.mobile ILIKE :like
            ORDER BY CASE WHEN (:is_num AND c.donor_cd = :num_val) THEN 0 ELSE 1 END, c.donor_cd DESC
            LIMIT 15
        """), {"is_num": is_num, "num_val": num_val, "like": like})

    items = [dict(r._mapping) for r in res.fetchall()]
    return {"items": items}


@app.get("/api/messages/donor-snapshot")
async def messages_donor_snapshot(entity_type: str, entity_id: int, db: AsyncSession = Depends(get_db)):
    label, snap = await _build_entity_snapshot(db, entity_type, entity_id)
    return {"entity_label": label, "snapshot": snap}


@app.get("/api/messages/list")
async def messages_list_api(
    request: Request,
    folder: str = "inbox",
    status: str = "",
    unread_only: int = 0,
    q: str = "",
    page: int = 1,
    page_size: int = 25,
    db: AsyncSession = Depends(get_db),
):
    cur = await _get_current_db_user(request, db)
    uid = cur["user_id"]
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    offset = (page - 1) * page_size
    folder = (folder or "inbox").strip().lower()

    where_clauses = []
    params: dict[str, Any] = {"uid": uid, "lim": page_size, "off": offset}

    if folder == "inbox":
        where_clauses.append("EXISTS (SELECT 1 FROM sys_message_recipients r WHERE r.message_id = m.message_id AND r.recipient_user_id = :uid AND r.is_archived = FALSE)")
    elif folder == "tasks":
        where_clauses.append("m.msg_type = 'directive' AND EXISTS (SELECT 1 FROM sys_message_recipients r WHERE r.message_id = m.message_id AND r.recipient_user_id = :uid)")
    elif folder == "assigned":
        where_clauses.append("m.msg_type = 'directive' AND m.sender_user_id = :uid")
    elif folder == "sent":
        where_clauses.append("m.sender_user_id = :uid")
    else:  # 'all'
        where_clauses.append("(m.sender_user_id = :uid OR EXISTS (SELECT 1 FROM sys_message_recipients r WHERE r.message_id = m.message_id AND r.recipient_user_id = :uid))")

    if status and status.strip().lower() in ("open", "new", "in_progress", "done", "cancelled"):
        where_clauses.append("m.status = :st")
        params["st"] = status.strip().lower()

    if unread_only:
        where_clauses.append("""(
            EXISTS (SELECT 1 FROM sys_message_recipients r WHERE r.message_id = m.message_id AND r.recipient_user_id = :uid AND r.is_read = FALSE)
            OR (m.sender_user_id = :uid AND m.sender_unread = TRUE)
        )""")

    if q and q.strip():
        where_clauses.append("(m.subject ILIKE :q OR m.body ILIKE :q OR COALESCE(m.entity_label, '') ILIKE :q OR m.sender_username ILIKE :q)")
        params["q"] = f"%{q.strip()}%"

    where_sql = " AND ".join(where_clauses)

    cnt_res = await db.execute(text(f"SELECT COUNT(*) FROM sys_messages m WHERE {where_sql}"), params)
    total = int(cnt_res.scalar() or 0)

    rows_res = await db.execute(text(f"""
        SELECT m.message_id, m.msg_type, m.category, m.priority, m.subject,
               LEFT(m.body, 160) AS snippet,
               m.sender_user_id, m.sender_username,
               COALESCE(su.full_name_en, m.sender_username) AS sender_name_en,
               m.entity_type, m.entity_id, m.entity_label,
               m.status, m.due_date, m.completed_by, m.completed_at,
               m.created_at, m.updated_at,
               COALESCE(
                   (SELECT NOT r.is_read FROM sys_message_recipients r WHERE r.message_id = m.message_id AND r.recipient_user_id = :uid),
                   FALSE
               ) OR (m.sender_user_id = :uid AND m.sender_unread = TRUE) AS is_unread,
               (SELECT COUNT(*) FROM sys_message_replies rp WHERE rp.message_id = m.message_id AND rp.is_system_event = FALSE) AS reply_count,
               (SELECT STRING_AGG(r.recipient_username, ', ' ORDER BY r.recipient_username) FROM sys_message_recipients r WHERE r.message_id = m.message_id) AS recipients_summary
        FROM sys_messages m
        LEFT JOIN sys_users su ON su.user_id = m.sender_user_id
        WHERE {where_sql}
        ORDER BY m.updated_at DESC, m.message_id DESC
        LIMIT :lim OFFSET :off
    """), params)

    items = []
    for r in rows_res.fetchall():
        d = dict(r._mapping)
        d["due_date"] = d["due_date"].isoformat() if d["due_date"] else None
        d["completed_at"] = d["completed_at"].isoformat() if d["completed_at"] else None
        d["created_at"] = d["created_at"].isoformat() if d["created_at"] else None
        d["updated_at"] = d["updated_at"].isoformat() if d["updated_at"] else None
        items.append(d)

    # Folder badge counts for current user
    counts_res = await db.execute(text("""
        SELECT
            (SELECT COUNT(*) FROM sys_message_recipients r WHERE r.recipient_user_id = :uid AND r.is_read = FALSE AND r.is_archived = FALSE) AS inbox_unread,
            (SELECT COUNT(*) FROM sys_messages m JOIN sys_message_recipients r ON r.message_id = m.message_id
             WHERE r.recipient_user_id = :uid AND m.msg_type = 'directive' AND m.status IN ('new', 'in_progress')) AS open_tasks,
            (SELECT COUNT(*) FROM sys_messages m
             WHERE m.sender_user_id = :uid AND m.msg_type = 'directive' AND m.status IN ('new', 'in_progress')) AS assigned_open,
            (SELECT COUNT(*) FROM sys_messages m WHERE m.sender_user_id = :uid AND m.sender_unread = TRUE) AS sent_unread
    """), {"uid": uid})
    counts = dict(counts_res.first()._mapping)

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "counts": counts,
    }


@app.get("/api/messages/{message_id}")
async def messages_detail_api(message_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    cur = await _get_current_db_user(request, db)
    uid = cur["user_id"]

    msg_res = await db.execute(text("""
        SELECT m.*,
               COALESCE(su.full_name_en, m.sender_username) AS sender_name_en,
               COALESCE(su.full_name_ar, m.sender_username) AS sender_name_ar
        FROM sys_messages m
        LEFT JOIN sys_users su ON su.user_id = m.sender_user_id
        WHERE m.message_id = :mid
    """), {"mid": message_id})
    msg_row = msg_res.first()
    if not msg_row:
        raise HTTPException(status_code=404, detail="Message not found.")
    msg = dict(msg_row._mapping)

    rec_res = await db.execute(text("""
        SELECT r.recipient_user_id, r.recipient_username, r.is_read, r.read_at,
               COALESCE(u.full_name_en, r.recipient_username) AS full_name_en,
               COALESCE(u.full_name_ar, r.recipient_username) AS full_name_ar
        FROM sys_message_recipients r
        LEFT JOIN sys_users u ON u.user_id = r.recipient_user_id
        WHERE r.message_id = :mid
        ORDER BY r.recipient_username
    """), {"mid": message_id})
    recipients = [dict(r._mapping) for r in rec_res.fetchall()]

    is_participant = (msg["sender_user_id"] == uid) or any(r["recipient_user_id"] == uid for r in recipients)
    if not is_participant:
        raise HTTPException(status_code=403, detail="You are not a participant in this message thread.")

    # Auto-mark as read for current user
    changed = False
    if any(r["recipient_user_id"] == uid and not r["is_read"] for r in recipients):
        await db.execute(text("""
            UPDATE sys_message_recipients
            SET is_read = TRUE, read_at = CURRENT_TIMESTAMP
            WHERE message_id = :mid AND recipient_user_id = :uid
        """), {"mid": message_id, "uid": uid})
        changed = True
    if msg["sender_user_id"] == uid and msg.get("sender_unread"):
        await db.execute(text("""
            UPDATE sys_messages SET sender_unread = FALSE WHERE message_id = :mid
        """), {"mid": message_id})
        changed = True
    if changed:
        await db.commit()

    rep_res = await db.execute(text("""
        SELECT rp.reply_id, rp.sender_user_id, rp.sender_username, rp.body, rp.is_system_event, rp.created_at,
               COALESCE(u.full_name_en, rp.sender_username) AS sender_name_en
        FROM sys_message_replies rp
        LEFT JOIN sys_users u ON u.user_id = rp.sender_user_id
        WHERE rp.message_id = :mid
        ORDER BY rp.created_at ASC, rp.reply_id ASC
    """), {"mid": message_id})
    replies = []
    for r in rep_res.fetchall():
        rd = dict(r._mapping)
        rd["created_at"] = rd["created_at"].isoformat() if rd["created_at"] else None
        replies.append(rd)

    for r in recipients:
        r["read_at"] = r["read_at"].isoformat() if r["read_at"] else None

    msg["due_date"] = msg["due_date"].isoformat() if msg["due_date"] else None
    msg["completed_at"] = msg["completed_at"].isoformat() if msg["completed_at"] else None
    msg["created_at"] = msg["created_at"].isoformat() if msg["created_at"] else None
    msg["updated_at"] = msg["updated_at"].isoformat() if msg["updated_at"] else None

    return {
        "message": msg,
        "recipients": recipients,
        "replies": replies,
        "current_user_id": uid,
        "is_sender": msg["sender_user_id"] == uid,
        "is_recipient": any(r["recipient_user_id"] == uid for r in recipients),
    }


@app.post("/api/messages/send")
async def messages_send_api(payload: MessageSendSchema, request: Request, db: AsyncSession = Depends(get_db)):
    cur = await _get_current_db_user(request, db)
    subj = (payload.subject or "").strip()
    body = (payload.body or "").strip()
    if not subj:
        raise HTTPException(status_code=400, detail="Subject is required.")
    if not body:
        raise HTTPException(status_code=400, detail="Message body is required.")
    rec_ids = list(dict.fromkeys([int(x) for x in (payload.recipient_user_ids or []) if x]))
    if not rec_ids:
        raise HTTPException(status_code=400, detail="Please select at least one recipient.")

    msg_type = payload.msg_type.strip().lower()
    if msg_type not in ("message", "directive"):
        msg_type = "message"
    priority = payload.priority.strip().lower()
    if priority not in ("normal", "high", "urgent"):
        priority = "normal"
    category = (payload.category or "general").strip().lower()
    init_status = "new" if msg_type == "directive" else "open"

    # Fetch valid recipients
    u_res = await db.execute(text(
        "SELECT user_id, username FROM sys_users WHERE user_id = ANY(:ids) AND is_active = TRUE"
    ), {"ids": rec_ids})
    valid_recs = [dict(r._mapping) for r in u_res.fetchall()]
    if not valid_recs:
        raise HTTPException(status_code=400, detail="No active recipients found.")

    entity_label, snapshot = await _build_entity_snapshot(db, payload.entity_type, payload.entity_id)

    ins = await db.execute(text("""
        INSERT INTO sys_messages (
            msg_type, category, priority, subject, body,
            sender_user_id, sender_username, sender_unread,
            entity_type, entity_id, entity_label, entity_snapshot,
            status, due_date
        ) VALUES (
            :mtype, :cat, :prio, :subj, :body,
            :suid, :suname, FALSE,
            :etype, :eid, :elabel, CAST(:esnap AS jsonb),
            :status, :ddate
        )
        RETURNING message_id
    """), {
        "mtype": msg_type,
        "cat": category,
        "prio": priority,
        "subj": subj[:200],
        "body": body,
        "suid": cur["user_id"],
        "suname": cur["username"],
        "etype": payload.entity_type if snapshot else None,
        "eid": payload.entity_id if snapshot else None,
        "elabel": entity_label,
        "esnap": json.dumps(snapshot) if snapshot else None,
        "status": init_status,
        "ddate": payload.due_date,
    })
    message_id = int(ins.scalar())

    for rec in valid_recs:
        await db.execute(text("""
            INSERT INTO sys_message_recipients (message_id, recipient_user_id, recipient_username, is_read)
            VALUES (:mid, :ruid, :runame, :is_read)
            ON CONFLICT (message_id, recipient_user_id) DO NOTHING
        """), {
            "mid": message_id,
            "ruid": rec["user_id"],
            "runame": rec["username"],
            "is_read": (rec["user_id"] == cur["user_id"]),
        })

    await db.commit()
    return {"status": "success", "message_id": message_id, "entity_label": entity_label}


@app.post("/api/messages/{message_id}/reply")
async def messages_reply_api(message_id: int, payload: MessageReplySchema, request: Request, db: AsyncSession = Depends(get_db)):
    cur = await _get_current_db_user(request, db)
    uid = cur["user_id"]
    body = (payload.body or "").strip()
    if not body:
        raise HTTPException(status_code=400, detail="Reply text cannot be empty.")

    m_res = await db.execute(text("SELECT sender_user_id FROM sys_messages WHERE message_id = :mid"), {"mid": message_id})
    m_row = m_res.first()
    if not m_row:
        raise HTTPException(status_code=404, detail="Message not found.")
    sender_uid = m_row._mapping["sender_user_id"]

    r_check = await db.execute(text(
        "SELECT 1 FROM sys_message_recipients WHERE message_id = :mid AND recipient_user_id = :uid"
    ), {"mid": message_id, "uid": uid})
    if sender_uid != uid and not r_check.first():
        raise HTTPException(status_code=403, detail="You are not a participant in this thread.")

    await db.execute(text("""
        INSERT INTO sys_message_replies (message_id, sender_user_id, sender_username, body, is_system_event)
        VALUES (:mid, :uid, :uname, :body, FALSE)
    """), {"mid": message_id, "uid": uid, "uname": cur["username"], "body": body})

    # Notify all other participants
    await db.execute(text("""
        UPDATE sys_message_recipients
        SET is_read = FALSE
        WHERE message_id = :mid AND recipient_user_id <> :uid
    """), {"mid": message_id, "uid": uid})

    await db.execute(text("""
        UPDATE sys_messages
        SET updated_at = CURRENT_TIMESTAMP,
            sender_unread = CASE WHEN sender_user_id <> :uid THEN TRUE ELSE FALSE END
        WHERE message_id = :mid
    """), {"mid": message_id, "uid": uid})

    await db.commit()
    return {"status": "success"}


@app.post("/api/messages/{message_id}/status")
async def messages_update_status_api(message_id: int, payload: DirectiveStatusSchema, request: Request, db: AsyncSession = Depends(get_db)):
    cur = await _get_current_db_user(request, db)
    uid = cur["user_id"]
    new_st = (payload.status or "").strip().lower()
    if new_st not in ("new", "in_progress", "done", "cancelled"):
        raise HTTPException(status_code=400, detail="Invalid directive status.")

    m_res = await db.execute(text("SELECT sender_user_id, msg_type FROM sys_messages WHERE message_id = :mid"), {"mid": message_id})
    m_row = m_res.first()
    if not m_row:
        raise HTTPException(status_code=404, detail="Message not found.")
    sender_uid = m_row._mapping["sender_user_id"]

    r_check = await db.execute(text(
        "SELECT 1 FROM sys_message_recipients WHERE message_id = :mid AND recipient_user_id = :uid"
    ), {"mid": message_id, "uid": uid})
    if sender_uid != uid and not r_check.first():
        raise HTTPException(status_code=403, detail="Not authorized to update this directive.")

    note = (payload.note or "").strip()[:500]
    status_labels = {"new": "New / Reopened", "in_progress": "In Progress", "done": "Completed ✅", "cancelled": "Cancelled"}
    ev_text = f"Status changed to [{status_labels.get(new_st, new_st)}]" + (f" — {note}" if note else "")

    await db.execute(text("""
        UPDATE sys_messages
        SET status = :st,
            completed_by = CASE WHEN :is_done THEN :uname ELSE completed_by END,
            completed_at = CASE WHEN :is_done THEN CURRENT_TIMESTAMP ELSE completed_at END,
            completion_note = CASE WHEN :has_note THEN :note ELSE completion_note END,
            updated_at = CURRENT_TIMESTAMP,
            sender_unread = CASE WHEN sender_user_id <> :uid THEN TRUE ELSE sender_unread END
        WHERE message_id = :mid
    """), {"st": new_st, "is_done": (new_st == "done"), "uname": cur["username"], "has_note": bool(note), "note": note, "uid": uid, "mid": message_id})

    await db.execute(text("""
        UPDATE sys_message_recipients
        SET is_read = FALSE
        WHERE message_id = :mid AND recipient_user_id <> :uid
    """), {"mid": message_id, "uid": uid})

    await db.execute(text("""
        INSERT INTO sys_message_replies (message_id, sender_user_id, sender_username, body, is_system_event)
        VALUES (:mid, :uid, :uname, :body, TRUE)
    """), {"mid": message_id, "uid": uid, "uname": cur["username"], "body": ev_text})

    await db.commit()
    return {"status": "success", "new_status": new_st}


@app.get("/api/notifications/summary")
async def notifications_summary_api(request: Request, db: AsyncSession = Depends(get_db)):
    cur = await _get_current_db_user(request, db)
    uid = cur["user_id"]
    uname = cur["username"]
    perms = (request.state.user or {}).get("page_permissions") or {}

    # 1. Unread messages / directives / replies for this user
    unread_res = await db.execute(text("""
        SELECT m.message_id, m.msg_type, m.category, m.priority, m.subject,
               m.sender_username, m.entity_label, m.status, m.due_date, m.updated_at,
               CASE WHEN m.sender_user_id = :uid THEN 'reply' ELSE 'incoming' END AS alert_kind
        FROM sys_messages m
        WHERE EXISTS (
                SELECT 1 FROM sys_message_recipients r
                WHERE r.message_id = m.message_id AND r.recipient_user_id = :uid AND r.is_read = FALSE AND r.is_archived = FALSE
              )
           OR (m.sender_user_id = :uid AND m.sender_unread = TRUE)
        ORDER BY m.updated_at DESC
        LIMIT 8
    """), {"uid": uid})
    unread_items = []
    for r in unread_res.fetchall():
        d = dict(r._mapping)
        d["due_date"] = d["due_date"].isoformat() if d["due_date"] else None
        d["updated_at"] = d["updated_at"].isoformat() if d["updated_at"] else None
        unread_items.append(d)

    unread_cnt_res = await db.execute(text("""
        SELECT COUNT(*) FROM sys_messages m
        WHERE EXISTS (
                SELECT 1 FROM sys_message_recipients r
                WHERE r.message_id = m.message_id AND r.recipient_user_id = :uid AND r.is_read = FALSE AND r.is_archived = FALSE
              )
           OR (m.sender_user_id = :uid AND m.sender_unread = TRUE)
    """), {"uid": uid})
    unread_count = int(unread_cnt_res.scalar() or 0)

    # 2. Due / Overdue Directives assigned to this user
    due_tasks_res = await db.execute(text("""
        SELECT m.message_id, m.subject, m.priority, m.category, m.entity_label, m.due_date, m.status, m.sender_username
        FROM sys_messages m
        JOIN sys_message_recipients r ON r.message_id = m.message_id
        WHERE r.recipient_user_id = :uid
          AND m.msg_type = 'directive'
          AND m.status IN ('new', 'in_progress')
        ORDER BY CASE WHEN m.due_date IS NOT NULL AND m.due_date <= CURRENT_DATE THEN 0 ELSE 1 END,
                 CASE m.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 ELSE 2 END,
                 m.due_date ASC NULLS LAST, m.updated_at DESC
        LIMIT 6
    """), {"uid": uid})
    open_tasks = []
    for r in due_tasks_res.fetchall():
        d = dict(r._mapping)
        d["is_overdue"] = bool(d["due_date"] and d["due_date"] < date.today())
        d["is_due_today"] = bool(d["due_date"] and d["due_date"] == date.today())
        d["due_date"] = d["due_date"].isoformat() if d["due_date"] else None
        open_tasks.append(d)

    open_tasks_cnt_res = await db.execute(text("""
        SELECT COUNT(*) FROM sys_messages m
        JOIN sys_message_recipients r ON r.message_id = m.message_id
        WHERE r.recipient_user_id = :uid
          AND m.msg_type = 'directive'
          AND m.status IN ('new', 'in_progress')
    """), {"uid": uid})
    open_tasks_count = int(open_tasks_cnt_res.scalar() or 0)

    # 3. Personal Follow-up Reminders (next_followup_date <= TODAY) for records logged by THIS user
    due_followups = []
    cash_fu_due_count = 0
    if perms.get("cash_followup", "none") != "none":
        cfu_res = await db.execute(text("""
            WITH latest_cfu AS (
                SELECT DISTINCT ON (f.donor_cd)
                       f.followup_id, f.donor_cd, f.next_followup_date, f.call_date, f.call_by,
                       COALESCE(NULLIF(TRIM(cd.donor_ename), ''), cd.donor_name, '') AS donor_name,
                       COALESCE(r.result_enm, r.result_nm, '') AS last_result
                FROM cash_donor_followup f
                JOIN cash_donors cd ON cd.donor_cd = f.donor_cd
                LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
                ORDER BY f.donor_cd, f.call_date DESC, f.call_time DESC, f.followup_id DESC
            )
            SELECT * FROM latest_cfu
            WHERE next_followup_date IS NOT NULL
              AND next_followup_date <= CURRENT_DATE
              AND UPPER(call_by) = UPPER(:uname)
            ORDER BY next_followup_date ASC
            LIMIT 6
        """), {"uname": uname})
        for r in cfu_res.fetchall():
            m = r._mapping
            due_followups.append({
                "module": "cash",
                "entity_id": m["donor_cd"],
                "title": f"Cash #{m['donor_cd']} — {m['donor_name']}",
                "due_date": m["next_followup_date"].isoformat(),
                "is_overdue": m["next_followup_date"] < date.today(),
                "subtitle": f"Last: {m['last_result'] or 'Follow-up'} ({m['call_date'].isoformat()})",
                "url": "/cash-followup",
            })
        cfu_cnt = await db.execute(text("""
            WITH latest_cfu AS (
                SELECT DISTINCT ON (donor_cd) donor_cd, next_followup_date, call_by
                FROM cash_donor_followup
                ORDER BY donor_cd, call_date DESC, call_time DESC, followup_id DESC
            )
            SELECT COUNT(*) FROM latest_cfu
            WHERE next_followup_date IS NOT NULL
              AND next_followup_date <= CURRENT_DATE
              AND UPPER(call_by) = UPPER(:uname)
        """), {"uname": uname})
        cash_fu_due_count = int(cfu_cnt.scalar() or 0)

    so_fu_due_count = 0
    if perms.get("followup", "none") != "none":
        sfu_res = await db.execute(text("""
            WITH latest_sfu AS (
                SELECT DISTINCT ON (f.donor_no)
                       f.trans_id, f.donor_no, f.next_followup_date, f.call_date, f.call_by,
                       COALESCE(NULLIF(TRIM(dm.donor_ename), ''), dm.donor_name, '') AS donor_name,
                       COALESCE(r.result_enm, r.result_nm, '') AS last_result
                FROM donor_followup f
                JOIN donor_master dm ON dm.donor_no = f.donor_no
                LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
                ORDER BY f.donor_no, f.call_date DESC, f.trans_id DESC
            )
            SELECT * FROM latest_sfu
            WHERE next_followup_date IS NOT NULL
              AND next_followup_date <= CURRENT_DATE
              AND UPPER(call_by) = UPPER(:uname)
            ORDER BY next_followup_date ASC
            LIMIT 6
        """), {"uname": uname})
        for r in sfu_res.fetchall():
            m = r._mapping
            due_followups.append({
                "module": "so",
                "entity_id": m["donor_no"],
                "title": f"SO #{m['donor_no']} — {m['donor_name']}",
                "due_date": m["next_followup_date"].isoformat(),
                "is_overdue": m["next_followup_date"] < date.today(),
                "subtitle": f"Last: {m['last_result'] or 'Follow-up'} ({m['call_date'].isoformat()})",
                "url": "/followup",
            })
        sfu_cnt = await db.execute(text("""
            WITH latest_sfu AS (
                SELECT DISTINCT ON (donor_no) donor_no, next_followup_date, call_by
                FROM donor_followup
                ORDER BY donor_no, call_date DESC, trans_id DESC
            )
            SELECT COUNT(*) FROM latest_sfu
            WHERE next_followup_date IS NOT NULL
              AND next_followup_date <= CURRENT_DATE
              AND UPPER(call_by) = UPPER(:uname)
        """), {"uname": uname})
        so_fu_due_count = int(sfu_cnt.scalar() or 0)

    # 4. Smart Radar Summary Cards (RBAC-filtered, fast queries, zero spam)
    radar_cards = []
    if perms.get("followup", "none") != "none" or perms.get("so_dashboard", "none") != "none":
        so_del_res = await db.execute(text("""
            SELECT COUNT(DISTINCT di.donor_no)
            FROM donor_item di
            WHERE di.status_no = 1
              AND NOT EXISTS (
                  SELECT 1 FROM money_trans mt
                  WHERE mt.so_id = di.so_id
                    AND mt.status_no = 1
                    AND mt.month_year >= date_trunc('month', CURRENT_DATE) - INTERVAL '2 months'
              )
        """))
        so_delayed_cnt = int(so_del_res.scalar() or 0)
        if so_delayed_cnt > 0:
            radar_cards.append({
                "key": "so_delayed",
                "title": f"{so_delayed_cnt:,} Standing Order donors with 2+ months delay",
                "subtitle": "Active Standing Orders with no recent paid transaction",
                "url": "/followup" if perms.get("followup", "none") != "none" else "/reports-dashboard",
                "tone": "amber",
            })

    if perms.get("system_settings", "none") != "none":
        deact_res = await db.execute(text("""
            SELECT COALESCE(NULLIF(TRIM(b.bank_e_desc), ''), b.bank_desc) AS bank_name,
                   COALESCE(b.deactivate_delay_months, 6) AS delay_limit,
                   COUNT(*) AS cnt
            FROM vw_standing_orders_summary s
            JOIN lkp_banks b ON b.bank_cd = s.bank2_cd
            WHERE s.status_no = 1
              AND b.run_deactivate_delayed_so = 1
              AND s.actual_delay_months > COALESCE(b.deactivate_delay_months, 6)
            GROUP BY b.bank_cd, b.bank_e_desc, b.bank_desc, b.deactivate_delay_months
            ORDER BY cnt DESC
        """))
        bank_alerts = [dict(r._mapping) for r in deact_res.fetchall()]
        total_over_limit = sum(int(x["cnt"]) for x in bank_alerts)
        if total_over_limit > 0:
            bank_summary = ", ".join(f"{x['bank_name']} ({x['cnt']})" for x in bank_alerts[:5])
            if len(bank_alerts) > 5:
                bank_summary += f" +{len(bank_alerts) - 5} more"
            radar_cards.insert(0, {
                "key": "so_deactivation_due",
                "title": f"{total_over_limit:,} Active SOs exceeded bank deactivation delay limit",
                "subtitle": f"Banks: {bank_summary}",
                "url": "/settings?tab=so_deactivation",
                "tone": "rose",
            })

        mismatch_res = await db.execute(text("""
            SELECT
                (SELECT COUNT(DISTINCT d.donor_no) FROM donor_master d JOIN donor_item i ON i.donor_no = d.donor_no AND i.status_no = 1 WHERE d.status_no = 2) AS inact_with_act,
                (SELECT COUNT(*) FROM donor_master d WHERE d.status_no = 1 AND EXISTS (SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no) AND NOT EXISTS (SELECT 1 FROM donor_item i WHERE i.donor_no = d.donor_no AND i.status_no = 1)) AS act_no_act
        """))
        mm_row = mismatch_res.first()
        inact_with_act = int(mm_row[0] or 0) if mm_row else 0
        act_no_act = int(mm_row[1] or 0) if mm_row else 0
        if inact_with_act > 0 or act_no_act > 0:
            parts = []
            if inact_with_act > 0:
                parts.append(f"{inact_with_act} Inactive donor(s) with Active SO")
            if act_no_act > 0:
                parts.append(f"{act_no_act} Active donor(s) with no Active SO")
            radar_cards.insert(0, {
                "key": "so_donor_status_audit",
                "title": "Donor / Standing Order Status Mismatch Detected",
                "subtitle": " · ".join(parts),
                "url": "/settings?tab=so_status_audit",
                "tone": "amber",
            })

        try:
            cu_res = await db.execute(text("SELECT COUNT(*) FROM donor_contact_update_requests WHERE status = 'PENDING'"))
            cu_cnt = int(cu_res.scalar() or 0)
            if cu_cnt > 0:
                radar_cards.insert(0, {
                    "key": "donor_contact_updates",
                    "title": f"{cu_cnt} Donor Contact Update Request(s) Pending Approval",
                    "subtitle": "Review and approve self-service contact updates from donors",
                    "url": "/settings?tab=contact_updates",
                    "tone": "blue",
                })
        except Exception:
            pass

    if perms.get("cash_followup", "none") != "none" or perms.get("cash_reports", "none") != "none":
        radar_cards.append({
            "key": "cash_risk_radar",
            "title": "Cash High-Risk & Missed Donors Queue",
            "subtitle": "Review donors ranked by dynamic Risk Score (0–100)",
            "url": "/cash-followup" if perms.get("cash_followup", "none") != "none" else "/cash-reports",
            "tone": "blue",
        })

    total_personal_due = cash_fu_due_count + so_fu_due_count
    total_badge = unread_count + total_personal_due

    return {
        "total_badge": total_badge,
        "unread_count": unread_count,
        "open_tasks_count": open_tasks_count,
        "personal_due_count": total_personal_due,
        "unread_items": unread_items,
        "open_tasks": open_tasks,
        "due_followups": due_followups,
        "radar_cards": radar_cards,
    }


# =================================================================================
# DELAYED STANDING ORDERS QUEUE (/so-delayed) — Per-SO Composite Risk Ranking
# =================================================================================

class SoDelayedFollowupSchema(BaseModel):
    so_id: int
    donor_no: int
    item_no: Optional[str] = "1"
    donation_start_date: Optional[str] = ""
    last_paid_month: Optional[str] = ""
    delayed_months: Optional[int] = 0
    call_date: date
    call_time: Optional[str] = ""
    contact_method: int = 1
    call_result_cd: int
    delay_reason_cd: int
    call_result_notes: Optional[str] = ""
    next_followup_date: Optional[date] = None

    @field_validator("next_followup_date", mode="before")
    @classmethod
    def clean_next_fu(cls, v: Any):
        if v == "" or v is None:
            return None
        return v


@app.get("/so-delayed", response_class=HTMLResponse)
async def so_delayed_queue_page(request: Request):
    return templates.TemplateResponse("so_delayed.html", {"request": request})


async def _query_so_delayed_rows(
    db: AsyncSession,
    so_scope: str = "active",
    bank_cd: Optional[int] = None,
    risk_tier: str = "",
    sort_by: str = "so_risk",
    q: str = "",
    page: int = 1,
    page_size: int = 25,
    export_all: bool = False,
):
    so_cfg = await _fetch_so_risk_config(db)
    scope = (so_scope or "active").strip().lower()
    if scope not in ("active", "inactive", "all"):
        scope = "active"
    if scope == "active":
        scope_cond = "i.status_no = 1"
    elif scope == "inactive":
        scope_cond = "i.status_no = 2"
    else:
        scope_cond = "TRUE"

    t_crit = int(so_cfg["tier_critical_min"])
    t_high = int(so_cfg["tier_high_min"])
    t_med = int(so_cfg["tier_medium_min"])

    cte_sql = f"""
        WITH donor_fu_latest AS (
            SELECT DISTINCT ON (f.donor_no)
                   f.donor_no,
                   f.call_date AS d_last_call,
                   f.call_by AS d_last_by,
                   COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS d_last_result,
                   f.next_followup_date AS d_next_fu,
                   COALESCE(r.risk_subscore, 55) AS d_subscore,
                   COALESCE(r.risk_multiplier, 1.00) AS d_mult,
                   COALESCE(r.risk_escalates_on_stale, TRUE) AS d_escalate
            FROM donor_followup f
            LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
            WHERE f.call_date IS NOT NULL
            ORDER BY f.donor_no, f.call_date DESC, f.trans_id DESC
        ),
        so_fu_latest AS (
            SELECT DISTINCT ON (f.so_id)
                   f.so_id,
                   f.call_date AS so_last_call,
                   f.call_by AS so_last_by,
                   COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm, '') AS so_last_result,
                   f.next_followup_date AS so_next_fu,
                   COALESCE(r.risk_subscore, 55) AS so_subscore,
                   COALESCE(r.risk_multiplier, 1.00) AS so_mult,
                   COALESCE(r.risk_escalates_on_stale, TRUE) AS so_escalate
            FROM donor_item_followup f
            LEFT JOIN lkp_follow_results r ON r.result_cd = f.call_result_cd
            WHERE f.call_date IS NOT NULL
            ORDER BY f.so_id, f.call_date DESC, f.trans_id DESC
        ),
        so_all_base AS (
            SELECT i.so_id,
                   i.donor_no,
                   i.item_no,
                   i.status_no,
                   i.bank2_cd,
                   COALESCE(NULLIF(TRIM(b.bank_e_desc), ''), b.bank_desc, '') AS bank_name,
                   COALESCE(i.sort_field, '') AS sort_field,
                   COALESCE(i.monthly_pay, 0) AS monthly_pay,
                   i.donation_start_date,
                   lp.last_paid_month,
                   COALESCE(lp.paid_count, 0) AS paid_count,
                   GREATEST(0, (
                       EXTRACT(YEAR FROM AGE(
                           DATE_TRUNC('month', CASE WHEN i.status_no = 2 AND i.deactive_date IS NOT NULL THEN i.deactive_date ELSE CURRENT_DATE END),
                           DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))
                       )) * 12 +
                       EXTRACT(MONTH FROM AGE(
                           DATE_TRUNC('month', CASE WHEN i.status_no = 2 AND i.deactive_date IS NOT NULL THEN i.deactive_date ELSE CURRENT_DATE END),
                           DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))
                       ))
                   )::int) AS delay_months,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_last_call
                       ELSE df.d_last_call
                   END AS last_call_date,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_last_by
                       ELSE df.d_last_by
                   END AS last_call_by,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_last_result
                       ELSE df.d_last_result
                   END AS last_call_result,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN 'SO'
                       WHEN df.d_last_call IS NOT NULL THEN 'DONOR'
                       ELSE ''
                   END AS last_call_source,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_next_fu
                       ELSE df.d_next_fu
                   END AS next_followup_date,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_subscore
                       WHEN df.d_last_call IS NOT NULL THEN df.d_subscore
                       ELSE 100
                   END AS eff_subscore,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_mult
                       WHEN df.d_last_call IS NOT NULL THEN df.d_mult
                       ELSE 1.00
                   END AS eff_mult,
                   CASE
                       WHEN sf.so_last_call IS NOT NULL AND (df.d_last_call IS NULL OR sf.so_last_call >= df.d_last_call) THEN sf.so_escalate
                       WHEN df.d_last_call IS NOT NULL THEN df.d_escalate
                       ELSE TRUE
                   END AS eff_escalate,
                   ({scope_cond}) AS in_scope,
                   COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name, '') AS donor_ename,
                   COALESCE(d.donor_name, '') AS donor_name,
                   COALESCE(d.donor_tel1, '') AS donor_tel1,
                   COALESCE(d.donor_tel2, '') AS donor_tel2,
                   COALESCE(d.donor_mobile, '') AS donor_mobile,
                   COALESCE(NULLIF(TRIM(d.donor_tel2), ''), NULLIF(TRIM(d.donor_mobile), ''), NULLIF(TRIM(d.donor_tel1), ''), '') AS mobile
            FROM donor_item i
            JOIN donor_master d ON d.donor_no = i.donor_no
            LEFT JOIN lkp_banks b ON b.bank_cd = i.bank2_cd
            LEFT JOIN so_payment_summary lp ON lp.so_id = i.so_id
            LEFT JOIN so_fu_latest sf ON sf.so_id = i.so_id
            LEFT JOIN donor_fu_latest df ON df.donor_no = i.donor_no
        ),
        donor_healthy AS (
            SELECT donor_no,
                   COUNT(*) FILTER (WHERE status_no = 1 AND delay_months <= :grace) AS donor_healthy_so_count,
                   COALESCE(SUM(monthly_pay) FILTER (WHERE status_no = 1 AND delay_months <= :grace), 0) AS healthy_active_monthly,
                   COALESCE(SUM(monthly_pay) FILTER (WHERE status_no = 1), 0) AS total_active_monthly,
                   COUNT(*) FILTER (WHERE status_no = 2) AS donor_inactive_so_count,
                   COALESCE(SUM(monthly_pay) FILTER (WHERE status_no = 2), 0) AS donor_inactive_monthly
            FROM so_all_base
            GROUP BY donor_no
        ),
        so_delayed_scored AS (
            SELECT sb.*,
                   LEAST(100, GREATEST(0, ROUND((
                       (
                           :wm * (CASE
                               WHEN sb.monthly_pay >= 100 THEN 100
                               WHEN sb.monthly_pay >= 50  THEN 85
                               WHEN sb.monthly_pay >= 25  THEN 70
                               WHEN sb.monthly_pay >= 10  THEN 50
                               WHEN sb.monthly_pay >= 5   THEN 35
                               WHEN sb.monthly_pay > 0    THEN 20
                               ELSE 0 END)
                           + :wd * (CASE
                               WHEN sb.delay_months BETWEEN 5 AND 6   THEN 100
                               WHEN sb.delay_months = 4               THEN 90
                               WHEN sb.delay_months = 3               THEN 80
                               WHEN sb.delay_months BETWEEN 7 AND 12  THEN 85
                               WHEN sb.delay_months BETWEEN 13 AND 24 THEN 65
                               WHEN sb.delay_months BETWEEN 1 AND 2   THEN 45
                               WHEN sb.delay_months > 24              THEN 35
                               ELSE 0 END)
                           + :wl * (CASE
                               WHEN sb.paid_count >= 36 THEN 100
                               WHEN sb.paid_count >= 18 THEN 80
                               WHEN sb.paid_count >= 6  THEN 60
                               WHEN sb.paid_count >= 1  THEN 35
                               ELSE 15 END)
                           + :wf * (CASE
                               WHEN sb.last_call_date IS NULL THEN 100
                               WHEN sb.eff_escalate AND sb.next_followup_date IS NOT NULL AND CURRENT_DATE > sb.next_followup_date THEN GREATEST(sb.eff_subscore, 85)
                               WHEN sb.eff_escalate AND sb.next_followup_date IS NULL AND (CURRENT_DATE - sb.last_call_date) >= :stale THEN GREATEST(sb.eff_subscore, 85)
                               ELSE sb.eff_subscore END)
                       ) / 100.0
                   ) * (CASE
                           WHEN sb.delay_months BETWEEN 5 AND 6   THEN 1.00
                           WHEN sb.delay_months BETWEEN 7 AND 12  THEN 0.85
                           WHEN sb.delay_months = 4               THEN 0.75
                           WHEN sb.delay_months BETWEEN 13 AND 24 THEN 0.65
                           WHEN sb.delay_months = 3               THEN 0.50
                           ELSE 0.40 END)
                     * sb.eff_mult
                     * (CASE WHEN sb.status_no = 1 THEN 1.00 ELSE :inactive_mult END)
                     * (1.0 - (:hd_pct / 100.0) * (
                         CASE WHEN COALESCE(dh.total_active_monthly, 0) > 0
                              THEN (dh.healthy_active_monthly / dh.total_active_monthly)
                              ELSE 0.0 END
                     )))))::int AS so_risk_score
            FROM so_all_base sb
            LEFT JOIN donor_healthy dh ON dh.donor_no = sb.donor_no
            WHERE sb.in_scope AND sb.delay_months > :grace
        ),
        donor_totals AS (
            SELECT s.donor_no,
                   COUNT(*) AS donor_delayed_so_count,
                   COALESCE(SUM(s.monthly_pay), 0) AS donor_delayed_monthly,
                   COALESCE(SUM(s.so_risk_score), 0) AS donor_raw_risk_pts,
                   COALESCE(dh.donor_healthy_so_count, 0) AS donor_healthy_so_count,
                   COALESCE(dh.healthy_active_monthly, 0) AS donor_healthy_monthly,
                   COALESCE(dh.donor_inactive_so_count, 0) AS donor_inactive_so_count,
                   COALESCE(dh.donor_inactive_monthly, 0) AS donor_inactive_monthly,
                   ROUND(
                       CASE WHEN COALESCE(dh.total_active_monthly, 0) > 0
                            THEN :hd_pct * (dh.healthy_active_monthly / dh.total_active_monthly)
                            ELSE 0.0 END,
                       1
                   ) AS donor_healthy_discount_pct,
                   COALESCE(SUM(s.so_risk_score), 0)::int AS donor_total_risk_pts
            FROM so_delayed_scored s
            LEFT JOIN donor_healthy dh ON dh.donor_no = s.donor_no
            GROUP BY s.donor_no, dh.donor_healthy_so_count, dh.healthy_active_monthly, dh.total_active_monthly, dh.donor_inactive_so_count, dh.donor_inactive_monthly
        ),
        final_rows AS (
            SELECT s.*,
                   dt.donor_delayed_so_count,
                   dt.donor_delayed_monthly,
                   dt.donor_raw_risk_pts,
                   dt.donor_healthy_so_count,
                   dt.donor_healthy_monthly,
                   dt.donor_inactive_so_count,
                   dt.donor_inactive_monthly,
                   dt.donor_healthy_discount_pct,
                   dt.donor_total_risk_pts,
                   CASE
                       WHEN s.so_risk_score <= 0        THEN 'Healthy'
                       WHEN s.so_risk_score >= {t_crit} THEN 'Critical'
                       WHEN s.so_risk_score >= {t_high} THEN 'High'
                       WHEN s.so_risk_score >= {t_med}  THEN 'Medium'
                       ELSE 'Low'
                   END AS so_risk_tier,
                   CASE
                       WHEN dt.donor_total_risk_pts <= 0        THEN 'Healthy'
                       WHEN dt.donor_total_risk_pts >= {t_crit} THEN 'Critical'
                       WHEN dt.donor_total_risk_pts >= {t_high} THEN 'High'
                       WHEN dt.donor_total_risk_pts >= {t_med}  THEN 'Medium'
                       ELSE 'Low'
                   END AS donor_risk_tier
            FROM so_delayed_scored s
            JOIN donor_totals dt ON dt.donor_no = s.donor_no
        )
    """

    where_clauses = ["1=1"]
    params: dict[str, Any] = {
        "wm": int(so_cfg["weight_monthly"]),
        "wd": int(so_cfg["weight_delay"]),
        "wl": int(so_cfg["weight_loyalty"]),
        "wf": int(so_cfg["weight_followup"]),
        "stale": int(so_cfg["followup_stale_days"]),
        "grace": int(so_cfg.get("grace_delay_months", 2)),
        "inactive_mult": float(so_cfg.get("inactive_so_multiplier", 0.50)),
        "hd_pct": int(so_cfg.get("healthy_so_max_discount_pct", 30)),
    }

    if bank_cd:
        where_clauses.append("bank2_cd = :bcd")
        params["bcd"] = int(bank_cd)

    rt = (risk_tier or "").strip().lower()
    if rt in ("critical", "high", "medium", "low"):
        where_clauses.append("LOWER(so_risk_tier) = :rt")
        params["rt"] = rt

    q_clean = (q or "").strip()
    if q_clean:
        params["q"] = f"%{q_clean}%"
        where_clauses.append("""
            (CAST(donor_no AS TEXT) ILIKE :q
             OR CAST(so_id AS TEXT) ILIKE :q
             OR donor_ename ILIKE :q
             OR donor_name ILIKE :q
             OR mobile ILIKE :q
             OR sort_field ILIKE :q)
        """)

    where_sql = " AND ".join(where_clauses)
    sb = (sort_by or "so_risk").strip().lower()
    if sb == "donor_total":
        order_sql = "ORDER BY donor_total_risk_pts DESC, donor_no ASC, so_risk_score DESC, (monthly_pay * delay_months) DESC, delay_months DESC"
    elif sb == "monthly":
        order_sql = "ORDER BY monthly_pay DESC, (monthly_pay * delay_months) DESC, so_risk_score DESC, delay_months DESC"
    elif sb == "delay":
        order_sql = "ORDER BY delay_months DESC, (monthly_pay * delay_months) DESC, so_risk_score DESC, monthly_pay DESC"
    else:
        order_sql = "ORDER BY so_risk_score DESC, (monthly_pay * delay_months) DESC, donor_total_risk_pts DESC, monthly_pay DESC, delay_months DESC"

    kpi_res = await db.execute(text(f"""
        {cte_sql}
        SELECT COUNT(*) AS total_sos,
               COUNT(DISTINCT donor_no) AS total_donors,
               COALESCE(SUM(monthly_pay), 0) AS total_monthly_at_risk,
               COUNT(*) FILTER (WHERE so_risk_tier = 'Critical') AS critical_count,
               COUNT(*) FILTER (WHERE so_risk_tier = 'High') AS high_count
        FROM final_rows
        WHERE {where_sql}
    """), params)
    kpi = dict(kpi_res.first()._mapping)
    kpi["total_monthly_at_risk"] = round(float(kpi["total_monthly_at_risk"] or 0), 3)

    limit_sql = ""
    if not export_all:
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        params["lim"] = page_size
        params["off"] = (page - 1) * page_size
        limit_sql = "LIMIT :lim OFFSET :off"

    rows_res = await db.execute(text(f"""
        {cte_sql}
        SELECT * FROM final_rows
        WHERE {where_sql}
        {order_sql}
        {limit_sql}
    """), params)

    rows = []
    for r in rows_res.fetchall():
        d = dict(r._mapping)
        d["monthly_pay"] = round(float(d["monthly_pay"] or 0), 3)
        d["total_delayed_bhd"] = round(d["monthly_pay"] * int(d.get("delay_months") or 0), 3)
        d["donor_healthy_monthly"] = round(float(d.get("donor_healthy_monthly") or 0), 3)
        d["donor_delayed_monthly"] = round(float(d.get("donor_delayed_monthly") or 0), 3)
        d["donor_inactive_monthly"] = round(float(d.get("donor_inactive_monthly") or 0), 3)
        d["eff_mult"] = round(float(d.get("eff_mult") or 1.0), 2)
        d["donor_healthy_discount_pct"] = round(float(d.get("donor_healthy_discount_pct") or 0.0), 1)
        d["donation_start_date"] = d["donation_start_date"].isoformat() if d["donation_start_date"] else ""
        d["last_paid_month"] = d["last_paid_month"].strftime("%Y-%m-%d") if d["last_paid_month"] else ""
        d["last_call_date"] = d["last_call_date"].isoformat() if d["last_call_date"] else ""
        d["next_followup_date"] = d["next_followup_date"].isoformat() if d["next_followup_date"] else ""
        rows.append(d)

    return rows, kpi, so_cfg


@app.get("/api/so-delayed/queue")
async def so_delayed_queue_api(
    so_scope: str = "active",
    bank_cd: Optional[int] = None,
    risk_tier: str = "",
    sort_by: str = "so_risk",
    q: str = "",
    page: int = 1,
    page_size: int = 25,
    include_lookups: bool = True,
    for_print: bool = False,
    db: AsyncSession = Depends(get_db),
):
    rows, kpi, so_cfg = await _query_so_delayed_rows(
        db, so_scope=so_scope, bank_cd=bank_cd, risk_tier=risk_tier,
        sort_by=sort_by, q=q, page=page, page_size=page_size, export_all=for_print
    )
    total = int(kpi["total_sos"] or 0)
    resp: dict[str, Any] = {
        "rows": rows,
        "kpi": kpi,
        "risk_config": so_cfg,
        "page": max(1, page),
        "page_size": page_size,
        "total": total,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }
    if include_lookups:
        b_res = await db.execute(text(ACTIVE_SO_BANKS_SQL))
        resp["banks"] = [{"bank_cd": r.bank_cd, "bank_name": r.bank_e_desc} for r in b_res.fetchall()]
        fr_res = await db.execute(text("""
            SELECT result_cd, COALESCE(NULLIF(TRIM(result_enm), ''), result_nm) AS result_enm
            FROM lkp_follow_results ORDER BY result_cd
        """))
        resp["follow_results"] = [dict(r._mapping) for r in fr_res.fetchall()]
        dr_res = await db.execute(text("""
            SELECT reason_cd, COALESCE(NULLIF(TRIM(reason_enm), ''), reason_nm) AS reason_enm
            FROM lkp_delay_reasons ORDER BY reason_cd
        """))
        resp["delay_reasons"] = [dict(r._mapping) for r in dr_res.fetchall()]
    return resp


@app.post("/api/so-delayed/log-followup")
async def so_delayed_log_followup_api(payload: SoDelayedFollowupSchema, request: Request, db: AsyncSession = Depends(get_db)):
    uname = (request.state.user or {}).get("username") or "HASAN"
    start_dt = datetime.strptime(payload.donation_start_date[:10], "%Y-%m-%d").date() if payload.donation_start_date else payload.call_date
    last_paid_dt = datetime.strptime(payload.last_paid_month[:10], "%Y-%m-%d").date() if payload.last_paid_month else start_dt
    await db.execute(text("""
        INSERT INTO donor_item_followup (
            so_id, donor_no, item_no, donation_start_date, call_date, call_time,
            call_by, contact_method, call_result_cd, delay_reason_cd, call_result_notes,
            delayed_months, last_paid_month, next_followup_date
        ) VALUES (
            :so_id, :donor_no, :item_no, :start_dt, :call_date, :call_time,
            :call_by, :contact_method, :call_result_cd, :delay_reason_cd, :call_result_notes,
            :delayed_months, :last_paid_dt, :next_fu
        )
    """), {
        "so_id": payload.so_id,
        "donor_no": payload.donor_no,
        "item_no": str(payload.item_no or "1"),
        "start_dt": start_dt,
        "call_date": payload.call_date,
        "call_time": (payload.call_time or "")[:10],
        "call_by": uname,
        "contact_method": int(payload.contact_method or 1),
        "call_result_cd": payload.call_result_cd,
        "delay_reason_cd": payload.delay_reason_cd,
        "call_result_notes": (payload.call_result_notes or "")[:250],
        "delayed_months": int(payload.delayed_months or 0),
        "last_paid_dt": last_paid_dt,
        "next_fu": payload.next_followup_date,
    })
    await db.execute(text("UPDATE donor_master SET call_date = :cdate WHERE donor_no = :dno"), {"cdate": payload.call_date, "dno": payload.donor_no})
    await db.commit()
    return {"status": "success", "message": f"Follow-up logged for SO #{payload.so_id}!"}


@app.get("/api/so-delayed/export-xlsx")
async def so_delayed_export_xlsx_api(
    so_scope: str = "active",
    bank_cd: Optional[int] = None,
    risk_tier: str = "",
    sort_by: str = "so_risk",
    q: str = "",
    db: AsyncSession = Depends(get_db),
):
    rows, _, _ = await _query_so_delayed_rows(
        db, so_scope=so_scope, bank_cd=bank_cd, risk_tier=risk_tier,
        sort_by=sort_by, q=q, export_all=True
    )
    headers = [
        "SO Risk Score", "SO Risk Tier", "Donor Total Risk (Adj)", "Donor Risk Tier",
        "Donor SO Summary",
        "Donor Healthy Active SOs", "Donor Healthy Monthly (BHD)", "Healthy Discount %",
        "Donor Delayed SOs", "Donor Delayed Monthly (BHD)",
        "Donor Inactive SOs", "Donor Inactive Monthly (BHD)",
        "Donor No", "Donor Name", "Mobile", "SO ID", "Bank", "Status",
        "Monthly (BHD)", "Delay Months", "Total Delayed (BHD)", "Last Paid", "Paid Months",
        "Last Follow-up", "Last Result", "Follow-up Source", "Next Follow-up"
    ]
    def _donor_summary_txt(r):
        h_cnt = int(r.get("donor_healthy_so_count") or 0)
        h_val = float(r.get("donor_healthy_monthly") or 0)
        d_cnt = int(r.get("donor_delayed_so_count") or 0)
        d_val = float(r.get("donor_delayed_monthly") or 0)
        i_cnt = int(r.get("donor_inactive_so_count") or 0)
        i_val = float(r.get("donor_inactive_monthly") or 0)
        parts = [
            f"Healthy: {h_cnt} ({h_val:.3f} BD)" if h_cnt > 0 else "No Healthy SOs",
            f"Delayed: {d_cnt} ({d_val:.3f} BD)",
        ]
        if i_cnt > 0:
            parts.append(f"Inactive: {i_cnt} ({i_val:.3f} BD)")
        return " | ".join(parts)

    excel_rows = [
        [
            r["so_risk_score"], r["so_risk_tier"], r["donor_total_risk_pts"], r["donor_risk_tier"],
            _donor_summary_txt(r),
            r["donor_healthy_so_count"], round(float(r.get("donor_healthy_monthly") or 0), 3), r["donor_healthy_discount_pct"],
            r["donor_delayed_so_count"], round(float(r.get("donor_delayed_monthly") or 0), 3),
            int(r.get("donor_inactive_so_count") or 0), round(float(r.get("donor_inactive_monthly") or 0), 3),
            r["donor_no"], r["donor_ename"], r["mobile"], r["so_id"], r["bank_name"],
            "Active" if r["status_no"] == 1 else "Inactive",
            round(float(r["monthly_pay"] or 0), 3), r["delay_months"],
            round(float(r.get("total_delayed_bhd") or 0), 3),
            r["last_paid_month"][:7] if r["last_paid_month"] else "",
            r["paid_count"], r["last_call_date"], r["last_call_result"] or "",
            r.get("last_call_source", ""), r["next_followup_date"]
        ]
        for r in rows
    ]
    filename = f"delayed_standing_orders_{so_scope}_{date.today().isoformat()}.xlsx"
    return _build_excel_response("Delayed SO Queue", headers, excel_rows, filename)

@app.get("/api/so-delayed/export-csv")
async def so_delayed_export_csv_api(
    so_scope: str = "active",
    bank_cd: Optional[int] = None,
    risk_tier: str = "",
    sort_by: str = "so_risk",
    q: str = "",
    db: AsyncSession = Depends(get_db),
):
    rows, _, _ = await _query_so_delayed_rows(
        db, so_scope=so_scope, bank_cd=bank_cd, risk_tier=risk_tier,
        sort_by=sort_by, q=q, export_all=True
    )
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow([
        "SO Risk Score", "SO Risk Tier", "Donor Total Risk (Adj)", "Donor Risk Tier",
        "Donor SO Summary",
        "Donor Healthy Active SOs", "Donor Healthy Monthly (BHD)", "Healthy Discount %",
        "Donor Delayed SOs", "Donor Delayed Monthly (BHD)",
        "Donor Inactive SOs", "Donor Inactive Monthly (BHD)",
        "Donor No", "Donor Name", "Mobile", "SO ID", "Bank", "Status",
        "Monthly (BHD)", "Delay Months", "Total Delayed (BHD)", "Last Paid", "Paid Months",
        "Last Follow-up", "Last Result", "Follow-up Source", "Next Follow-up"
    ])
    for r in rows:
        h_cnt = int(r.get("donor_healthy_so_count") or 0)
        h_val = float(r.get("donor_healthy_monthly") or 0)
        d_cnt = int(r.get("donor_delayed_so_count") or 0)
        d_val = float(r.get("donor_delayed_monthly") or 0)
        i_cnt = int(r.get("donor_inactive_so_count") or 0)
        i_val = float(r.get("donor_inactive_monthly") or 0)
        sum_parts = [f"Healthy: {h_cnt} ({h_val:.3f} BD)" if h_cnt > 0 else "No Healthy SOs", f"Delayed: {d_cnt} ({d_val:.3f} BD)"]
        if i_cnt > 0:
            sum_parts.append(f"Inactive: {i_cnt} ({i_val:.3f} BD)")
        writer.writerow([
            r["so_risk_score"], r["so_risk_tier"], r["donor_total_risk_pts"], r["donor_risk_tier"],
            " | ".join(sum_parts),
            h_cnt, f"{h_val:.3f}", r["donor_healthy_discount_pct"],
            d_cnt, f"{d_val:.3f}",
            i_cnt, f"{i_val:.3f}",
            r["donor_no"], r["donor_ename"], r["mobile"], r["so_id"], r["bank_name"],
            "Active" if r["status_no"] == 1 else "Inactive",
            f"{r['monthly_pay']:.3f}", r["delay_months"], f"{float(r.get('total_delayed_bhd') or 0):.3f}",
            r["last_paid_month"][:7] if r["last_paid_month"] else "",
            r["paid_count"], r["last_call_date"], r["last_call_result"] or "", r.get("last_call_source", ""), r["next_followup_date"]
        ])
    buf.seek(0)
    filename = f"delayed_standing_orders_{so_scope}_{date.today().isoformat()}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


# =================================================================================
# CENTRAL LOOKUP TABLES MANAGEMENT (/lookups) — Metadata-Driven 15 lkp_* Tables
# =================================================================================

LOOKUP_GROUPS = [
    {"key": "banking",  "title_en": "Banking & Accounts",       "title_ar": "البنوك والحسابات",      "icon": "🏦"},
    {"key": "donation", "title_en": "Donation Items & Bands",   "title_ar": "بنود التبرع والمشاريع", "icon": "💰"},
    {"key": "followup", "title_en": "Follow-up & Messaging",    "title_ar": "المتابعة والتواصل",     "icon": "📞"},
    {"key": "general",  "title_en": "General & Geography",      "title_ar": "البيانات العامة والعناوين", "icon": "🌐"},
]

LOOKUP_REGISTRY: dict[str, dict[str, Any]] = {
    "lkp_banks": {
        "group": "banking", "title_en": "Banks", "title_ar": "البنوك",
        "pk": ["bank_cd"], "auto_pk": True, "order_by": "bank_cd ASC",
        "columns": [
            {"name": "bank_cd", "label": "Bank Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "bank_desc", "label": "Bank Name (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "bank_e_desc", "label": "Bank Name (EN)", "type": "str", "required": True, "in_table": True},
            {"name": "bank_type_islam", "label": "Bank Type", "type": "select", "default": 1, "in_table": True,
             "options": [{"value": 1, "label": "Islamic"}, {"value": 2, "label": "Conventional"}]},
            {"name": "dic_accno", "label": "Society Account No", "type": "str", "in_table": True},
            {"name": "po_box", "label": "P.O. Box", "type": "int", "in_table": False},
            {"name": "fawri_keywords", "label": "SO Fawri / Cash Keywords", "type": "str", "default": "FAWRI,CASH,BENEFIT", "in_table": False},
            {"name": "bnkstmnt_code_type", "label": "SO Statement Code Type", "type": "select", "default": 1, "in_table": False,
             "options": [{"value": 1, "label": "1 - Standard SO Code"}, {"value": 2, "label": "2 - Alt / Custom Code"}]},
            {"name": "run_deactivate_delayed_so", "label": "SO Auto Deactivate Delayed", "type": "select", "default": 1, "required": True, "in_table": True,
             "options": [{"value": 1, "label": "Yes (1)"}, {"value": 2, "label": "No (2)"}]},
            {"name": "deactivate_delay_months", "label": "Deactivate Delay Limit (Mos)", "type": "int", "default": 6, "required": True, "in_table": True},
            {"name": "auto_so_based_code", "label": "Auto SO Code", "type": "select", "default": 1, "required": True, "in_table": False,
             "options": [{"value": 1, "label": "Yes (1)"}, {"value": 0, "label": "No (0)"}]},
        ],
    },
    "lkp_bank_accounts": {
        "group": "banking", "title_en": "Society Bank Accounts", "title_ar": "حسابات الجمعية البنكية",
        "pk": ["bank_cd", "bank_acc_no"], "auto_pk": False, "order_by": "bank_cd ASC, bank_acc_no ASC",
        "columns": [
            {"name": "bank_cd", "label": "Bank", "type": "fk", "fk_table": "lkp_banks", "fk_val": "bank_cd", "fk_lbl": "COALESCE(NULLIF(TRIM(bank_e_desc), ''), bank_desc)", "required": True, "pk": True, "in_table": True},
            {"name": "bank_acc_no", "label": "Account No", "type": "str", "required": True, "pk": True, "in_table": True},
            {"name": "iban", "label": "IBAN", "type": "str", "in_table": True},
            {"name": "account_name", "label": "Account Name", "type": "str", "in_table": True},
            {"name": "account_status", "label": "Status", "type": "select", "default": 1, "required": True, "in_table": True,
             "options": [{"value": 1, "label": "Active (1)"}, {"value": 2, "label": "Inactive (2)"}]},
            {"name": "so_account", "label": "SO Account?", "type": "select", "default": 1, "required": True, "in_table": True,
             "options": [{"value": 1, "label": "Yes (1)"}, {"value": 0, "label": "No (0)"}]},
            {"name": "deactivation_date", "label": "Deactivation Date", "type": "date", "in_table": False},
            {"name": "deactivation_reason", "label": "Deactivation Reason", "type": "str", "in_table": False},
        ],
    },
    "lkp_acc_types": {
        "group": "banking", "title_en": "Account Types", "title_ar": "أنواع الحسابات",
        "pk": ["acc_type_no"], "auto_pk": True, "order_by": "acc_type_no ASC",
        "columns": [
            {"name": "acc_type_no", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "acc_type_desc", "label": "Description (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "acc_type_e_desc", "label": "Description (EN)", "type": "str", "in_table": True},
        ],
    },
    "lkp_payment_types": {
        "group": "banking", "title_en": "Payment Methods", "title_ar": "طرق الدفع",
        "pk": ["type_cd"], "auto_pk": True, "order_by": "type_cd ASC",
        "columns": [
            {"name": "type_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "type_desc", "label": "Payment Method (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "type_edesc", "label": "Payment Method (EN)", "type": "str", "required": True, "in_table": True},
        ],
    },
    "lkp_charity_items": {
        "group": "donation", "title_en": "SO Charity Items", "title_ar": "بنود الاستقطاعات الخيرية",
        "pk": ["item_cd"], "auto_pk": True, "pk_is_str": True, "order_by": "CASE WHEN item_cd ~ '^[0-9]+$' THEN item_cd::int ELSE 9999 END, item_cd",
        "columns": [
            {"name": "item_cd", "label": "Item Code", "type": "str", "required": True, "pk": True, "in_table": True},
            {"name": "item_desc", "label": "Item Name (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "item_e_desc", "label": "Item Name (EN)", "type": "str", "in_table": True},
            {"name": "item_max_value", "label": "Max Value (BD)", "type": "float", "in_table": True},
            {"name": "has_details", "label": "Has Details", "type": "select", "default": 0, "in_table": True,
             "options": [{"value": 1, "label": "Yes (1)"}, {"value": 0, "label": "No (0)"}]},
            {"name": "receipt_print", "label": "Print Receipt", "type": "select", "default": 1, "in_table": True,
             "options": [{"value": 1, "label": "Yes (1)"}, {"value": 0, "label": "No (0)"}]},
        ],
    },
    "lkp_band_master": {
        "group": "donation", "title_en": "Cash Main Bands", "title_ar": "البنود الرئيسية للتبرعات النقدية",
        "pk": ["band_cd"], "auto_pk": True, "order_by": "band_cd ASC",
        "columns": [
            {"name": "band_cd", "label": "Band Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "band_desc", "label": "Band Name (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "band_edesc", "label": "Band Name (EN)", "type": "str", "in_table": True},
            {"name": "estimate_val", "label": "Estimated Value", "type": "float", "in_table": True},
            {"name": "outgoing_val", "label": "Outgoing Value", "type": "float", "in_table": True},
            {"name": "benefit_code", "label": "Benefit Code", "type": "str", "in_table": True},
        ],
    },
    "lkp_band_details": {
        "group": "donation", "title_en": "Cash Sub-Bands", "title_ar": "البنود الفرعية للتبرعات النقدية",
        "pk": ["band_det_cd"], "auto_pk": True, "order_by": "band_det_cd ASC",
        "columns": [
            {"name": "band_det_cd", "label": "Sub-Band Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "band_cd", "label": "Main Band", "type": "fk", "fk_table": "lkp_band_master", "fk_val": "band_cd", "fk_lbl": "COALESCE(NULLIF(TRIM(band_edesc), ''), band_desc)", "in_table": True},
            {"name": "band_det_desc", "label": "Sub-Band Name (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "band_det_edesc", "label": "Sub-Band Name (EN)", "type": "str", "in_table": True},
            {"name": "estimate_det_val", "label": "Estimated Value", "type": "float", "in_table": True},
            {"name": "outgoing_det_val", "label": "Outgoing Value", "type": "float", "in_table": False},
        ],
    },
    "lkp_follow_results": {
        "group": "followup", "title_en": "Follow-up Results", "title_ar": "نتائج المتابعة",
        "pk": ["result_cd"], "auto_pk": True, "order_by": "result_cd ASC",
        "columns": [
            {"name": "result_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "result_nm", "label": "Result (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "result_enm", "label": "Result (EN)", "type": "str", "in_table": True},
        ],
    },
    "lkp_delay_reasons": {
        "group": "followup", "title_en": "Delay / Stop Reasons", "title_ar": "أسباب التأخير والتوقف",
        "pk": ["reason_cd"], "auto_pk": True, "order_by": "reason_cd ASC",
        "columns": [
            {"name": "reason_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "reason_nm", "label": "Reason (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "reason_enm", "label": "Reason (EN)", "type": "str", "in_table": True},
        ],
    },
    "lkp_contact_feedback": {
        "group": "followup", "title_en": "Contact Feedback", "title_ar": "تقييم التواصل",
        "pk": ["feedback_cd"], "auto_pk": True, "order_by": "feedback_cd ASC",
        "columns": [
            {"name": "feedback_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "feedback_desc", "label": "Feedback (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "feedback_e_desc", "label": "Feedback (EN)", "type": "str", "in_table": True},
        ],
    },
    "lkp_messages": {
        "group": "followup", "title_en": "Follow-up Message Templates", "title_ar": "قوالب رسائل المتابعة",
        "pk": ["message_cd"], "auto_pk": True, "order_by": "message_cd ASC",
        "columns": [
            {"name": "message_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "message_brief", "label": "Brief Title", "type": "str", "required": True, "in_table": True},
            {"name": "message_text", "label": "Message Text (AR)", "type": "textarea", "required": True, "rtl": True, "in_table": True},
            {"name": "message_etext", "label": "Message Text (EN)", "type": "textarea", "in_table": False},
            {"name": "message_type", "label": "Type", "type": "int", "in_table": True},
        ],
    },
    "lkp_name_prefixes": {
        "group": "general", "title_en": "Name Titles / Prefixes", "title_ar": "الألقاب والمسميات",
        "pk": ["prefix_cd"], "auto_pk": True, "order_by": "prefix_cd ASC",
        "columns": [
            {"name": "prefix_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "prefix_name", "label": "Title (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "prefix_ename", "label": "Title (EN)", "type": "str", "in_table": True},
        ],
    },
    "lkp_cares": {
        "group": "general", "title_en": "Salutations (Care)", "title_ar": "صيغ المخاطبة",
        "pk": ["care_cd"], "auto_pk": True, "order_by": "care_cd ASC",
        "columns": [
            {"name": "care_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "care_nm", "label": "Salutation (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "care_enm", "label": "Salutation (EN)", "type": "str", "in_table": True},
        ],
    },
    "lkp_regions": {
        "group": "general", "title_en": "Regions", "title_ar": "المناطق",
        "pk": ["region_cd"], "auto_pk": True, "order_by": "region_cd ASC",
        "columns": [
            {"name": "region_cd", "label": "Code", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "region_desc", "label": "Region (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "region_e_desc", "label": "Region (EN)", "type": "str", "in_table": True},
        ],
    },
    "lkp_towns": {
        "group": "general", "title_en": "Blocks & Towns", "title_ar": "المجمعات والمدن",
        "pk": ["block_cd"], "auto_pk": False, "order_by": "block_cd ASC",
        "columns": [
            {"name": "block_cd", "label": "Block No.", "type": "int", "required": True, "pk": True, "in_table": True},
            {"name": "town_nm", "label": "Town / Area (AR)", "type": "str", "required": True, "rtl": True, "in_table": True},
            {"name": "etown_nm", "label": "Town / Area (EN)", "type": "str", "in_table": True},
        ],
    },
}


def _coerce_lookup_val(col: dict, val: Any) -> Any:
    ctype = col["type"]
    if val is None or (isinstance(val, str) and val.strip() == ""):
        return None
    if ctype == "bool_select":
        if isinstance(val, bool):
            return val
        return str(val).strip().lower() in ("true", "1", "yes", "t")
    if ctype in ("int", "fk", "select"):
        return int(val)
    if ctype == "float":
        return float(val)
    if ctype == "date":
        if isinstance(val, date):
            return val
        return date.fromisoformat(str(val)[:10])
    return str(val).strip()


@app.get("/lookups", response_class=HTMLResponse)
async def lookup_tables_page(request: Request):
    return templates.TemplateResponse("lookup_tables.html", {"request": request})


@app.get("/api/lookups/catalog")
async def lookups_catalog_api(db: AsyncSession = Depends(get_db)):
    counts: dict[str, int] = {}
    for tname in LOOKUP_REGISTRY:
        res = await db.execute(text(f"SELECT COUNT(*) FROM {tname}"))
        counts[tname] = int(res.scalar() or 0)

    tables = []
    for tname, meta in LOOKUP_REGISTRY.items():
        tables.append({
            "key": tname,
            "group": meta["group"],
            "title_en": meta["title_en"],
            "title_ar": meta["title_ar"],
            "row_count": counts.get(tname, 0),
            "pk": meta["pk"],
            "auto_pk": meta.get("auto_pk", False),
        })
    return {"groups": LOOKUP_GROUPS, "tables": tables}


@app.get("/api/lookups/{table_key}")
async def lookups_table_rows_api(
    table_key: str,
    q: str = "",
    page: int = 1,
    page_size: int = 25,
    db: AsyncSession = Depends(get_db),
):
    meta = LOOKUP_REGISTRY.get(table_key)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Unknown lookup table '{table_key}'.")

    cols = meta["columns"]
    col_names = [c["name"] for c in cols]
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    offset = (page - 1) * page_size

    # Load FK options for dropdown columns
    fk_options: dict[str, list[dict]] = {}
    fk_maps: dict[str, dict[Any, str]] = {}
    for c in cols:
        if c["type"] == "fk":
            fk_res = await db.execute(text(f"SELECT {c['fk_val']} AS val, {c['fk_lbl']} AS lbl FROM {c['fk_table']} ORDER BY {c['fk_val']}"))
            opts = [{"value": r.val, "label": f"{r.val} — {r.lbl}"} for r in fk_res.fetchall()]
            fk_options[c["name"]] = opts
            fk_maps[c["name"]] = {o["value"]: o["label"] for o in opts}

    where_sql = "1=1"
    params: dict[str, Any] = {"lim": page_size, "off": offset}
    q_clean = (q or "").strip()
    if q_clean:
        params["q"] = f"%{q_clean}%"
        like_parts = [f"CAST({cn} AS TEXT) ILIKE :q" for cn in col_names]
        where_sql = "(" + " OR ".join(like_parts) + ")"

    cnt_res = await db.execute(text(f"SELECT COUNT(*) FROM {table_key} WHERE {where_sql}"), params)
    total = int(cnt_res.scalar() or 0)

    sel_sql = f"SELECT {', '.join(col_names)} FROM {table_key} WHERE {where_sql} ORDER BY {meta['order_by']} LIMIT :lim OFFSET :off"
    rows_res = await db.execute(text(sel_sql), params)
    rows = []
    for r in rows_res.fetchall():
        d = dict(r._mapping)
        for c in cols:
            cn = c["name"]
            v = d.get(cn)
            if isinstance(v, (date, datetime)):
                d[cn] = v.isoformat()[:10]
            elif c["type"] == "float" and v is not None:
                d[cn] = round(float(v), 3)
            elif c["type"] == "bool_select" and v is not None:
                d[cn] = "true" if bool(v) else "false"
            if c["type"] == "fk" and v is not None:
                d[cn + "__label"] = fk_maps.get(cn, {}).get(v, str(v))
        rows.append(d)

    return {
        "table_key": table_key,
        "meta": {
            "title_en": meta["title_en"],
            "title_ar": meta["title_ar"],
            "pk": meta["pk"],
            "auto_pk": meta.get("auto_pk", False),
            "singleton": meta.get("singleton", False),
            "columns": cols,
        },
        "fk_options": fk_options,
        "rows": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


@app.post("/api/lookups/{table_key}/save")
async def lookups_table_save_api(table_key: str, request: Request, db: AsyncSession = Depends(get_db)):
    meta = LOOKUP_REGISTRY.get(table_key)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Unknown lookup table '{table_key}'.")

    payload = await request.json()
    is_new = bool(payload.get("is_new", False))
    if is_new and meta.get("singleton"):
        raise HTTPException(status_code=403, detail="This is a single-row setup table; adding new records is not allowed. / هذا الجدول سجل واحد فقط ولا يسمح بإضافة سجلات جديدة.")
    rec = payload.get("record") or {}
    cols = meta["columns"]
    pk_cols = meta["pk"]

    values: dict[str, Any] = {}
    for c in cols:
        cn = c["name"]
        raw_v = rec.get(cn)
        coerced = _coerce_lookup_val(c, raw_v)
        if coerced is None and "default" in c and is_new:
            coerced = c["default"]
        if is_new and c.get("pk") and meta.get("auto_pk") and coerced is None:
            # Auto-generate next PK safely
            if meta.get("pk_is_str"):
                mx = await db.execute(text(f"SELECT COALESCE(MAX(CASE WHEN {cn} ~ '^[0-9]+$' THEN {cn}::int ELSE 0 END), 0) + 1 FROM {table_key}"))
                coerced = str(int(mx.scalar() or 1))
            else:
                mx = await db.execute(text(f"SELECT COALESCE(MAX({cn}), 0) + 1 FROM {table_key}"))
                coerced = int(mx.scalar() or 1)
        if c.get("required") and coerced is None:
            raise HTTPException(status_code=400, detail=f"Field '{c['label']}' is required. / الحقل '{c['label']}' إلزامي.")
        values[cn] = coerced

    try:
        if is_new:
            col_list = ", ".join(values.keys())
            val_list = ", ".join(f":{k}" for k in values.keys())
            await db.execute(text(f"INSERT INTO {table_key} ({col_list}) VALUES ({val_list})"), values)
        else:
            set_cols = [c["name"] for c in cols if c["name"] not in pk_cols]
            if not set_cols:
                raise HTTPException(status_code=400, detail="No editable columns on this table.")
            set_sql = ", ".join(f"{k} = :{k}" for k in set_cols)
            where_sql = " AND ".join(f"{k} = :pk_{k}" for k in pk_cols)
            upd_params = {k: values[k] for k in set_cols}
            for k in pk_cols:
                orig_pk = payload.get("original_pk", {}).get(k, values[k])
                c_meta = next(c for c in cols if c["name"] == k)
                upd_params[f"pk_{k}"] = _coerce_lookup_val(c_meta, orig_pk)
            res = await db.execute(text(f"UPDATE {table_key} SET {set_sql} WHERE {where_sql}"), upd_params)
            if res.rowcount == 0:
                raise HTTPException(status_code=404, detail="Record not found.")
        await db.commit()
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        err_str = str(e).lower()
        if "unique" in err_str or "duplicate" in err_str:
            raise HTTPException(status_code=409, detail="This code already exists! Please use a unique code. / هذا الكود موجود بالفعل.")
        raise HTTPException(status_code=400, detail=f"Database error: {str(e)[:220]}")

    return {"status": "success", "message": "Lookup record saved successfully! / تم حفظ السجل بنجاح."}


@app.post("/api/lookups/{table_key}/delete")
async def lookups_table_delete_api(table_key: str, request: Request, db: AsyncSession = Depends(get_db)):
    meta = LOOKUP_REGISTRY.get(table_key)
    if not meta:
        raise HTTPException(status_code=404, detail=f"Unknown lookup table '{table_key}'.")
    if meta.get("singleton"):
        raise HTTPException(status_code=403, detail="Deleting the setup record is not allowed. / لا يمكن حذف سجل الإعدادات.")

    payload = await request.json()
    pk_vals = payload.get("pk") or {}
    cols = meta["columns"]
    pk_cols = meta["pk"]

    where_parts = []
    params: dict[str, Any] = {}
    for k in pk_cols:
        c_meta = next(c for c in cols if c["name"] == k)
        v = _coerce_lookup_val(c_meta, pk_vals.get(k))
        if v is None:
            raise HTTPException(status_code=400, detail=f"Missing primary key '{k}'.")
        where_parts.append(f"{k} = :pk_{k}")
        params[f"pk_{k}"] = v

    try:
        res = await db.execute(text(f"DELETE FROM {table_key} WHERE {' AND '.join(where_parts)}"), params)
        await db.commit()
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Record not found.")
    except HTTPException:
        await db.rollback()
        raise
    except Exception as e:
        await db.rollback()
        err_str = str(e).lower()
        if "foreign key" in err_str or "violates" in err_str or "23503" in err_str:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete this record because it is currently used by existing ERP data! / لا يمكن حذف هذا السجل لأنه مرتبط ببيانات فعلية في النظام."
            )
        raise HTTPException(status_code=400, detail=f"Cannot delete record: {str(e)[:200]}")

    return {"status": "success", "message": "Lookup record deleted successfully! / تم حذف السجل بنجاح."}
