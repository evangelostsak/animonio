from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

ENCODING = "utf-8"


def read(path: Path) -> str:
    return path.read_text(encoding=ENCODING)  # pragma: no mutate


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding=ENCODING)  # pragma: no mutate


def append(path: Path, text: str) -> None:
    with path.open("a", encoding=ENCODING) as handle:  # pragma: no mutate
        handle.write(text)
