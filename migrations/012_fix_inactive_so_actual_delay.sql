-- =================================================================================
-- Migration 012: Accurate actual_delay_months for Inactive Standing Orders
--                whose deactive_date is NULL (legacy Oracle records)
-- =================================================================================
BEGIN;

-- 1. Track MAX(month_year) in so_payment_summary (zero extra cost in views)
ALTER TABLE so_payment_summary
    ADD COLUMN IF NOT EXISTS last_trans_month DATE;

UPDATE so_payment_summary s
SET last_trans_month = sub.max_month
FROM (
    SELECT so_id, MAX(month_year) AS max_month
    FROM money_trans
    GROUP BY so_id
) sub
WHERE s.so_id = sub.so_id;

-- 2. Keep last_trans_month synced automatically via trigger helper
CREATE OR REPLACE FUNCTION fn_refresh_so_payment_summary_for_ids(p_so_ids INT[])
RETURNS VOID AS $$
BEGIN
    IF p_so_ids IS NULL OR array_length(p_so_ids, 1) IS NULL THEN
        RETURN;
    END IF;

    INSERT INTO so_payment_summary (so_id, last_paid_month, last_trans_month, paid_count, unpaid_count)
    SELECT
        u.so_id,
        MAX(m.month_year) FILTER (WHERE m.status_no = 1) AS last_paid_month,
        MAX(m.month_year) AS last_trans_month,
        COUNT(m.so_id) FILTER (WHERE m.status_no = 1) AS paid_count,
        COUNT(m.so_id) FILTER (WHERE m.status_no <> 1) AS unpaid_count
    FROM (SELECT DISTINCT unnest(p_so_ids) AS so_id) u
    LEFT JOIN money_trans m ON m.so_id = u.so_id
    GROUP BY u.so_id
    ON CONFLICT (so_id) DO UPDATE SET
        last_paid_month  = EXCLUDED.last_paid_month,
        last_trans_month = EXCLUDED.last_trans_month,
        paid_count       = EXCLUDED.paid_count,
        unpaid_count     = EXCLUDED.unpaid_count;
END;
$$ LANGUAGE plpgsql;

-- 3. Update vw_standing_orders_summary:
--    For Inactive SOs (status_no = 2) with NULL deactive_date, cap actual_delay_months
--    at the last generated transaction month instead of CURRENT_DATE.
CREATE OR REPLACE VIEW vw_standing_orders_summary AS
SELECT 
    i.so_id,
    i.donor_no,
    d.donor_name,
    COALESCE(NULLIF(TRIM(d.donor_ename), ''), d.donor_name) AS donor_ename,
    d.donor_cpr,
    d.status_no AS donor_status_no,
    d.donor_tel1,
    d.donor_tel2,
    d.donor_mobile,
    i.item_no,
    i.item_no2,
    c.item_desc,
    COALESCE(NULLIF(TRIM(c.item_e_desc), ''), c.item_desc) AS item_e_desc,
    i.donation_start_date,
    i.donation_expected_edate,
    i.monthly_pay,
    i.bank2_cd,
    b.bank_desc,
    COALESCE(NULLIF(TRIM(b.bank_e_desc), ''), b.bank_desc) AS bank_e_desc,
    i.donor_acc_no,
    i.sort_field,
    i.alt_so_code,
    i.through_form,
    i.status_no,
    i.deactive_date,
    lp.last_paid_month,
    COALESCE(lp.paid_count, 0) AS paid_installments_count,
    COALESCE(lp.unpaid_count, 0) AS unpaid_installments_count,
    GREATEST(0, (
        EXTRACT(YEAR FROM AGE(
            DATE_TRUNC('month',
                CASE
                    WHEN i.status_no = 2 AND i.deactive_date IS NOT NULL THEN i.deactive_date::timestamp
                    WHEN i.status_no = 2 AND lp.last_trans_month IS NOT NULL AND lp.last_paid_month IS NULL THEN (lp.last_trans_month + INTERVAL '1 month')
                    WHEN i.status_no = 2 AND lp.last_trans_month IS NOT NULL THEN lp.last_trans_month::timestamp
                    ELSE CURRENT_DATE::timestamp
                END
            ),
            DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date)::timestamp)
        )) * 12 +
        EXTRACT(MONTH FROM AGE(
            DATE_TRUNC('month',
                CASE
                    WHEN i.status_no = 2 AND i.deactive_date IS NOT NULL THEN i.deactive_date::timestamp
                    WHEN i.status_no = 2 AND lp.last_trans_month IS NOT NULL AND lp.last_paid_month IS NULL THEN (lp.last_trans_month + INTERVAL '1 month')
                    WHEN i.status_no = 2 AND lp.last_trans_month IS NOT NULL THEN lp.last_trans_month::timestamp
                    ELSE CURRENT_DATE::timestamp
                END
            ),
            DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date)::timestamp)
        ))
    )::int) AS actual_delay_months,
    GREATEST(0, (
        EXTRACT(YEAR FROM AGE(DATE_TRUNC('month', CURRENT_DATE), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date)))) * 12 +
        EXTRACT(MONTH FROM AGE(DATE_TRUNC('month', CURRENT_DATE), DATE_TRUNC('month', COALESCE(lp.last_paid_month, i.donation_start_date))))
    )::int) AS virtual_delay_months,
    CASE 
        WHEN lp.last_paid_month IS NULL THEN 'Never Paid'
        ELSE ''
    END AS payment_notes,
    COALESCE(dc.total_so_count, 0) AS donor_total_so_count,
    COALESCE(dc.active_so_count, 0) AS donor_active_so_count,
    lf.last_call_date,
    lf.last_call_by,
    COALESCE(lf.last_result_enm, 'No Follow-up') AS last_followup_result,
    COALESCE(lf.last_reason_enm, '-') AS last_delay_reason,
    COALESCE(lf.last_method_enm, '-') AS last_contact_method,
    COALESCE(lf.last_call_notes, '') AS last_followup_notes,
    CASE 
        WHEN lf.last_call_date IS NOT NULL THEN 
            TO_CHAR(lf.last_call_date, 'YYYY-MM-DD') || ' [' || lf.last_method_enm || ' - ' || lf.last_call_by || ']: ' || 
            COALESCE(lf.last_result_enm, '') || ' (Reason: ' || COALESCE(lf.last_reason_enm, 'N/A') || ')'
        ELSE 'No Follow-up'
    END AS last_followup_summary,
    COALESCE(lf.total_followups_count, 0) AS has_followup
FROM donor_item i
JOIN donor_master d ON i.donor_no = d.donor_no
LEFT JOIN lkp_banks b ON i.bank2_cd = b.bank_cd
LEFT JOIN lkp_charity_items c ON i.item_no = c.item_cd
LEFT JOIN so_payment_summary lp ON i.so_id = lp.so_id
LEFT JOIN (
    SELECT 
        donor_no,
        COUNT(*) AS total_so_count,
        COUNT(*) FILTER (WHERE status_no = 1) AS active_so_count
    FROM donor_item
    GROUP BY donor_no
) dc ON i.donor_no = dc.donor_no
LEFT JOIN (
    SELECT DISTINCT ON (f.donor_no)
        f.donor_no,
        f.call_date AS last_call_date,
        f.call_by AS last_call_by,
        COALESCE(NULLIF(TRIM(r.result_enm), ''), r.result_nm) AS last_result_enm,
        COALESCE(NULLIF(TRIM(dr.reason_enm), ''), dr.reason_nm) AS last_reason_enm,
        CASE COALESCE(f.contact_method, 1)
            WHEN 1 THEN 'Call'
            WHEN 2 THEN 'SMS'
            WHEN 3 THEN 'Email'
            WHEN 4 THEN 'WhatsApp'
            ELSE 'Call'
        END AS last_method_enm,
        f.call_result_notes AS last_call_notes,
        COUNT(*) OVER (PARTITION BY f.donor_no) AS total_followups_count
    FROM donor_followup f
    LEFT JOIN lkp_follow_results r ON f.call_result_cd = r.result_cd
    LEFT JOIN lkp_delay_reasons dr ON f.delay_reason_cd = dr.reason_cd
    ORDER BY f.donor_no, f.call_date DESC, f.trans_id DESC
) lf ON i.donor_no = lf.donor_no;

COMMIT;
