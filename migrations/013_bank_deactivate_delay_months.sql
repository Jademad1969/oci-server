-- =================================================================================
-- Migration 013: Add per-bank deactivation delay limit (default 6 months) to lkp_banks
-- =================================================================================
BEGIN;

ALTER TABLE lkp_banks
    ADD COLUMN IF NOT EXISTS deactivate_delay_months SMALLINT NOT NULL DEFAULT 6;

COMMIT;
