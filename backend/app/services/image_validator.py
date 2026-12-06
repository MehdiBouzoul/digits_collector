import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class ImageValidationError(Exception):
    """Raised when an uploaded image fails format, size, or non-empty checks."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedPngMetadata:
    width: int
    height: int


def validate_png_bytes(raw_bytes: bytes, max_upload_bytes: int) -> ValidatedPngMetadata:
    """Validate raw PNG bytes and read image dimensions without modifying the bytes."""
    if not raw_bytes:
        raise ImageValidationError("Uploaded image file is empty.", status_code=400)

    if len(raw_bytes) > max_upload_bytes:
        raise ImageValidationError(
            f"Uploaded image exceeds the maximum size limit of {max_upload_bytes} bytes.",
            status_code=413,
        )

    if not raw_bytes.startswith(PNG_SIGNATURE):
        raise ImageValidationError("Invalid image format: expected a valid PNG binary file.", status_code=400)

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.format != "PNG":
                raise ImageValidationError("Invalid image format: expected PNG.", status_code=400)
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ImageValidationError("Image has invalid dimensions.", status_code=400)

            # Single-pass decode + read-only blank-canvas check without altering raw_bytes.
            img.load()
            extrema = img.convert("RGBA").getextrema() if img.mode == "P" else img.getextrema()
            if isinstance(extrema[0], (int, float)):
                is_blank = extrema[0] == extrema[1]
            else:
                is_blank = all(low == high for low, high in extrema)
            if is_blank:
                raise ImageValidationError("Submitted canvas is empty.", status_code=400)
    except ImageValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise ImageValidationError(f"Corrupted or invalid PNG file: {exc}", status_code=400) from exc

    return ValidatedPngMetadata(width=width, height=height)
