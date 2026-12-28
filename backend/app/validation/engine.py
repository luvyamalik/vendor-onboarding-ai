"""Deterministic validation engine. Consumes extraction evidence; never calls Groq."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from psycopg.rows import dict_row

from app.db import get_connection
from app.services.extraction import gst_pan_required
from app.validation.cross_checks import run_cross_checks
from app.validation.decision import decide
from app.validation.duplicates import evaluate_duplicates, load_duplicate_context
from app.validation.formats import (
    account_format_valid,
    cin_format_valid,
    gstin_checksum_valid,
    gstin_format_valid,
    ifsc_format_valid,
    normalize_identifier,
    pan_format_valid,
    phone_format_valid,
)
from app.validation.models import (
    DOC_TYPES,
    FORM_FIELDS,
    REQUIRED_EXTRACTED,
    CheckResult,
    DecisionResult,
    DocumentExtraction,
    ExtractedField,
    ValidationPacket,
)


def _check(
    code: str,
    category: str,
    status: str,
    severity: str,
    message: str,
    **kwargs: Any,
) -> CheckResult:
    return CheckResult(
        check_code=code,
        category=category,
        status=status,
        severity=severity,
        message=message,
        **kwargs,
    )


def _form_value(packet: ValidationPacket, name: str) -> str:
    if name == "account_number":
        return str(packet.form.get("account_number") or packet.form.get("bank_account_number") or "").strip()
    return str(packet.form.get(name) or "").strip()


def _field_value(extraction: DocumentExtraction | None, name: str) -> str | None:
    if extraction is None:
        return None
    item = extraction.fields.get(name)
    if item is None:
        return None
    return item.normalized_value or item.value


MIN_FIELD_CONFIDENCE = 0.70


def _field_evidence_ready(extraction: DocumentExtraction, field_name: str) -> bool:
    item = extraction.fields.get(field_name)
    if item is None or not (item.normalized_value or item.value):
        return False
    if item.combined_confidence < MIN_FIELD_CONFIDENCE:
        return False
    return bool(item.ocr_supported or item.vision_supported)


def _mandatory_checks(packet: ValidationPacket) -> list[CheckResult]:
    checks: list[CheckResult] = []
    for field_name in FORM_FIELDS:
        value = _form_value(packet, field_name)
        code = f"FORM_{field_name.upper()}_PRESENT"
        if value:
            checks.append(_check(code, "mandatory", "pass", "pending", f"Form field {field_name} is present.", field_name=field_name, value_a=value))
        else:
            checks.append(_check(code, "mandatory", "fail", "pending", f"Form field {field_name} is missing.", field_name=field_name))
    present = set(packet.documents)
    for doc_type in DOC_TYPES:
        code = f"DOCUMENT_{doc_type.upper()}_PRESENT"
        if doc_type in present:
            checks.append(_check(code, "document", "pass", "pending", f"{doc_type} is present.", field_name=doc_type))
        else:
            checks.append(_check(code, "document", "fail", "pending", f"Mandatory document {doc_type} is missing.", field_name=doc_type))
    return checks


def _extraction_checks(packet: ValidationPacket) -> list[CheckResult]:
    checks: list[CheckResult] = []
    unreadable: list[str] = []
    mismatch: list[str] = []
    failed: list[str] = []
    low: list[str] = []
    missing_fields: list[str] = []
    for doc_type in DOC_TYPES:
        extraction = packet.extractions.get(doc_type)
        if extraction is None:
            failed.append(doc_type)
            continue
        if extraction.status == "failed":
            if extraction.error_message and "unreadable" in extraction.error_message.lower():
                unreadable.append(doc_type)
            else:
                failed.append(doc_type)
        elif extraction.status == "low_confidence":
            low.append(doc_type)
        detected = extraction.detected_doc_type
        if detected and detected not in {doc_type, "unknown"}:
            mismatch.append(doc_type)
        required = list(REQUIRED_EXTRACTED[doc_type])
        if doc_type == "gst_certificate" and gst_pan_required(extraction.raw_text):
            required.append("pan")
        checked_fields = set(required)
        for field_name, item in extraction.fields.items():
            if item.normalized_value or item.value:
                checked_fields.add(field_name)
        for field_name in required:
            if not _field_evidence_ready(extraction, field_name):
                missing_fields.append(f"{doc_type}.{field_name}")
        for field_name in checked_fields:
            if field_name in required:
                continue
            if _field_value(extraction, field_name) and not _field_evidence_ready(extraction, field_name):
                missing_fields.append(f"{doc_type}.{field_name}")
        if extraction.status == "success" and (extraction.overall_confidence or 0) < 0.55:
            low.append(doc_type)

    if unreadable:
        checks.append(_check("DOCUMENT_UNREADABLE", "extraction", "fail", "pending", f"Unreadable documents: {', '.join(unreadable)}.", field_name=unreadable[0]))
    else:
        checks.append(_check("DOCUMENT_UNREADABLE", "extraction", "pass", "pending", "No mandatory document was unreadable."))
    if mismatch:
        checks.append(_check("DOCUMENT_TYPE_MISMATCH", "extraction", "fail", "pending", f"Document type mismatch: {', '.join(mismatch)}.", field_name=mismatch[0]))
    else:
        checks.append(_check("DOCUMENT_TYPE_MISMATCH", "extraction", "pass", "pending", "Detected document types match the upload slots."))
    if failed:
        checks.append(_check("EXTRACTION_FAILED", "extraction", "fail", "pending", f"Extraction failed for: {', '.join(failed)}.", field_name=failed[0]))
    else:
        checks.append(_check("EXTRACTION_FAILED", "extraction", "pass", "pending", "Extraction completed for all documents."))
    if low or missing_fields:
        detail = ", ".join(low + missing_fields)
        checks.append(_check("EXTRACTION_LOW_CONFIDENCE", "extraction", "fail", "pending", f"Low-confidence or missing extracted fields: {detail}.", field_name="extraction"))
    else:
        checks.append(_check("EXTRACTION_LOW_CONFIDENCE", "extraction", "pass", "pending", "Required extracted fields are present and confident enough to continue."))
    return checks


def _format_checks(packet: ValidationPacket) -> list[CheckResult]:
    pan = normalize_identifier(_form_value(packet, "pan"))
    gstin = normalize_identifier(_form_value(packet, "gstin"))
    cin = normalize_identifier(_form_value(packet, "cin"))
    ifsc = normalize_identifier(_form_value(packet, "ifsc"))
    phone = _form_value(packet, "phone")
    account = _form_value(packet, "account_number")
    checks = [
        _check("PAN_FORMAT", "format", "pass" if pan_format_valid(pan) else "fail", "pending", "PAN format is valid." if pan_format_valid(pan) else "PAN format is invalid.", field_name="pan", value_a=_form_value(packet, "pan"), normalized_a=pan),
        _check("GSTIN_FORMAT", "format", "pass" if gstin_format_valid(gstin) else "fail", "pending", "GSTIN format is valid." if gstin_format_valid(gstin) else "GSTIN format is invalid.", field_name="gstin", value_a=_form_value(packet, "gstin"), normalized_a=gstin),
        _check("CIN_FORMAT", "format", "pass" if cin_format_valid(cin) else "fail", "pending", "CIN format is valid." if cin_format_valid(cin) else "CIN format is invalid.", field_name="cin", value_a=_form_value(packet, "cin"), normalized_a=cin),
        _check("IFSC_FORMAT", "format", "pass" if ifsc_format_valid(ifsc) else "fail", "pending", "IFSC format is valid." if ifsc_format_valid(ifsc) else "IFSC format is invalid.", field_name="ifsc", value_a=_form_value(packet, "ifsc"), normalized_a=ifsc),
        _check("PHONE_FORMAT", "format", "pass" if phone_format_valid(phone) else "fail", "pending", "Phone format is valid." if phone_format_valid(phone) else "Phone format is invalid.", field_name="phone", value_a=phone),
        _check("ACCOUNT_FORMAT", "format", "pass" if account_format_valid(account) else "fail", "pending", "Account number format is valid." if account_format_valid(account) else "Account number format is invalid.", field_name="account_number", value_a=account),
    ]
    if gstin_format_valid(gstin) and gstin:
        checksum_ok = gstin_checksum_valid(gstin)
        checks.append(_check("GSTIN_CHECKSUM", "format", "pass" if checksum_ok else "fail", "pending", "GSTIN checksum is valid." if checksum_ok else "GSTIN checksum is invalid.", field_name="gstin", value_a=gstin, normalized_a=gstin))
    else:
        checks.append(_check("GSTIN_CHECKSUM", "format", "skipped", "pending", "GSTIN checksum skipped because format is invalid.", field_name="gstin"))
    checks.append(_check("BANK_FORMAT_ONLY", "format", "pass" if account_format_valid(account) else "fail", "info", "Account format check is not bank-account verification.", field_name="account_number"))
    checks.append(_check("IFSC_FORMAT_ONLY", "format", "pass" if ifsc_format_valid(ifsc) else "fail", "info", "IFSC format check is not bank verification.", field_name="ifsc"))
    return checks


def validate_packet(packet: ValidationPacket) -> DecisionResult:
    checks: list[CheckResult] = []
    checks.extend(_mandatory_checks(packet))
    checks.extend(_extraction_checks(packet))
    checks.extend(_format_checks(packet))
    checks.extend(run_cross_checks(packet))
    checks.extend(evaluate_duplicates(packet))
    if any(check.message == "Accepted legal-suffix variation." for check in checks):
        checks.append(
            _check(
                "NAME_VARIATION_ACCEPTED",
                "cross_check",
                "pass",
                "info",
                "Accepted legal-suffix variation.",
                field_name="legal_name",
            )
        )
    unique: dict[str, CheckResult] = {}
    for check in checks:
        unique[check.check_code] = check
    return decide(list(unique.values()))


def packet_from_submission(submission_id: UUID | str, attempt: int | None = None) -> ValidationPacket:
    with get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM submissions WHERE id = %s", (str(submission_id),))
            submission = cur.fetchone()
            if submission is None:
                raise ValueError("Submission was not found")
            current_attempt = attempt or submission["current_attempt"]
            cur.execute("SELECT doc_type FROM documents WHERE submission_id = %s", (str(submission_id),))
            documents = [row["doc_type"] for row in cur.fetchall()]
            cur.execute(
                """
                SELECT er.*, d.doc_type
                FROM extraction_runs er
                JOIN documents d ON d.id = er.document_id
                WHERE er.submission_id = %s AND er.attempt = %s
                """,
                (str(submission_id), current_attempt),
            )
            extractions: dict[str, DocumentExtraction] = {}
            for run in cur.fetchall():
                cur.execute(
                    """
                    SELECT field_name, raw_value, normalized_value, combined_confidence,
                           ocr_supported, vision_supported, format_valid
                    FROM extraction_fields WHERE extraction_run_id = %s
                    """,
                    (run["id"],),
                )
                fields = {
                    row["field_name"]: ExtractedField(
                        value=row["raw_value"],
                        normalized_value=row["normalized_value"],
                        combined_confidence=float(row["combined_confidence"]),
                        ocr_supported=bool(row["ocr_supported"]),
                        vision_supported=row["vision_supported"],
                        format_valid=row["format_valid"],
                    )
                    for row in cur.fetchall()
                }
                extractions[run["doc_type"]] = DocumentExtraction(
                    doc_type=run["doc_type"],
                    status=run["status"],
                    detected_doc_type=run["detected_doc_type"],
                    overall_confidence=float(run["overall_confidence"]) if run["overall_confidence"] is not None else None,
                    raw_text=run["raw_text"] or "",
                    fields=fields,
                    error_message=run["error_message"],
                )
            form = dict(submission["form_payload"] or {})
            form.setdefault("legal_name", submission["submitted_legal_name"])
            form.setdefault("pan", submission["submitted_pan"])
            form.setdefault("gstin", submission["submitted_gstin"])
            form.setdefault("cin", submission["submitted_cin"])
            form.setdefault("account_number", submission["submitted_account_number"])
            packet = ValidationPacket(
                vendor_id=submission["vendor_id"],
                submission_id=submission["id"],
                attempt=current_attempt,
                form=form,
                documents=documents,
                extractions=extractions,
            )
            load_duplicate_context(cur, packet)
            return packet


def run_validation(submission_id: UUID | str, attempt: int | None = None) -> DecisionResult:
    return validate_packet(packet_from_submission(submission_id, attempt))
