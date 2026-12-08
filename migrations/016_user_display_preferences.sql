-- =================================================================================
-- Migration 016: Per-User Display Preferences (UI Density / Spacing & Dark Mode)
--                Persisted on sys_users so each user's choices load on every login
-- =================================================================================
BEGIN;

ALTER TABLE sys_users
    ADD COLUMN IF NOT EXISTS ui_density VARCHAR(16) NOT NULL DEFAULT 'normal',
    ADD COLUMN IF NOT EXISTS ui_theme   VARCHAR(16) NOT NULL DEFAULT 'light';

COMMIT;
