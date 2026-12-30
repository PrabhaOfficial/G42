"""Image files the model connector can send."""

from pathlib import Path
from typing import Final

from claims.application.ports import ImageInput, LanguageModelError

IMAGE_TYPES: Final = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
MAX_IMAGE_BYTES: Final = 10 * 1024 * 1024


def load_image(path: Path) -> ImageInput:
    media_type = IMAGE_TYPES.get(path.suffix.lower())
    if media_type is None:
        raise LanguageModelError(
            f"Use a PNG, JPEG or WebP image, not {path.suffix or 'a file without type'}."
        )
    data = path.read_bytes()
    if not 0 < len(data) <= MAX_IMAGE_BYTES:
        raise LanguageModelError("Image must be between 1 byte and 10 MB.")
    return ImageInput(media_type, data)
