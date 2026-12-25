from __future__ import annotations

import re
from typing import TYPE_CHECKING

from pydantic import ValidationError

from animonio.character import layers
from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.figure.files import open_figure
from animonio.character.figure.kinds import is_figure
from animonio.character.freeze import MANIFEST, digest
from animonio.character.load import DEFINITION, Character, definition
from animonio.generation.puppet import files as puppet
from animonio.spec.character import Manifest
from animonio.spec.load import parse
from animonio.spec.models import CHARACTER_REF_PATTERN
from animonio.spec.problems import SpecError, from_validation_error

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.character.figure.files import Figure


def read_manifest(path: Path) -> tuple[Manifest | None, list[FileProblem]]:
    try:
        return Manifest.model_validate(parse(path)), []
    except SpecError as error:
        return None, located(path, error.problems)
    except ValidationError as error:
        return None, located(path, from_validation_error(error))


def altered(directory: Path, files: Mapping[str, str]) -> list[FileProblem]:
    """Args:
    directory: the folder of a frozen version.
    files: the digest of every file that its manifest lists, by its path.

    Returns every file that is missing, changed, or not listed.
    """
    problems: list[FileProblem] = []
    for relative, expected in files.items():
        frozen_file = directory / relative
        if not frozen_file.is_file():
            problems.append(file_problem(frozen_file, "is missing"))
        elif digest(frozen_file.read_bytes()) != expected:
            problems.append(file_problem(frozen_file, f"no longer matches its hash in {MANIFEST}"))
    return problems + [
        file_problem(extra, f"is not listed in {MANIFEST}")
        for extra in sorted(directory.rglob("*"))
        if extra.is_file()
        and extra != directory / MANIFEST
        and extra.relative_to(directory).as_posix() not in files
    ]


def verify(store: Path, ref: str) -> list[FileProblem]:
    if not re.fullmatch(CHARACTER_REF_PATTERN, ref):
        return [file_problem(store, f"{ref!r} is not a frozen version such as max@v2")]
    character_id, number = ref.split("@v")
    directory = store / character_id / f"v{number}"
    if not directory.is_dir():
        return [file_problem(directory, f"is missing, so {ref} is not frozen")]
    path = directory / MANIFEST
    manifest, problems = read_manifest(path)
    if manifest is None:
        return problems
    if (manifest.character, manifest.version) != (character_id, int(number)):
        frozen = f"{manifest.character}@v{manifest.version}"
        problems.append(file_problem(path, f"describes {frozen}, not {ref}"))
    return problems + altered(directory, manifest.files)


def load_version(store: Path, ref: str) -> Character | Figure:
    problems = verify(store, ref)
    if problems:
        raise CharacterError(problems)
    character_id, number = ref.split("@v")
    directory = store / character_id / f"v{number}"
    if is_figure(directory):
        return open_figure(directory, character_id)
    character = definition(directory / DEFINITION)
    found, _ = layers.find(directory, character.layer_format)
    rigged, _ = puppet.find(directory, character.kind)
    return Character(character_id, directory, character, found, rigged)
