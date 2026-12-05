-- =================================================================================
-- Migration 015: Self-Service Donor Contact Update Requests (Staging Table)
--                48-hour single-use links, CPR-last-4 or 4-digit PIN verification,
--                Manager-only approval workflow before updating donor_master.
-- =================================================================================
BEGIN;

CREATE TABLE IF NOT EXISTS donor_contact_update_requests (
    request_id        SERIAL PRIMARY KEY,
    donor_no          INT NOT NULL REFERENCES donor_master(donor_no),
    token             VARCHAR(64) NOT NULL UNIQUE,
    verify_mode       VARCHAR(10) NOT NULL DEFAULT 'pin', -- 'cpr' or 'pin'
    pin_code          VARCHAR(10),
    failed_attempts   SMALLINT NOT NULL DEFAULT 0,
    status            VARCHAR(20) NOT NULL DEFAULT 'LINK_SENT', -- LINK_SENT, PENDING, APPROVED, REJECTED
    expires_at        TIMESTAMP WITH TIME ZONE NOT NULL,
    created_by        VARCHAR(30) NOT NULL,
    created_at        TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    submitted_at      TIMESTAMP WITH TIME ZONE,
    submitted_ip      VARCHAR(64),
    new_tel1          VARCHAR(30),
    new_tel2          VARCHAR(30),
    new_mobile        VARCHAR(30),
    new_cpr           VARCHAR(20),
    new_address_type  SMALLINT,
    new_flat          INT,
    new_building      VARCHAR(30),
    new_road          VARCHAR(30),
    new_block         INT,
    new_p_box         INT,
    donor_notes       VARCHAR(300),
    reviewed_by       VARCHAR(30),
    reviewed_at       TIMESTAMP WITH TIME ZONE,
    review_note       VARCHAR(250)
);

CREATE INDEX IF NOT EXISTS idx_contact_upd_status ON donor_contact_update_requests(status, submitted_at DESC);
CREATE INDEX IF NOT EXISTS idx_contact_upd_donor  ON donor_contact_update_requests(donor_no, created_at DESC);

COMMIT;
