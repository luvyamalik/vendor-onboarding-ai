-- 016_worker_heartbeats.sql
-- Phase 7 additive table. processing_jobs stores job locks, not an idle worker
-- heartbeat that the API process can read. Architecture GET /api/health/worker
-- needs the last heartbeat age across separate API and worker processes.

CREATE TABLE IF NOT EXISTS worker_heartbeats (
    worker_id text PRIMARY KEY,
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    state text NOT NULL,
    last_job_id uuid,
    last_successful_job_id uuid,
    last_job_duration_ms integer,
    jobs_completed integer NOT NULL DEFAULT 0,
    jobs_failed integer NOT NULL DEFAULT 0,
    CONSTRAINT worker_heartbeats_state_check CHECK (
        state IN ('running', 'idle', 'stopping', 'stopped')
    ),
    CONSTRAINT worker_heartbeats_jobs_completed_check CHECK (jobs_completed >= 0),
    CONSTRAINT worker_heartbeats_jobs_failed_check CHECK (jobs_failed >= 0),
    CONSTRAINT worker_heartbeats_duration_check CHECK (
        last_job_duration_ms IS NULL OR last_job_duration_ms >= 0
    )
);
