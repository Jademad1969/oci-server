-- =================================================================================
-- Migration 017: Per-User Sound Notification Preference (ui_sound)
--                Persisted on sys_users alongside ui_density and ui_theme
-- =================================================================================
BEGIN;

ALTER TABLE sys_users
    ADD COLUMN IF NOT EXISTS ui_sound BOOLEAN NOT NULL DEFAULT true;

COMMIT;
