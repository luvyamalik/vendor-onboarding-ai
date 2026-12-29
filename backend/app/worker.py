"""Postgres-backed worker process.

Run from the backend directory:

    python -m app.worker
"""

from __future__ import annotations

import logging
import signal
import threading
import time
from typing import Any
from uuid import UUID

from app.config import ConfigurationError, get_settings
from app.db import DatabaseUnavailable
from app.logging_setup import configure_logging
from app.services.jobs import (
    LostOwnershipError,
    PermanentJobError,
    RetryableJobError,
    WorkerShutdown,
    claim_job,
    complete_job,
    recover_stale_jobs,
    resolve_worker_id,
    retry_or_fail_job,
    write_heartbeat,
)
from app.services.ocr import configure_tesseract
from app.services.pipeline import process_claimed_job
from app.services.submissions import fail_stale_uploads

logger = logging.getLogger("app.worker")


class Worker:
    def __init__(
        self,
        *,
        worker_id: str | None = None,
        poll_seconds: float | None = None,
        submission_ids: list[UUID | str] | None = None,
        extractor: Any = None,
        timeout_seconds: int | None = None,
    ) -> None:
        self.worker_id = worker_id or resolve_worker_id()
        self.poll_seconds = poll_seconds if poll_seconds is not None else get_settings().worker_poll_seconds
        self.submission_ids = submission_ids
        self.extractor = extractor
        self.timeout_seconds = timeout_seconds
        self.stop_event = threading.Event()
        self.jobs_completed = 0
        self.jobs_failed = 0

    def request_stop(self, *_args: object) -> None:
        self.stop_event.set()

    def run_once(self) -> dict[str, Any] | None:
        recover_stale_jobs(self.timeout_seconds, submission_ids=self.submission_ids)
        if self.submission_ids is None:
            fail_stale_uploads()
        write_heartbeat(self.worker_id, "idle")
        job = claim_job(
            self.worker_id,
            submission_ids=self.submission_ids,
            timeout_seconds=self.timeout_seconds,
        )
        if job is None:
            return None
        return self._process(job)

    def run_forever(self) -> None:
        configure_logging(get_settings().log_level)
        configure_tesseract()
        logger.info("worker_started worker_id=%s", self.worker_id)
        write_heartbeat(self.worker_id, "running")
        while not self.stop_event.is_set():
            try:
                recover_stale_jobs(self.timeout_seconds, submission_ids=self.submission_ids)
                if self.submission_ids is None:
                    fail_stale_uploads()
                write_heartbeat(self.worker_id, "running")
                job = claim_job(
                    self.worker_id,
                    submission_ids=self.submission_ids,
                    timeout_seconds=self.timeout_seconds,
                )
                if job is None:
                    write_heartbeat(self.worker_id, "idle")
                    self.stop_event.wait(self.poll_seconds)
                    continue
                self._process(job)
            except DatabaseUnavailable:
                logger.info("worker_database_unavailable worker_id=%s", self.worker_id)
                self.stop_event.wait(self.poll_seconds)
        write_heartbeat(self.worker_id, "stopped")
        logger.info("worker_stopped worker_id=%s", self.worker_id)

    def _process(self, job: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        write_heartbeat(self.worker_id, "running", last_job_id=job["id"])
        outcome = "failed"
        decision = None
        try:
            decision = process_claimed_job(
                job,
                self.worker_id,
                extractor=self.extractor,
                stop_requested=self.stop_event.is_set,
            )
            complete_job(job["id"], self.worker_id)
            outcome = "succeeded"
            self.jobs_completed += 1
        except WorkerShutdown:
            retry_or_fail_job(job, self.worker_id, "Worker shutdown requested.", retryable=True)
            outcome = "shutdown"
        except LostOwnershipError:
            outcome = "lost"
        except PermanentJobError as exc:
            retry_or_fail_job(job, self.worker_id, str(exc), retryable=False)
            outcome = "failed"
            self.jobs_failed += 1
        except RetryableJobError as exc:
            outcome = retry_or_fail_job(job, self.worker_id, str(exc), retryable=True)
            if outcome == "failed":
                self.jobs_failed += 1
        except Exception:
            logger.exception("worker_job_error job_id=%s submission_id=%s", job["id"], job["submission_id"])
            outcome = retry_or_fail_job(job, self.worker_id, "Temporary processing failure.", retryable=True)
            if outcome == "failed":
                self.jobs_failed += 1
        duration_ms = int((time.perf_counter() - started) * 1000)
        write_heartbeat(
            self.worker_id,
            "idle" if not self.stop_event.is_set() else "stopping",
            last_job_id=job["id"],
            last_successful_job_id=job["id"] if outcome == "succeeded" else None,
            last_job_duration_ms=duration_ms,
            completed_delta=1 if outcome == "succeeded" else 0,
            failed_delta=1 if outcome == "failed" else 0,
        )
        logger.info(
            "job_finished job_id=%s submission_id=%s outcome=%s decision=%s duration_ms=%s",
            job["id"],
            job["submission_id"],
            outcome,
            decision,
            duration_ms,
        )
        return {"job_id": str(job["id"]), "outcome": outcome, "decision": decision, "duration_ms": duration_ms}


def main() -> None:
    try:
        get_settings()
    except ConfigurationError as exc:
        raise SystemExit(str(exc)) from exc
    worker = Worker()
    signal.signal(signal.SIGINT, worker.request_stop)
    signal.signal(signal.SIGTERM, worker.request_stop)
    worker.run_forever()


if __name__ == "__main__":
    main()
