from __future__ import annotations

import re
from typing import TYPE_CHECKING

from animonio.character.errors import file_problem
from animonio.spec.models import ID_PATTERN

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.errors import FileProblem

LAYERS = "layers"
REQUIRED = (
    "body",
    "head",
    "eyes-open",
    "eyes-closed",
    "mouth/a",
    "mouth/b",
    "mouth/c",
    "mouth/d",
    "mouth/e",
    "mouth/f",
)
EXTENDED_MOUTHS = ("mouth/g", "mouth/h", "mouth/x")
NAMED = re.compile(rf"^(poses|brows)/{ID_PATTERN.removeprefix('^')}")
UNKNOWN = "is not a layer of the character contract"


def is_layer(name: str) -> bool:
    return name in REQUIRED or name in EXTENDED_MOUTHS or NAMED.match(name) is not None


def find(directory: Path, layer_format: str) -> tuple[dict[str, Path], list[FileProblem]]:
    root = directory / LAYERS
    files = sorted(path for path in root.rglob("*") if path.is_file())
    found: dict[str, Path] = {}
    problems: list[FileProblem] = []
    for path in files:
        relative = path.relative_to(root)
        name = relative.with_suffix("").as_posix()
        if not is_layer(name):
            problems.append(file_problem(path, UNKNOWN))
        elif relative.suffix != f".{layer_format}":
            problems.append(file_problem(path, f"is not a .{layer_format} file like every layer"))
        else:
            found[name] = path
    missing = [
        file_problem(root / f"{name}.{layer_format}", "is missing")
        for name in REQUIRED
        if name not in found
    ]
    return found, missing + problems
