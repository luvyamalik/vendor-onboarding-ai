-- 013_audit_events.sql
-- Append-only audit trail. Payloads must store masked identifiers or HMAC hashes,
-- never a full PAN, GSTIN, CIN, or bank account number. Masking is an application
-- rule; the database enforces append-only writes and dedupe_key uniqueness.

CREATE TABLE audit_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vendor_id uuid NOT NULL REFERENCES vendors (id),
    submission_id uuid REFERENCES submissions (id),
    event_type text NOT NULL,
    actor_type text NOT NULL,
    actor_id uuid,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    dedupe_key text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT audit_events_dedupe_key_unique UNIQUE (dedupe_key),
    CONSTRAINT audit_events_actor_type_check CHECK (
        actor_type IN ('vendor', 'system', 'admin', 'worker')
    ),
    CONSTRAINT audit_events_payload_object_check CHECK (jsonb_typeof(payload) = 'object')
);

CREATE OR REPLACE FUNCTION forbid_audit_mutation()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_events_no_update
    BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW
    EXECUTE FUNCTION forbid_audit_mutation();
