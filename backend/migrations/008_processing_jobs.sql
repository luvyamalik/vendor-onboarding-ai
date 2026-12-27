-- 008_processing_jobs.sql
-- Durable Postgres jobs. Only one queued or running job may exist per submission.

CREATE TABLE processing_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id uuid NOT NULL REFERENCES submissions (id),
    attempt integer NOT NULL,
    status text NOT NULL,
    stage text NOT NULL,
    idempotency_key text NOT NULL,
    locked_by text,
    locked_at timestamptz,
    attempts integer NOT NULL DEFAULT 0,
    max_attempts integer NOT NULL DEFAULT 3,
    available_at timestamptz NOT NULL DEFAULT now(),
    timeout_at timestamptz,
    last_error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT processing_jobs_submission_attempt_unique UNIQUE (submission_id, attempt),
    CONSTRAINT processing_jobs_idempotency_key_unique UNIQUE (idempotency_key),
    CONSTRAINT processing_jobs_attempt_check CHECK (attempt >= 1),
    CONSTRAINT processing_jobs_attempts_check CHECK (attempts >= 0),
    CONSTRAINT processing_jobs_max_attempts_check CHECK (max_attempts >= 1),
    CONSTRAINT processing_jobs_status_check CHECK (
        status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')
    ),
    CONSTRAINT processing_jobs_stage_check CHECK (
        stage IN (
            'queued',
            'extracting',
            'interpreting',
            'validating',
            'deciding',
            'completed'
        )
    )
);

CREATE UNIQUE INDEX processing_jobs_one_active_uidx
    ON processing_jobs (submission_id)
    WHERE status IN ('queued', 'running');
