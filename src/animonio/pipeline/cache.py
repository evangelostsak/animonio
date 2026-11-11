from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

from pydantic import BaseModel, ValidationError

from animonio import textfile

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

STAMPS = "stages"
# Exception: HyperFrames writes its own state into the composition it renders or snapshots, so
# that folder is left out of every digest or each render would make the composition look changed.
RENDERER_STATE = ".hyperframes"


class Stamp(BaseModel):
    key: str
    outputs: dict[str, str | None]
    summary: list[str]
    warnings: list[str]
    failures: list[str]


def digest(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def tree(directory: Path) -> dict[str, str]:
    return {
        found.relative_to(directory).as_posix(): hashlib.sha256(found.read_bytes()).hexdigest()
        for found in sorted(directory.rglob("*"))
        if found.is_file() and found.relative_to(directory).parts[0] != RENDERER_STATE
    }


def contents(work: Path, outputs: Sequence[Path]) -> dict[str, str | None]:
    found: dict[str, str | None] = {}
    for output in outputs:
        name = output.relative_to(work).as_posix()
        if output.is_dir():
            found.update({f"{name}/{inner}": value for inner, value in tree(output).items()})
        else:
            found[name] = digest(output)
    return found


def key(material: object) -> str:
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


def stamp_path(work: Path, stage: str) -> Path:
    return work / STAMPS / f"{stage}.json"


def read_stamp(path: Path) -> Stamp | None:
    if not path.is_file():
        return None
    try:
        return Stamp.model_validate_json(textfile.read(path))
    except ValidationError:
        return None


def write_stamp(path: Path, stamp: Stamp) -> None:
    path.parent.mkdir(exist_ok=True)
    textfile.write(path, stamp.model_dump_json(indent=2) + "\n")


def fresh(stamp: Stamp | None, wanted: str, work: Path, outputs: Sequence[Path]) -> bool:
    return stamp is not None and stamp.key == wanted and stamp.outputs == contents(work, outputs)
