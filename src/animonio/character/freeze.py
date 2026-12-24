from __future__ import annotations

import hashlib
import re
from typing import TYPE_CHECKING

import yaml

from animonio import __version__, textfile
from animonio.character.figure.files import Figure, source
from animonio.spec.character import Manifest, Provenance

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.load import Character

MANIFEST = "manifest.yml"
VERSION = re.compile(r"^v([1-9][0-9]*)$")
READ_ONLY = 0o444


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def versions(directory: Path) -> list[int]:
    return sorted(
        int(match[1])
        for path in directory.iterdir()
        if path.is_dir() and (match := VERSION.match(path.name))
    )


def copy(source: Path, destination: Path) -> str:
    data = source.read_bytes()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    destination.chmod(READ_ONLY)
    return digest(data)


def freeze(character: Character | Figure) -> Path:
    number = max(versions(character.directory), default=0) + 1
    target = character.directory / f"v{number}"
    target.mkdir()
    files = {
        path.relative_to(character.directory).as_posix(): copy(
            path, target / path.relative_to(character.directory)
        )
        for path in character.files
    }
    if isinstance(character, Figure):
        provenance, model = Provenance(), source(character)
    else:
        provenance, model = character.definition.provenance, None
    manifest = Manifest(
        character=character.id,
        version=number,
        animonio=__version__,
        input=character.definition.input,
        provenance=provenance,
        model=model,
        files=files,
    )
    path = target / MANIFEST
    text = yaml.safe_dump(manifest.model_dump(), sort_keys=False)  # pragma: no mutate
    textfile.write(path, text)
    path.chmod(READ_ONLY)
    return target
