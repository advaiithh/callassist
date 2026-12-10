"""Draw the PWA icons (a white microphone on slate) as PNGs, with no dependencies.

Run from ``frontend/``: ``python scripts/make_icons.py``. The shapes match
``public/favicon.svg`` (a 32-unit grid). Output goes to ``public/icons/``.
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path

SLATE = (15, 23, 42)
WHITE = (255, 255, 255)
SAMPLES = 3  # supersampling per axis, for smooth edges


def _capsule(x: float, y: float, top: float, bottom: float, cx: float, radius: float) -> float:
    """Signed distance to a vertical capsule (negative inside)."""
    clamped = min(max(y, top), bottom)
    return math.hypot(x - cx, y - clamped) - radius


def _microphone(x: float, y: float) -> bool:
    """True where the white glyph covers point (x, y) of the 32-unit grid."""
    if _capsule(x, y, 10, 15, 16, 4) <= 0:  # the head: x 12..20, y 6..19
        return True
    if y >= 15:  # the cradle: lower half of a circle of radius 7 round (16, 15)
        arc = abs(math.hypot(x - 16, y - 15) - 7)
    else:
        arc = min(math.hypot(x - 9, y - 15), math.hypot(x - 23, y - 15))
    if arc <= 1:
        return True
    return _capsule(x, y, 22, 26, 16, 1) <= 0  # the stand


def _rounded_square(x: float, y: float, radius: float) -> bool:
    qx = max(abs(x - 16) - (16 - radius), 0)
    qy = max(abs(y - 16) - (16 - radius), 0)
    return math.hypot(qx, qy) <= radius


def render(size: int, *, maskable: bool) -> bytes:
    """RGBA rows for one icon. Maskable icons fill the square and keep the glyph in the safe zone."""
    glyph_scale = 0.62 if maskable else 1.0
    rows = bytearray()
    for py in range(size):
        rows.append(0)  # PNG filter: none
        for px in range(size):
            background = glyph = 0
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    x = (px + (sx + 0.5) / SAMPLES) * 32 / size
                    y = (py + (sy + 0.5) / SAMPLES) * 32 / size
                    if maskable or _rounded_square(x, y, 8):
                        background += 1
                        gx = 16 + (x - 16) / glyph_scale
                        gy = 16 + (y - 16) / glyph_scale
                        if _microphone(gx, gy):
                            glyph += 1
            total = SAMPLES * SAMPLES
            alpha = round(255 * background / total)
            mix = glyph / background if background else 0
            colour = [round(SLATE[i] + (WHITE[i] - SLATE[i]) * mix) for i in range(3)]
            rows += bytes((*colour, alpha))
    return bytes(rows)


def png(size: int, rgba_rows: bytes) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rgba_rows, 9))
        + chunk(b"IEND", b"")
    )


def main() -> int:
    out = Path("public/icons")
    out.mkdir(parents=True, exist_ok=True)
    for name, size, maskable in (
        ("icon-192.png", 192, False),
        ("icon-512.png", 512, False),
        ("maskable-512.png", 512, True),
        ("apple-touch-icon.png", 180, True),
    ):
        (out / name).write_bytes(png(size, render(size, maskable=maskable)))
        sys.stdout.write(f"wrote {out / name}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
