"""Image preparation for OCR and Groq vision.

RGB decode, grayscale for Tesseract, upscale small sources, and rotation.
Does not log image contents.
"""

from __future__ import annotations

import io

from PIL import Image, ImageOps

from app.services.files import MAX_IMAGE_PIXELS

MIN_LONG_EDGE = 1200


class ImagePrepError(Exception):
    """Raised when an image cannot be decoded or exceeds resource limits."""


def decode_rgb(content: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            rgb = image.convert("RGB")
    except Exception as exc:
        raise ImagePrepError("Image could not be decoded.") from exc
    width, height = rgb.size
    if width <= 0 or height <= 0:
        raise ImagePrepError("Image could not be decoded.")
    if width * height > MAX_IMAGE_PIXELS:
        raise ImagePrepError("Image exceeds the 20 megapixel limit.")
    return rgb


def upscale_if_small(image: Image.Image) -> Image.Image:
    width, height = image.size
    long_edge = max(width, height)
    if long_edge >= MIN_LONG_EDGE:
        return image
    scale = MIN_LONG_EDGE / float(long_edge)
    new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
    if new_size[0] * new_size[1] > MAX_IMAGE_PIXELS:
        raise ImagePrepError("Image exceeds the 20 megapixel limit.")
    return image.resize(new_size, Image.Resampling.LANCZOS)


def to_ocr_image(content: bytes) -> Image.Image:
    rgb = decode_rgb(content)
    gray = ImageOps.grayscale(upscale_if_small(rgb))
    return gray.convert("L")


def to_vision_image(content: bytes) -> Image.Image:
    return upscale_if_small(decode_rgb(content))


def rotate_image(image: Image.Image, degrees: int) -> Image.Image:
    if degrees not in {0, 90, 180, 270}:
        raise ImagePrepError("Unsupported rotation.")
    if degrees == 0:
        return image
    return image.rotate(-degrees, expand=True)


def image_to_png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def image_to_jpeg_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()
