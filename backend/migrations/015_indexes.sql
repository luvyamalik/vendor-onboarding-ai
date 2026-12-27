-- 015_indexes.sql
-- Lookup indexes from architecture section 4.16. Unique indexes were created
-- with their tables.

CREATE INDEX submissions_status_submitted_at_idx
    ON submissions (status, submitted_at);

CREATE INDEX processing_jobs_status_available_at_idx
    ON processing_jobs (status, available_at);

CREATE INDEX audit_events_submission_id_created_at_idx
    ON audit_events (submission_id, created_at);
