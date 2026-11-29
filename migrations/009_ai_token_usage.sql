-- Migration 009: Track exact Gemini API token usage in sys_ai_audit_log
-- Safe, additive, idempotent migration (PostgreSQL 16)

ALTER TABLE sys_ai_audit_log
    ADD COLUMN IF NOT EXISTS prompt_tokens   INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS output_tokens   INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS thinking_tokens INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS total_tokens    INTEGER NOT NULL DEFAULT 0;
