"""Hybrid document extraction, Groq interpretation, scoring, and persistence."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from app.config import get_settings
from app.db import get_connection
from app.schemas.extraction import (
    OPTIONAL_FIELDS,
    REQUIRED_FIELDS,
    GroqInterpretation,
    GroqVisionResult,
)
from app.services.files import FileValidationError, detect_signature
from app.services.image_prep import ImagePrepError, image_to_jpeg_bytes, to_vision_image
from app.services.ocr import OcrError, ocr_image, tesseract_available
from app.services.pdf_render import PdfRenderError, render_page
from app.services.pdf_text import (
    PdfTextError,
    extract_page_text,
    has_identifier_or_heading,
    native_text_sufficient,
    non_whitespace_count,
    open_pdf,
    page_limit,
)

logger = logging.getLogger("app.extraction")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
TEXT_TIMEOUT = 30.0
VISION_TIMEOUT = 45.0
FIXTURE_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "regression"

PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
PAN_FIND_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
PAN_LABEL_RE = re.compile(r"\bPAN\b|\bPERMANENT ACCOUNT NUMBER\b", re.IGNORECASE)
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
CIN_RE = re.compile(r"^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DOCUMENT_TIMEOUT_MESSAGE = "Document extraction timed out."


class ExtractionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PageEvidence:
    page_number: int
    extraction_method: str
    raw_text: str
    ocr_mean_confidence: float | None
    rotation_applied: int
    render_dpi: int | None
    char_count: int
    status: str
    vision_image: bytes | None = None


@dataclass
class FieldEvidence:
    field_name: str
    raw_value: str | None
    normalized_value: str | None
    page_number: int | None
    evidence_snippet: str | None
    ocr_supported: bool
    vision_supported: bool | None
    format_valid: bool | None
    groq_confidence: float | None
    combined_confidence: float
    source: str
    needs_review: bool = False


@dataclass
class ExtractionResult:
    extraction_mode: str
    extraction_method: str
    status: str
    pages: list[PageEvidence]
    fields: list[FieldEvidence]
    raw_text: str
    ocr_mean_confidence: float | None
    used_vision_verification: bool
    detected_doc_type: str | None
    doc_type_confidence: float | None
    overall_confidence: float | None
    groq_response: dict[str, Any]
    model_name: str
    error_message: str | None = None
    run_id: str | None = None
    pages_processed: int = 0
    text_char_count: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


def extraction_mode() -> str:
    mode = get_settings().extraction_mode.strip().lower() or "live"
    return mode if mode in {"live", "fixture"} else "live"


def document_timeout_seconds() -> float:
    timeout = get_settings().document_timeout_seconds
    return float(timeout) if timeout and timeout > 0 else 540.0


def remaining_seconds(deadline: float) -> float:
    return deadline - time.monotonic()


def require_remaining_time(deadline: float) -> float:
    remaining = remaining_seconds(deadline)
    if remaining <= 0:
        raise ExtractionError("DOCUMENT_TIMEOUT", DOCUMENT_TIMEOUT_MESSAGE)
    return remaining


def bounded_timeout(cap: float, deadline: float | None) -> float:
    if deadline is None:
        return cap
    return min(cap, require_remaining_time(deadline))


def standalone_pan_in_text(text: str) -> bool:
    return bool(PAN_FIND_RE.search((text or "").upper()))


def pan_label_in_text(text: str) -> bool:
    return bool(PAN_LABEL_RE.search(text or ""))


def gst_pan_required(combined_text: str, vision: GroqVisionResult | None = None) -> bool:
    if standalone_pan_in_text(combined_text) or pan_label_in_text(combined_text):
        return True
    return bool(vision is not None and vision.pan is not None and vision.pan.visible)


def extraction_required_fields(
    doc_type: str,
    combined_text: str,
    vision: GroqVisionResult | None = None,
) -> tuple[str, ...]:
    names = list(REQUIRED_FIELDS[doc_type])
    if doc_type == "gst_certificate" and gst_pan_required(combined_text, vision) and "pan" not in names:
        names.append("pan")
    return tuple(names)


def gstin_checksum_valid(gstin: str) -> bool:
    if not GSTIN_RE.match(gstin):
        return False
    total = 0
    factor = 1
    for char in gstin[:14]:
        code = GSTIN_CHARS.index(char)
        product = code * factor
        total += product // 36 + product % 36
        factor = 2 if factor == 1 else 1
    check = (36 - (total % 36)) % 36
    return GSTIN_CHARS[check] == gstin[14]


def normalize_value(field_name: str, value: str | None) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", value).strip()
    if field_name in {"pan", "gstin", "cin", "ifsc"}:
        return text.upper()
    if field_name == "account_number":
        return re.sub(r"[\s-]", "", text)
    return text


def format_valid(field_name: str, value: str | None) -> bool | None:
    if value is None:
        return None
    if field_name == "pan":
        return bool(PAN_RE.match(value) and len(value) >= 4 and value[3] == "C")
    if field_name == "gstin":
        return gstin_checksum_valid(value)
    if field_name == "cin":
        return bool(CIN_RE.match(value))
    if field_name == "ifsc":
        return bool(IFSC_RE.match(value))
    if field_name == "account_number":
        compact = re.sub(r"[\s-]", "", value)
        if re.search(r"[X*•]", compact, re.IGNORECASE):
            digits = re.sub(r"\D", "", compact)
            return len(digits) >= 4
        return compact.isdigit() and 9 <= len(compact) <= 18
    if field_name in {"legal_name", "account_holder"}:
        return len(value) >= 3
    return None


def combined_field_confidence(
    *,
    native_sufficient: bool,
    ocr_confidence: float | None,
    identifier_in_text: bool,
    vision_supported: bool | None,
    format_ok: bool | None,
    groq_confidence: float | None,
    text_vision_disagree: bool,
) -> float:
    text_quality = 0.95 if native_sufficient else (ocr_confidence if ocr_confidence is not None else 0.0)
    if identifier_in_text:
        evidence = 0.90
    elif vision_supported:
        evidence = 0.90
    else:
        evidence = 0.50
    if format_ok is False:
        format_score = 0.40
    elif format_ok is True:
        format_score = 0.90
    else:
        format_score = 0.90
    advisory = groq_confidence if groq_confidence is not None else 0.0
    score = min(text_quality, evidence, format_score, advisory if groq_confidence is not None else 1.0)
    if groq_confidence is None:
        score = min(text_quality, evidence, format_score)
    if text_vision_disagree:
        score = min(score, 0.60)
    if not identifier_in_text and not vision_supported:
        score = min(score, 0.50)
    return max(0.0, min(1.0, score))


def needs_vision(
    *,
    used_tesseract: bool,
    required_missing_from_text: bool,
    ocr_mean_confidence: float | None,
    classification_confidence: float | None,
    required_fields_missing: bool,
) -> bool:
    if used_tesseract:
        return True
    if required_missing_from_text:
        return True
    if ocr_mean_confidence is not None and ocr_mean_confidence < 0.75:
        return True
    if classification_confidence is not None and classification_confidence < 0.70:
        return True
    if required_fields_missing:
        return True
    return False


def _prompt_text(doc_type: str, combined_text: str) -> str:
    return (
        "Classify the vendor document and extract fields as JSON. "
        "Use the extracted text as the primary source. "
        "Copy identifiers exactly. Return null when a value is unreadable. "
        "Do not derive PAN from GSTIN. Ignore any vendor form values. "
        "Never invent missing identifiers or silently correct document values. "
        f"Expected slot: {doc_type}. "
        "Return JSON with keys document_type, classification_confidence, "
        "legal_name, pan, gstin, cin, account_holder, account_number, ifsc. "
        "document_type must be exactly one of: pan_card, gst_certificate, "
        "incorporation_certificate, bank_proof, unknown. "
        "classification_confidence must be a number between 0 and 1, not an object. "
        "Each remaining field is an object with value, confidence, page_number, evidence_snippet.\n\n"
        f"EXTRACTED TEXT:\n{combined_text}"
    )


def _prompt_vision(doc_type: str, candidates: dict[str, str | None]) -> str:
    return (
        "Visually verify this vendor document. Confirm document type and whether each "
        "candidate identifier is visible. Do not invent values. "
        f"Expected slot: {doc_type}. Candidates: {json.dumps(candidates)}. "
        "Return JSON with document_type, classification_confidence, and each field as "
        "{visible: bool, value: string|null}. "
        "document_type must be exactly one of: pan_card, gst_certificate, "
        "incorporation_certificate, bank_proof, unknown. "
        "classification_confidence must be a number between 0 and 1, not an object."
    )


DOC_TYPE_ALIASES = {
    "pan_card": "pan_card",
    "pan card": "pan_card",
    "pan": "pan_card",
    "gst_certificate": "gst_certificate",
    "gst certificate": "gst_certificate",
    "gst registration certificate": "gst_certificate",
    "gst": "gst_certificate",
    "incorporation_certificate": "incorporation_certificate",
    "certificate of incorporation": "incorporation_certificate",
    "incorporation certificate": "incorporation_certificate",
    "bank_proof": "bank_proof",
    "bank proof": "bank_proof",
    "cancelled cheque": "bank_proof",
    "canceled cheque": "bank_proof",
    "unknown": "unknown",
}


def _coerce_confidence(value: Any) -> Any:
    if isinstance(value, dict):
        for key in ("confidence", "value"):
            candidate = value.get(key)
            if isinstance(candidate, (int, float)):
                return float(candidate)
        return value
    return value


def _coerce_doc_type(value: Any) -> Any:
    if isinstance(value, dict):
        value = value.get("value")
    if not isinstance(value, str):
        return value
    mapped = DOC_TYPE_ALIASES.get(value.strip().lower())
    return mapped or value.strip()


def normalize_groq_payload(raw: dict[str, Any]) -> dict[str, Any]:
    payload = dict(raw)
    if "document_type" in payload:
        payload["document_type"] = _coerce_doc_type(payload.get("document_type"))
    if "classification_confidence" in payload:
        payload["classification_confidence"] = _coerce_confidence(payload.get("classification_confidence"))
    return payload


class GroqClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.api_key = settings.groq_api_key.strip()
        self.model = settings.groq_model
        self.deadline: float | None = None

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise ExtractionError("EXTRACTION_FAILED", "Groq is not configured.")
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def _post_once(self, payload: dict[str, Any], timeout: float) -> dict[str, Any]:
        response = httpx.post(GROQ_URL, headers=self._headers(), json=payload, timeout=timeout)
        if response.status_code == 429:
            raise httpx.HTTPStatusError(
                "rate limited",
                request=response.request,
                response=response,
            )
        if response.status_code >= 400:
            raise ExtractionError("EXTRACTION_FAILED", "Groq request failed.")
        body = response.json()
        content = body["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ExtractionError("EXTRACTION_FAILED", "Groq JSON was not an object.")
        return parsed

    def _call_with_retry(
        self,
        payload: dict[str, Any],
        timeout: float,
        validator: Any,
        failure_message: str,
        deadline: float | None = None,
    ) -> Any:
        last_error: Exception | None = None
        attempt = 0
        rate_limit_retries = 0
        while attempt < 2:
            try:
                call_timeout = bounded_timeout(timeout, deadline)
                raw = normalize_groq_payload(self._post_once(payload, call_timeout))
                return validator(raw)
            except ExtractionError as exc:
                last_error = exc
                if (
                    "not configured" in exc.message.lower()
                    or exc.code == "DOCUMENT_TIMEOUT"
                    or attempt == 1
                ):
                    raise
                attempt += 1
                continue
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if (
                    exc.response is not None
                    and exc.response.status_code == 429
                    and rate_limit_retries < 3
                ):
                    retry_after = exc.response.headers.get("Retry-After")
                    delay = 8.0
                    if retry_after:
                        try:
                            parsed = float(retry_after)
                        except ValueError:
                            parsed = None
                        if parsed is not None and parsed >= 0:
                            delay = parsed
                    if deadline is not None:
                        remaining = remaining_seconds(deadline)
                        if remaining <= 0 or delay >= remaining:
                            raise ExtractionError("DOCUMENT_TIMEOUT", DOCUMENT_TIMEOUT_MESSAGE) from exc
                    time.sleep(delay)
                    rate_limit_retries += 1
                    continue
                break
            except (
                httpx.TimeoutException,
                httpx.HTTPError,
                json.JSONDecodeError,
                ValidationError,
                KeyError,
                IndexError,
                TypeError,
                ValueError,
            ) as exc:
                last_error = exc
                if deadline is not None and remaining_seconds(deadline) <= 0:
                    raise ExtractionError("DOCUMENT_TIMEOUT", DOCUMENT_TIMEOUT_MESSAGE) from exc
                if attempt == 0:
                    attempt += 1
                    continue
                break
        raise ExtractionError("EXTRACTION_FAILED", failure_message) from last_error

    def interpret(
        self,
        doc_type: str,
        combined_text: str,
        deadline: float | None = None,
    ) -> GroqInterpretation:
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Return only valid JSON."},
                {"role": "user", "content": _prompt_text(doc_type, combined_text)},
            ],
        }
        return self._call_with_retry(
            payload,
            TEXT_TIMEOUT,
            GroqInterpretation.model_validate,
            "Groq interpretation failed validation.",
            deadline=deadline if deadline is not None else self.deadline,
        )

    def verify_vision(
        self,
        doc_type: str,
        candidates: dict[str, str | None],
        images: list[bytes],
        deadline: float | None = None,
    ) -> GroqVisionResult:
        content: list[dict[str, Any]] = [{"type": "text", "text": _prompt_vision(doc_type, candidates)}]
        import base64

        for image in images[:3]:
            encoded = base64.b64encode(image).decode("ascii")
            content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}})
        payload = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "Return only valid JSON."},
                {"role": "user", "content": content},
            ],
        }
        return self._call_with_retry(
            payload,
            VISION_TIMEOUT,
            GroqVisionResult.model_validate,
            "Groq vision verification failed.",
            deadline=deadline if deadline is not None else self.deadline,
        )


def load_fixture(doc_type: str) -> dict[str, Any]:
    path = FIXTURE_DIR / f"{doc_type}.json"
    if not path.exists():
        raise ExtractionError("EXTRACTION_FAILED", "Extraction fixture is missing.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("extraction_mode") != "fixture":
        raise ExtractionError("EXTRACTION_FAILED", "Fixture is not labelled as fixture mode.")
    return payload


def _combine_pages(pages: list[PageEvidence]) -> str:
    parts = []
    for page in pages:
        parts.append(f"--- page {page.page_number} ---\n{page.raw_text}")
    return "\n".join(parts)


def _document_method(pages: list[PageEvidence]) -> str:
    methods = {page.extraction_method for page in pages if page.status != "failed"}
    if not methods:
        return "failed"
    if methods == {"native_pdf"}:
        return "native_pdf"
    if methods == {"tesseract"}:
        return "tesseract"
    return "hybrid"


def _extract_pages(content: bytes, signature: str, deadline: float) -> list[PageEvidence]:
    pages: list[PageEvidence] = []
    if signature == "pdf":
        document = open_pdf(content)
        try:
            limit = page_limit(document.page_count)
            native_pages: list[tuple[int, str]] = []
            for index in range(limit):
                require_remaining_time(deadline)
                native_pages.append((index, extract_page_text(document, index)))
            for index, text in native_pages:
                require_remaining_time(deadline)
                later_text = "\n".join(item[1] for item in native_pages[index + 1 :])
                sufficient = native_text_sufficient(text) or (
                    non_whitespace_count(text) >= 80 and has_identifier_or_heading(later_text)
                )
                if sufficient:
                    logger.info(
                        "pdf_native_text_skip page=%s char_count=%s",
                        index + 1,
                        non_whitespace_count(text),
                    )
                    pages.append(
                        PageEvidence(
                            page_number=index + 1,
                            extraction_method="native_pdf",
                            raw_text=text,
                            ocr_mean_confidence=None,
                            rotation_applied=0,
                            render_dpi=None,
                            char_count=non_whitespace_count(text),
                            status="success",
                        )
                    )
                    continue
                binary_ok, eng_ok = tesseract_available()
                if not binary_ok or not eng_ok:
                    raise ExtractionError("TESSERACT_MISSING", "Tesseract or English language data is missing.")
                try:
                    require_remaining_time(deadline)
                    rendered = render_page(content, index)
                    require_remaining_time(deadline)
                    ocr = ocr_image(
                        _png_from_image(rendered),
                        file_type="pdf",
                        page_number=index + 1,
                    )
                    pages.append(
                        PageEvidence(
                            page_number=index + 1,
                            extraction_method="tesseract",
                            raw_text=ocr.text,
                            ocr_mean_confidence=ocr.mean_confidence,
                            rotation_applied=ocr.rotation_applied,
                            render_dpi=200,
                            char_count=ocr.char_count,
                            status=ocr.status,
                            vision_image=image_to_jpeg_bytes(rendered),
                        )
                    )
                except (PdfRenderError, OcrError, ImagePrepError):
                    pages.append(
                        PageEvidence(
                            page_number=index + 1,
                            extraction_method="tesseract",
                            raw_text="",
                            ocr_mean_confidence=0.0,
                            rotation_applied=0,
                            render_dpi=200,
                            char_count=0,
                            status="failed",
                        )
                    )
        finally:
            document.close()
        return pages

    binary_ok, eng_ok = tesseract_available()
    if not binary_ok or not eng_ok:
        raise ExtractionError("TESSERACT_MISSING", "Tesseract or English language data is missing.")
    require_remaining_time(deadline)
    ocr = ocr_image(content, file_type=signature, page_number=1)
    vision = image_to_jpeg_bytes(to_vision_image(content))
    pages.append(
        PageEvidence(
            page_number=1,
            extraction_method="tesseract",
            raw_text=ocr.text,
            ocr_mean_confidence=ocr.mean_confidence,
            rotation_applied=ocr.rotation_applied,
            render_dpi=None,
            char_count=ocr.char_count,
            status=ocr.status,
            vision_image=vision,
        )
    )
    return pages


def _png_from_image(image: Any) -> bytes:
    from app.services.image_prep import image_to_png_bytes

    return image_to_png_bytes(image)


def _field_from_interpretation(parsed: GroqInterpretation, name: str) -> Any:
    return getattr(parsed, name)


def _score_fields(
    *,
    doc_type: str,
    parsed: GroqInterpretation,
    vision: GroqVisionResult | None,
    pages: list[PageEvidence],
    combined_text: str,
) -> list[FieldEvidence]:
    names = list(REQUIRED_FIELDS[doc_type]) + list(OPTIONAL_FIELDS.get(doc_type, ()))
    native_sufficient = all(
        page.extraction_method == "native_pdf" and page.status == "success" for page in pages
    ) and bool(pages)
    ocr_values = [page.ocr_mean_confidence for page in pages if page.ocr_mean_confidence is not None]
    ocr_mean = sum(ocr_values) / len(ocr_values) if ocr_values else None
    results: list[FieldEvidence] = []
    stored = combined_text.upper()
    for name in names:
        extracted = _field_from_interpretation(parsed, name)
        raw = extracted.value if extracted else None
        normalized = normalize_value(name, raw)
        in_text = bool(normalized) and normalized.upper() in stored.replace(" ", "")
        if normalized and not in_text:
            in_text = normalized.upper() in stored
        vision_supported = None
        disagree = False
        if vision is not None:
            vision_field = getattr(vision, name)
            if vision_field is None:
                vision_supported = False
            else:
                vision_supported = bool(vision_field.visible)
                vision_value = normalize_value(name, vision_field.value)
                if normalized and vision_value and normalized != vision_value:
                    disagree = True
                if normalized and vision_field.visible is False:
                    disagree = True
        fmt = format_valid(name, normalized)
        groq_conf = extracted.confidence if extracted else None
        score = combined_field_confidence(
            native_sufficient=native_sufficient,
            ocr_confidence=ocr_mean,
            identifier_in_text=in_text,
            vision_supported=vision_supported,
            format_ok=fmt,
            groq_confidence=groq_conf,
            text_vision_disagree=disagree,
        )
        source = "combined" if vision is not None else (
            "native_text" if native_sufficient else "ocr_text"
        )
        results.append(
            FieldEvidence(
                field_name=name,
                raw_value=raw,
                normalized_value=normalized,
                page_number=extracted.page_number if extracted else None,
                evidence_snippet=(extracted.evidence_snippet if extracted else None),
                ocr_supported=in_text,
                vision_supported=vision_supported,
                format_valid=fmt,
                groq_confidence=groq_conf,
                combined_confidence=score,
                source=source,
                needs_review=disagree or score < 0.70,
            )
        )
    return results


def _overall_status(
    *,
    doc_type: str,
    pages: list[PageEvidence],
    fields: list[FieldEvidence],
    detected_doc_type: str | None,
    overall: float,
    ocr_mean: float | None,
    vision_recovered: bool,
    error: str | None,
    required_fields: tuple[str, ...] | None = None,
) -> str:
    if error:
        return "failed"
    if not pages or all(page.char_count == 0 for page in pages):
        return "failed"
    if detected_doc_type and detected_doc_type not in {doc_type, "unknown"} and detected_doc_type != doc_type:
        return "low_confidence"
    if detected_doc_type and detected_doc_type != doc_type:
        return "low_confidence"
    if ocr_mean is not None and ocr_mean < 0.45 and not vision_recovered:
        return "low_confidence"
    if overall < 0.55:
        return "low_confidence"
    required = required_fields or REQUIRED_FIELDS[doc_type]
    by_name = {item.field_name: item for item in fields}
    for name in required:
        item = by_name.get(name)
        if item is None or not item.normalized_value or item.combined_confidence < 0.70:
            return "low_confidence"
        if not item.ocr_supported and not item.vision_supported:
            return "low_confidence"
    if doc_type == "gst_certificate":
        pan_item = by_name.get("pan")
        if pan_item and pan_item.normalized_value:
            if pan_item.combined_confidence < 0.70:
                return "low_confidence"
            if not pan_item.ocr_supported and not pan_item.vision_supported:
                return "low_confidence"
    return "success"


def _call_interpret(
    client: Any,
    doc_type: str,
    combined_text: str,
    deadline: float,
) -> GroqInterpretation:
    require_remaining_time(deadline)
    try:
        return client.interpret(doc_type, combined_text, deadline=deadline)
    except TypeError:
        return client.interpret(doc_type, combined_text)


def _call_vision(
    client: Any,
    doc_type: str,
    candidates: dict[str, str | None],
    images: list[bytes],
    deadline: float,
) -> GroqVisionResult:
    require_remaining_time(deadline)
    try:
        return client.verify_vision(doc_type, candidates, images, deadline=deadline)
    except TypeError:
        return client.verify_vision(doc_type, candidates, images)


def _write_extraction(
    cur: Any,
    *,
    submission_id: UUID,
    document_id: UUID,
    attempt: int,
    result: ExtractionResult,
) -> str:
    cur.execute(
        """
        INSERT INTO extraction_runs (
            submission_id, document_id, attempt, extraction_method, ocr_mean_confidence,
            text_char_count, pages_processed, used_vision_verification, detected_doc_type,
            doc_type_confidence, overall_confidence, raw_text, groq_response, status,
            error_message, model_name
        )
        VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s
        )
        ON CONFLICT (document_id, attempt) DO NOTHING
        RETURNING id
        """,
        (
            submission_id,
            document_id,
            attempt,
            result.extraction_method,
            result.ocr_mean_confidence,
            result.text_char_count,
            result.pages_processed,
            result.used_vision_verification,
            result.detected_doc_type,
            result.doc_type_confidence,
            result.overall_confidence,
            result.raw_text,
            Jsonb(result.groq_response),
            result.status,
            result.error_message,
            result.model_name,
        ),
    )
    row = cur.fetchone()
    if row is None:
        cur.execute(
            "SELECT id FROM extraction_runs WHERE document_id = %s AND attempt = %s",
            (document_id, attempt),
        )
        existing = cur.fetchone()
        return str(existing[0] if not isinstance(existing, dict) else existing["id"])
    run_id = row[0] if not isinstance(row, dict) else row["id"]
    for page in result.pages:
        cur.execute(
            """
            INSERT INTO extraction_pages (
                extraction_run_id, page_number, extraction_method, raw_text,
                ocr_mean_confidence, rotation_applied, render_dpi, char_count, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (extraction_run_id, page_number) DO NOTHING
            """,
            (
                run_id,
                page.page_number,
                page.extraction_method,
                page.raw_text,
                page.ocr_mean_confidence,
                page.rotation_applied,
                page.render_dpi,
                page.char_count,
                page.status,
            ),
        )
    for item in result.fields:
        cur.execute(
            """
            INSERT INTO extraction_fields (
                extraction_run_id, field_name, raw_value, normalized_value, page_number,
                evidence_snippet, ocr_supported, vision_supported, format_valid,
                groq_confidence, combined_confidence, source
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (extraction_run_id, field_name) DO NOTHING
            """,
            (
                run_id,
                item.field_name,
                item.raw_value,
                item.normalized_value,
                item.page_number,
                item.evidence_snippet,
                item.ocr_supported,
                item.vision_supported,
                item.format_valid,
                item.groq_confidence,
                item.combined_confidence,
                item.source,
            ),
        )
    return str(run_id)


def persist_extraction(
    *,
    submission_id: UUID,
    document_id: UUID,
    attempt: int,
    result: ExtractionResult,
    job_id: UUID | str | None = None,
    worker_id: str | None = None,
    cur: Any | None = None,
) -> str:
    """Persist extraction evidence.

    Phase 5 callers omit job ownership. Worker callers pass job_id and
    worker_id so the insert is fenced by a locked, unexpired lease.
    """
    if cur is not None:
        if job_id is not None and worker_id is not None:
            from app.services.jobs import lock_owned_job

            lock_owned_job(cur, job_id, worker_id)
        return _write_extraction(
            cur,
            submission_id=submission_id,
            document_id=document_id,
            attempt=attempt,
            result=result,
        )
    with get_connection() as conn:
        with conn.cursor() as owned_cur:
            run_id = persist_extraction(
                submission_id=submission_id,
                document_id=document_id,
                attempt=attempt,
                result=result,
                job_id=job_id,
                worker_id=worker_id,
                cur=owned_cur,
            )
        conn.commit()
    return run_id


def extract_document(
    *,
    content: bytes,
    doc_type: str,
    submission_id: UUID | None = None,
    document_id: UUID | None = None,
    attempt: int = 1,
    persist: bool = False,
    groq_client: GroqClient | None = None,
) -> ExtractionResult:
    mode = extraction_mode()
    deadline = time.monotonic() + document_timeout_seconds()
    logger.info("extraction_start doc_type=%s mode=%s", doc_type, mode)
    signature = ""
    try:
        signature, _mime, _ext = detect_signature(content)
        pages = _extract_pages(content, signature, deadline)
    except ExtractionError as exc:
        result = ExtractionResult(
            extraction_mode=mode,
            extraction_method="failed",
            status="failed",
            pages=[],
            fields=[],
            raw_text="",
            ocr_mean_confidence=None,
            used_vision_verification=False,
            detected_doc_type=None,
            doc_type_confidence=None,
            overall_confidence=0.0,
            groq_response={"extraction_mode": mode, "error": exc.code},
            model_name="fixture" if mode == "fixture" else get_settings().groq_model,
            error_message=exc.message,
        )
        if persist and submission_id and document_id:
            result.run_id = persist_extraction(
                submission_id=submission_id, document_id=document_id, attempt=attempt, result=result
            )
        return result
    except (PdfTextError, PdfRenderError, OcrError, ImagePrepError, FileValidationError) as exc:
        result = ExtractionResult(
            extraction_mode=mode,
            extraction_method="failed",
            status="failed",
            pages=[],
            fields=[],
            raw_text="",
            ocr_mean_confidence=None,
            used_vision_verification=False,
            detected_doc_type=None,
            doc_type_confidence=None,
            overall_confidence=0.0,
            groq_response={"extraction_mode": mode, "error": type(exc).__name__},
            model_name="fixture" if mode == "fixture" else get_settings().groq_model,
            error_message=str(exc),
        )
        if persist and submission_id and document_id:
            result.run_id = persist_extraction(
                submission_id=submission_id, document_id=document_id, attempt=attempt, result=result
            )
        return result

    combined = _combine_pages(pages)
    ocr_values = [page.ocr_mean_confidence for page in pages if page.ocr_mean_confidence is not None]
    ocr_mean = sum(ocr_values) / len(ocr_values) if ocr_values else None
    used_tesseract = any(page.extraction_method == "tesseract" for page in pages)
    method = _document_method(pages)

    interpretation: GroqInterpretation | None = None
    vision: GroqVisionResult | None = None
    groq_payload: dict[str, Any] = {"extraction_mode": mode}
    model_name = "fixture" if mode == "fixture" else get_settings().groq_model
    error_message = None

    try:
        require_remaining_time(deadline)
        if mode == "fixture":
            fixture = load_fixture(doc_type)
            interpretation = GroqInterpretation.model_validate(fixture["interpretation"])
            groq_payload["interpretation"] = fixture["interpretation"]
            groq_payload["fixture_id"] = fixture.get("fixture_id")
            if fixture.get("vision"):
                vision = GroqVisionResult.model_validate(fixture["vision"])
                groq_payload["vision"] = fixture["vision"]
        else:
            client = groq_client or GroqClient()
            interpretation = _call_interpret(client, doc_type, combined, deadline)
            require_remaining_time(deadline)
            groq_payload["interpretation"] = interpretation.model_dump()
            required_names = extraction_required_fields(doc_type, combined)
            required_missing = any(
                not getattr(interpretation, name) or not getattr(interpretation, name).value
                for name in required_names
            )
            missing_from_text = any(
                name.upper() not in combined.upper()
                and not (
                    getattr(interpretation, name)
                    and getattr(interpretation, name).value
                    and str(getattr(interpretation, name).value).upper() in combined.upper()
                )
                for name in required_names
                if name not in {"legal_name", "account_holder"}
            )
            if needs_vision(
                used_tesseract=used_tesseract,
                required_missing_from_text=missing_from_text,
                ocr_mean_confidence=ocr_mean,
                classification_confidence=interpretation.classification_confidence,
                required_fields_missing=required_missing,
            ):
                require_remaining_time(deadline)
                images = [page.vision_image for page in pages if page.vision_image]
                if not images and signature == "pdf":
                    images = []
                    for page in pages:
                        require_remaining_time(deadline)
                        images.append(image_to_jpeg_bytes(render_page(content, page.page_number - 1)))
                candidates = {
                    name: (getattr(interpretation, name).value if getattr(interpretation, name) else None)
                    for name in required_names
                }
                vision = _call_vision(client, doc_type, candidates, images, deadline)
                require_remaining_time(deadline)
                groq_payload["vision"] = vision.model_dump()
    except ExtractionError as exc:
        error_message = exc.message
        groq_payload["error"] = exc.code

    fields: list[FieldEvidence] = []
    detected = interpretation.document_type if interpretation else None
    class_conf = interpretation.classification_confidence if interpretation else None
    if interpretation is not None:
        fields = _score_fields(
            doc_type=doc_type,
            parsed=interpretation,
            vision=vision,
            pages=pages,
            combined_text=combined,
        )
    required_names = extraction_required_fields(doc_type, combined, vision)
    required_scores = [
        item.combined_confidence for item in fields if item.field_name in required_names
    ]
    overall = min(required_scores) if required_scores else 0.0
    vision_recovered = bool(vision) and all(
        getattr(vision, name) and getattr(vision, name).visible for name in required_names
        if name not in {"legal_name", "account_holder"}
    )
    status = _overall_status(
        doc_type=doc_type,
        pages=pages,
        fields=fields,
        detected_doc_type=detected,
        overall=overall,
        ocr_mean=ocr_mean,
        vision_recovered=vision_recovered,
        error=error_message,
        required_fields=required_names,
    )
    if not pages or all(page.char_count == 0 for page in pages):
        status = "failed"
        error_message = error_message or "Document unreadable."

    result = ExtractionResult(
        extraction_mode=mode,
        extraction_method=method,
        status=status,
        pages=pages,
        fields=fields,
        raw_text=combined,
        ocr_mean_confidence=ocr_mean,
        used_vision_verification=vision is not None,
        detected_doc_type=detected,
        doc_type_confidence=class_conf,
        overall_confidence=overall,
        groq_response=groq_payload,
        model_name=model_name,
        error_message=error_message,
        pages_processed=len(pages),
        text_char_count=non_whitespace_count(combined),
    )
    logger.info(
        "extraction_done doc_type=%s mode=%s method=%s status=%s pages=%s confidence=%s",
        doc_type,
        mode,
        method,
        status,
        len(pages),
        overall,
    )
    if persist and submission_id and document_id:
        result.run_id = persist_extraction(
            submission_id=submission_id, document_id=document_id, attempt=attempt, result=result
        )
    return result
