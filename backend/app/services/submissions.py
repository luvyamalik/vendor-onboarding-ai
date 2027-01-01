"""Submission intake, upload, retrieval, and signed URL access."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.db import DatabaseUnavailable, get_connection
from app.deps import AuthUser, assert_vendor_owns
from app.guest import is_demo_reviewer
from app.services.audit import hash_identifier, mask_account, mask_identifier, write_audit_event
from app.services.files import (
    DOC_TYPES,
    FileValidationError,
    ValidatedFile,
    architecture_storage_path,
    storage_object_path,
    validate_upload,
)
from app.services.idempotency import (
    IdempotencyConflict,
    load_idempotent_response,
    request_hash,
    save_idempotent_response,
)
from app.services.storage import (
    SIGNED_URL_TTL_SECONDS,
    StorageError,
    get_storage,
    object_path_from_storage_path,
)

ACTIVE_STATUSES = {"uploading", "queued", "processing"}
RESUBMIT_STATUSES = {"pending", "upload_failed"}
SUBMIT_ROUTE = "POST /api/vendor/submissions"
RESUBMIT_ROUTE = "POST /api/vendor/submissions/{id}/resubmit"
PREFILL_FIELDS = (
    "legal_name",
    "cin",
    "pan",
    "gstin",
    "registered_address",
    "contact_name",
    "email",
    "phone",
    "account_holder_name",
    "ifsc",
)


class IntakeError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _normalize_form(form: dict[str, str]) -> dict[str, str]:
    required = [
        "legal_name",
        "cin",
        "pan",
        "gstin",
        "registered_address",
        "contact_name",
        "email",
        "phone",
        "account_holder_name",
        "account_number",
        "ifsc",
    ]
    cleaned: dict[str, str] = {}
    missing = [field for field in required if not str(form.get(field, "")).strip()]
    if missing:
        raise IntakeError(422, "VALIDATION_ERROR", "All vendor form fields are required.")
    for field in required:
        cleaned[field] = str(form[field]).strip()
    cleaned["pan"] = cleaned["pan"].upper()
    cleaned["gstin"] = cleaned["gstin"].upper()
    cleaned["cin"] = cleaned["cin"].upper()
    cleaned["ifsc"] = cleaned["ifsc"].upper()
    cleaned["email"] = cleaned["email"].lower()
    if not cleaned["account_number"].isdigit() or not (9 <= len(cleaned["account_number"]) <= 18):
        raise IntakeError(422, "VALIDATION_ERROR", "Account number must contain 9 to 18 digits.")
    return cleaned


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)


def _mask_extracted_value(field_name: str, value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if field_name == "pan":
        return mask_identifier(text)
    if field_name == "gstin":
        return mask_identifier(text, keep_start=2, keep_end=3)
    if field_name == "cin":
        return mask_identifier(text, keep_start=4, keep_end=3)
    if field_name == "account_number":
        return mask_account(text)
    return text


def _unavailable_extraction() -> dict[str, Any]:
    return {
        "extraction_status": "unavailable",
        "detected_doc_type": None,
        "extraction_method": None,
        "overall_confidence": None,
        "extracted_fields": [],
    }


def _form_prefill(row: dict[str, Any]) -> dict[str, str]:
    payload = row.get("form_payload") or {}
    prefill = {field: str(payload.get(field) or "").strip() for field in PREFILL_FIELDS}
    prefill["account_number"] = ""
    return prefill


def _mask_submission(
    row: dict[str, Any],
    documents: list[dict[str, Any]],
    extractions: dict[str, dict[str, Any]] | None = None,
    *,
    include_prefill: bool = False,
) -> dict[str, Any]:
    extraction_by_document = extractions or {}
    payload = {
        "id": str(row["id"]),
        "vendor_id": str(row["vendor_id"]),
        "version": row["version"],
        "status": row["status"],
        "processing_stage": row["processing_stage"],
        "submitted_legal_name": row["submitted_legal_name"],
        "submitted_pan": mask_identifier(row["submitted_pan"]),
        "submitted_gstin": mask_identifier(row["submitted_gstin"], keep_start=2, keep_end=3),
        "submitted_cin": mask_identifier(row["submitted_cin"], keep_start=4, keep_end=3),
        "submitted_account_number": mask_account(row["submitted_account_number"]),
        "correction_fields": row["correction_fields"] or [],
        "vendor_message": row["vendor_message"],
        "documents": [
            {
                "id": str(item["id"]),
                "doc_type": item["doc_type"],
                "original_filename": item["original_filename"],
                "mime_type": item["mime_type"],
                "detected_signature": item["detected_signature"],
                "file_size_bytes": item["file_size_bytes"],
                "page_count": item["page_count"],
                "uploaded_at": item["uploaded_at"].isoformat(),
                **extraction_by_document.get(str(item["id"]), _unavailable_extraction()),
            }
            for item in documents
        ],
    }
    if include_prefill:
        payload["form_prefill"] = _form_prefill(row)
    return payload


def _load_documents(cur: Any, submission_id: UUID) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT id, doc_type, original_filename, mime_type, detected_signature,
               file_size_bytes, page_count, uploaded_at, storage_path
        FROM documents
        WHERE submission_id = %s
        ORDER BY doc_type
        """,
        (submission_id,),
    )
    return list(cur.fetchall())


def _load_extractions(cur: Any, submission_id: UUID, attempt: int) -> dict[str, dict[str, Any]]:
    cur.execute(
        """
        SELECT id, document_id, status, detected_doc_type, extraction_method, overall_confidence
        FROM extraction_runs
        WHERE submission_id = %s AND attempt = %s
        """,
        (submission_id, attempt),
    )
    runs = list(cur.fetchall())
    if not runs:
        return {}
    cur.execute(
        """
        SELECT extraction_run_id, field_name, raw_value, normalized_value,
               combined_confidence, format_valid
        FROM extraction_fields
        WHERE extraction_run_id = ANY(%s)
        ORDER BY field_name
        """,
        ([row["id"] for row in runs],),
    )
    fields_by_run: dict[Any, list[dict[str, Any]]] = {}
    for field in cur.fetchall():
        fields_by_run.setdefault(field["extraction_run_id"], []).append(field)
    extractions: dict[str, dict[str, Any]] = {}
    for run in runs:
        extracted_fields = []
        for field in fields_by_run.get(run["id"], []):
            value = field["normalized_value"] if field["normalized_value"] else field["raw_value"]
            extracted_fields.append(
                {
                    "field_name": field["field_name"],
                    "value": _mask_extracted_value(field["field_name"], value),
                    "confidence": _as_float(field["combined_confidence"]),
                    "format_valid": field["format_valid"],
                }
            )
        extractions[str(run["document_id"])] = {
            "extraction_status": run["status"],
            "detected_doc_type": run["detected_doc_type"],
            "extraction_method": run["extraction_method"],
            "overall_confidence": _as_float(run["overall_confidence"]),
            "extracted_fields": extracted_fields,
        }
    return extractions


def _serialize_submission(
    cur: Any,
    row: dict[str, Any],
    *,
    include_prefill: bool = False,
) -> dict[str, Any]:
    documents = _load_documents(cur, row["id"])
    extractions = _load_extractions(cur, row["id"], int(row["current_attempt"]))
    return _mask_submission(row, documents, extractions, include_prefill=include_prefill)


def _accepted_payload(submission_id: UUID, status: str, version: int, stage: str) -> dict[str, Any]:
    return {
        "submission_id": str(submission_id),
        "status": status,
        "version": version,
        "processing_stage": stage,
    }


def _fail_upload(vendor_id: UUID, submission_id: UUID, actor_id: UUID) -> None:
    storage = get_storage()
    try:
        storage.delete_prefix(f"{vendor_id}/{submission_id}")
    except StorageError:
        pass
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE submissions
                SET status = 'upload_failed',
                    processing_error = 'One or more documents failed to store.'
                WHERE id = %s
                """,
                (submission_id,),
            )
            cur.execute(
                """
                UPDATE vendors
                SET current_status = 'upload_failed',
                    current_submission_id = %s,
                    updated_at = now()
                WHERE id = %s
                """,
                (submission_id, vendor_id),
            )
            write_audit_event(
                cur,
                vendor_id=vendor_id,
                submission_id=submission_id,
                event_type="upload_failed",
                actor_type="vendor",
                actor_id=actor_id,
                payload={"reason": "storage_or_validation_failure"},
                dedupe_key=f"{submission_id}:1:upload_failed",
            )
        conn.commit()


def _complete_upload(
    *,
    vendor_id: UUID,
    submission_id: UUID,
    actor_id: UUID,
    files: list[ValidatedFile],
    version: int,
) -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor() as cur:
            for item in files:
                cur.execute(
                    """
                    INSERT INTO documents (
                        submission_id, doc_type, storage_path, original_filename, mime_type,
                        detected_signature, file_size_bytes, page_count, sha256
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        submission_id,
                        item.doc_type,
                        architecture_storage_path(
                            str(vendor_id), str(submission_id), item.doc_type, item.extension
                        ),
                        item.original_filename,
                        item.mime_type,
                        item.detected_signature,
                        item.file_size_bytes,
                        item.page_count,
                        item.sha256,
                    ),
                )
            cur.execute(
                """
                UPDATE submissions
                SET status = 'queued', processing_stage = 'queued', processing_error = NULL
                WHERE id = %s
                """,
                (submission_id,),
            )
            cur.execute(
                """
                INSERT INTO processing_jobs (
                    submission_id, attempt, status, stage, idempotency_key
                )
                VALUES (%s, 1, 'queued', 'queued', %s)
                """,
                (submission_id, f"{submission_id}:1"),
            )
            cur.execute(
                """
                UPDATE vendors
                SET current_status = 'queued',
                    current_submission_id = %s,
                    updated_at = now()
                WHERE id = %s
                """,
                (submission_id, vendor_id),
            )
            write_audit_event(
                cur,
                vendor_id=vendor_id,
                submission_id=submission_id,
                event_type="files_stored",
                actor_type="vendor",
                actor_id=actor_id,
                payload={"document_count": 4},
                dedupe_key=f"{submission_id}:1:files_stored",
            )
            write_audit_event(
                cur,
                vendor_id=vendor_id,
                submission_id=submission_id,
                event_type="job_queued",
                actor_type="system",
                actor_id=None,
                payload={"attempt": 1},
                dedupe_key=f"{submission_id}:1:job_queued",
            )
        conn.commit()
    return _accepted_payload(submission_id, "queued", version, "queued")


def _store_files(vendor_id: UUID, submission_id: UUID, files: list[ValidatedFile]) -> None:
    storage = get_storage()
    for item in files:
        object_path = storage_object_path(
            str(vendor_id), str(submission_id), item.doc_type, item.extension
        )
        storage.upload(object_path, item.content, item.mime_type)


def _assert_owned_submission(user: AuthUser, submission_id: UUID) -> None:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT vendor_id FROM submissions WHERE id = %s", (submission_id,))
            row = cur.fetchone()
    if row is None:
        raise IntakeError(404, "NOT_FOUND", "Submission was not found.")
    if user.vendor_id != row["vendor_id"]:
        raise IntakeError(403, "FORBIDDEN", "You do not have access to this vendor record.")


def _create_uploading_submission(
    *,
    user: AuthUser,
    form: dict[str, str],
    previous_submission_id: UUID | None,
) -> tuple[UUID, int]:
    if user.vendor_id is None:
        raise IntakeError(403, "FORBIDDEN", "Vendor access is required.")
    vendor_id = user.vendor_id
    submission_id = uuid4()
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT id, current_status FROM vendors WHERE id = %s FOR UPDATE", (vendor_id,))
            vendor = cur.fetchone()
            if vendor is None:
                raise IntakeError(404, "NOT_FOUND", "Vendor record was not found.")
            cur.execute("SELECT vendor_id FROM vendor_master WHERE vendor_id = %s", (vendor_id,))
            if vendor.get("current_status") == "approved" or cur.fetchone() is not None:
                raise IntakeError(
                    409,
                    "VENDOR_ALREADY_APPROVED",
                    "This vendor is already approved. New submissions are not accepted.",
                )
            cur.execute(
                """
                SELECT id, version, status
                FROM submissions
                WHERE vendor_id = %s
                ORDER BY version DESC
                LIMIT 1
                FOR UPDATE
                """,
                (vendor_id,),
            )
            latest = cur.fetchone()
            if previous_submission_id is None:
                if latest and latest["status"] in ACTIVE_STATUSES:
                    raise IntakeError(
                        409,
                        "CONFLICT",
                        "A submission is already uploading or being processed.",
                    )
                version = 1 if latest is None else latest["version"] + 1
            else:
                if latest is None or latest["id"] != previous_submission_id:
                    raise IntakeError(409, "CONFLICT", "Only the latest submission can be resubmitted.")
                if latest["status"] not in RESUBMIT_STATUSES:
                    raise IntakeError(
                        409,
                        "CONFLICT",
                        "Resubmit is allowed only from pending or upload_failed.",
                    )
                version = latest["version"] + 1
            cur.execute(
                """
                INSERT INTO submissions (
                    id, vendor_id, version, previous_submission_id, status, processing_stage,
                    form_payload, submitted_legal_name, submitted_pan, submitted_gstin,
                    submitted_cin, submitted_account_number, submitted_by
                )
                VALUES (
                    %s, %s, %s, %s, 'uploading', 'queued',
                    %s, %s, %s, %s,
                    %s, %s, %s
                )
                """,
                (
                    submission_id,
                    vendor_id,
                    version,
                    previous_submission_id,
                    Jsonb(form),
                    form["legal_name"],
                    form["pan"],
                    form["gstin"],
                    form["cin"],
                    form["account_number"],
                    user.id,
                ),
            )
            cur.execute(
                """
                UPDATE vendors
                SET current_status = 'uploading',
                    current_submission_id = %s,
                    updated_at = now()
                WHERE id = %s
                """,
                (submission_id, vendor_id),
            )
            payload = {
                "legal_name": form["legal_name"],
                "pan_masked": mask_identifier(form["pan"]),
                "gstin_masked": mask_identifier(form["gstin"], keep_start=2, keep_end=3),
                "account_last4": form["account_number"][-4:],
            }
            pan_hash = hash_identifier(form["pan"])
            if pan_hash:
                payload["pan_hash"] = pan_hash
            write_audit_event(
                cur,
                vendor_id=vendor_id,
                submission_id=submission_id,
                event_type="submitted",
                actor_type="vendor",
                actor_id=user.id,
                payload=payload,
                dedupe_key=f"{submission_id}:1:submitted",
            )
        conn.commit()
    return submission_id, version


def submit_vendor_packet(
    *,
    user: AuthUser,
    idempotency_key: str,
    form: dict[str, str],
    uploads: dict[str, tuple[str | None, str | None, bytes]],
    previous_submission_id: UUID | None = None,
) -> tuple[int, dict[str, Any]]:
    if not idempotency_key.strip():
        raise IntakeError(422, "VALIDATION_ERROR", "Idempotency-Key is required.")
    route = RESUBMIT_ROUTE if previous_submission_id else SUBMIT_ROUTE
    cleaned_form = _normalize_form(form)
    validated: list[ValidatedFile] = []
    try:
        for doc_type in DOC_TYPES:
            if doc_type not in uploads:
                raise FileValidationError("UPLOAD_INCOMPLETE", "All four documents are required.")
            filename, declared_mime, content = uploads[doc_type]
            validated.append(
                validate_upload(
                    doc_type=doc_type,
                    filename=filename,
                    declared_mime=declared_mime,
                    content=content,
                )
            )
    except FileValidationError as exc:
        raise IntakeError(400, exc.code, exc.message) from exc

    if previous_submission_id is not None:
        _assert_owned_submission(user, previous_submission_id)

    payload_hash = request_hash(cleaned_form, {item.doc_type: item.sha256 for item in validated})
    existing = load_idempotent_response(user.id, route, idempotency_key)
    if existing:
        if existing["request_hash"] != payload_hash:
            raise IdempotencyConflict("Idempotency-Key was reused with a different payload.")
        return int(existing["response_code"]), dict(existing["response_body"])

    try:
        submission_id, version = _create_uploading_submission(
            user=user,
            form=cleaned_form,
            previous_submission_id=previous_submission_id,
        )
    except DatabaseUnavailable as exc:
        raise IntakeError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc

    vendor_id = user.vendor_id
    assert vendor_id is not None
    try:
        _store_files(vendor_id, submission_id, validated)
        body = _complete_upload(
            vendor_id=vendor_id,
            submission_id=submission_id,
            actor_id=user.id,
            files=validated,
            version=version,
        )
        save_idempotent_response(user.id, route, idempotency_key, payload_hash, 202, body)
        return 202, body
    except (StorageError, FileValidationError, DatabaseUnavailable):
        _fail_upload(vendor_id, submission_id, user.id)
        error_body = {
            "error": {
                "code": "UPLOAD_INCOMPLETE",
                "message": "One or more documents failed to store.",
                "details": {"submission_id": str(submission_id), "status": "upload_failed"},
            }
        }
        save_idempotent_response(user.id, route, idempotency_key, payload_hash, 500, error_body)
        raise IntakeError(500, "UPLOAD_INCOMPLETE", "One or more documents failed to store.")


def get_owned_submission(user: AuthUser, submission_id: UUID) -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM submissions WHERE id = %s", (submission_id,))
            row = cur.fetchone()
            if row is None:
                raise IntakeError(404, "NOT_FOUND", "Submission was not found.")
            assert_vendor_owns(user, row["vendor_id"])
            return _serialize_submission(cur, row, include_prefill=True)


def get_current_submission(user: AuthUser) -> dict[str, Any]:
    if user.vendor_id is None:
        raise IntakeError(403, "FORBIDDEN", "Vendor access is required.")
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT *
                FROM submissions
                WHERE vendor_id = %s
                ORDER BY version DESC
                LIMIT 1
                """,
                (user.vendor_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise IntakeError(404, "NOT_FOUND", "No submission exists yet.")
            return _serialize_submission(cur, row, include_prefill=True)


def list_submissions(user: AuthUser, page: int, page_size: int) -> dict[str, Any]:
    if user.vendor_id is None:
        raise IntakeError(403, "FORBIDDEN", "Vendor access is required.")
    page = max(page, 1)
    page_size = min(max(page_size, 1), 50)
    offset = (page - 1) * page_size
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT count(*) AS n FROM submissions WHERE vendor_id = %s",
                (user.vendor_id,),
            )
            total = cur.fetchone()["n"]
            cur.execute(
                """
                SELECT *
                FROM submissions
                WHERE vendor_id = %s
                ORDER BY version DESC
                LIMIT %s OFFSET %s
                """,
                (user.vendor_id, page_size, offset),
            )
            rows = list(cur.fetchall())
            items = []
            for row in rows:
                items.append(_serialize_submission(cur, row, include_prefill=False))
    return {"page": page, "page_size": page_size, "total": total, "items": items}


def signed_document_url(user: AuthUser, document_id: UUID, *, admin: bool = False) -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT d.id, d.storage_path, s.vendor_id
                FROM documents d
                JOIN submissions s ON s.id = d.submission_id
                WHERE d.id = %s
                """,
                (document_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise IntakeError(404, "NOT_FOUND", "Document was not found.")
    if admin:
        if user.role == "admin":
            pass
        elif is_demo_reviewer(user.email, user.role, user.vendor_id):
            if user.vendor_id != row["vendor_id"]:
                raise IntakeError(403, "FORBIDDEN", "This document is outside the reviewer demo scope.")
        else:
            raise IntakeError(403, "FORBIDDEN", "Admin access is required.")
    else:
        if user.role != "vendor":
            raise IntakeError(403, "FORBIDDEN", "Vendor access is required.")
        assert_vendor_owns(user, row["vendor_id"])
    try:
        url = get_storage().create_signed_url(
            object_path_from_storage_path(row["storage_path"]),
            SIGNED_URL_TTL_SECONDS,
        )
    except StorageError as exc:
        raise IntakeError(503, "SERVICE_UNAVAILABLE", "Storage is unavailable.") from exc
    return {"url": url, "expires_in": SIGNED_URL_TTL_SECONDS}


def fail_stale_uploads(max_age_minutes: int = 10) -> int:
    """Mark stale uploading submissions as upload_failed. Periodic sweeper belongs to Phase 7."""
    updated = 0
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, vendor_id, submitted_by
                FROM submissions
                WHERE status = 'uploading'
                  AND submitted_at < now() - (%s * interval '1 minute')
                """,
                (max_age_minutes,),
            )
            rows = list(cur.fetchall())
        conn.commit()
    for row in rows:
        _fail_upload(row["vendor_id"], row["id"], row["submitted_by"])
        updated += 1
    return updated
