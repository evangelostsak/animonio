from __future__ import annotations

import functools
from pathlib import Path

FONT = Path(__file__).with_name("static") / "fonts" / "noto-sans-regular.ttf"
FAMILY = "Noto Sans"
TABLE_DIRECTORY = 12
TABLE_RECORD = 16
ENCODING_RECORD = 8
FULL_UNICODE = (3, 10)
GROUPS = 16
GROUP = 12
LINE_BREAKS = frozenset("\n")


def number(font: bytes, offset: int, size: int) -> int:
    return int.from_bytes(font[offset : offset + size])


def ranges(font: bytes) -> tuple[tuple[int, int], ...]:
    tables = number(font, 4, 2)
    (cmap,) = (
        number(font, record + 8, 4)
        for record in range(TABLE_DIRECTORY, TABLE_DIRECTORY + TABLE_RECORD * tables, TABLE_RECORD)
        if font[record : record + 4] == b"cmap"
    )
    encodings = number(font, cmap + 2, 2)
    (subtable,) = (
        number(font, record + 4, 4)
        for record in range(cmap + 4, cmap + 4 + ENCODING_RECORD * encodings, ENCODING_RECORD)
        if (number(font, record, 2), number(font, record + 2, 2)) == FULL_UNICODE
    )
    start = cmap + subtable  # pragma: no mutate
    groups = number(font, start + 12, 4)
    return tuple(
        (number(font, group, 4), number(font, group + 4, 4))
        for group in range(start + GROUPS, start + GROUPS + GROUP * groups, GROUP)
    )


@functools.cache
def covered() -> tuple[tuple[int, int], ...]:
    return ranges(FONT.read_bytes())


def missing(text: str) -> list[str]:
    return sorted(
        {
            character
            for character in text
            if character not in LINE_BREAKS
            and not any(low <= ord(character) <= high for low, high in covered())
        }
    )
