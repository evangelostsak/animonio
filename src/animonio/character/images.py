from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

SVG_ROOT = "{http://www.w3.org/2000/svg}svg"
WHOLE_PIXELS = re.compile(r"^([1-9][0-9]*)(px)?$")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_HEADER = 26
PNG_ALPHA_COLOUR_TYPES = frozenset({4, 6})
WEBP_HEADER = 30
VP8X_ALPHA = 0x10
VP8L_SIGNATURE = 0x2F
FOURTEEN_BITS = 0x3FFF
NOT_SVG = "is not an SVG document"
NO_SVG_SIZE = "needs width and height attributes in whole pixels"
NOT_PNG = "is not a PNG image"
NOT_WEBP = "is not a WebP image"
NO_ALPHA = "has no alpha channel, so it cannot be transparent"


@dataclass(frozen=True)
class Image:
    width: int
    height: int
    alpha: bool


class ImageError(Exception):
    pass


def whole_pixels(value: str | None) -> int | None:
    if value is None:
        return None
    match = WHOLE_PIXELS.match(value)
    return int(match[1]) if match else None


def read_svg(data: bytes) -> Image:
    try:
        # Exception: expat 2.4.1 and later refuses entity expansion attacks, and ElementTree
        # never loads external entities, so a stdlib parse of a layer is safe.
        root = ET.fromstring(data)  # noqa: S314
    except ET.ParseError:
        raise ImageError(NOT_SVG) from None
    if root.tag != SVG_ROOT:
        raise ImageError(NOT_SVG)
    width, height = whole_pixels(root.get("width")), whole_pixels(root.get("height"))
    if width is None or height is None:
        raise ImageError(NO_SVG_SIZE)
    return Image(width, height, alpha=True)


def png_chunks(data: bytes) -> set[bytes]:
    chunks = set()
    offset = len(PNG_SIGNATURE)
    while offset + 8 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        chunks.add(kind)
        offset += 12 + length
    return chunks


def read_png(data: bytes) -> Image:
    if len(data) < PNG_HEADER or data[:8] != PNG_SIGNATURE or data[12:16] != b"IHDR":
        raise ImageError(NOT_PNG)
    width, height, _, colour = struct.unpack(">IIBB", data[16:PNG_HEADER])
    alpha = colour in PNG_ALPHA_COLOUR_TYPES or b"tRNS" in png_chunks(data)
    return Image(width, height, alpha)


def read_webp(data: bytes) -> Image:
    if len(data) < WEBP_HEADER or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ImageError(NOT_WEBP)
    kind, payload = data[12:16], data[20:]
    if kind == b"VP8X":
        width = 1 + int.from_bytes(payload[4:7], "little")
        height = 1 + int.from_bytes(payload[7:10], "little")
        return Image(width, height, alpha=bool(payload[0] & VP8X_ALPHA))
    bits = int.from_bytes(payload[1:5], "little")
    if kind == b"VP8L" and payload[0] == VP8L_SIGNATURE and bits >> 29 == 0:
        width, height = 1 + (bits & FOURTEEN_BITS), 1 + (bits >> 14 & FOURTEEN_BITS)
        return Image(width, height, alpha=bool(bits >> 28 & 1))
    if kind == b"VP8 ":
        raise ImageError(NO_ALPHA)
    raise ImageError(NOT_WEBP)


READERS: dict[str, Callable[[bytes], Image]] = {
    "svg": read_svg,
    "png": read_png,
    "webp": read_webp,
}


def read(path: Path, layer_format: str) -> Image:
    return READERS[layer_format](path.read_bytes())
