-- =================================================================================
-- Migration 014: Rebalance SO Risk default weights (Delay 40%, Monthly 35%,
--                Follow-up 15%, Loyalty 10%) and increase Healthy Active SO
--                mitigation max discount to 45%
-- =================================================================================
BEGIN;

UPDATE so_risk_config
SET weight_monthly              = 35,
    weight_delay                = 40,
    weight_loyalty              = 10,
    weight_followup             = 15,
    healthy_so_max_discount_pct = 45,
    updated_by                  = 'SYSTEM',
    updated_at                  = CURRENT_TIMESTAMP
WHERE config_id = 1;

COMMIT;
