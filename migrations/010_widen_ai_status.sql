-- Migration 010: Widen sys_ai_audit_log.ai_status to VARCHAR(80)
-- Prevents StringDataRightTruncationError when fallback model names (e.g. CACHE:gemini-3.1-flash-lite-preview) exceed 30 chars.
-- Safe, idempotent migration (PostgreSQL 16).

ALTER TABLE sys_ai_audit_log
    ALTER COLUMN ai_status TYPE VARCHAR(80);
