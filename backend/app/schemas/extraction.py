"""Pydantic schemas for Groq extraction and vision JSON."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

DocType = Literal[
    "pan_card",
    "gst_certificate",
    "incorporation_certificate",
    "bank_proof",
    "unknown",
]


class ExtractedField(BaseModel):
    value: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    page_number: int | None = Field(default=None, ge=1)
    evidence_snippet: str | None = None

    @field_validator("value", mode="before")
    @classmethod
    def empty_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class GroqInterpretation(BaseModel):
    document_type: DocType
    classification_confidence: float = Field(ge=0.0, le=1.0)
    legal_name: ExtractedField | None = None
    pan: ExtractedField | None = None
    gstin: ExtractedField | None = None
    cin: ExtractedField | None = None
    account_holder: ExtractedField | None = None
    account_number: ExtractedField | None = None
    ifsc: ExtractedField | None = None


class VisionField(BaseModel):
    visible: bool
    value: str | None = None


class GroqVisionResult(BaseModel):
    document_type: DocType
    classification_confidence: float = Field(ge=0.0, le=1.0)
    legal_name: VisionField | None = None
    pan: VisionField | None = None
    gstin: VisionField | None = None
    cin: VisionField | None = None
    account_holder: VisionField | None = None
    account_number: VisionField | None = None
    ifsc: VisionField | None = None


REQUIRED_FIELDS = {
    "pan_card": ("legal_name", "pan"),
    "gst_certificate": ("legal_name", "gstin"),
    "incorporation_certificate": ("legal_name", "cin"),
    "bank_proof": ("account_holder", "account_number", "ifsc"),
}

OPTIONAL_FIELDS = {
    "gst_certificate": ("pan",),
}
