"""Admin queue, evidence, review, reveal, dashboard, and audit reads."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.db import DatabaseUnavailable, get_connection
from app.deps import AuthUser
from app.guest import is_demo_reviewer, vendor_is_guest
from app.services.audit import hash_identifier, mask_account, mask_identifier, write_audit_event
from app.services.jobs import job_timeout_seconds
from app.validation.persistence import (
    PersistenceConstraintError,
    canonical_master_values,
    existing_master_conflict,
)

REVIEWABLE_STATUSES = {"pending", "rejected"}
QUEUE_STATUSES = {
    "uploading",
    "upload_failed",
    "queued",
    "processing",
    "approved",
    "pending",
    "rejected",
    "failed",
}
SENSITIVE_FIELDS = {"pan", "gstin", "cin", "account_number", "bank_account_number"}
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
GSTIN_RE = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
CIN_RE = re.compile(r"\b[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}\b")
ACCOUNT_RE = re.compile(r"\b[0-9]{9,18}\b")

NON_OVERRIDABLE_FAIL_CODES = {
    "DUPLICATE_CONFIRMED",
    "DOCUMENT_UNREADABLE",
    "DOCUMENT_TYPE_MISMATCH",
    "EXTRACTION_FAILED",
    "PAN_FORMAT",
    "GSTIN_FORMAT",
    "GSTIN_CHECKSUM",
    "CIN_FORMAT",
    "IFSC_FORMAT",
    "BANK_ACCOUNT_MASKED_MATCH",
    "VENDOR_ALREADY_APPROVED",
}
CONFIDENT_IDENTITY_CODES = {
    "GSTIN_EMBEDDED_PAN_MATCH",
    "PAN_FORM_VS_CARD",
    "GSTIN_FORM_VS_CERT",
    "CIN_FORM_VS_CERT",
}
MANDATORY_PREFIXES = ("FORM_", "DOCUMENT_")


class AdminError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def display_id(submission_id: UUID | str) -> str:
    return f"SUB-{str(submission_id).replace('-', '')[:8].upper()}"


def _search_compact(value: str) -> str:
    compact = value.replace("-", "").upper()
    if compact.startswith("SUB"):
        compact = compact[3:]
    return compact or value.replace("-", "").upper()


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def mask_field_value(field_name: str | None, value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    name = (field_name or "").lower()
    if name == "pan":
        return mask_identifier(text)
    if name == "gstin":
        return mask_identifier(text, keep_start=2, keep_end=3)
    if name == "cin":
        return mask_identifier(text, keep_start=4, keep_end=3)
    if name in {"account_number", "bank_account_number"}:
        return mask_account(text)
    return mask_embedded_identifiers(text)


def mask_embedded_identifiers(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value)
    text = GSTIN_RE.sub(lambda match: mask_identifier(match.group(0), keep_start=2, keep_end=3), text)
    text = CIN_RE.sub(lambda match: mask_identifier(match.group(0), keep_start=4, keep_end=3), text)
    text = PAN_RE.sub(lambda match: mask_identifier(match.group(0)), text)
    text = ACCOUNT_RE.sub(lambda match: mask_account(match.group(0)), text)
    return text


def mask_queue_pan(pan: str) -> str:
    text = pan.strip().upper()
    if len(text) < 5:
        return "*" * len(text)
    return f"{'*' * (len(text) - 5)}{text[-5:]}"


def _mask_form(payload: dict[str, Any]) -> dict[str, Any]:
    form = dict(payload or {})
    if form.get("pan"):
        form["pan"] = mask_identifier(str(form["pan"]))
    if form.get("gstin"):
        form["gstin"] = mask_identifier(str(form["gstin"]), keep_start=2, keep_end=3)
    if form.get("cin"):
        form["cin"] = mask_identifier(str(form["cin"]), keep_start=4, keep_end=3)
    if form.get("account_number"):
        form["account_number"] = mask_account(str(form["account_number"]))
    return form


def _is_demo_reviewer(user: AuthUser) -> bool:
    return is_demo_reviewer(user.email, user.role, user.vendor_id)


def _require_admin(user: AuthUser) -> None:
    if user.role == "admin" or _is_demo_reviewer(user):
        return
    raise AdminError(403, "FORBIDDEN", "Admin access is required.")


def _demo_vendor_id(user: AuthUser) -> UUID | None:
    if _is_demo_reviewer(user):
        return user.vendor_id
    return None


def _assert_submission_scope(user: AuthUser, vendor_id: UUID) -> None:
    scoped = _demo_vendor_id(user)
    if scoped is not None and scoped != vendor_id:
        raise AdminError(403, "FORBIDDEN", "This submission is outside the reviewer demo scope.")


def assert_admin_submission_scope(user: AuthUser, submission_id: UUID) -> None:
    _require_admin(user)
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT vendor_id FROM submissions WHERE id = %s", (submission_id,))
                row = cur.fetchone()
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc
    if row is None:
        raise AdminError(404, "NOT_FOUND", "Submission was not found.")
    _assert_submission_scope(user, row["vendor_id"])


def _page_bounds(page: int, page_size: int) -> tuple[int, int, int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 50)
    return page, page_size, (page - 1) * page_size


def _check_blocks_approval(check: dict[str, Any]) -> str | None:
    code = str(check.get("check_code") or "")
    status = str(check.get("status") or "")
    if status in {"pass", "skipped"}:
        return None
    if code in NON_OVERRIDABLE_FAIL_CODES and status == "fail":
        return check.get("message") or code
    if code in CONFIDENT_IDENTITY_CODES and status == "fail":
        return check.get("message") or code
    if code.startswith(MANDATORY_PREFIXES) and code.endswith("_PRESENT") and status == "fail":
        return check.get("message") or code
    if code == "BANK_ACCOUNT_MASKED_MATCH" and status in {"fail", "needs_review"}:
        return check.get("message") or code
    return None


def approval_blockers(checks: list[dict[str, Any]]) -> list[dict[str, str]]:
    blockers: list[dict[str, str]] = []
    for check in checks:
        reason = _check_blocks_approval(check)
        if reason:
            blockers.append({"check_code": str(check["check_code"]), "message": reason})
    return blockers


def _load_checks(cur: Any, submission_id: UUID, attempt: int) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT check_code, category, status, severity, field_name, source_a, source_b,
               value_a, value_b, normalized_a, normalized_b, match_result, message, created_at
        FROM validation_checks
        WHERE submission_id = %s AND attempt = %s
        ORDER BY check_code
        """,
        (submission_id, attempt),
    )
    rows = []
    for row in cur.fetchall():
        field_name = row["field_name"]
        rows.append(
            {
                "check_code": row["check_code"],
                "category": row["category"],
                "status": row["status"],
                "severity": row["severity"],
                "field_name": field_name,
                "source_a": row["source_a"],
                "source_b": row["source_b"],
                "value_a": mask_field_value(field_name, row["value_a"]),
                "value_b": mask_field_value(field_name, row["value_b"]),
                "normalized_a": mask_field_value(field_name, row["normalized_a"]),
                "normalized_b": mask_field_value(field_name, row["normalized_b"]),
                "match_result": row["match_result"],
                "message": mask_embedded_identifiers(row["message"]),
                "created_at": _iso(row["created_at"]),
            }
        )
    return rows


def _load_documents(cur: Any, submission_id: UUID, attempt: int) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT id, doc_type, original_filename, mime_type, detected_signature,
               file_size_bytes, page_count, uploaded_at
        FROM documents
        WHERE submission_id = %s
        ORDER BY doc_type
        """,
        (submission_id,),
    )
    documents = list(cur.fetchall())
    cur.execute(
        """
        SELECT id, document_id, status, detected_doc_type, extraction_method,
               overall_confidence, ocr_mean_confidence, pages_processed,
               used_vision_verification, model_name, groq_response, error_message
        FROM extraction_runs
        WHERE submission_id = %s AND attempt = %s
        """,
        (submission_id, attempt),
    )
    runs = {row["document_id"]: row for row in cur.fetchall()}
    run_ids = [row["id"] for row in runs.values()]
    fields_by_run: dict[Any, list[dict[str, Any]]] = {}
    pages_by_run: dict[Any, list[dict[str, Any]]] = {}
    if run_ids:
        cur.execute(
            """
            SELECT extraction_run_id, field_name, raw_value, normalized_value, page_number,
                   evidence_snippet, ocr_supported, vision_supported, format_valid,
                   groq_confidence, combined_confidence, source
            FROM extraction_fields
            WHERE extraction_run_id = ANY(%s)
            ORDER BY field_name
            """,
            (run_ids,),
        )
        for field in cur.fetchall():
            fields_by_run.setdefault(field["extraction_run_id"], []).append(field)
        cur.execute(
            """
            SELECT extraction_run_id, page_number, extraction_method, ocr_mean_confidence,
                   rotation_applied, char_count, status
            FROM extraction_pages
            WHERE extraction_run_id = ANY(%s)
            ORDER BY page_number
            """,
            (run_ids,),
        )
        for page in cur.fetchall():
            pages_by_run.setdefault(page["extraction_run_id"], []).append(page)

    payload = []
    for document in documents:
        run = runs.get(document["id"])
        extracted_fields = []
        pages = []
        extraction_mode = None
        if run:
            groq = run.get("groq_response") or {}
            if isinstance(groq, dict):
                extraction_mode = groq.get("extraction_mode")
            if not extraction_mode and run.get("model_name") == "fixture":
                extraction_mode = "fixture"
            elif not extraction_mode:
                extraction_mode = "live"
            for field in fields_by_run.get(run["id"], []):
                extracted_fields.append(
                    {
                        "field_name": field["field_name"],
                        "raw_value": mask_field_value(field["field_name"], field["raw_value"]),
                        "normalized_value": mask_field_value(field["field_name"], field["normalized_value"]),
                        "page_number": field["page_number"],
                        "evidence_snippet": mask_embedded_identifiers(field["evidence_snippet"]),
                        "ocr_supported": field["ocr_supported"],
                        "vision_supported": field["vision_supported"],
                        "format_valid": field["format_valid"],
                        "combined_confidence": _as_float(field["combined_confidence"]),
                        "source": field["source"],
                    }
                )
            for page in pages_by_run.get(run["id"], []):
                pages.append(
                    {
                        "page_number": page["page_number"],
                        "extraction_method": page["extraction_method"],
                        "ocr_mean_confidence": _as_float(page["ocr_mean_confidence"]),
                        "rotation_applied": page["rotation_applied"],
                        "char_count": page["char_count"],
                        "status": page["status"],
                    }
                )
        payload.append(
            {
                "id": str(document["id"]),
                "doc_type": document["doc_type"],
                "original_filename": document["original_filename"],
                "mime_type": document["mime_type"],
                "detected_signature": document["detected_signature"],
                "file_size_bytes": document["file_size_bytes"],
                "page_count": document["page_count"],
                "uploaded_at": _iso(document["uploaded_at"]),
                "extraction_status": run["status"] if run else "unavailable",
                "detected_doc_type": run["detected_doc_type"] if run else None,
                "extraction_method": run["extraction_method"] if run else None,
                "overall_confidence": _as_float(run["overall_confidence"]) if run else None,
                "ocr_mean_confidence": _as_float(run["ocr_mean_confidence"]) if run else None,
                "pages_processed": run["pages_processed"] if run else 0,
                "used_vision_verification": bool(run["used_vision_verification"]) if run else False,
                "extraction_mode": extraction_mode,
                "error_message": run["error_message"] if run else None,
                "extracted_fields": extracted_fields,
                "pages": pages,
            }
        )
    return payload


def _queue_item(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "display_id": display_id(row["id"]),
        "vendor_id": str(row["vendor_id"]),
        "submitted_legal_name": row["submitted_legal_name"],
        "submitted_pan": mask_queue_pan(row["submitted_pan"]),
        "version": row["version"],
        "status": row["status"],
        "processing_stage": row["processing_stage"],
        "needs_human_review": bool(row["needs_human_review"]),
        "submitted_at": _iso(row["submitted_at"]),
        "decision": row["decision"],
        "decision_source": row["decision_source"],
        "explanation": mask_embedded_identifiers(row["explanation"]),
    }


def list_admin_submissions(
    user: AuthUser,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    search: str | None = None,
    needs_human_review: bool | None = None,
    sort: str = "newest",
) -> dict[str, Any]:
    _require_admin(user)
    page, page_size, offset = _page_bounds(page, page_size)
    clauses = ["TRUE"]
    params: list[Any] = []
    scoped_vendor_id = _demo_vendor_id(user)
    if scoped_vendor_id is not None:
        clauses.append("vendor_id = %s")
        params.append(scoped_vendor_id)
    if status:
        if status == "processing":
            clauses.append("status IN ('uploading', 'queued', 'processing')")
        elif status not in QUEUE_STATUSES:
            raise AdminError(422, "VALIDATION_ERROR", "Unknown status filter.")
        else:
            clauses.append("status = %s")
            params.append(status)
    if needs_human_review is True:
        clauses.append("needs_human_review = true")
    elif needs_human_review is False:
        clauses.append("needs_human_review = false")
    if search and search.strip():
        raw = search.strip()
        term = f"%{raw}%"
        compact = _search_compact(raw)
        clauses.append(
            """
            (
                submitted_legal_name ILIKE %s
                OR submitted_pan ILIKE %s
                OR id::text ILIKE %s
                OR replace(id::text, '-', '') ILIKE %s
            )
            """
        )
        params.extend([term, term, term, f"%{compact}%"])
    where_sql = " AND ".join(clauses)
    order_sql = "submitted_at ASC" if sort == "oldest" else "submitted_at DESC"
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(f"SELECT count(*) AS n FROM submissions WHERE {where_sql}", params)
                total = int(cur.fetchone()["n"])
                cur.execute(
                    f"""
                    SELECT id, vendor_id, submitted_legal_name, submitted_pan, version, status,
                           processing_stage, needs_human_review, submitted_at, decision,
                           decision_source, explanation
                    FROM submissions
                    WHERE {where_sql}
                    ORDER BY {order_sql}
                    LIMIT %s OFFSET %s
                    """,
                    [*params, page_size, offset],
                )
                items = [_queue_item(row) for row in cur.fetchall()]
                if scoped_vendor_id is None:
                    cur.execute(
                        "SELECT count(*) AS n FROM submissions WHERE needs_human_review = true AND status = 'pending'"
                    )
                else:
                    cur.execute(
                        """
                        SELECT count(*) AS n FROM submissions
                        WHERE needs_human_review = true AND status = 'pending' AND vendor_id = %s
                        """,
                        (scoped_vendor_id,),
                    )
                review_count = int(cur.fetchone()["n"])
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "review_count": review_count,
        "items": items,
    }


def get_admin_submission(user: AuthUser, submission_id: UUID) -> dict[str, Any]:
    _require_admin(user)
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT * FROM submissions WHERE id = %s", (submission_id,))
                row = cur.fetchone()
                if row is None:
                    raise AdminError(404, "NOT_FOUND", "Submission was not found.")
                _assert_submission_scope(user, row["vendor_id"])
                attempt = int(row["current_attempt"])
                documents = _load_documents(cur, row["id"], attempt)
                checks = _load_checks(cur, row["id"], attempt)
                blockers = approval_blockers(checks)
                cur.execute(
                    """
                    SELECT status, locked_at, updated_at, timeout_at
                    FROM processing_jobs
                    WHERE submission_id = %s
                    ORDER BY attempt DESC
                    LIMIT 1
                    """,
                    (row["id"],),
                )
                job = cur.fetchone()
                can_reprocess = _can_reprocess(cur, row, job)
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc

    form = _mask_form(row.get("form_payload") or {})
    review_allowed = row["status"] in REVIEWABLE_STATUSES
    return {
        "id": str(row["id"]),
        "display_id": display_id(row["id"]),
        "vendor_id": str(row["vendor_id"]),
        "version": row["version"],
        "previous_submission_id": str(row["previous_submission_id"]) if row["previous_submission_id"] else None,
        "status": row["status"],
        "processing_stage": row["processing_stage"],
        "current_attempt": attempt,
        "submitted_legal_name": row["submitted_legal_name"],
        "submitted_pan": mask_identifier(row["submitted_pan"]),
        "submitted_gstin": mask_identifier(row["submitted_gstin"], keep_start=2, keep_end=3),
        "submitted_cin": mask_identifier(row["submitted_cin"], keep_start=4, keep_end=3),
        "submitted_account_number": mask_account(row["submitted_account_number"]),
        "form_snapshot": form,
        "decision": row["decision"],
        "decision_source": row["decision_source"],
        "needs_human_review": bool(row["needs_human_review"]),
        "explanation": mask_embedded_identifiers(row["explanation"]),
        "vendor_message": mask_embedded_identifiers(row["vendor_message"]),
        "correction_fields": row["correction_fields"] or [],
        "submitted_at": _iso(row["submitted_at"]),
        "decided_at": _iso(row["decided_at"]),
        "processing_error": row["processing_error"],
        "documents": documents,
        "validation_checks": checks,
        "approval_blocked": bool(blockers) or not review_allowed,
        "approval_blockers": blockers,
        "review_allowed": review_allowed,
        "can_reprocess": can_reprocess,
        "masked": True,
    }


def _can_reprocess(cur: Any, submission: dict[str, Any], job: dict[str, Any] | None) -> bool:
    if submission["decision"] is not None or submission["status"] in {"approved", "pending", "rejected"}:
        return False
    if submission["status"] == "failed":
        return True
    if submission["status"] not in {"queued", "processing"}:
        return False
    timeout = job_timeout_seconds()
    stamp = None
    if job and job.get("locked_at"):
        stamp = job["locked_at"]
    elif job:
        stamp = job["updated_at"]
    else:
        stamp = submission["submitted_at"]
    cur.execute("SELECT now() - %s > (%s * interval '1 second') AS stale", (stamp, timeout))
    return bool(cur.fetchone()["stale"])


def list_submission_audit(
    user: AuthUser,
    submission_id: UUID,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    _require_admin(user)
    page, page_size, offset = _page_bounds(page, page_size)
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT id, vendor_id FROM submissions WHERE id = %s", (submission_id,))
                submission = cur.fetchone()
                if submission is None:
                    raise AdminError(404, "NOT_FOUND", "Submission was not found.")
                _assert_submission_scope(user, submission["vendor_id"])
                cur.execute(
                    "SELECT count(*) AS n FROM audit_events WHERE submission_id = %s",
                    (submission_id,),
                )
                total = int(cur.fetchone()["n"])
                cur.execute(
                    """
                    SELECT id, vendor_id, submission_id, event_type, actor_type, actor_id, payload, created_at
                    FROM audit_events
                    WHERE submission_id = %s
                    ORDER BY created_at ASC, id ASC
                    LIMIT %s OFFSET %s
                    """,
                    (submission_id, page_size, offset),
                )
                items = [_audit_item(row) for row in cur.fetchall()]
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc
    return {"page": page, "page_size": page_size, "total": total, "items": items}


def list_admin_audit(
    user: AuthUser,
    *,
    page: int = 1,
    page_size: int = 20,
    event_type: str | None = None,
    search: str | None = None,
) -> dict[str, Any]:
    _require_admin(user)
    page, page_size, offset = _page_bounds(page, page_size)
    clauses = ["TRUE"]
    params: list[Any] = []
    scoped_vendor_id = _demo_vendor_id(user)
    if scoped_vendor_id is not None:
        clauses.append("vendor_id = %s")
        params.append(scoped_vendor_id)
    if event_type:
        clauses.append("event_type = %s")
        params.append(event_type)
    if search and search.strip():
        raw = search.strip()
        term = f"%{raw}%"
        compact = _search_compact(raw)
        clauses.append(
            """
            (
                event_type ILIKE %s
                OR submission_id::text ILIKE %s
                OR replace(coalesce(submission_id::text, ''), '-', '') ILIKE %s
                OR payload::text ILIKE %s
            )
            """
        )
        params.extend([term, term, f"%{compact}%", term])
    where_sql = " AND ".join(clauses)
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(f"SELECT count(*) AS n FROM audit_events WHERE {where_sql}", params)
                total = int(cur.fetchone()["n"])
                cur.execute(
                    f"""
                    SELECT id, vendor_id, submission_id, event_type, actor_type, actor_id, payload, created_at
                    FROM audit_events
                    WHERE {where_sql}
                    ORDER BY created_at DESC, id DESC
                    LIMIT %s OFFSET %s
                    """,
                    [*params, page_size, offset],
                )
                items = [_audit_item(row) for row in cur.fetchall()]
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc
    return {"page": page, "page_size": page_size, "total": total, "items": items}


def _audit_item(row: dict[str, Any]) -> dict[str, Any]:
    payload = row.get("payload") or {}
    if isinstance(payload, dict):
        payload = {key: mask_embedded_identifiers(str(value)) if isinstance(value, str) else value for key, value in payload.items()}
    return {
        "id": str(row["id"]),
        "vendor_id": str(row["vendor_id"]),
        "submission_id": str(row["submission_id"]) if row["submission_id"] else None,
        "display_id": display_id(row["submission_id"]) if row["submission_id"] else None,
        "event_type": row["event_type"],
        "actor_type": row["actor_type"],
        "actor_id": str(row["actor_id"]) if row["actor_id"] else None,
        "payload": payload,
        "created_at": _iso(row["created_at"]),
    }


def reveal_sensitive_fields(user: AuthUser, submission_id: UUID, reason: str, fields: list[str]) -> dict[str, Any]:
    _require_admin(user)
    cleaned_reason = reason.strip()
    if not cleaned_reason:
        raise AdminError(422, "VALIDATION_ERROR", "A reveal reason is required.")
    requested = [field for field in fields if field in {"account_number", "pan"}]
    if not requested:
        requested = ["account_number", "pan"]
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT * FROM submissions WHERE id = %s", (submission_id,))
                row = cur.fetchone()
                if row is None:
                    raise AdminError(404, "NOT_FOUND", "Submission was not found.")
                _assert_submission_scope(user, row["vendor_id"])
                revealed: dict[str, str] = {}
                if "account_number" in requested:
                    revealed["account_number"] = row["submitted_account_number"]
                if "pan" in requested:
                    revealed["pan"] = row["submitted_pan"]
                write_audit_event(
                    cur,
                    vendor_id=row["vendor_id"],
                    submission_id=row["id"],
                    event_type="sensitive_unmasked",
                    actor_type="admin",
                    actor_id=user.id,
                    payload={
                        "fields": requested,
                        "reason": cleaned_reason,
                        "account_last4": row["submitted_account_number"][-4:],
                        "pan_masked": mask_identifier(row["submitted_pan"]),
                    },
                )
            conn.commit()
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc
    return {
        "submission_id": str(submission_id),
        "fields": revealed,
        "expires_in": 60,
        "reason": cleaned_reason,
    }


def review_submission(user: AuthUser, submission_id: UUID, action: str, note: str) -> dict[str, Any]:
    _require_admin(user)
    cleaned_note = note.strip()
    if not cleaned_note:
        raise AdminError(422, "VALIDATION_ERROR", "A reviewer note is required.")
    if action not in {"approve", "pending", "reject"}:
        raise AdminError(422, "VALIDATION_ERROR", "Review action must be approve, pending, or reject.")
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT * FROM submissions WHERE id = %s FOR UPDATE", (submission_id,))
                submission = cur.fetchone()
                if submission is None:
                    raise AdminError(404, "NOT_FOUND", "Submission was not found.")
                _assert_submission_scope(user, submission["vendor_id"])
                cur.execute("SELECT id FROM vendors WHERE id = %s FOR UPDATE", (submission["vendor_id"],))
                if submission["status"] not in REVIEWABLE_STATUSES:
                    raise AdminError(
                        409,
                        "CONFLICT",
                        "Review is allowed only for pending or rejected submissions.",
                    )
                attempt = int(submission["current_attempt"])
                checks = _load_checks(cur, submission["id"], attempt)
                blockers = approval_blockers(checks)
                if action == "approve":
                    if blockers:
                        raise AdminError(
                            409,
                            "OVERRIDE_BLOCKED",
                            "This submission has a non-overridable validation failure and cannot be approved.",
                            {"blockers": blockers},
                        )
                    _approve_override(cur, submission, user, cleaned_note, attempt)
                elif action == "pending":
                    _write_admin_decision(
                        cur,
                        submission,
                        user,
                        attempt,
                        "pending",
                        cleaned_note,
                        vendor_message="This packet remains pending human review. " + cleaned_note,
                    )
                else:
                    _write_admin_decision(
                        cur,
                        submission,
                        user,
                        attempt,
                        "rejected",
                        cleaned_note,
                        vendor_message="Onboarding cannot continue on this packet. " + cleaned_note,
                    )
            conn.commit()
    except UniqueViolation:
        return _reject_duplicate_race(user, submission_id, cleaned_note)
    except PersistenceConstraintError as exc:
        raise AdminError(409, "CONFLICT", str(exc)) from exc
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc
    return get_admin_submission(user, submission_id)


def _approve_override(cur: Any, submission: dict[str, Any], user: AuthUser, note: str, attempt: int) -> None:
    values = canonical_master_values(submission)
    conflict = existing_master_conflict(cur, submission["vendor_id"], values)
    if conflict:
        raise AdminError(
            409,
            "OVERRIDE_BLOCKED",
            "This submission matches an approved PAN, GSTIN, or CIN and cannot be approved.",
            {"matched_vendor_id": conflict[0], "field_name": conflict[1]},
        )
    cur.execute("SELECT vendor_id FROM vendor_master WHERE vendor_id = %s FOR UPDATE", (submission["vendor_id"],))
    if cur.fetchone() is not None:
        raise AdminError(409, "CONFLICT", "This vendor is already approved.")
    if not vendor_is_guest(cur, submission["vendor_id"]):
        cur.execute(
            """
            INSERT INTO vendor_master (
                vendor_id, legal_name, pan, gstin, cin, bank_account_number,
                ifsc, registered_address, source_submission_id, approved_by
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'admin')
            """,
            (
                submission["vendor_id"],
                values["legal_name"],
                values["pan"],
                values["gstin"],
                values["cin"],
                values["bank_account_number"],
                values["ifsc"],
                values["registered_address"],
                submission["id"],
            ),
        )
    _write_admin_decision(
        cur,
        submission,
        user,
        attempt,
        "approved",
        note,
        vendor_message="Your vendor onboarding packet was approved. No action is required.",
    )


def _write_admin_decision(
    cur: Any,
    submission: dict[str, Any],
    user: AuthUser,
    attempt: int,
    decision: str,
    note: str,
    *,
    vendor_message: str,
) -> None:
    cur.execute(
        """
        UPDATE submissions
        SET status = %s,
            processing_stage = 'completed',
            decision = %s,
            decision_source = 'admin',
            needs_human_review = %s,
            explanation = %s,
            vendor_message = %s,
            decided_at = now()
        WHERE id = %s
        """,
        (
            decision,
            decision,
            decision == "pending",
            f"Admin {decision}: {note}",
            vendor_message,
            submission["id"],
        ),
    )
    cur.execute(
        """
        UPDATE vendors
        SET current_status = %s, current_submission_id = %s, updated_at = now()
        WHERE id = %s
        """,
        (decision, submission["id"], submission["vendor_id"]),
    )
    payload = {
        "decision": decision,
        "attempt": attempt,
        "note": note,
        "pan": mask_identifier(submission["submitted_pan"]),
        "gstin": mask_identifier(submission["submitted_gstin"]),
        "cin": mask_identifier(submission["submitted_cin"]),
        "account": mask_account(submission["submitted_account_number"]),
        "pan_hash": hash_identifier(submission["submitted_pan"]),
    }
    write_audit_event(
        cur,
        vendor_id=submission["vendor_id"],
        submission_id=submission["id"],
        event_type="admin_reviewed",
        actor_type="admin",
        actor_id=user.id,
        payload=payload,
    )
    write_audit_event(
        cur,
        vendor_id=submission["vendor_id"],
        submission_id=submission["id"],
        event_type="decision_made",
        actor_type="admin",
        actor_id=user.id,
        payload=payload,
        dedupe_key=f"{submission['id']}:{attempt}:admin_decision_made:{decision}",
    )


def _reject_duplicate_race(user: AuthUser, submission_id: UUID, note: str) -> dict[str, Any]:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM submissions WHERE id = %s FOR UPDATE", (submission_id,))
            submission = cur.fetchone()
            if submission is None:
                raise AdminError(404, "NOT_FOUND", "Submission was not found.")
            _assert_submission_scope(user, submission["vendor_id"])
            cur.execute("SELECT id FROM vendors WHERE id = %s FOR UPDATE", (submission["vendor_id"],))
            _write_admin_decision(
                cur,
                submission,
                user,
                int(submission["current_attempt"]),
                "rejected",
                note,
                vendor_message="Onboarding cannot continue on this packet because a confirmed duplicate was found.",
            )
        conn.commit()
    raise AdminError(
        409,
        "DUPLICATE_CONFIRMED",
        "Approval failed because a PAN, GSTIN, or CIN unique index conflicted. The case was rejected as a duplicate.",
    )


def list_admin_vendors(user: AuthUser, *, page: int = 1, page_size: int = 20, search: str | None = None) -> dict[str, Any]:
    _require_admin(user)
    page, page_size, offset = _page_bounds(page, page_size)
    clauses = ["TRUE"]
    params: list[Any] = []
    scoped_vendor_id = _demo_vendor_id(user)
    if scoped_vendor_id is not None:
        clauses.append("v.id = %s")
        params.append(scoped_vendor_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        clauses.append("(vm.legal_name ILIKE %s OR vm.pan ILIKE %s OR v.id::text ILIKE %s)")
        params.extend([term, term, term])
    where_sql = " AND ".join(clauses)
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""
                    SELECT count(*) AS n
                    FROM vendors v
                    LEFT JOIN vendor_master vm ON vm.vendor_id = v.id
                    WHERE {where_sql}
                    """,
                    params,
                )
                total = int(cur.fetchone()["n"])
                cur.execute(
                    f"""
                    SELECT v.id, v.current_status, v.current_submission_id, v.created_at,
                           vm.legal_name, vm.pan, vm.gstin, vm.cin, vm.bank_account_number,
                           vm.ifsc, vm.approved_at, vm.approved_by, vm.source_submission_id
                    FROM vendors v
                    LEFT JOIN vendor_master vm ON vm.vendor_id = v.id
                    WHERE {where_sql}
                    ORDER BY COALESCE(vm.approved_at, v.created_at) DESC
                    LIMIT %s OFFSET %s
                    """,
                    [*params, page_size, offset],
                )
                items = []
                for row in cur.fetchall():
                    items.append(
                        {
                            "vendor_id": str(row["id"]),
                            "current_status": row["current_status"],
                            "current_submission_id": str(row["current_submission_id"]) if row["current_submission_id"] else None,
                            "legal_name": row["legal_name"],
                            "pan": mask_identifier(row["pan"]) if row["pan"] else None,
                            "gstin": mask_identifier(row["gstin"], keep_start=2, keep_end=3) if row["gstin"] else None,
                            "cin": mask_identifier(row["cin"], keep_start=4, keep_end=3) if row["cin"] else None,
                            "bank_account_number": mask_account(row["bank_account_number"]) if row["bank_account_number"] else None,
                            "ifsc": row["ifsc"],
                            "approved_at": _iso(row["approved_at"]),
                            "approved_by": row["approved_by"],
                            "source_submission_id": str(row["source_submission_id"]) if row["source_submission_id"] else None,
                            "approved": row["legal_name"] is not None,
                        }
                    )
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc
    return {"page": page, "page_size": page_size, "total": total, "items": items}


def get_dashboard(user: AuthUser) -> dict[str, Any]:
    _require_admin(user)
    scoped_vendor_id = _demo_vendor_id(user)
    vendor_filter = " AND id = %s" if scoped_vendor_id is not None else ""
    submission_filter = " AND vendor_id = %s" if scoped_vendor_id is not None else ""
    scope_params: tuple[Any, ...] = (scoped_vendor_id,) if scoped_vendor_id is not None else ()
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(f"SELECT count(*) AS n FROM vendors WHERE TRUE{vendor_filter}", scope_params)
                total_vendors = int(cur.fetchone()["n"])
                cur.execute(
                    f"SELECT count(*) AS n FROM vendors WHERE created_at >= date_trunc('month', now()){vendor_filter}",
                    scope_params,
                )
                vendors_this_month = int(cur.fetchone()["n"])
                cur.execute(f"SELECT count(*) AS n FROM submissions WHERE TRUE{submission_filter}", scope_params)
                total_submissions = int(cur.fetchone()["n"])
                cur.execute(
                    f"SELECT count(*) AS n FROM submissions WHERE status = 'approved'{submission_filter}",
                    scope_params,
                )
                approved = int(cur.fetchone()["n"])
                cur.execute(
                    f"SELECT count(*) AS n FROM submissions WHERE status = 'rejected'{submission_filter}",
                    scope_params,
                )
                rejected = int(cur.fetchone()["n"])
                cur.execute(
                    f"""
                    SELECT count(*) AS n FROM submissions
                    WHERE needs_human_review = true AND status = 'pending'{submission_filter}
                    """,
                    scope_params,
                )
                pending_reviews = int(cur.fetchone()["n"])
                cur.execute(
                    f"""
                    SELECT count(*) AS n FROM submissions
                    WHERE status IN ('queued', 'processing', 'uploading', 'failed'){submission_filter}
                    """,
                    scope_params,
                )
                processing_failed = int(cur.fetchone()["n"])
                cur.execute(
                    f"SELECT count(*) AS n FROM submissions WHERE status = 'failed'{submission_filter}",
                    scope_params,
                )
                failed = int(cur.fetchone()["n"])
                if scoped_vendor_id is None:
                    cur.execute(
                        """
                        SELECT count(*) AS n
                        FROM extraction_runs
                        WHERE status = 'failed'
                        """
                    )
                else:
                    cur.execute(
                        """
                        SELECT count(*) AS n
                        FROM extraction_runs er
                        JOIN submissions s ON s.id = er.submission_id
                        WHERE er.status = 'failed' AND s.vendor_id = %s
                        """,
                        (scoped_vendor_id,),
                    )
                failed_ocr = int(cur.fetchone()["n"])
                cur.execute(
                    f"""
                    SELECT submitted_at::date AS day, count(*) AS n
                    FROM submissions
                    WHERE submitted_at >= (now() - interval '6 days')::date{submission_filter}
                    GROUP BY submitted_at::date
                    ORDER BY day
                    """,
                    scope_params,
                )
                volume_rows = {row["day"]: int(row["n"]) for row in cur.fetchall()}
                cur.execute(
                    f"""
                    SELECT s.id, s.submitted_legal_name, s.version, s.explanation, s.submitted_at
                    FROM submissions s
                    WHERE s.needs_human_review = true AND s.status = 'pending'{submission_filter.replace('vendor_id', 's.vendor_id')}
                    ORDER BY s.submitted_at DESC
                    LIMIT 8
                    """,
                    scope_params,
                )
                pending_items = [
                    {
                        "id": str(row["id"]),
                        "display_id": display_id(row["id"]),
                        "submitted_legal_name": row["submitted_legal_name"],
                        "version": row["version"],
                        "flagged_reason": mask_embedded_identifiers(row["explanation"]) or "Human review required",
                        "submitted_at": _iso(row["submitted_at"]),
                    }
                    for row in cur.fetchall()
                ]
                cur.execute(
                    f"""
                    SELECT id, submitted_legal_name, status, processing_error, processing_stage, submitted_at, decided_at
                    FROM submissions
                    WHERE status IN ('failed', 'approved', 'pending', 'rejected'){submission_filter}
                    ORDER BY COALESCE(decided_at, submitted_at) DESC
                    LIMIT 8
                    """,
                    scope_params,
                )
                alerts = []
                for row in cur.fetchall():
                    if row["status"] == "failed":
                        alerts.append(
                            {
                                "kind": "error",
                                "title": "Processing failed",
                                "detail": mask_embedded_identifiers(row["processing_error"])
                                or f"{display_id(row['id'])} exhausted processing retries.",
                                "at": _iso(row["decided_at"] or row["submitted_at"]),
                                "submission_id": str(row["id"]),
                            }
                        )
                    elif row["status"] == "approved":
                        alerts.append(
                            {
                                "kind": "info",
                                "title": "Recent submission",
                                "detail": f"{row['submitted_legal_name']} ({display_id(row['id'])}) was approved.",
                                "at": _iso(row["decided_at"] or row["submitted_at"]),
                                "submission_id": str(row["id"]),
                            }
                        )
                    elif row["status"] == "pending":
                        alerts.append(
                            {
                                "kind": "warning",
                                "title": "Pending review",
                                "detail": f"{row['submitted_legal_name']} ({display_id(row['id'])}) is pending.",
                                "at": _iso(row["submitted_at"]),
                                "submission_id": str(row["id"]),
                            }
                        )
                cur.execute(
                    f"""
                    SELECT count(*) AS n FROM submissions
                    WHERE status IN ('queued', 'processing', 'pending'){submission_filter}
                    """,
                    scope_params,
                )
                queue_count = int(cur.fetchone()["n"])
    except DatabaseUnavailable as exc:
        raise AdminError(503, "SERVICE_UNAVAILABLE", "Database is unavailable.") from exc

    today = datetime.now(timezone.utc).date()
    volume = []
    total_volume = 0
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        count = volume_rows.get(day, 0)
        total_volume += count
        volume.append({"date": day.isoformat(), "label": f"{day.day:02d}", "count": count})

    decided = approved + rejected
    approval_rate = round((approved / decided) * 100, 1) if decided else 0.0
    avg_per_vendor = round(total_submissions / total_vendors, 2) if total_vendors else 0.0
    rejected_pct = round((rejected / total_submissions) * 100, 1) if total_submissions else 0.0
    return {
        "total_vendors": total_vendors,
        "vendors_this_month": vendors_this_month,
        "total_submissions": total_submissions,
        "avg_submissions_per_vendor": avg_per_vendor,
        "approved": approved,
        "approval_rate": approval_rate,
        "pending_reviews": pending_reviews,
        "rejected": rejected,
        "rejected_pct": rejected_pct,
        "processing_failed": processing_failed,
        "failed": failed,
        "failed_ocr": failed_ocr,
        "queue_count": queue_count,
        "volume_last_7_days": volume,
        "volume_total": total_volume,
        "status_distribution": {
            "approved": approved,
            "rejected": rejected,
            "processing_failed": processing_failed,
            "pending_reviews": pending_reviews,
            "total": total_submissions,
        },
        "pending_review_items": pending_items,
        "alerts": alerts[:6],
    }
