-- 006_vendor_master.sql
-- Approved identity only. PAN, GSTIN, and CIN are unique. Bank account is indexed
-- for lookup and is not unique.

CREATE TABLE vendor_master (
    vendor_id uuid PRIMARY KEY REFERENCES vendors (id),
    legal_name text NOT NULL,
    pan text NOT NULL,
    gstin text NOT NULL,
    cin text NOT NULL,
    bank_account_number text NOT NULL,
    ifsc text NOT NULL,
    registered_address text NOT NULL,
    source_submission_id uuid NOT NULL REFERENCES submissions (id),
    approved_at timestamptz NOT NULL DEFAULT now(),
    approved_by text NOT NULL,
    CONSTRAINT vendor_master_approved_by_check CHECK (approved_by IN ('engine', 'admin')),
    CONSTRAINT vendor_master_pan_uppercase CHECK (pan = upper(pan)),
    CONSTRAINT vendor_master_gstin_uppercase CHECK (gstin = upper(gstin)),
    CONSTRAINT vendor_master_cin_uppercase CHECK (cin = upper(cin)),
    CONSTRAINT vendor_master_ifsc_uppercase CHECK (ifsc = upper(ifsc)),
    CONSTRAINT vendor_master_account_digits CHECK (bank_account_number ~ '^[0-9]{9,18}$'),
    CONSTRAINT vendor_master_pan_format CHECK (pan ~ '^[A-Z]{5}[0-9]{4}[A-Z]$'),
    CONSTRAINT vendor_master_gstin_format CHECK (gstin ~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$'),
    CONSTRAINT vendor_master_cin_format CHECK (cin ~ '^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$'),
    CONSTRAINT vendor_master_ifsc_format CHECK (ifsc ~ '^[A-Z]{4}0[A-Z0-9]{6}$')
);

CREATE UNIQUE INDEX vendor_master_pan_uidx ON vendor_master (pan);
CREATE UNIQUE INDEX vendor_master_gstin_uidx ON vendor_master (gstin);
CREATE UNIQUE INDEX vendor_master_cin_uidx ON vendor_master (cin);
CREATE INDEX vendor_master_account_idx ON vendor_master (bank_account_number);

CREATE OR REPLACE FUNCTION forbid_vendor_master_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'vendor_master is write-once';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER vendor_master_no_update
    BEFORE UPDATE OR DELETE ON vendor_master
    FOR EACH ROW
    EXECUTE FUNCTION forbid_vendor_master_mutation();
