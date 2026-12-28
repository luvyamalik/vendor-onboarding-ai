# Phase 07 — Background Processing and Reliability

**Status:** Completed

Worker and pipeline code lives in the central `backend/` directory. This folder holds Phase 7 documentation and recorded results.

Do not start Phase 8 until Phase 7 is Completed and it is explicitly assigned.

## What was implemented

- Dedicated worker process: `python -m app.worker`
- `backend/app/services/jobs.py` for claim, retry, stale recovery, heartbeat, and admin reprocess
- `backend/app/services/pipeline.py` for download, Phase 5 extraction, Phase 6 validation, and decision persistence
- Authenticated storage download on the existing private storage backends
- `GET /api/health/worker`
- `POST /api/admin/submissions/{id}/reprocess`
- Additive migration `016_worker_heartbeats.sql`

FastAPI `BackgroundTasks`, Redis, Celery, and Kubernetes were not used. PostgreSQL remains the job queue.

## Worker architecture

The API and worker are separate processes. Both use the same `DATABASE_URL` and the same backend environment.

Startup, from the `backend/` directory:

```text
python -m app.worker
```

Equivalent from the repository root:

```text
$env:PYTHONPATH = "backend"
python -m app.worker
```

Stop with Ctrl+C or SIGTERM. The worker finishes the current loop check, requeues an in-flight job if shutdown is requested between documents, writes a `stopped` heartbeat, and exits.

The worker loop:

1. Recover stale `running` jobs
2. Mark stale `uploading` submissions as `upload_failed`
3. Write a heartbeat
4. Claim one queued job with `FOR UPDATE SKIP LOCKED`
5. Run the pipeline without holding the claim lock
6. Mark the job `succeeded`, requeue it, or fail it

## Job lifecycle

Existing job states were reused: `queued`, `running`, `succeeded`, `failed`, `cancelled`.

1. Phase 4 intake inserts a `queued` job for attempt 1.
2. The worker claims the job, increments `attempts`, sets `locked_by`, `locked_at`, and `timeout_at`.
3. The submission moves from `queued` to `processing`.
4. Missing documents for the current attempt are downloaded and passed to `extract_document()`.
5. Documents that already have `extraction_runs` for the attempt are skipped.
6. Extraction evidence and `ocr_completed` are persisted only after the job row is locked and the lease is still valid.
7. `persist_validation()` writes checks, the decision, optional `vendor_master`, and `decision_made` in the same transaction that locks and verifies the job lease.
8. The job is marked `succeeded` only if this worker still owns a running, unexpired lease.

Approved, Pending, and Rejected are business outcomes. They mark the job `succeeded`. A technical failure marks the submission `failed` only when no decision exists.

## Retry strategy

- Temporary database, storage, and unexpected processing errors are retryable.
- Retry uses bounded attempts from `processing_jobs.max_attempts` (default 3) and exponential backoff `min(300, 2^attempts)` seconds.
- Permanent invalid jobs, such as a missing required document, fail immediately.
- Unreadable or low-confidence extraction is not retried as a technical failure. Validation returns Pending.
- A business rejection is not treated as a processing failure.
- Groq call retries remain inside the Phase 5 extraction client. A document that still fails is persisted as failed extraction and the other documents continue.

## Stale-job recovery

A `running` job whose `locked_at` is older than `JOB_TIMEOUT_SECONDS` (default 2400) is recovered:

- If attempts remain, the job returns to `queued`.
- If attempts are exhausted, the job and undecided submission become `failed`.

A worker may persist extraction evidence, OCR audit events, validation checks, a decision, `vendor_master`, `decision_made`, retry state, or job completion only while all of the following are true at the database transaction:

- the job exists
- `status = 'running'`
- `locked_by` matches the worker
- `timeout_at > now()` using PostgreSQL time

The ownership check and the protected writes share one transaction. The job row is locked with `FOR UPDATE` before those writes. A preliminary Python check is not sufficient.

If Worker A starts a persistence transaction while its lease is still valid, that transaction may finish the atomic write while holding the job lock. Recovery or reclaim by Worker B waits until that lock is released. A transaction that starts after `timeout_at` has passed fails with `LostOwnershipError`, even if no replacement worker has claimed the job yet. A stale worker cannot requeue the job, increment attempts, or mark it succeeded.

If a decision was already committed, a later owner marks the job `succeeded` and does not write a second decision. `LostOwnershipError` is not treated as a processing failure.

## Idempotency

- Unique `(document_id, attempt)` prevents duplicate extraction runs.
- Unique `(submission_id, attempt, check_code)` prevents duplicate checks.
- `persist_validation()` returns the existing decision when the submission is already decided.
- Audit `dedupe_key` prevents duplicate `ocr_completed`, `job_claimed`, `job_retry`, `decision_made`, and `reprocess_requested` events.
- `vendor_master` unique PAN, GSTIN, and CIN constraints remain the Phase 6 approval guard.

## Heartbeat and health

`processing_jobs` stores job locks, not an idle worker heartbeat. Migration 016 adds `worker_heartbeats` so the API process can report the last heartbeat age.

`GET /api/health/worker` is unauthenticated and intended for demo operations. It returns worker state, heartbeat age, job counts, retry totals, last job, last successful job, and last duration. It does not return secrets, document contents, or full identifiers.

## Admin reprocess

`POST /api/admin/submissions/{id}/reprocess` is admin-only and rate-limited to 30/hour.

It is allowed for `failed` submissions, or for `queued`/`processing` submissions older than the job timeout. It cancels a stale active job, increments `current_attempt`, inserts a new queued job, preserves prior evidence, and writes `reprocess_requested`. A second call is idempotent when the new attempt is already queued.

## Remaining limitations

- Render deployment is Phase 10. The worker is ready to run as a separate process, and Tesseract plus `eng` must be present in that runtime.
- The existing demo queued submission was not processed.
- Automated Phase 7 tests use isolated synthetic rows and a mocked extractor. The worker pipeline persists through the real extraction and validation services after the mock returns in-memory evidence. They are not live Groq verification.
- Earlier Phase 7 test runs left synthetic queued or running jobs. The current tests cancel their own leftover queued or running jobs. Historical leftovers from earlier runs were not deleted.
- One isolated live worker run completed with live Groq extraction and stored Pending after `NAME_BANK_VS_LEGAL` needed review.
- Explanation rewrite remains optional and was not added.
- There is no root `README.md`. Worker startup commands are recorded here.
