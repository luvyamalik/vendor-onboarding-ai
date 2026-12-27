-- 004_submissions.sql
-- Immutable submitted snapshot. form_payload and submitted identity columns
-- cannot change after insert. Status, decision, and processing fields may change.

CREATE TABLE submissions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vendor_id uuid NOT NULL REFERENCES vendors (id),
    version integer NOT NULL,
    previous_submission_id uuid REFERENCES submissions (id),
    status text NOT NULL,
    processing_stage text NOT NULL,
    form_payload jsonb NOT NULL,
    submitted_legal_name text NOT NULL,
    submitted_pan text NOT NULL,
    submitted_gstin text NOT NULL,
    submitted_cin text NOT NULL,
    submitted_account_number text NOT NULL,
    decision text,
    decision_source text,
    needs_human_review boolean NOT NULL DEFAULT false,
    explanation text,
    vendor_message text,
    correction_fields jsonb,
    submitted_by uuid NOT NULL REFERENCES users (id),
    submitted_at timestamptz NOT NULL DEFAULT now(),
    decided_at timestamptz,
    processing_error text,
    current_attempt integer NOT NULL DEFAULT 1,
    CONSTRAINT submissions_vendor_version_unique UNIQUE (vendor_id, version),
    CONSTRAINT submissions_version_check CHECK (version >= 1),
    CONSTRAINT submissions_current_attempt_check CHECK (current_attempt >= 1),
    CONSTRAINT submissions_status_check CHECK (
        status IN (
            'uploading',
            'upload_failed',
            'queued',
            'processing',
            'approved',
            'pending',
            'rejected',
            'failed'
        )
    ),
    CONSTRAINT submissions_processing_stage_check CHECK (
        processing_stage IN (
            'queued',
            'extracting',
            'interpreting',
            'validating',
            'deciding',
            'completed'
        )
    ),
    CONSTRAINT submissions_decision_check CHECK (
        decision IS NULL
        OR decision IN ('approved', 'pending', 'rejected')
    ),
    CONSTRAINT submissions_decision_source_check CHECK (
        decision_source IS NULL
        OR decision_source IN ('engine', 'admin')
    ),
    CONSTRAINT submissions_pan_uppercase CHECK (submitted_pan = upper(submitted_pan)),
    CONSTRAINT submissions_gstin_uppercase CHECK (submitted_gstin = upper(submitted_gstin)),
    CONSTRAINT submissions_cin_uppercase CHECK (submitted_cin = upper(submitted_cin)),
    CONSTRAINT submissions_account_digits CHECK (submitted_account_number ~ '^[0-9]{9,18}$'),
    CONSTRAINT submissions_previous_not_self CHECK (
        previous_submission_id IS NULL
        OR previous_submission_id <> id
    )
);

CREATE OR REPLACE FUNCTION forbid_submission_snapshot_mutation()
RETURNS trigger AS $$
BEGIN
    IF NEW.vendor_id IS DISTINCT FROM OLD.vendor_id
        OR NEW.version IS DISTINCT FROM OLD.version
        OR NEW.previous_submission_id IS DISTINCT FROM OLD.previous_submission_id
        OR NEW.form_payload IS DISTINCT FROM OLD.form_payload
        OR NEW.submitted_legal_name IS DISTINCT FROM OLD.submitted_legal_name
        OR NEW.submitted_pan IS DISTINCT FROM OLD.submitted_pan
        OR NEW.submitted_gstin IS DISTINCT FROM OLD.submitted_gstin
        OR NEW.submitted_cin IS DISTINCT FROM OLD.submitted_cin
        OR NEW.submitted_account_number IS DISTINCT FROM OLD.submitted_account_number
        OR NEW.submitted_by IS DISTINCT FROM OLD.submitted_by
        OR NEW.submitted_at IS DISTINCT FROM OLD.submitted_at
    THEN
        RAISE EXCEPTION 'submission snapshot columns are immutable';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER submissions_snapshot_immutable
    BEFORE UPDATE ON submissions
    FOR EACH ROW
    EXECUTE FUNCTION forbid_submission_snapshot_mutation();
