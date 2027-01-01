"""Tesseract OCR with PSM retries, word confidence, and rotation retry."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import pytesseract
from PIL import Image

from app.config import get_settings
from app.logging_setup import redact_text
from app.services.image_prep import rotate_image, to_ocr_image
from app.ttl_cache import TtlCache

logger = logging.getLogger("app.ocr")

LOW_CONFIDENCE = 0.75
MIN_PSM_CHARS = 40
ROTATIONS = (0, 90, 180, 270)
TESSERACT_FAILURE_TTL_SECONDS = 20.0
_TESSERACT_AVAILABILITY_CACHE: TtlCache[tuple[bool, bool]] = TtlCache()


class OcrError(Exception):
    """Raised when Tesseract is missing or OCR cannot complete."""


class OcrTimeoutError(OcrError):
    """Raised when a Tesseract subprocess exceeds the per-attempt timeout."""


@dataclass(frozen=True)
class OcrResult:
    text: str
    mean_confidence: float
    rotation_applied: int
    char_count: int
    status: str


def configure_tesseract() -> str:
    settings = get_settings()
    cmd = settings.tesseract_cmd.strip() or shutil.which("tesseract") or ""
    if settings.tessdata_prefix.strip():
        os.environ["TESSDATA_PREFIX"] = settings.tessdata_prefix.strip()
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    return cmd


def clear_tesseract_availability_cache() -> None:
    _TESSERACT_AVAILABILITY_CACHE.clear()


def _detect_tesseract_available() -> tuple[bool, bool]:
    cmd = configure_tesseract()
    if not cmd:
        return False, False
    binary = Path(cmd)
    if binary.suffix.lower() == ".exe" or "\\" in cmd or "/" in cmd:
        if not binary.exists():
            return False, False
    try:
        langs = subprocess.run(
            [cmd, "--list-langs"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, False
    if langs.returncode != 0:
        return True, False
    listed = {line.strip() for line in (langs.stdout or "").splitlines() if line.strip()}
    return True, "eng" in listed


def tesseract_available() -> tuple[bool, bool]:
    cached = _TESSERACT_AVAILABILITY_CACHE.get()
    if cached is not None:
        binary_ok, eng_ok = cached
        logger.info(
            "tesseract_available binary_ok=%s eng_ok=%s cached=true",
            binary_ok,
            eng_ok,
        )
        return cached
    result = _detect_tesseract_available()
    binary_ok, eng_ok = result
    ttl = None if binary_ok and eng_ok else TESSERACT_FAILURE_TTL_SECONDS
    _TESSERACT_AVAILABILITY_CACHE.set(result, ttl)
    logger.info(
        "tesseract_available binary_ok=%s eng_ok=%s cached=false",
        binary_ok,
        eng_ok,
    )
    return result


def ping_tesseract() -> str:
    binary_ok, eng_ok = tesseract_available()
    return "ok" if binary_ok and eng_ok else "error"


def ping_tesseract_eng() -> str:
    _binary_ok, eng_ok = tesseract_available()
    return "ok" if eng_ok else "error"


def _timeout() -> int:
    return get_settings().ocr_page_timeout_seconds or 20


def _ocr_once(image: Image.Image, psm: int) -> tuple[str, float, int]:
    configure_tesseract()
    binary_ok, eng_ok = tesseract_available()
    if not binary_ok or not eng_ok:
        raise OcrError("Tesseract or English language data is missing.")
    config = f"--oem 3 --psm {psm}"
    try:
        data = pytesseract.image_to_data(
            image,
            lang="eng",
            config=config,
            timeout=_timeout(),
            output_type=pytesseract.Output.DICT,
        )
    except subprocess.TimeoutExpired as exc:
        raise OcrTimeoutError("OCR timed out.") from exc
    except pytesseract.TesseractError as exc:
        raise OcrError("OCR failed.") from exc
    except RuntimeError as exc:
        if "timeout" in str(exc).lower():
            raise OcrTimeoutError("OCR timed out.") from exc
        raise OcrError("OCR failed.") from exc
    except Exception as exc:
        raise OcrError("OCR failed.") from exc

    confidences: list[float] = []
    lines: dict[tuple[int, int, int], list[str]] = {}
    words = data.get("text", [])
    for index, raw_word in enumerate(words):
        word = str(raw_word or "").strip()
        try:
            value = float(data.get("conf", [None])[index])
        except (TypeError, ValueError, IndexError):
            value = -1.0
        if value < 0 or not word:
            continue
        confidences.append(value / 100.0)
        key = (
            int(data.get("block_num", [0])[index] or 0),
            int(data.get("par_num", [0])[index] or 0),
            int(data.get("line_num", [0])[index] or 0),
        )
        lines.setdefault(key, []).append(word)
    mean = sum(confidences) / len(confidences) if confidences else 0.0
    cleaned = "\n".join(" ".join(parts) for parts in lines.values())
    chars = len("".join(cleaned.split()))
    return cleaned, mean, chars


def ocr_image(
    content: bytes,
    *,
    file_type: str = "image",
    page_number: int = 1,
) -> OcrResult:
    image = to_ocr_image(content)
    attempts = 0
    best: OcrResult | None = None
    execution_timed_out = False

    def consider(result: OcrResult) -> None:
        nonlocal best
        if best is None or (result.mean_confidence, result.char_count) > (best.mean_confidence, best.char_count):
            best = result

    def run(rotation: int, psm: int) -> OcrResult | None:
        nonlocal attempts, execution_timed_out
        attempts += 1
        logger.info(
            "ocr_start file_type=%s page=%s attempt=%s",
            file_type,
            page_number,
            attempts,
        )
        started = time.perf_counter()
        try:
            text, mean, chars = _ocr_once(rotate_image(image, rotation), psm)
        except OcrError as exc:
            logger.info(
                "ocr_failure file_type=%s page=%s attempt=%s error_type=%s error=%s",
                file_type,
                page_number,
                attempts,
                type(exc).__name__,
                redact_text(str(exc)),
            )
            if isinstance(exc, OcrTimeoutError):
                execution_timed_out = True
            return None
        duration_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "ocr_success file_type=%s page=%s attempt=%s duration_ms=%s char_count=%s",
            file_type,
            page_number,
            attempts,
            duration_ms,
            chars,
        )
        result = OcrResult(
            text=text,
            mean_confidence=mean,
            rotation_applied=rotation,
            char_count=chars,
            status="success",
        )
        consider(result)
        return result

    first = run(0, 6)
    current = first
    if not execution_timed_out:
        timed_out = first is None
        insufficient = first is None or first.char_count < MIN_PSM_CHARS
        if (timed_out or insufficient) and attempts < 5:
            current = run(0, 4)
        if (
            not execution_timed_out
            and current is not None
            and current.char_count >= MIN_PSM_CHARS
            and current.mean_confidence >= LOW_CONFIDENCE
        ):
            return current

        if not execution_timed_out:
            for rotation in (90, 180, 270):
                if attempts >= 5:
                    break
                rotated = run(rotation, 6)
                if execution_timed_out:
                    break
                if (
                    rotated is not None
                    and rotated.char_count >= MIN_PSM_CHARS
                    and rotated.mean_confidence >= LOW_CONFIDENCE
                ):
                    return rotated

    if best is None:
        logger.info(
            "ocr_failure file_type=%s page=%s attempt=%s error_type=%s error=%s",
            file_type,
            page_number,
            attempts,
            "OcrError",
            "OCR produced no result.",
        )
        raise OcrError("OCR produced no result.")
    status = "failed" if best.char_count == 0 else ("low_confidence" if best.mean_confidence < 0.45 else "success")
    return OcrResult(
        text=best.text,
        mean_confidence=best.mean_confidence,
        rotation_applied=best.rotation_applied,
        char_count=best.char_count,
        status=status,
    )
