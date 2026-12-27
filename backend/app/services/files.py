"""Upload file validation.

Trusts magic bytes rather than filename or declared MIME type alone.
Does not log file contents.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass

from PIL import Image

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
PDF_PAGE_CAP = 3

DOC_TYPES = (
    "pan_card",
    "gst_certificate",
    "incorporation_certificate",
    "bank_proof",
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
PDF_MAGIC = b"%PDF"

DECLARED_MIME = {
    "pdf": {"application/pdf", "application/x-pdf"},
    "jpeg": {"image/jpeg", "image/jpg"},
    "png": {"image/png"},
}


class FileValidationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ValidatedFile:
    doc_type: str
    original_filename: str
    content: bytes
    mime_type: str
    detected_signature: str
    extension: str
    file_size_bytes: int
    page_count: int
    sha256: str


def sanitize_filename(filename: str | None) -> str:
    raw = (filename or "upload").replace("\\", "/").split("/")[-1].strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", raw)
    if not cleaned or cleaned in {".", ".."}:
        return "upload"
    return cleaned[:180]


def detect_signature(content: bytes) -> tuple[str, str, str]:
    if content.startswith(PDF_MAGIC):
        return "pdf", "application/pdf", "pdf"
    if content.startswith(JPEG_MAGIC):
        return "jpeg", "image/jpeg", "jpg"
    if content.startswith(PNG_MAGIC):
        return "png", "image/png", "png"
    raise FileValidationError("UNSUPPORTED_FILE", "File type is not PDF, JPEG, or PNG.")


def _pdf_page_count(content: bytes) -> int:
    if b"%%EOF" not in content[-1024:] and b"%%EOF" not in content:
        raise FileValidationError("MALFORMED_FILE", "PDF file is malformed.")
    pages = len(re.findall(rb"/Type\s*/Page(?!s)", content))
    if pages < 1:
        raise FileValidationError("MALFORMED_FILE", "PDF file has no readable pages.")
    return min(pages, PDF_PAGE_CAP)


def _image_page_and_pixels(content: bytes) -> int:
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            width, height = image.size
    except Exception as exc:
        raise FileValidationError("MALFORMED_FILE", "Image file is malformed.") from exc
    if width <= 0 or height <= 0:
        raise FileValidationError("MALFORMED_FILE", "Image file is malformed.")
    if width * height > MAX_IMAGE_PIXELS:
        raise FileValidationError("FILE_TOO_LARGE", "Image exceeds the 20 megapixel limit.")
    return 1


def validate_upload(
    *,
    doc_type: str,
    filename: str | None,
    declared_mime: str | None,
    content: bytes,
) -> ValidatedFile:
    if doc_type not in DOC_TYPES:
        raise FileValidationError("UNSUPPORTED_FILE", "Unknown document type.")
    if not content:
        raise FileValidationError("MALFORMED_FILE", "File is empty.")
    if len(content) > MAX_FILE_BYTES:
        raise FileValidationError("FILE_TOO_LARGE", "File exceeds the 5 MB limit.")

    signature, mime_type, extension = detect_signature(content)
    declared = (declared_mime or "").split(";")[0].strip().lower()
    if declared and declared not in {"application/octet-stream", mime_type} | DECLARED_MIME[signature]:
        raise FileValidationError("INVALID_MIME", "Declared MIME type does not match file content.")

    if signature == "pdf":
        page_count = _pdf_page_count(content)
    else:
        page_count = _image_page_and_pixels(content)

    return ValidatedFile(
        doc_type=doc_type,
        original_filename=sanitize_filename(filename),
        content=content,
        mime_type=mime_type,
        detected_signature=signature,
        extension=extension,
        file_size_bytes=len(content),
        page_count=page_count,
        sha256=hashlib.sha256(content).hexdigest(),
    )


def storage_object_path(vendor_id: str, submission_id: str, doc_type: str, extension: str) -> str:
    if doc_type not in DOC_TYPES:
        raise FileValidationError("UNSUPPORTED_FILE", "Unknown document type.")
    if extension not in {"pdf", "jpg", "png"}:
        raise FileValidationError("UNSUPPORTED_FILE", "Unsupported file extension.")
    if "/" in vendor_id or "/" in submission_id or ".." in vendor_id or ".." in submission_id:
        raise FileValidationError("MALFORMED_FILE", "Unsafe storage path.")
    return f"{vendor_id}/{submission_id}/{doc_type}.{extension}"


def architecture_storage_path(vendor_id: str, submission_id: str, doc_type: str, extension: str) -> str:
    return f"vendor-docs/{storage_object_path(vendor_id, submission_id, doc_type, extension)}"
