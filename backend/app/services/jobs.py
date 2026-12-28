"""Postgres job claiming, retry, stale recovery, heartbeat, and reprocess."""

from __future__ import annotations

import logging
import os
import socket
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from app.config import get_settings
from app.db import DatabaseUnavailable, get_connection
from app.services.audit import write_audit_event

logger = logging.getLogger("app.jobs")

BACKOFF_CAP_SECONDS = 300
HEARTBEAT_STALE_SECONDS = 30


class RetryableJobError(Exception):
    """Temporary infrastructure failure that should return the job to the queue."""


class PermanentJobError(Exception):
    """Invalid or unrecoverable job that must not be retried."""


class LostOwnershipError(Exception):
    """Raised when this worker no longer owns the claimed job."""


class WorkerShutdown(Exception):
    """Raised when the worker is asked to stop during processing."""


class ReprocessError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def resolve_worker_id() -> str:
    configured = get_settings().worker_id.strip()
    if configured:
        return configured
    return f"{socket.gethostname()}-{os.getpid()}"


def job_timeout_seconds() -> int:
    timeout = get_settings().job_timeout_seconds
    return int(timeout) if timeout and timeout > 0 else 2400


def backoff_seconds(attempts: int) -> int:
    return min(BACKOFF_CAP_SECONDS, 2 ** max(int(attempts), 1))


def write_heartbeat(
    worker_id: str,
    state: str,
    *,
    last_job_id: UUID | str | None = None,
    last_successful_job_id: UUID | str | None = None,
    last_job_duration_ms: int | None = None,
    completed_delta: int = 0,
    failed_delta: int = 0,
) -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO worker_heartbeats (
                    worker_id, last_seen_at, state, last_job_id, last_successful_job_id,
                    last_job_duration_ms, jobs_completed, jobs_failed
                )
                VALUES (%s, now(), %s, %s, %s, %s, %s, %s)
                ON CONFLICT (worker_id) DO UPDATE
                SET last_seen_at = now(),
                    state = EXCLUDED.state,
                    last_job_id = COALESCE(EXCLUDED.last_job_id, worker_heartbeats.last_job_id),
                    last_successful_job_id = COALESCE(
                        EXCLUDED.last_successful_job_id, worker_heartbeats.last_successful_job_id
                    ),
                    last_job_duration_ms = COALESCE(
                        EXCLUDED.last_job_duration_ms, worker_heartbeats.last_job_duration_ms
                    ),
                    jobs_completed = worker_heartbeats.jobs_completed + EXCLUDED.jobs_completed,
                    jobs_failed = worker_heartbeats.jobs_failed + EXCLUDED.jobs_failed
                """,
                (
                    worker_id,
                    state,
                    str(last_job_id) if last_job_id else None,
                    str(last_successful_job_id) if last_successful_job_id else None,
                    last_job_duration_ms,
                    completed_delta,
                    failed_delta,
                ),
            )
        conn.commit()


def recover_stale_jobs(
    timeout_seconds: int | None = None,
    *,
    submission_ids: list[UUID | str] | None = None,
) -> int:
    """Requeue or fail running jobs whose lock is older than the job timeout."""
    timeout = timeout_seconds if timeout_seconds is not None else job_timeout_seconds()
    allowed = [str(item) for item in submission_ids] if submission_ids else None
    recovered = 0
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if allowed:
                cur.execute(
                    """
                    SELECT id, submission_id, attempts, max_attempts, locked_by
                    FROM processing_jobs
                    WHERE status = 'running'
                      AND locked_at IS NOT NULL
                      AND locked_at < now() - (%s * interval '1 second')
                      AND submission_id::text = ANY(%s)
                    FOR UPDATE SKIP LOCKED
                    """,
                    (timeout, allowed),
                )
            else:
                cur.execute(
                    """
                    SELECT id, submission_id, attempts, max_attempts, locked_by
                    FROM processing_jobs
                    WHERE status = 'running'
                      AND locked_at IS NOT NULL
                      AND locked_at < now() - (%s * interval '1 second')
                    FOR UPDATE SKIP LOCKED
                    """,
                    (timeout,),
                )
            rows = list(cur.fetchall())
            for row in rows:
                if int(row["attempts"]) < int(row["max_attempts"]):
                    cur.execute(
                        """
                        UPDATE processing_jobs
                        SET status = 'queued',
                            stage = 'queued',
                            locked_by = NULL,
                            locked_at = NULL,
                            timeout_at = NULL,
                            available_at = now(),
                            last_error = 'Stale worker lock recovered.',
                            updated_at = now()
                        WHERE id = %s AND status = 'running'
                        """,
                        (row["id"],),
                    )
                    cur.execute(
                        """
                        UPDATE submissions
                        SET status = 'queued', processing_stage = 'queued'
                        WHERE id = %s AND decision IS NULL AND status IN ('queued', 'processing')
                        """,
                        (row["submission_id"],),
                    )
                else:
                    _fail_job_and_submission(
                        cur,
                        row["id"],
                        row["submission_id"],
                        "Job timed out after the maximum number of attempts.",
                    )
                recovered += 1
                logger.info(
                    "job_recovered job_id=%s submission_id=%s attempts=%s",
                    row["id"],
                    row["submission_id"],
                    row["attempts"],
                )
        conn.commit()
    return recovered


def claim_job(
    worker_id: str,
    *,
    submission_ids: list[UUID | str] | None = None,
    timeout_seconds: int | None = None,
) -> dict[str, Any] | None:
    """Claim one queued job. Locks are released before extraction starts."""
    timeout = timeout_seconds if timeout_seconds is not None else job_timeout_seconds()
    allowed = [str(item) for item in submission_ids] if submission_ids else None
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            if allowed:
                cur.execute(
                    """
                    SELECT id
                    FROM processing_jobs
                    WHERE status = 'queued'
                      AND available_at <= now()
                      AND submission_id::text = ANY(%s)
                    ORDER BY available_at, created_at
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                    """,
                    (allowed,),
                )
            else:
                cur.execute(
                    """
                    SELECT id
                    FROM processing_jobs
                    WHERE status = 'queued'
                      AND available_at <= now()
                    ORDER BY available_at, created_at
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                    """
                )
            found = cur.fetchone()
            if found is None:
                conn.commit()
                return None
            cur.execute(
                """
                UPDATE processing_jobs
                SET status = 'running',
                    stage = 'extracting',
                    locked_by = %s,
                    locked_at = now(),
                    timeout_at = now() + (%s * interval '1 second'),
                    attempts = attempts + 1,
                    updated_at = now()
                WHERE id = %s AND status = 'queued'
                RETURNING *
                """,
                (worker_id, timeout, found["id"]),
            )
            job = cur.fetchone()
            if job is None:
                conn.commit()
                return None
            cur.execute(
                """
                SELECT vendor_id, decision, status
                FROM submissions
                WHERE id = %s
                """,
                (job["submission_id"],),
            )
            submission = cur.fetchone()
            if submission and submission["decision"] is None and submission["status"] in {"queued", "processing"}:
                cur.execute(
                    """
                    UPDATE submissions
                    SET status = 'processing', processing_stage = 'extracting', processing_error = NULL
                    WHERE id = %s AND decision IS NULL
                    """,
                    (job["submission_id"],),
                )
                cur.execute(
                    """
                    UPDATE vendors
                    SET current_status = 'processing',
                        current_submission_id = %s,
                        updated_at = now()
                    WHERE id = %s
                    """,
                    (job["submission_id"], submission["vendor_id"]),
                )
                write_audit_event(
                    cur,
                    vendor_id=submission["vendor_id"],
                    submission_id=job["submission_id"],
                    event_type="job_claimed",
                    actor_type="worker",
                    actor_id=None,
                    payload={"attempt": job["attempt"], "worker_id": worker_id},
                    dedupe_key=f"{job['submission_id']}:{job['attempt']}:job_claimed:{job['attempts']}",
                )
        conn.commit()
    logger.info(
        "job_claimed job_id=%s submission_id=%s attempt=%s worker_id=%s",
        job["id"],
        job["submission_id"],
        job["attempt"],
        worker_id,
    )
    return dict(job)


def _row_value(row: Any, key: str, index: int) -> Any:
    if isinstance(row, dict):
        return row[key]
    return row[index]


def lock_owned_job(cur: Any, job_id: UUID | str, worker_id: str) -> None:
    """Lock the job row and require a live lease using PostgreSQL time.

    The caller must keep this lock until the protected writes commit or roll
    back. A transaction that acquired a valid lease may finish while holding
    the lock. A transaction that starts after expiry, or after another worker
    owns the job, raises LostOwnershipError.
    """
    cur.execute(
        """
        SELECT status, locked_by,
               (timeout_at IS NOT NULL AND timeout_at > now()) AS lease_valid
        FROM processing_jobs
        WHERE id = %s
        FOR UPDATE
        """,
        (str(job_id),),
    )
    row = cur.fetchone()
    if row is None:
        raise LostOwnershipError("Worker no longer owns this job.")
    status = _row_value(row, "status", 0)
    locked_by = _row_value(row, "locked_by", 1)
    lease_valid = _row_value(row, "lease_valid", 2)
    if status != "running" or locked_by != worker_id or not lease_valid:
        raise LostOwnershipError("Worker no longer owns this job.")


def still_owns_job(job_id: UUID | str, worker_id: str) -> bool:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM processing_jobs
                WHERE id = %s
                  AND status = 'running'
                  AND locked_by = %s
                  AND timeout_at IS NOT NULL
                  AND timeout_at > now()
                """,
                (str(job_id), worker_id),
            )
            owned = cur.fetchone() is not None
        conn.commit()
    return owned


def set_job_stage(job_id: UUID | str, worker_id: str, stage: str, submission_id: UUID | str) -> None:
    with get_connection() as conn:
        with conn.cursor() as cur:
            lock_owned_job(cur, job_id, worker_id)
            cur.execute(
                """
                UPDATE processing_jobs
                SET stage = %s, updated_at = now()
                WHERE id = %s
                """,
                (stage, str(job_id)),
            )
            cur.execute(
                """
                UPDATE submissions
                SET processing_stage = %s
                WHERE id = %s AND decision IS NULL AND status = 'processing'
                """,
                (stage, str(submission_id)),
            )
        conn.commit()


def complete_job(job_id: UUID | str, worker_id: str) -> bool:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            lock_owned_job(cur, job_id, worker_id)
            cur.execute(
                """
                UPDATE processing_jobs
                SET status = 'succeeded',
                    stage = 'completed',
                    locked_by = NULL,
                    locked_at = NULL,
                    timeout_at = NULL,
                    last_error = NULL,
                    updated_at = now()
                WHERE id = %s
                RETURNING id, submission_id
                """,
                (str(job_id),),
            )
            row = cur.fetchone()
        conn.commit()
    if row is None:
        raise LostOwnershipError("Worker no longer owns this job.")
    logger.info("job_succeeded job_id=%s submission_id=%s", row["id"], row["submission_id"])
    return True


def retry_or_fail_job(job: dict[str, Any], worker_id: str, error: str, *, retryable: bool) -> str:
    """Return the job to queued with backoff, or fail it when attempts are exhausted."""
    safe_error = (error or "Processing failed.")[:500]
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, submission_id, attempt, attempts, max_attempts, status, locked_by,
                       (timeout_at IS NOT NULL AND timeout_at > now()) AS lease_valid
                FROM processing_jobs
                WHERE id = %s
                FOR UPDATE
                """,
                (str(job["id"]),),
            )
            current = cur.fetchone()
            if (
                current is None
                or current["status"] != "running"
                or current["locked_by"] != worker_id
                or not current["lease_valid"]
            ):
                conn.commit()
                return "lost"
            if retryable and int(current["attempts"]) < int(current["max_attempts"]):
                delay = backoff_seconds(int(current["attempts"]))
                cur.execute(
                    """
                    UPDATE processing_jobs
                    SET status = 'queued',
                        stage = 'queued',
                        locked_by = NULL,
                        locked_at = NULL,
                        timeout_at = NULL,
                        available_at = now() + (%s * interval '1 second'),
                        last_error = %s,
                        updated_at = now()
                    WHERE id = %s
                    """,
                    (delay, safe_error, current["id"]),
                )
                cur.execute(
                    """
                    UPDATE submissions
                    SET status = 'queued', processing_stage = 'queued', processing_error = %s
                    WHERE id = %s AND decision IS NULL
                    """,
                    (safe_error, current["submission_id"]),
                )
                cur.execute("SELECT vendor_id FROM submissions WHERE id = %s", (current["submission_id"],))
                vendor = cur.fetchone()
                if vendor:
                    write_audit_event(
                        cur,
                        vendor_id=vendor["vendor_id"],
                        submission_id=current["submission_id"],
                        event_type="job_retry",
                        actor_type="worker",
                        actor_id=None,
                        payload={"attempt": current["attempt"], "attempts": current["attempts"]},
                        dedupe_key=f"{current['submission_id']}:{current['attempt']}:job_retry:{current['attempts']}",
                    )
                outcome = "queued"
            else:
                _fail_job_and_submission(cur, current["id"], current["submission_id"], safe_error)
                outcome = "failed"
        conn.commit()
    logger.info(
        "job_%s job_id=%s submission_id=%s retryable=%s",
        outcome,
        job["id"],
        job["submission_id"],
        retryable,
    )
    return outcome


def requeue_owned_job(job: dict[str, Any], worker_id: str, reason: str) -> None:
    retry_or_fail_job(job, worker_id, reason, retryable=True)


def _fail_job_and_submission(cur: Any, job_id: Any, submission_id: Any, error: str) -> None:
    cur.execute(
        """
        UPDATE processing_jobs
        SET status = 'failed',
            stage = 'completed',
            locked_by = NULL,
            locked_at = NULL,
            last_error = %s,
            updated_at = now()
        WHERE id = %s
        """,
        (error, job_id),
    )
    cur.execute(
        """
        UPDATE submissions
        SET status = 'failed',
            processing_stage = 'completed',
            processing_error = %s
        WHERE id = %s AND decision IS NULL
        """,
        (error, submission_id),
    )
    cur.execute(
        """
        UPDATE vendors
        SET current_status = 'failed', updated_at = now()
        WHERE current_submission_id = %s
        """,
        (submission_id,),
    )


def job_counts() -> dict[str, int]:
    counts = {"queued": 0, "running": 0, "succeeded": 0, "failed": 0, "cancelled": 0, "retries": 0}
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT status, COUNT(*) AS total, COALESCE(SUM(GREATEST(attempts - 1, 0)), 0) AS retries
                FROM processing_jobs
                GROUP BY status
                """
            )
            for row in cur.fetchall():
                counts[row["status"]] = int(row["total"])
                counts["retries"] += int(row["retries"])
        conn.commit()
    return counts


def worker_health_payload() -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT worker_id, last_seen_at, state, last_job_id, last_successful_job_id,
                       last_job_duration_ms, jobs_completed, jobs_failed
                FROM worker_heartbeats
                ORDER BY last_seen_at DESC
                LIMIT 1
                """
            )
            heartbeat = cur.fetchone()
        conn.commit()
    counts = job_counts()
    if heartbeat is None:
        return {
            "status": "absent",
            "state": "stopped",
            "last_heartbeat_age_seconds": None,
            "worker_id": None,
            "last_job_id": None,
            "last_successful_job_id": None,
            "last_job_duration_ms": None,
            "jobs_completed": 0,
            "jobs_failed": 0,
            "jobs": counts,
        }
    last_seen = heartbeat["last_seen_at"]
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    age = max(0, int((datetime.now(timezone.utc) - last_seen).total_seconds()))
    state = heartbeat["state"]
    if state in {"stopped", "stopping"}:
        status = "stopped"
    elif age > HEARTBEAT_STALE_SECONDS:
        status = "stale"
    else:
        status = "ok"
    return {
        "status": status,
        "state": state,
        "last_heartbeat_age_seconds": age,
        "worker_id": heartbeat["worker_id"],
        "last_job_id": str(heartbeat["last_job_id"]) if heartbeat["last_job_id"] else None,
        "last_successful_job_id": (
            str(heartbeat["last_successful_job_id"]) if heartbeat["last_successful_job_id"] else None
        ),
        "last_job_duration_ms": heartbeat["last_job_duration_ms"],
        "jobs_completed": heartbeat["jobs_completed"],
        "jobs_failed": heartbeat["jobs_failed"],
        "jobs": counts,
    }


def reprocess_submission(submission_id: UUID | str, admin_id: UUID) -> dict[str, Any]:
    timeout = job_timeout_seconds()
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM submissions WHERE id = %s FOR UPDATE", (str(submission_id),))
            submission = cur.fetchone()
            if submission is None:
                raise ReprocessError(404, "NOT_FOUND", "Submission was not found.")
            if submission["decision"] is not None or submission["status"] in {"approved", "pending", "rejected"}:
                raise ReprocessError(409, "CONFLICT", "A decided submission cannot be reprocessed.")
            cur.execute(
                """
                SELECT *
                FROM processing_jobs
                WHERE submission_id = %s
                ORDER BY attempt DESC
                FOR UPDATE
                """,
                (str(submission_id),),
            )
            jobs = list(cur.fetchall())
            active = next((item for item in jobs if item["status"] in {"queued", "running"}), None)
            latest = jobs[0] if jobs else None
            if (
                active
                and active["status"] == "queued"
                and latest
                and int(latest["attempt"]) == int(submission["current_attempt"])
                and submission["status"] == "queued"
            ):
                conn.commit()
                return {
                    "submission_id": str(submission["id"]),
                    "status": "queued",
                    "attempt": submission["current_attempt"],
                    "job_id": str(active["id"]),
                    "idempotent": True,
                }
            allowed = submission["status"] == "failed"
            if submission["status"] in {"queued", "processing"}:
                stamp = None
                if active and active["locked_at"]:
                    stamp = active["locked_at"]
                elif active:
                    stamp = active["updated_at"]
                else:
                    stamp = submission["submitted_at"]
                cur.execute("SELECT now() - %s > (%s * interval '1 second') AS stale", (stamp, timeout))
                allowed = bool(cur.fetchone()["stale"])
            if not allowed:
                raise ReprocessError(
                    409,
                    "CONFLICT",
                    "Reprocess is allowed only for failed submissions or stuck jobs older than the job timeout.",
                )
            if active:
                cur.execute(
                    """
                    UPDATE processing_jobs
                    SET status = 'cancelled',
                        locked_by = NULL,
                        locked_at = NULL,
                        updated_at = now(),
                        last_error = 'Cancelled by admin reprocess.'
                    WHERE id = %s
                    """,
                    (active["id"],),
                )
            new_attempt = int(submission["current_attempt"]) + 1
            cur.execute(
                """
                UPDATE submissions
                SET current_attempt = %s,
                    status = 'queued',
                    processing_stage = 'queued',
                    processing_error = NULL
                WHERE id = %s
                """,
                (new_attempt, submission["id"]),
            )
            cur.execute(
                """
                INSERT INTO processing_jobs (
                    submission_id, attempt, status, stage, idempotency_key
                )
                VALUES (%s, %s, 'queued', 'queued', %s)
                RETURNING id
                """,
                (submission["id"], new_attempt, f"{submission['id']}:{new_attempt}"),
            )
            job_id = cur.fetchone()["id"]
            cur.execute(
                """
                UPDATE vendors
                SET current_status = 'queued',
                    current_submission_id = %s,
                    updated_at = now()
                WHERE id = %s
                """,
                (submission["id"], submission["vendor_id"]),
            )
            write_audit_event(
                cur,
                vendor_id=submission["vendor_id"],
                submission_id=submission["id"],
                event_type="reprocess_requested",
                actor_type="admin",
                actor_id=admin_id,
                payload={"attempt": new_attempt},
                dedupe_key=f"{submission['id']}:{new_attempt}:reprocess_requested",
            )
        conn.commit()
    return {
        "submission_id": str(submission_id),
        "status": "queued",
        "attempt": new_attempt,
        "job_id": str(job_id),
        "idempotent": False,
    }


def ping_jobs_database() -> bool:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                row = cur.fetchone()
            conn.commit()
            return bool(row) and row[0] == 1
    except DatabaseUnavailable:
        return False
