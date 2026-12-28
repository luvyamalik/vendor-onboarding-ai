"""Native PDF text extraction with PyMuPDF."""

from __future__ import annotations

import re

import pymupdf

from app.config import get_settings

IDENTIFIER_PATTERNS = (
    re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"),
    re.compile(r"\b[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}\b"),
    re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),
    re.compile(r"\b[0-9]{9,18}\b"),
)
HEADING_PATTERNS = (
    re.compile(r"\bPAN\b", re.IGNORECASE),
    re.compile(r"\bGST", re.IGNORECASE),
    re.compile(r"INCORPORATION", re.IGNORECASE),
    re.compile(r"\bBANK\b", re.IGNORECASE),
    re.compile(r"ACCOUNT", re.IGNORECASE),
    re.compile(r"IFSC", re.IGNORECASE),
)


class PdfTextError(Exception):
    """Raised when a PDF cannot be opened for native text extraction."""


def open_pdf(content: bytes) -> pymupdf.Document:
    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise PdfTextError("PDF could not be opened.") from exc
    if document.page_count < 1:
        document.close()
        raise PdfTextError("PDF has no pages.")
    return document


def page_limit(page_count: int) -> int:
    cap = get_settings().pdf_page_cap or 3
    return max(1, min(page_count, cap, 3))


def extract_page_text(document: pymupdf.Document, page_index: int) -> str:
    page = document.load_page(page_index)
    return page.get_text("text") or ""


def non_whitespace_count(text: str) -> int:
    return len(re.sub(r"\s+", "", text or ""))


def has_identifier_or_heading(text: str) -> bool:
    sample = text or ""
    if any(pattern.search(sample) for pattern in IDENTIFIER_PATTERNS):
        return True
    return any(pattern.search(sample) for pattern in HEADING_PATTERNS)


def native_text_sufficient(text: str) -> bool:
    return non_whitespace_count(text) >= 80 and has_identifier_or_heading(text)
