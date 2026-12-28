"""Worker pipeline: download, extract, validate, and persist a decision."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from app.db import DatabaseUnavailable, get_connection
from app.services.audit import write_audit_event
from app.services.extraction import ExtractionResult, extract_document, persist_extraction
from app.services.files import DOC_TYPES
from app.services.jobs import (
    LostOwnershipError,
    PermanentJobError,
    RetryableJobError,
    WorkerShutdown,
    lock_owned_job,
    set_job_stage,
    still_owns_job,
)
from app.services.ocr import tesseract_available
from app.services.storage import StorageError, get_storage, object_path_from_storage_path
from app.validation.persistence import PersistenceConstraintError, persist_validation

logger = logging.getLogger("app.pipeline")

Extractor = Callable[..., ExtractionResult]


def _load_context(job: dict[str, Any]) -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM submissions WHERE id = %s", (job["submission_id"],))
            submission = cur.fetchone()
            if submission is None:
                raise PermanentJobError("Job references a missing submission.")
            cur.execute(
                """
                SELECT id, doc_type, storage_path, mime_type, sha256, file_size_bytes
                FROM documents
                WHERE submission_id = %s
                """,
                (job["submission_id"],),
            )
            documents = list(cur.fetchall())
            cur.execute(
                """
                SELECT document_id
                FROM extraction_runs
                WHERE submission_id = %s AND attempt = %s
                """,
                (job["submission_id"], job["attempt"]),
            )
            extracted = {row["document_id"] for row in cur.fetchall()}
        conn.commit()
    return {"submission": dict(submission), "documents": documents, "extracted": extracted}


def _validate_job(job: dict[str, Any], context: dict[str, Any]) -> None:
    submission = context["submission"]
    if str(submission["id"]) != str(job["submission_id"]):
        raise PermanentJobError("Job submission does not match the loaded record.")
    if int(submission["current_attempt"]) != int(job["attempt"]):
        raise PermanentJobError("Job attempt does not match the submission attempt.")
    documents = context["documents"]
    present = {row["doc_type"] for row in documents}
    if present != set(DOC_TYPES) or len(documents) != 4:
        raise PermanentJobError("Submission is missing one or more required documents.")
    for row in documents:
        if not row["storage_path"] or not row["sha256"] or int(row["file_size_bytes"] or 0) <= 0:
            raise PermanentJobError("Document metadata is incomplete.")


def _download_document(storage_path: str) -> bytes:
    storage = get_storage()
    object_path = object_path_from_storage_path(storage_path)
    try:
        if not storage.object_exists(object_path):
            raise PermanentJobError("A required document is missing from storage.")
        content = storage.download(object_path)
    except PermanentJobError:
        raise
    except StorageError as exc:
        message = str(exc)
        if "not found" in message.lower():
            raise PermanentJobError("A required document is missing from storage.") from exc
        raise RetryableJobError("Storage download failed.") from exc
    if not content:
        raise PermanentJobError("A required document is empty.")
    return content


def persist_owned_extraction(
    *,
    job: dict[str, Any],
    worker_id: str,
    submission: dict[str, Any],
    document: dict[str, Any],
    result: ExtractionResult,
) -> str:
    """Persist extraction evidence and the OCR audit event under a live job lease."""
    with get_connection() as conn:
        try:
            with conn.cursor() as cur:
                lock_owned_job(cur, job["id"], worker_id)
                run_id = persist_extraction(
                    submission_id=submission["id"],
                    document_id=document["id"],
                    attempt=int(job["attempt"]),
                    result=result,
                    cur=cur,
                )
                write_audit_event(
                    cur,
                    vendor_id=submission["vendor_id"],
                    submission_id=submission["id"],
                    event_type="ocr_completed",
                    actor_type="worker",
                    actor_id=None,
                    payload={
                        "doc_type": document["doc_type"],
                        "status": result.status,
                        "attempt": job["attempt"],
                    },
                    dedupe_key=f"{submission['id']}:{job['attempt']}:ocr_completed:{document['id']}",
                )
            conn.commit()
        except LostOwnershipError:
            conn.rollback()
            raise
    return run_id


def persist_owned_ocr_audit(
    *,
    job: dict[str, Any],
    worker_id: str,
    submission: dict[str, Any],
    document_id: UUID,
    doc_type: str,
    status: str,
) -> None:
    with get_connection() as conn:
        try:
            with conn.cursor() as cur:
                lock_owned_job(cur, job["id"], worker_id)
                write_audit_event(
                    cur,
                    vendor_id=submission["vendor_id"],
                    submission_id=submission["id"],
                    event_type="ocr_completed",
                    actor_type="worker",
                    actor_id=None,
                    payload={"doc_type": doc_type, "status": status, "attempt": job["attempt"]},
                    dedupe_key=f"{submission['id']}:{job['attempt']}:ocr_completed:{document_id}",
                )
            conn.commit()
        except LostOwnershipError:
            conn.rollback()
            raise


def process_claimed_job(
    job: dict[str, Any],
    worker_id: str,
    *,
    extractor: Extractor | None = None,
    stop_requested: Callable[[], bool] | None = None,
) -> str:
    """Run extraction and validation for a claimed job. Returns the submission decision or status."""
    extract = extractor or extract_document
    try:
        if not still_owns_job(job["id"], worker_id):
            raise LostOwnershipError("Worker no longer owns this job.")
        context = _load_context(job)
        submission = context["submission"]
        if submission["decision"] is not None:
            logger.info(
                "job_already_decided job_id=%s submission_id=%s decision=%s",
                job["id"],
                submission["id"],
                submission["decision"],
            )
            return str(submission["decision"])
        _validate_job(job, context)
        if extractor is None:
            binary_ok, eng_ok = tesseract_available()
            if not binary_ok or not eng_ok:
                raise RetryableJobError("Tesseract is not available.")
        set_job_stage(job["id"], worker_id, "extracting", submission["id"])
        for document in context["documents"]:
            if stop_requested and stop_requested():
                raise WorkerShutdown("Worker shutdown requested.")
            if not still_owns_job(job["id"], worker_id):
                raise LostOwnershipError("Worker no longer owns this job.")
            if document["id"] in context["extracted"]:
                continue
            content = _download_document(document["storage_path"])
            logger.info(
                "document_extract_start job_id=%s submission_id=%s doc_type=%s",
                job["id"],
                submission["id"],
                document["doc_type"],
            )
            result = extract(
                content=content,
                doc_type=document["doc_type"],
                submission_id=submission["id"],
                document_id=document["id"],
                attempt=int(job["attempt"]),
                persist=False,
            )
            persist_owned_extraction(
                job=job,
                worker_id=worker_id,
                submission=submission,
                document=document,
                result=result,
            )
            logger.info(
                "document_extract_done job_id=%s submission_id=%s doc_type=%s status=%s",
                job["id"],
                submission["id"],
                document["doc_type"],
                result.status,
            )
        if stop_requested and stop_requested():
            raise WorkerShutdown("Worker shutdown requested.")
        if not still_owns_job(job["id"], worker_id):
            raise LostOwnershipError("Worker no longer owns this job.")
        set_job_stage(job["id"], worker_id, "validating", submission["id"])
        set_job_stage(job["id"], worker_id, "deciding", submission["id"])
        result = persist_validation(
            submission["id"],
            int(job["attempt"]),
            job_id=job["id"],
            worker_id=worker_id,
        )
        logger.info(
            "decision_persisted job_id=%s submission_id=%s decision=%s",
            job["id"],
            submission["id"],
            result.decision,
        )
        return result.decision
    except (PermanentJobError, RetryableJobError, LostOwnershipError, WorkerShutdown):
        raise
    except PersistenceConstraintError as exc:
        raise RetryableJobError("Decision persistence failed a database constraint.") from exc
    except DatabaseUnavailable as exc:
        raise RetryableJobError("Database connection failed.") from exc
    except Exception as exc:
        logger.info("pipeline_error class=%s", exc.__class__.__name__)
        raise RetryableJobError("Temporary processing failure.") from exc
