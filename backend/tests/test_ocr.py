"""OCR retry behaviour for Tesseract timeouts and recognition failures."""

from __future__ import annotations

import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pytesseract
from dotenv import load_dotenv
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)

from app.services.ocr import OcrError, clear_tesseract_availability_cache, ocr_image  # noqa: E402


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (80, 40), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _ocr_data(text: str = "", conf: float = 10.0) -> dict[str, list[object]]:
    words = text.split()
    return {
        "text": words,
        "conf": [conf] * len(words),
        "block_num": [1] * len(words),
        "par_num": [1] * len(words),
        "line_num": [1] * len(words),
    }


class OcrRetryTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_tesseract_availability_cache()

    def tearDown(self) -> None:
        clear_tesseract_availability_cache()

    def _ocr_patches(self, image_to_data):
        return (
            patch("app.services.ocr.configure_tesseract", return_value="tesseract"),
            patch("app.services.ocr.tesseract_available", return_value=(True, True)),
            patch("app.services.ocr.pytesseract.image_to_data", side_effect=image_to_data),
        )

    def test_execution_timeout_runs_tesseract_once(self) -> None:
        configure, available, image_to_data = self._ocr_patches(
            RuntimeError("Tesseract process timeout")
        )
        with configure, available, image_to_data as ocr:
            with self.assertRaises(OcrError) as raised:
                ocr_image(_png_bytes(), file_type="pdf", page_number=1)
        self.assertEqual(str(raised.exception), "OCR produced no result.")
        self.assertEqual(ocr.call_count, 1)

    def test_timeout_expired_runs_tesseract_once(self) -> None:
        configure, available, image_to_data = self._ocr_patches(
            subprocess.TimeoutExpired(cmd="tesseract", timeout=20)
        )
        with configure, available, image_to_data as ocr:
            with self.assertRaises(OcrError):
                ocr_image(_png_bytes(), file_type="pdf", page_number=1)
        self.assertEqual(ocr.call_count, 1)

    def test_recognition_failure_keeps_existing_retries(self) -> None:
        configure, available, image_to_data = self._ocr_patches(
            pytesseract.TesseractError(1, "recognition failed")
        )
        with configure, available, image_to_data as ocr:
            with self.assertRaises(OcrError) as raised:
                ocr_image(_png_bytes(), file_type="pdf", page_number=1)
        self.assertEqual(str(raised.exception), "OCR produced no result.")
        self.assertEqual(ocr.call_count, 5)

    def test_insufficient_recognition_keeps_existing_retries(self) -> None:
        configure, available, image_to_data = self._ocr_patches(lambda *args, **kwargs: _ocr_data())
        with configure, available, image_to_data as ocr:
            result = ocr_image(_png_bytes(), file_type="pdf", page_number=1)
        self.assertEqual(result.char_count, 0)
        self.assertEqual(result.status, "failed")
        self.assertEqual(ocr.call_count, 5)


if __name__ == "__main__":
    unittest.main()
