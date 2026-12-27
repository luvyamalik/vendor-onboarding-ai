-- 012_validation_checks.sql

CREATE TABLE validation_checks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id uuid NOT NULL REFERENCES submissions (id),
    attempt integer NOT NULL,
    check_code text NOT NULL,
    category text NOT NULL,
    status text NOT NULL,
    severity text NOT NULL,
    field_name text,
    source_a text,
    source_b text,
    value_a text,
    value_b text,
    normalized_a text,
    normalized_b text,
    match_result text,
    message text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT validation_checks_submission_attempt_code_unique UNIQUE (submission_id, attempt, check_code),
    CONSTRAINT validation_checks_attempt_check CHECK (attempt >= 1),
    CONSTRAINT validation_checks_category_check CHECK (
        category IN ('mandatory', 'format', 'document', 'extraction', 'cross_check', 'duplicate')
    ),
    CONSTRAINT validation_checks_status_check CHECK (
        status IN ('pass', 'fail', 'needs_review', 'skipped')
    ),
    CONSTRAINT validation_checks_severity_check CHECK (
        severity IN ('info', 'pending', 'reject')
    ),
    CONSTRAINT validation_checks_match_result_check CHECK (
        match_result IS NULL
        OR match_result IN ('exact', 'minor_variation', 'uncertain', 'mismatch')
    )
);
