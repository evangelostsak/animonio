from __future__ import annotations

import re
from typing import TYPE_CHECKING

import yaml

from animonio import __version__, textfile
from animonio.character.errors import CharacterError, file_problem
from animonio.character.figure.files import parsed
from animonio.character.freeze import MANIFEST, READ_ONLY, copy, digest, versions
from animonio.character.frozen import altered
from animonio.character.load import document
from animonio.environment import model
from animonio.environment.definition import Making, Manifest
from animonio.environment.load import MODELS, open_world
from animonio.spec.character import ModelSource
from animonio.spec.models import ENVIRONMENT_REF_PATTERN

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.environment.load import World


def sources(world: World) -> dict[str, ModelSource]:
    """Returns what built each model."""
    scripts = {
        path.name: digest(path.read_bytes())
        for path in sorted((world.directory / MODELS).glob("*.py"))
    }
    return {
        name: ModelSource(blender=str(parsed(path, model.read).blender), scripts=scripts)
        for name, path in world.models.items()
    }


def freeze(world: World) -> Path:
    number = max(versions(world.directory), default=0) + 1
    target = world.directory / f"v{number}"
    target.mkdir()

    def named(path: Path) -> str:
        return path.relative_to(world.directory).as_posix()

    manifest = Manifest(
        environment=world.id,
        version=number,
        animonio=__version__,
        models=sources(world),
        made={named(path): document(path, Making) for path in world.records},
        files={named(path): copy(path, target / named(path)) for path in world.files},
    )
    path = target / MANIFEST
    text = yaml.safe_dump(manifest.model_dump(), sort_keys=False)  # pragma: no mutate
    textfile.write(path, text)
    path.chmod(READ_ONLY)
    return target


def folder(store: Path, ref: str) -> Path:
    environment_id, number = ref.split("@v")
    return store / environment_id / f"v{number}"


def verify(store: Path, ref: str) -> list[FileProblem]:
    if not re.fullmatch(ENVIRONMENT_REF_PATTERN, ref):
        return [file_problem(store, f"{ref!r} is not a frozen version such as forest@v2")]
    directory = folder(store, ref)
    if not directory.is_dir():
        return [file_problem(directory, f"is missing, so {ref} is not frozen")]
    path = directory / MANIFEST
    try:
        manifest = document(path, Manifest)
    except CharacterError as error:
        return error.problems
    problems = []
    frozen = f"{manifest.environment}@v{manifest.version}"
    if frozen != ref:
        problems.append(file_problem(path, f"describes {frozen}, not {ref}"))
    return problems + altered(directory, manifest.files)


def load_version(store: Path, ref: str) -> World:
    problems = verify(store, ref)
    if problems:
        raise CharacterError(problems)
    environment_id, _ = ref.split("@v")
    return open_world(folder(store, ref), environment_id)
