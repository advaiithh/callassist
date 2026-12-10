"""Checks on uploaded photos of letters. Images live only in request memory."""

from __future__ import annotations

#: Photos and screenshots of letters must be at most this size (BUILD_PROMPT Phase 7).
MAX_IMAGE_BYTES = 2 * 1024 * 1024

_SIGNATURES: tuple[tuple[bytes, int, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", 0, "image/png"),
    (b"\xff\xd8\xff", 0, "image/jpeg"),
    (b"WEBP", 8, "image/webp"),
)


class InvalidImageError(ValueError):
    """The upload is not a usable photo. The message is safe to show the citizen."""


def sniff_image(data: bytes, *, max_bytes: int = MAX_IMAGE_BYTES) -> str:
    """Return the image's MIME type from its bytes (never from its name), or raise."""
    if not data:
        msg = "No photo was received. Please try again."
        raise InvalidImageError(msg)
    if len(data) > max_bytes:
        msg = "The photo is larger than 2 MB. Please take a smaller photo or a screenshot."
        raise InvalidImageError(msg)
    for signature, offset, mime_type in _SIGNATURES:
        if data[offset : offset + len(signature)] == signature and (
            mime_type != "image/webp" or data[:4] == b"RIFF"
        ):
            return mime_type
    msg = "Please send a photo in JPEG, PNG or WebP format."
    raise InvalidImageError(msg)
