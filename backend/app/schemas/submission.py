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


class DocumentMeta(BaseModel):
    id: UUID
    doc_type: str
    original_filename: str
    mime_type: str
    detected_signature: str
    file_size_bytes: int
    page_count: int
    uploaded_at: str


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


class SignedUrlResponse(BaseModel):
    url: str
    expires_in: int
