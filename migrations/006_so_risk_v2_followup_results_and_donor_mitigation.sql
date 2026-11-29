-- =================================================================================
-- Migration 006: Standing Orders Risk Scoring V2
--   1. Per-SO grace period, inactive SO multiplier, and donor healthy-SO discount
--   2. Follow-up result risk weights & multipliers in lkp_follow_results
-- =================================================================================
BEGIN;

-- 1. Extend so_risk_config with V2 parameters
ALTER TABLE so_risk_config
    ADD COLUMN IF NOT EXISTS grace_delay_months SMALLINT NOT NULL DEFAULT 2
        CHECK (grace_delay_months BETWEEN 0 AND 12);

ALTER TABLE so_risk_config
    ADD COLUMN IF NOT EXISTS inactive_so_multiplier NUMERIC(4,2) NOT NULL DEFAULT 0.50
        CHECK (inactive_so_multiplier BETWEEN 0.00 AND 1.00);

ALTER TABLE so_risk_config
    ADD COLUMN IF NOT EXISTS healthy_so_max_discount_pct SMALLINT NOT NULL DEFAULT 30
        CHECK (healthy_so_max_discount_pct BETWEEN 0 AND 80);

-- 2. Extend lkp_follow_results with dynamic risk scoring metadata
ALTER TABLE lkp_follow_results
    ADD COLUMN IF NOT EXISTS risk_subscore SMALLINT NOT NULL DEFAULT 55
        CHECK (risk_subscore BETWEEN 0 AND 100);

ALTER TABLE lkp_follow_results
    ADD COLUMN IF NOT EXISTS risk_multiplier NUMERIC(4,2) NOT NULL DEFAULT 1.00
        CHECK (risk_multiplier BETWEEN 0.00 AND 1.50);

ALTER TABLE lkp_follow_results
    ADD COLUMN IF NOT EXISTS risk_escalates_on_stale BOOLEAN NOT NULL DEFAULT TRUE;

-- 3. Seed intelligent defaults by semantic match (works across both migrated & fresh DBs)
-- 3a. No Answer / لم يرد -> stays high (90)
UPDATE lkp_follow_results
SET risk_subscore = 90, risk_multiplier = 1.00, risk_escalates_on_stale = TRUE
WHERE UPPER(COALESCE(result_enm, '')) LIKE '%NO ANSWER%'
   OR COALESCE(result_nm, '') LIKE '%لم يرد%';

-- 3b. Will Continue / Increase Amt / Promised to Update -> low (15) while fresh/before next_followup_date, escalates if overdue/stale
UPDATE lkp_follow_results
SET risk_subscore = 15, risk_multiplier = 1.00, risk_escalates_on_stale = TRUE
WHERE UPPER(COALESCE(result_enm, '')) LIKE '%WILL CONTINUE%'
   OR UPPER(COALESCE(result_enm, '')) LIKE '%INCRE%'
   OR UPPER(COALESCE(result_enm, '')) LIKE '%PROMIS%'
   OR COALESCE(result_nm, '') LIKE '%سوف يستمر%'
   OR COALESCE(result_nm, '') LIKE '%زيادة%'
   OR COALESCE(result_nm, '') LIKE '%وعد%';

-- 3c. Will Stop / Cancelled -> major reduction (multiplier 0.20, subscore 10, no escalation)
UPDATE lkp_follow_results
SET risk_subscore = 10, risk_multiplier = 0.20, risk_escalates_on_stale = FALSE
WHERE UPPER(COALESCE(result_enm, '')) LIKE '%WILL STOP%'
   OR UPPER(COALESCE(result_enm, '')) LIKE '%CANCEL%'
   OR COALESCE(result_nm, '') LIKE '%لن يستمر%'
   OR COALESCE(result_nm, '') LIKE '%اعتذر%';

-- 3d. Number Not In Use / Wrong Number -> lower than No Answer (40), no stale escalation
UPDATE lkp_follow_results
SET risk_subscore = 40, risk_multiplier = 1.00, risk_escalates_on_stale = FALSE
WHERE UPPER(COALESCE(result_enm, '')) LIKE '%NOT IN USE%'
   OR UPPER(COALESCE(result_enm, '')) LIKE '%WRONG%'
   OR COALESCE(result_nm, '') LIKE '%غير مستعمل%'
   OR COALESCE(result_nm, '') LIKE '%خطأ%'
   OR COALESCE(result_nm, '') LIKE '%غير صحيح%';

-- 3e. Others -> neutral (55), escalates if stale
UPDATE lkp_follow_results
SET risk_subscore = 55, risk_multiplier = 1.00, risk_escalates_on_stale = TRUE
WHERE UPPER(COALESCE(result_enm, '')) LIKE '%OTHER%'
   OR COALESCE(result_nm, '') LIKE '%أخرى%';

COMMIT;
