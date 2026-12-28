"""PDF page rendering with pypdfium2."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout

import pypdfium2 as pdfium
from PIL import Image

RENDER_DPI = 200
RENDER_TIMEOUT_SECONDS = 10


class PdfRenderError(Exception):
    """Raised when a PDF page cannot be rendered."""


def _render_page(content: bytes, page_index: int, dpi: int) -> Image.Image:
    document = pdfium.PdfDocument(content)
    try:
        if page_index < 0 or page_index >= len(document):
            raise PdfRenderError("PDF page is out of range.")
        page = document[page_index]
        scale = dpi / 72.0
        bitmap = page.render(scale=scale)
        image = bitmap.to_pil()
        return image.convert("RGB")
    finally:
        document.close()


def render_page(content: bytes, page_index: int, dpi: int = RENDER_DPI) -> Image.Image:
    last_error: Exception | None = None
    for _attempt in range(2):
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(_render_page, content, page_index, dpi)
                return future.result(timeout=RENDER_TIMEOUT_SECONDS)
        except (FuturesTimeout, PdfRenderError, Exception) as exc:
            last_error = exc
    raise PdfRenderError("PDF page render failed.") from last_error


def render_page_png(content: bytes, page_index: int, dpi: int = RENDER_DPI) -> bytes:
    from app.services.image_prep import image_to_png_bytes

    return image_to_png_bytes(render_page(content, page_index, dpi))
