import struct
import zlib
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

from animonio.character.layers import REQUIRED

WIDTH = 64
HEIGHT = 96
VOICE = {"engine": "speech", "model": "kokoro", "voice": "am_michael"}
EVERY_LAYER = (*REQUIRED, "mouth/g", "mouth/h", "mouth/x", "poses/wave", "brows/raised")


def definition(**fields: object) -> dict[str, Any]:
    document: dict[str, Any] = {
        "name": "Max",
        "kind": "recipe",
        "input": {"recipe": {"style": "flat", "hair": "short"}},
        "voice": dict(VOICE),
        "canvas": {"width": WIDTH, "height": HEIGHT},
        "layer_format": "svg",
        "anchors": {
            "head_pivot": {"x": 32, "y": 40},
            "eyes": {"x": 32, "y": 20},
            "mouth": {"x": 32, "y": 30},
        },
    }
    document.update(fields)
    return document


def svg(width: int, height: int, label: str) -> bytes:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
        f"<desc>{label}</desc></svg>"
    ).encode()


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(width: int, height: int, colour_type: int, chunks: Iterable[bytes]) -> bytes:
    header = struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0)
    return b"".join(
        (
            b"\x89PNG\r\n\x1a\n",
            png_chunk(b"IHDR", header),
            *chunks,
            png_chunk(b"IDAT", zlib.compress(b"\0")),
            png_chunk(b"IEND", b""),
        )
    )


def riff(*chunks: tuple[bytes, bytes]) -> bytes:
    body = b"".join(kind + struct.pack("<I", len(data)) + data for kind, data in chunks)
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body


def webp_extended(width: int, height: int, *, alpha: bool) -> bytes:
    flags = 0x10 if alpha else 0
    size = (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    return riff((b"VP8X", bytes([flags, 0, 0, 0]) + size), (b"ALPH", b"\xff\xff"))


def webp_lossless(width: int, height: int, *, alpha: bool) -> bytes:
    bits = (width - 1) | (height - 1) << 14 | int(alpha) << 28
    return riff((b"VP8L", bytes([0x2F]) + bits.to_bytes(4, "little") + b"\xff" * 5))


def webp_lossy(width: int, height: int) -> bytes:
    frame = bytes(3) + b"\x9d\x01\x2a" + struct.pack("<HH", width, height) + b"\xff" * 4
    return riff((b"VP8 ", frame))


def layer(layer_format: str, width: int, height: int, label: str) -> bytes:
    if layer_format == "png":
        return png(width, height, 6, [png_chunk(b"tEXt", label.encode())])
    if layer_format == "webp":
        return webp_extended(width, height, alpha=True) + label.encode()
    return svg(width, height, label)


def write_character(
    store: Path, character_id: str, document: dict[str, Any], names: Iterable[str]
) -> Path:
    directory = store / character_id
    directory.mkdir(parents=True)
    (directory / "character.yml").write_text(yaml.safe_dump(document), encoding="utf-8")
    layer_format = document["layer_format"]
    canvas = document["canvas"]
    for name in names:
        path = directory / "layers" / f"{name}.{layer_format}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(layer(layer_format, canvas["width"], canvas["height"], name))
    return directory
