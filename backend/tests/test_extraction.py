"""Phase 5 extraction tests. Uses dummy documents only."""

from __future__ import annotations

import io
import os
import sys
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import httpx
import pymupdf
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont
from psycopg.rows import dict_row
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.config import REQUIRED_GROQ_MODEL, Settings, get_settings  # noqa: E402
from app.db import get_connection  # noqa: E402
from app.schemas.extraction import GroqInterpretation, GroqVisionResult  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services.extraction import (  # noqa: E402
    ExtractionError,
    GroqClient,
    combined_field_confidence,
    extract_document,
    gst_pan_required,
    needs_vision,
    normalize_groq_payload,
    standalone_pan_in_text,
)
from app.services.image_prep import to_ocr_image  # noqa: E402
from app.services.ocr import OcrResult, ping_tesseract  # noqa: E402
from app.services.pdf_text import extract_page_text, native_text_sufficient, open_pdf  # noqa: E402

DUMMY_NAME = "Phase Five Testing Private Limited"
DUMMY_PAN = "AABCT1234C"
DUMMY_GSTIN = "27AABCT1234C1ZW"
DUMMY_CIN = "U25190MH2018PTC654321"
DUMMY_IFSC = "HDFC0001234"
DUMMY_ACCOUNT = "123456789012"
MISMATCH_PAN = "AAACT9999C"

GST_LINES_WITH_PAN = [
    "GOODS AND SERVICES TAX",
    "GST REGISTRATION CERTIFICATE",
    DUMMY_NAME,
    f"GSTIN {DUMMY_GSTIN}",
    f"PAN {DUMMY_PAN}",
    "This dummy GST certificate is long enough for native text extraction checks.",
]
GST_LINES_NO_PAN = [
    "GOODS AND SERVICES TAX",
    "GST REGISTRATION CERTIFICATE",
    DUMMY_NAME,
    f"GSTIN {DUMMY_GSTIN}",
    "This dummy GST certificate prints only the registration identifier.",
    "Native text remains long enough for extraction checks.",
]
GST_LINES_UNREADABLE_PAN = [
    "GOODS AND SERVICES TAX",
    "GST REGISTRATION CERTIFICATE",
    DUMMY_NAME,
    f"GSTIN {DUMMY_GSTIN}",
    "PAN is printed on this dummy certificate but the identifier is unreadable.",
    "Native text remains long enough for extraction checks.",
]
GST_LINES_MISMATCH = [
    "GOODS AND SERVICES TAX",
    "GST REGISTRATION CERTIFICATE",
    DUMMY_NAME,
    f"GSTIN {DUMMY_GSTIN}",
    f"PAN {MISMATCH_PAN}",
    "This dummy GST certificate prints a PAN that does not match the GSTIN.",
]

PAN_LINES = [
    "INCOME TAX DEPARTMENT",
    "PERMANENT ACCOUNT NUMBER CARD",
    DUMMY_NAME,
    f"PAN {DUMMY_PAN}",
    "This is a dummy PAN card for extraction tests.",
]


def _font(size: int = 28) -> ImageFont.ImageFont:
    for path in (
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _text_image(
    lines: list[str],
    size: tuple[int, int] = (1400, 900),
    rotate: int = 0,
) -> Image.Image:
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    font = _font(32 if size[0] >= 800 else 14)
    y = 40
    for line in lines:
        draw.text((40, y), line, fill="black", font=font)
        y += 50 if size[0] >= 800 else 22
    if rotate:
        image = image.rotate(-rotate, expand=True, fillcolor="white")
    return image


def _image_bytes(
    lines: list[str],
    fmt: str = "PNG",
    size: tuple[int, int] = (1400, 900),
    rotate: int = 0,
) -> bytes:
    buffer = io.BytesIO()
    _text_image(lines, size=size, rotate=rotate).save(buffer, format=fmt)
    return buffer.getvalue()


def _digital_pdf(pages: list[list[str]]) -> bytes:
    document = pymupdf.open()
    for lines in pages:
        page = document.new_page()
        y = 72
        for line in lines:
            page.insert_text((72, y), line, fontsize=14)
            y += 22
    content = document.tobytes()
    document.close()
    return content


def _scanned_pdf(lines: list[str]) -> bytes:
    image = _text_image(lines)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    document = pymupdf.open()
    page = document.new_page(width=image.width, height=image.height)
    page.insert_image(page.rect, stream=buffer.getvalue())
    content = document.tobytes()
    document.close()
    return content


def _ocr_ok(text: str, rotation: int = 0) -> OcrResult:
    return OcrResult(
        text=text,
        mean_confidence=0.92,
        rotation_applied=rotation,
        char_count=len("".join(text.split())),
        status="success",
    )


def _gst_interpretation(
    pan: str | None = DUMMY_PAN,
    gstin: str = DUMMY_GSTIN,
) -> GroqInterpretation:
    return GroqInterpretation.model_validate(
        {
            "document_type": "gst_certificate",
            "classification_confidence": 0.95,
            "legal_name": {
                "value": DUMMY_NAME,
                "confidence": 0.93,
                "page_number": 1,
                "evidence_snippet": DUMMY_NAME,
            },
            "gstin": {
                "value": gstin,
                "confidence": 0.94,
                "page_number": 1,
                "evidence_snippet": gstin,
            },
            "pan": {
                "value": pan,
                "confidence": 0.92 if pan else 0.0,
                "page_number": 1,
                "evidence_snippet": pan,
            },
        }
    )


class FakeGstGroq:
    def __init__(
        self,
        pan: str | None = DUMMY_PAN,
        gstin: str = DUMMY_GSTIN,
        vision_pan_visible: bool = True,
    ) -> None:
        self.pan = pan
        self.gstin = gstin
        self.vision_pan_visible = vision_pan_visible
        self.vision_calls = 0
        self.interpret_calls = 0

    def interpret(
        self,
        doc_type: str,
        combined_text: str,
        deadline: float | None = None,
    ) -> GroqInterpretation:
        self.interpret_calls += 1
        return _gst_interpretation(self.pan, self.gstin)

    def verify_vision(
        self,
        doc_type: str,
        candidates: dict,
        images: list[bytes],
        deadline: float | None = None,
    ) -> GroqVisionResult:
        self.vision_calls += 1
        return GroqVisionResult.model_validate(
            {
                "document_type": "gst_certificate",
                "classification_confidence": 0.93,
                "legal_name": {"visible": True, "value": DUMMY_NAME},
                "gstin": {"visible": True, "value": self.gstin},
                "pan": {"visible": self.vision_pan_visible, "value": self.pan},
            }
        )


def _pan_interpretation(pan: str = DUMMY_PAN) -> GroqInterpretation:
    return GroqInterpretation.model_validate(
        {
            "document_type": "pan_card",
            "classification_confidence": 0.96,
            "legal_name": {
                "value": DUMMY_NAME,
                "confidence": 0.94,
                "page_number": 1,
                "evidence_snippet": DUMMY_NAME,
            },
            "pan": {
                "value": pan,
                "confidence": 0.95,
                "page_number": 1,
                "evidence_snippet": pan,
            },
        }
    )


class FakeGroq:
    def __init__(self, vision_pan: str | None = DUMMY_PAN, vision_visible: bool = True) -> None:
        self.vision_calls = 0
        self.vision_pan = vision_pan
        self.vision_visible = vision_visible

    def interpret(
        self,
        doc_type: str,
        combined_text: str,
        deadline: float | None = None,
    ) -> GroqInterpretation:
        return _pan_interpretation()

    def verify_vision(
        self,
        doc_type: str,
        candidates: dict,
        images: list[bytes],
        deadline: float | None = None,
    ) -> GroqVisionResult:
        self.vision_calls += 1
        return GroqVisionResult.model_validate(
            {
                "document_type": "pan_card",
                "classification_confidence": 0.93,
                "legal_name": {"visible": True, "value": DUMMY_NAME},
                "pan": {"visible": self.vision_visible, "value": self.vision_pan},
            }
        )


class _FakeResponse:
    def __init__(self, status_code: int, content: str, headers: dict | None = None) -> None:
        self.status_code = status_code
        self._content = content
        self.headers = headers or {}
        self.request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")

    def json(self) -> dict:
        return {"choices": [{"message": {"content": self._content}}]}


class ExtractionUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["EXTRACTION_MODE"] = "fixture"
        get_settings.cache_clear()

    def tearDown(self) -> None:
        get_settings.cache_clear()

    def test_digital_pdf_native_text(self) -> None:
        content = _digital_pdf([PAN_LINES])
        document = open_pdf(content)
        text = extract_page_text(document, 0)
        document.close()
        self.assertIn(DUMMY_PAN, text)
        self.assertTrue(native_text_sufficient(text))
        result = extract_document(content=content, doc_type="pan_card")
        self.assertEqual(result.extraction_method, "native_pdf")
        self.assertEqual(result.pages[0].extraction_method, "native_pdf")
        self.assertEqual(result.extraction_mode, "fixture")
        self.assertEqual(result.model_name, "fixture")

    def test_malformed_groq_json_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            GroqInterpretation.model_validate({"document_type": "pan_card"})
        client = GroqClient()
        client.api_key = "test-key"
        calls = {"n": 0}

        def fake_post(*_args, **_kwargs):
            calls["n"] += 1
            return _FakeResponse(200, "not-json")

        with patch("app.services.extraction.httpx.post", side_effect=fake_post):
            with self.assertRaises(ExtractionError):
                client.interpret("pan_card", "PAN AABCT1234C")
        self.assertEqual(calls["n"], 2)

    def test_combined_confidence_is_not_groq_only(self) -> None:
        score = combined_field_confidence(
            native_sufficient=False,
            ocr_confidence=0.20,
            identifier_in_text=False,
            vision_supported=False,
            format_ok=True,
            groq_confidence=0.99,
            text_vision_disagree=False,
        )
        self.assertLessEqual(score, 0.50)
        self.assertLess(score, 0.99)

    def test_text_vision_disagreement_caps_confidence(self) -> None:
        score = combined_field_confidence(
            native_sufficient=True,
            ocr_confidence=None,
            identifier_in_text=True,
            vision_supported=True,
            format_ok=True,
            groq_confidence=0.95,
            text_vision_disagree=True,
        )
        self.assertLessEqual(score, 0.60)

    def test_vision_required_for_tesseract_and_missing_fields(self) -> None:
        self.assertTrue(
            needs_vision(
                used_tesseract=True,
                required_missing_from_text=False,
                ocr_mean_confidence=0.90,
                classification_confidence=0.90,
                required_fields_missing=False,
            )
        )
        self.assertTrue(
            needs_vision(
                used_tesseract=False,
                required_missing_from_text=True,
                ocr_mean_confidence=None,
                classification_confidence=0.90,
                required_fields_missing=False,
            )
        )
        self.assertFalse(
            needs_vision(
                used_tesseract=False,
                required_missing_from_text=False,
                ocr_mean_confidence=None,
                classification_confidence=0.90,
                required_fields_missing=False,
            )
        )

    def test_groq_timeout_retries_once(self) -> None:
        client = GroqClient()
        client.api_key = "test-key"
        calls = {"n": 0}

        def fake_post(*_args, **_kwargs):
            calls["n"] += 1
            raise httpx.TimeoutException("timeout")

        with patch("app.services.extraction.httpx.post", side_effect=fake_post):
            with self.assertRaises(ExtractionError):
                client.interpret("pan_card", "PAN AABCT1234C")
        self.assertEqual(calls["n"], 2)

    def test_nested_groq_classification_fields_are_normalized(self) -> None:
        payload = normalize_groq_payload(
            {
                "document_type": {"value": "PAN Card", "confidence": 1.0},
                "classification_confidence": {"value": 1.0, "confidence": 1.0},
                "legal_name": {"value": DUMMY_NAME, "confidence": 0.9, "page_number": 1},
                "pan": {"value": DUMMY_PAN, "confidence": 0.9, "page_number": 1},
            }
        )
        parsed = GroqInterpretation.model_validate(payload)
        self.assertEqual(parsed.document_type, "pan_card")
        self.assertEqual(parsed.classification_confidence, 1.0)
        self.assertEqual(parsed.pan.value if parsed.pan else None, DUMMY_PAN)

    def test_groq_http_429_recovers_after_retry(self) -> None:
        client = GroqClient()
        client.api_key = "test-key"
        calls = {"n": 0}
        success = (
            '{"document_type":"pan_card","classification_confidence":0.96,'
            f'"legal_name":{{"value":"{DUMMY_NAME}","confidence":0.94,"page_number":1}},'
            f'"pan":{{"value":"{DUMMY_PAN}","confidence":0.95,"page_number":1}}}}'
        )

        def fake_post(*_args, **_kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return _FakeResponse(429, "rate limited", headers={"Retry-After": "2"})
            return _FakeResponse(200, success)

        with patch("app.services.extraction.httpx.post", side_effect=fake_post):
            with patch("app.services.extraction.time.sleep") as slept:
                parsed = client.interpret("pan_card", "PAN AABCT1234C")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(parsed.pan.value if parsed.pan else None, DUMMY_PAN)
        slept.assert_called_once_with(2.0)

    def test_groq_http_429_fails_after_retry_exhaustion(self) -> None:
        client = GroqClient()
        client.api_key = "test-key"
        calls = {"n": 0}

        def fake_post(*_args, **_kwargs):
            calls["n"] += 1
            return _FakeResponse(429, "rate limited")

        with patch("app.services.extraction.httpx.post", side_effect=fake_post):
            with patch("app.services.extraction.time.sleep") as slept:
                with self.assertRaises(ExtractionError) as raised:
                    client.interpret("pan_card", "PAN AABCT1234C")
        self.assertEqual(raised.exception.code, "EXTRACTION_FAILED")
        self.assertEqual(calls["n"], 4)
        self.assertEqual(slept.call_count, 3)
        slept.assert_called_with(8.0)

    def test_invalid_groq_api_key_fails_closed(self) -> None:
        client = GroqClient()
        client.api_key = "invalid-test-key"
        calls = {"n": 0}

        def fake_post(*_args, **_kwargs):
            calls["n"] += 1
            return _FakeResponse(401, "unauthorized")

        with patch("app.services.extraction.httpx.post", side_effect=fake_post):
            with self.assertRaises(ExtractionError):
                client.interpret("pan_card", "PAN AABCT1234C")
        self.assertEqual(calls["n"], 2)

    def test_groq_schema_mismatch_is_rejected(self) -> None:
        client = GroqClient()
        client.api_key = "test-key"
        calls = {"n": 0}

        def fake_post(*_args, **_kwargs):
            calls["n"] += 1
            return _FakeResponse(200, '{"document_type":"pan_card"}')

        with patch("app.services.extraction.httpx.post", side_effect=fake_post):
            with self.assertRaises(ExtractionError):
                client.interpret("pan_card", "PAN AABCT1234C")
        self.assertEqual(calls["n"], 2)

    def test_missing_required_fields_do_not_succeed(self) -> None:
        os.environ["EXTRACTION_MODE"] = "live"
        get_settings.cache_clear()

        class MissingPanGroq(FakeGroq):
            def interpret(
                self,
                doc_type: str,
                combined_text: str,
                deadline: float | None = None,
            ) -> GroqInterpretation:
                return GroqInterpretation.model_validate(
                    {
                        "document_type": "pan_card",
                        "classification_confidence": 0.9,
                        "legal_name": {
                            "value": DUMMY_NAME,
                            "confidence": 0.9,
                            "page_number": 1,
                            "evidence_snippet": DUMMY_NAME,
                        },
                        "pan": {
                            "value": None,
                            "confidence": 0.0,
                            "page_number": 1,
                            "evidence_snippet": None,
                        },
                    }
                )

        result = extract_document(
            content=_digital_pdf(
                [[
                    "INCOME TAX DEPARTMENT",
                    "PERMANENT ACCOUNT NUMBER CARD",
                    DUMMY_NAME,
                    "PAN is intentionally omitted from this synthetic card.",
                    "This dummy page is long enough for native text extraction checks.",
                ]]
            ),
            doc_type="pan_card",
            groq_client=MissingPanGroq(),  # type: ignore[arg-type]
        )
        self.assertEqual(result.extraction_method, "native_pdf")
        pan = next(item for item in result.fields if item.field_name == "pan")
        self.assertIsNone(pan.normalized_value)
        self.assertNotEqual(result.status, "success")

    def test_missing_tesseract_fails_closed(self) -> None:
        image = _image_bytes(PAN_LINES)
        with patch("app.services.extraction.tesseract_available", return_value=(False, False)):
            result = extract_document(content=image, doc_type="pan_card")
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.extraction_method, "failed")
        self.assertNotEqual(result.status, "success")

    def test_unreadable_document_fails_closed(self) -> None:
        blank = io.BytesIO()
        Image.new("RGB", (400, 400), "white").save(blank, format="PNG")
        empty = OcrResult(
            text="",
            mean_confidence=0.0,
            rotation_applied=0,
            char_count=0,
            status="failed",
        )
        with patch("app.services.extraction.tesseract_available", return_value=(True, True)):
            with patch("app.services.extraction.ocr_image", return_value=empty):
                result = extract_document(content=blank.getvalue(), doc_type="pan_card")
        self.assertEqual(result.status, "failed")
        self.assertNotEqual(result.status, "success")

    def test_low_resolution_image_is_upscaled(self) -> None:
        prepared = to_ocr_image(_image_bytes(PAN_LINES, size=(320, 200)))
        self.assertGreaterEqual(max(prepared.size), 1200)

    def test_scanned_pdf_routes_to_ocr_when_native_text_is_insufficient(self) -> None:
        ocr_text = "\n".join(PAN_LINES)
        with patch("app.services.extraction.tesseract_available", return_value=(True, True)):
            with patch("app.services.extraction.ocr_image", return_value=_ocr_ok(ocr_text)):
                result = extract_document(content=_scanned_pdf(PAN_LINES), doc_type="pan_card")
        self.assertEqual(result.pages[0].extraction_method, "tesseract")
        self.assertEqual(result.extraction_mode, "fixture")

    def test_jpg_and_png_route_to_ocr(self) -> None:
        ocr_text = "\n".join(PAN_LINES)
        with patch("app.services.extraction.tesseract_available", return_value=(True, True)):
            with patch("app.services.extraction.ocr_image", return_value=_ocr_ok(ocr_text)):
                png = extract_document(content=_image_bytes(PAN_LINES, "PNG"), doc_type="pan_card")
                jpg = extract_document(content=_image_bytes(PAN_LINES, "JPEG"), doc_type="pan_card")
        self.assertEqual(png.pages[0].extraction_method, "tesseract")
        self.assertEqual(jpg.pages[0].extraction_method, "tesseract")

    def test_rotated_ocr_records_rotation(self) -> None:
        ocr_text = "\n".join(PAN_LINES)
        with patch("app.services.extraction.tesseract_available", return_value=(True, True)):
            with patch(
                "app.services.extraction.ocr_image",
                return_value=_ocr_ok(ocr_text, rotation=90),
            ):
                result = extract_document(
                    content=_image_bytes(PAN_LINES, rotate=90),
                    doc_type="pan_card",
                )
        self.assertEqual(result.pages[0].rotation_applied, 90)

    def test_live_pipeline_uses_vision_for_ocr_pages(self) -> None:
        os.environ["EXTRACTION_MODE"] = "live"
        get_settings.cache_clear()
        fake = FakeGroq()
        ocr_text = "\n".join(PAN_LINES)
        with patch("app.services.extraction.tesseract_available", return_value=(True, True)):
            with patch("app.services.extraction.ocr_image", return_value=_ocr_ok(ocr_text)):
                result = extract_document(
                    content=_image_bytes(PAN_LINES),
                    doc_type="pan_card",
                    groq_client=fake,  # type: ignore[arg-type]
                )
        self.assertEqual(result.extraction_mode, "live")
        self.assertNotEqual(result.model_name, "fixture")
        self.assertTrue(result.used_vision_verification)
        self.assertEqual(fake.vision_calls, 1)

    def test_digital_native_text_skips_vision_when_fields_are_present(self) -> None:
        os.environ["EXTRACTION_MODE"] = "live"
        get_settings.cache_clear()
        fake = FakeGroq()
        result = extract_document(
            content=_digital_pdf([PAN_LINES]),
            doc_type="pan_card",
            groq_client=fake,  # type: ignore[arg-type]
        )
        self.assertEqual(result.extraction_method, "native_pdf")
        self.assertFalse(result.used_vision_verification)
        self.assertEqual(fake.vision_calls, 0)
        pan = next(item for item in result.fields if item.field_name == "pan")
        self.assertGreaterEqual(pan.combined_confidence, 0.70)
        self.assertEqual(result.status, "success")

    def test_text_vision_disagreement_marks_needs_review(self) -> None:
        os.environ["EXTRACTION_MODE"] = "live"
        get_settings.cache_clear()
        fake = FakeGroq(vision_pan="ZZZZZ9999Z", vision_visible=True)
        ocr_text = "\n".join(PAN_LINES)
        with patch("app.services.extraction.tesseract_available", return_value=(True, True)):
            with patch("app.services.extraction.ocr_image", return_value=_ocr_ok(ocr_text)):
                result = extract_document(
                    content=_image_bytes(PAN_LINES),
                    doc_type="pan_card",
                    groq_client=fake,  # type: ignore[arg-type]
                )
        pan = next(item for item in result.fields if item.field_name == "pan")
        self.assertLessEqual(pan.combined_confidence, 0.60)
        self.assertTrue(pan.needs_review)
        self.assertNotEqual(result.status, "success")

    def test_multipage_pdf_finds_identifier_on_page_two(self) -> None:
        content = _digital_pdf(
            [
                [
                    "INCOME TAX DEPARTMENT",
                    "PERMANENT ACCOUNT NUMBER CARD",
                    DUMMY_NAME,
                    "Identifier is printed on the following page of this dummy card.",
                    "Keep this first page long enough for native text extraction checks.",
                ],
                [
                    f"PAN {DUMMY_PAN}",
                    "Page two contains the identifier for this dummy document.",
                    "Additional dummy heading text keeps the second page readable.",
                ],
            ]
        )
        result = extract_document(content=content, doc_type="pan_card")
        self.assertGreaterEqual(len(result.pages), 2)
        self.assertIn(DUMMY_PAN, result.raw_text)
        self.assertIn("--- page 2 ---", result.raw_text)
        self.assertEqual(result.pages[1].page_number, 2)

    def _live_gst(self, lines: list[str], client: FakeGstGroq):
        os.environ["EXTRACTION_MODE"] = "live"
        get_settings.cache_clear()
        return extract_document(
            content=_digital_pdf([lines]),
            doc_type="gst_certificate",
            groq_client=client,  # type: ignore[arg-type]
        )

    def test_gst_visible_pan_extracted_succeeds(self) -> None:
        result = self._live_gst(GST_LINES_WITH_PAN, FakeGstGroq())
        pan = next(item for item in result.fields if item.field_name == "pan")
        self.assertEqual(pan.normalized_value, DUMMY_PAN)
        self.assertTrue(pan.ocr_supported)
        self.assertEqual(result.status, "success")
        self.assertFalse(standalone_pan_in_text(DUMMY_GSTIN))
        self.assertTrue(gst_pan_required(result.raw_text))

    def test_gst_visible_pan_missing_from_extraction_is_low_confidence(self) -> None:
        result = self._live_gst(
            GST_LINES_WITH_PAN,
            FakeGstGroq(pan=None, vision_pan_visible=False),
        )
        pan = next(item for item in result.fields if item.field_name == "pan")
        self.assertIsNone(pan.normalized_value)
        self.assertTrue(pan.needs_review)
        self.assertEqual(result.status, "low_confidence")
        self.assertNotEqual(result.status, "success")

    def test_gst_absent_pan_can_succeed(self) -> None:
        result = self._live_gst(
            GST_LINES_NO_PAN,
            FakeGstGroq(pan=None, vision_pan_visible=False),
        )
        self.assertFalse(standalone_pan_in_text(result.raw_text))
        self.assertFalse(gst_pan_required(result.raw_text))
        gstin = next(item for item in result.fields if item.field_name == "gstin")
        self.assertEqual(gstin.normalized_value, DUMMY_GSTIN)
        pan = next(item for item in result.fields if item.field_name == "pan")
        self.assertIsNone(pan.normalized_value)
        self.assertEqual(result.status, "success")

    def test_gst_unreadable_pan_is_low_confidence(self) -> None:
        result = self._live_gst(
            GST_LINES_UNREADABLE_PAN,
            FakeGstGroq(pan=None, vision_pan_visible=False),
        )
        self.assertTrue(gst_pan_required(result.raw_text))
        pan = next(item for item in result.fields if item.field_name == "pan")
        self.assertIsNone(pan.normalized_value)
        self.assertTrue(pan.needs_review)
        self.assertEqual(result.status, "low_confidence")

    def test_gstin_pan_mismatch_does_not_rewrite_pan_from_gstin(self) -> None:
        result = self._live_gst(
            GST_LINES_MISMATCH,
            FakeGstGroq(pan=MISMATCH_PAN),
        )
        pan = next(item for item in result.fields if item.field_name == "pan")
        gstin = next(item for item in result.fields if item.field_name == "gstin")
        self.assertEqual(gstin.normalized_value, DUMMY_GSTIN)
        self.assertEqual(pan.normalized_value, MISMATCH_PAN)
        self.assertNotEqual(pan.normalized_value, DUMMY_PAN)
        self.assertNotIn(DUMMY_PAN, pan.normalized_value or "")

    def test_document_timeout_during_page_extraction_fails_closed(self) -> None:
        original = extract_page_text

        def slow_extract(document, page_index):
            time.sleep(0.2)
            return original(document, page_index)

        with patch("app.services.extraction.document_timeout_seconds", return_value=0.1):
            with patch("app.services.extraction.extract_page_text", side_effect=slow_extract):
                result = extract_document(content=_digital_pdf([PAN_LINES]), doc_type="pan_card")
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.groq_response.get("error"), "DOCUMENT_TIMEOUT")
        self.assertNotEqual(result.status, "success")

    def test_document_timeout_during_groq_interpretation_fails_closed(self) -> None:
        os.environ["EXTRACTION_MODE"] = "live"
        get_settings.cache_clear()

        class SlowInterpret(FakeGroq):
            def interpret(self, doc_type: str, combined_text: str, deadline: float | None = None):
                time.sleep(0.3)
                return super().interpret(doc_type, combined_text, deadline=deadline)

        with patch("app.services.extraction.document_timeout_seconds", return_value=0.2):
            result = extract_document(
                content=_digital_pdf([PAN_LINES]),
                doc_type="pan_card",
                groq_client=SlowInterpret(),  # type: ignore[arg-type]
            )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.groq_response.get("error"), "DOCUMENT_TIMEOUT")

    def test_document_timeout_during_vision_fails_closed(self) -> None:
        os.environ["EXTRACTION_MODE"] = "live"
        get_settings.cache_clear()

        class SlowVision(FakeGroq):
            def verify_vision(self, doc_type: str, candidates: dict, images: list[bytes], deadline: float | None = None):
                time.sleep(0.35)
                return super().verify_vision(doc_type, candidates, images, deadline=deadline)

        fake = SlowVision()
        ocr_text = "\n".join(PAN_LINES)
        with patch("app.services.extraction.document_timeout_seconds", return_value=0.25):
            with patch("app.services.extraction.tesseract_available", return_value=(True, True)):
                with patch("app.services.extraction.ocr_image", return_value=_ocr_ok(ocr_text)):
                    result = extract_document(
                        content=_image_bytes(PAN_LINES),
                        doc_type="pan_card",
                        groq_client=fake,  # type: ignore[arg-type]
                    )
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.groq_response.get("error"), "DOCUMENT_TIMEOUT")
        self.assertGreaterEqual(fake.vision_calls, 1)

    def test_groq_http_timeout_cannot_exceed_remaining_deadline(self) -> None:
        client = GroqClient()
        client.api_key = "test-key"
        captured: dict[str, float] = {}

        def fake_post(*_args, **kwargs):
            captured["timeout"] = float(kwargs["timeout"])
            raise httpx.TimeoutException("timeout")

        deadline = time.monotonic() + 0.2
        with patch("app.services.extraction.httpx.post", side_effect=fake_post):
            with self.assertRaises(ExtractionError):
                client.interpret("pan_card", "PAN AABCT1234C", deadline=deadline)
        self.assertLessEqual(captured["timeout"], 0.2)
        self.assertLess(captured["timeout"], 30.0)

    def test_unsupported_groq_model_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            Settings(groq_model="llama-3.1-8b-instant")
        self.assertEqual(REQUIRED_GROQ_MODEL, "qwen/qwen3.8-27b")
        self.assertEqual(get_settings().groq_model, "qwen/qwen3.8-27b")
        self.assertNotIn("gsk_", str(get_settings().safe_dict()))


class ExtractionPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not os.environ.get("DATABASE_URL", "").strip():
            raise unittest.SkipTest("DATABASE_URL must be set for persistence tests")

    def setUp(self) -> None:
        os.environ["EXTRACTION_MODE"] = "fixture"
        get_settings.cache_clear()

    def tearDown(self) -> None:
        get_settings.cache_clear()

    def _persist_ids(self) -> tuple[uuid.UUID, uuid.UUID]:
        vendor_id = uuid.uuid4()
        user_id = uuid.uuid4()
        submission_id = uuid.uuid4()
        document_id = uuid.uuid4()
        email = f"phase5.{user_id.hex}@test.local"
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO vendors (id) VALUES (%s)", (vendor_id,))
                cur.execute(
                    """
                    INSERT INTO users (id, email, password_hash, role, vendor_id)
                    VALUES (%s, %s, %s, 'vendor', %s)
                    """,
                    (user_id, email, hash_password("Phase5Test#2026"), vendor_id),
                )
                cur.execute(
                    """
                    INSERT INTO submissions (
                        id, vendor_id, version, status, processing_stage, form_payload,
                        submitted_legal_name, submitted_pan, submitted_gstin, submitted_cin,
                        submitted_account_number, submitted_by
                    )
                    VALUES (
                        %s, %s, 1, 'queued', 'queued', '{}'::jsonb,
                        %s, %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        submission_id,
                        vendor_id,
                        DUMMY_NAME,
                        DUMMY_PAN,
                        DUMMY_GSTIN,
                        DUMMY_CIN,
                        DUMMY_ACCOUNT,
                        user_id,
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO documents (
                        id, submission_id, doc_type, storage_path, original_filename, mime_type,
                        detected_signature, file_size_bytes, page_count, sha256
                    )
                    VALUES (%s, %s, 'pan_card', %s, 'pan.pdf', 'application/pdf', 'pdf', 1200, 1, %s)
                    """,
                    (
                        document_id,
                        submission_id,
                        f"vendor-docs/{vendor_id}/{submission_id}/pan_card.pdf",
                        "a" * 64,
                    ),
                )
            conn.commit()
        return submission_id, document_id

    def test_fixture_extraction_persists_evidence(self) -> None:
        content = _digital_pdf([PAN_LINES])
        submission_id, document_id = self._persist_ids()
        result = extract_document(
            content=content,
            doc_type="pan_card",
            submission_id=submission_id,
            document_id=document_id,
            persist=True,
        )
        self.assertEqual(result.extraction_mode, "fixture")
        self.assertEqual(result.model_name, "fixture")
        self.assertEqual(result.extraction_method, "native_pdf")
        self.assertIn(DUMMY_PAN, result.raw_text)
        self.assertIsNotNone(result.run_id)
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT extraction_method, status, model_name, groq_response,
                           overall_confidence, used_vision_verification
                    FROM extraction_runs WHERE id = %s
                    """,
                    (result.run_id,),
                )
                run = cur.fetchone()
                cur.execute(
                    "SELECT page_number, extraction_method, raw_text FROM extraction_pages WHERE extraction_run_id = %s",
                    (result.run_id,),
                )
                pages = cur.fetchall()
                cur.execute(
                    """
                    SELECT field_name, combined_confidence, evidence_snippet, source
                    FROM extraction_fields WHERE extraction_run_id = %s
                    """,
                    (result.run_id,),
                )
                fields = cur.fetchall()
        self.assertEqual(run["model_name"], "fixture")
        self.assertEqual(run["groq_response"]["extraction_mode"], "fixture")
        self.assertGreaterEqual(len(pages), 1)
        self.assertEqual(pages[0]["extraction_method"], "native_pdf")
        self.assertGreaterEqual(len(fields), 2)
        self.assertTrue(any(item["field_name"] == "pan" for item in fields))


@unittest.skipUnless(ping_tesseract() == "ok", "Tesseract with eng is required for live OCR tests")
class ExtractionOcrLiveTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["EXTRACTION_MODE"] = "fixture"
        get_settings.cache_clear()

    def test_scanned_pdf_uses_ocr(self) -> None:
        result = extract_document(content=_scanned_pdf(PAN_LINES), doc_type="pan_card")
        self.assertEqual(result.pages[0].extraction_method, "tesseract")
        self.assertTrue(result.raw_text.strip())

    def test_jpg_and_png_ocr(self) -> None:
        png = extract_document(content=_image_bytes(PAN_LINES, "PNG"), doc_type="pan_card")
        jpg = extract_document(content=_image_bytes(PAN_LINES, "JPEG"), doc_type="pan_card")
        self.assertEqual(png.pages[0].extraction_method, "tesseract")
        self.assertEqual(jpg.pages[0].extraction_method, "tesseract")

    def test_low_resolution_document(self) -> None:
        result = extract_document(
            content=_image_bytes(PAN_LINES, size=(320, 200)),
            doc_type="pan_card",
        )
        self.assertEqual(result.pages[0].extraction_method, "tesseract")
        self.assertIn(result.status, {"success", "low_confidence", "failed"})

    def test_rotated_document_records_rotation(self) -> None:
        result = extract_document(
            content=_image_bytes(PAN_LINES, rotate=90),
            doc_type="pan_card",
        )
        self.assertEqual(result.pages[0].extraction_method, "tesseract")
        self.assertIn(result.pages[0].rotation_applied, {0, 90, 180, 270})
        self.assertTrue(result.raw_text.strip())


if __name__ == "__main__":
    unittest.main()
