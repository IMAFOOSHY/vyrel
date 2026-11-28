"""Minimal PNG encoder (standard library only: ``zlib`` + ``struct``).

Used by the headless SVG backend (to embed a rendered 3D frame in the SVG as
an image) and by ``gfx3d.save_image``.  Only 8-bit RGB, no interlacing.
"""

from __future__ import annotations

import struct
import zlib

_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return (struct.pack(">I", len(data)) + body
            + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))


def encode_png(rgb: bytes, width: int, height: int, level: int = 3) -> bytes:
    """Encode ``width * height * 3`` bytes of RGB data as a PNG file."""
    if width < 1 or height < 1:
        raise ValueError("image width and height must be at least 1")
    if len(rgb) != width * height * 3:
        raise ValueError("pixel data does not match the image size")
    stride = width * 3
    # Every row is prefixed with filter type 0 ("none").
    raw = b"".join(b"\x00" + bytes(rgb[y * stride:(y + 1) * stride])
                   for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (_SIGNATURE + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(raw, level))
            + _chunk(b"IEND", b""))
