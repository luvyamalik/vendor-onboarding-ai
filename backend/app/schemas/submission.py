"""Vendor submission request and response schemas."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class SubmissionAccepted(BaseModel):
    submission_id: UUID
    status: str
    version: int
    processing_stage: str


class ExtractedFieldSummary(BaseModel):
    field_name: str
    value: str | None = None
    confidence: float | None = None
    format_valid: bool | None = None


class DocumentMeta(BaseModel):
    id: UUID
    doc_type: str
    original_filename: str
    mime_type: str
    detected_signature: str
    file_size_bytes: int
    page_count: int
    uploaded_at: str
    extraction_status: str = "unavailable"
    detected_doc_type: str | None = None
    extraction_method: str | None = None
    overall_confidence: float | None = None
    extracted_fields: list[ExtractedFieldSummary] = Field(default_factory=list)


class FormPrefill(BaseModel):
    legal_name: str = ""
    cin: str = ""
    pan: str = ""
    gstin: str = ""
    registered_address: str = ""
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    account_holder_name: str = ""
    account_number: str = ""
    ifsc: str = ""


class SubmissionDetail(BaseModel):
    id: UUID
    vendor_id: UUID
    version: int
    status: str
    processing_stage: str
    submitted_legal_name: str
    submitted_pan: str
    submitted_gstin: str
    submitted_cin: str
    submitted_account_number: str
    correction_fields: list[Any] = Field(default_factory=list)
    vendor_message: str | None = None
    documents: list[DocumentMeta] = Field(default_factory=list)
    form_prefill: FormPrefill | None = None


class SignedUrlResponse(BaseModel):
    url: str
    expires_in: int
