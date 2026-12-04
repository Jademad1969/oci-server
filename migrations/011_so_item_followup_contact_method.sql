-- =================================================================================
-- Migration 011: Add contact_method to donor_item_followup (separate SMS & WhatsApp)
-- contact_method codes:
--   1 = Phone Call
--   2 = SMS
--   3 = Email
--   4 = WhatsApp
-- =================================================================================
BEGIN;

ALTER TABLE donor_item_followup
    ADD COLUMN IF NOT EXISTS contact_method SMALLINT NOT NULL DEFAULT 1;

COMMIT;
