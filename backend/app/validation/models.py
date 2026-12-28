"""Shared validation input, check, and decision models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

DOC_TYPES = (
    "pan_card",
    "gst_certificate",
    "incorporation_certificate",
    "bank_proof",
)

FORM_FIELDS = (
    "legal_name",
    "pan",
    "gstin",
    "cin",
    "registered_address",
    "contact_name",
    "email",
    "phone",
    "account_holder_name",
    "account_number",
    "ifsc",
)

REQUIRED_EXTRACTED = {
    "pan_card": ("legal_name", "pan"),
    "gst_certificate": ("legal_name", "gstin"),
    "incorporation_certificate": ("legal_name", "cin"),
    "bank_proof": ("account_holder", "account_number", "ifsc"),
}


@dataclass
class ExtractedField:
    value: str | None
    normalized_value: str | None
    combined_confidence: float
    ocr_supported: bool
    vision_supported: bool | None
    format_valid: bool | None = None


@dataclass
class DocumentExtraction:
    doc_type: str
    status: str
    detected_doc_type: str | None
    overall_confidence: float | None
    raw_text: str
    fields: dict[str, ExtractedField] = field(default_factory=dict)
    error_message: str | None = None


@dataclass
class DuplicateMatch:
    kind: str
    vendor_id: str
    submission_id: str | None
    field_name: str
    value: str


@dataclass
class ValidationPacket:
    vendor_id: UUID | str
    submission_id: UUID | str
    attempt: int
    form: dict[str, Any]
    documents: list[str]
    extractions: dict[str, DocumentExtraction]
    master_matches: list[DuplicateMatch] = field(default_factory=list)
    inflight_matches: list[DuplicateMatch] = field(default_factory=list)
    master_names: list[tuple[str, str]] = field(default_factory=list)
    inflight_names: list[tuple[str, str, str]] = field(default_factory=list)


@dataclass
class CheckResult:
    check_code: str
    category: str
    status: str
    severity: str
    message: str
    field_name: str | None = None
    source_a: str | None = None
    source_b: str | None = None
    value_a: str | None = None
    value_b: str | None = None
    normalized_a: str | None = None
    normalized_b: str | None = None
    match_result: str | None = None


@dataclass
class DecisionResult:
    decision: str
    needs_human_review: bool
    explanation: str
    vendor_message: str
    correction_fields: list[dict[str, str]]
    checks: list[CheckResult]
