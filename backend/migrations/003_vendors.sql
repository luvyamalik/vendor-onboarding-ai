-- 003_vendors.sql
-- Lifecycle record only. Approved legal identity lives in vendor_master.
-- current_submission_id is created without a foreign key. The FK is added in 005
-- after submissions exists.

CREATE TABLE vendors (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    current_status text,
    current_submission_id uuid,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT vendors_current_status_check CHECK (
        current_status IS NULL
        OR current_status IN (
            'uploading',
            'upload_failed',
            'queued',
            'processing',
            'approved',
            'pending',
            'rejected',
            'failed'
        )
    )
);

ALTER TABLE users
    ADD CONSTRAINT users_vendor_id_fkey
    FOREIGN KEY (vendor_id) REFERENCES vendors (id);
