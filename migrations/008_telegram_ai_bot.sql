-- Migration 008: Telegram Executive Bot Users, BOARD Role & AI Audit Log
-- Safe, additive, idempotent migration (PostgreSQL 16)

-- 1. Ensure BOARD role exists in sys_roles
SELECT setval(pg_get_serial_sequence('sys_roles', 'role_id'), COALESCE((SELECT MAX(role_id) FROM sys_roles), 1), true);
INSERT INTO sys_roles (role_code, role_name_ar, role_name_en, permissions, is_active)
SELECT 'BOARD', 'مجلس الإدارة', 'Board of Directors',
       '{"about":"view","so_dashboard":"view","cash_dashboard":"view","reports":"view","cash_reports":"view","reports_matrix":"view","messages":"edit","can_edit":false}'::jsonb,
       TRUE
WHERE NOT EXISTS (SELECT 1 FROM sys_roles WHERE UPPER(role_code) = 'BOARD');

-- 2. Authorized Telegram Bot Users (strict Chat ID whitelist mapped to ERP roles)
CREATE TABLE IF NOT EXISTS sys_telegram_users (
    chat_id         BIGINT PRIMARY KEY,
    username        VARCHAR(60),
    display_name    VARCHAR(100) NOT NULL,
    role_code       VARCHAR(30) NOT NULL DEFAULT 'BOARD',
    active_role     VARCHAR(30),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at    TIMESTAMPTZ
);

-- 3. AI & Bot Query Audit Log
CREATE TABLE IF NOT EXISTS sys_ai_audit_log (
    log_id          BIGSERIAL PRIMARY KEY,
    chat_id         BIGINT,
    display_name    VARCHAR(100),
    role_used       VARCHAR(30),
    query_key       VARCHAR(80) NOT NULL,
    summary_text    TEXT,
    ai_model        VARCHAR(60),
    ai_status       VARCHAR(30),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ai_audit_created ON sys_ai_audit_log (created_at DESC);
