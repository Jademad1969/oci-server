-- =================================================================================
-- 018. Delete All Rent Vouchers & Rent Lookup Bands (Cash Donations Module)
-- =================================================================================
-- Removes:
--   1. All rent receipts from vouch_history and vouch_mstr
--      (band_det_cd IN (8, 9, 27, 28, 29, 32) or any band matching Rent / إيجار)
--   2. The rent sub-bands from lkp_band_details
--   3. The rent master bands from lkp_band_master
--      (band_cd IN (7, 8, 13, 14, 15, 18) or any band matching Rent / إيجار)
-- Idempotent and safe to run inside a single transaction.
-- =================================================================================

BEGIN;

-- 1. Delete rent vouchers from history archive first
DELETE FROM vouch_history
WHERE band_det_cd IN (8, 9, 27, 28, 29, 32)
   OR band_det_cd IN (
       SELECT band_det_cd
       FROM lkp_band_details
       WHERE band_cd IN (7, 8, 13, 14, 15, 18)
          OR COALESCE(band_det_edesc, '') ~* '\mrent\M'
          OR COALESCE(band_det_desc, '')  ~* '\mrent\M'
          OR COALESCE(band_det_desc, '')  LIKE '%إيجار%'
          OR COALESCE(band_det_desc, '')  LIKE '%ايجار%'
   );

-- 2. Delete rent vouchers from vouch_mstr (must precede lkp_band_details due to FK)
DELETE FROM vouch_mstr
WHERE band_det_cd IN (8, 9, 27, 28, 29, 32)
   OR band_det_cd IN (
       SELECT band_det_cd
       FROM lkp_band_details
       WHERE band_cd IN (7, 8, 13, 14, 15, 18)
          OR COALESCE(band_det_edesc, '') ~* '\mrent\M'
          OR COALESCE(band_det_desc, '')  ~* '\mrent\M'
          OR COALESCE(band_det_desc, '')  LIKE '%إيجار%'
          OR COALESCE(band_det_desc, '')  LIKE '%ايجار%'
   );

-- 3. Delete rent sub-bands from lkp_band_details (must precede lkp_band_master due to FK)
DELETE FROM lkp_band_details
WHERE band_det_cd IN (8, 9, 27, 28, 29, 32)
   OR band_cd IN (7, 8, 13, 14, 15, 18)
   OR COALESCE(band_det_edesc, '') ~* '\mrent\M'
   OR COALESCE(band_det_desc, '')  ~* '\mrent\M'
   OR COALESCE(band_det_desc, '')  LIKE '%إيجار%'
   OR COALESCE(band_det_desc, '')  LIKE '%ايجار%';

-- 4. Delete rent master bands from lkp_band_master
DELETE FROM lkp_band_master m
WHERE (
    m.band_cd IN (7, 8, 13, 14, 15, 18)
    OR COALESCE(m.band_edesc, '') ~* '\mrent\M'
    OR COALESCE(m.band_desc, '')  ~* '\mrent\M'
    OR COALESCE(m.band_desc, '')  LIKE '%إيجار%'
    OR COALESCE(m.band_desc, '')  LIKE '%ايجار%'
)
AND NOT EXISTS (
    SELECT 1 FROM lkp_band_details d WHERE d.band_cd = m.band_cd
);

COMMIT;
