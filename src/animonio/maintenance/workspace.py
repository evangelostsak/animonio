from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

from pydantic import Field

from animonio import textfile
from animonio.character import frozen as frozen_characters
from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.freeze import versions
from animonio.character.load import COMPANIONS, document
from animonio.environment import frozen as frozen_environments
from animonio.spec.load import load
from animonio.spec.models import Strict
from animonio.spec.problems import SpecError
from animonio.stages.compose.acting import rehearse
from animonio.stages.compose.acting.lively.files import (
    ACTIONS,
    MOVEMENTS,
    SITUATIONS,
    Library,
    owned,
)
from animonio.stages.compose.inputs import Stores

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.errors import FileProblem

FORMAT = 1
LAYOUT = "workspace.yml"
CHARACTERS = "characters"
ENVIRONMENTS = "environments"
PROJECTS = "projects"
PROJECT = "project.yml"
OWN = (ACTIONS, MOVEMENTS, SITUATIONS)
FOLDERS = (CHARACTERS, ENVIRONMENTS, PROJECTS, "recordings", "inventories", "videos")
DUMMIES = (
    f"{CHARACTERS}/dummy",
    f"{CHARACTERS}/{COMPANIONS}/dummy",
    f"{ENVIRONMENTS}/forest",
)
EXAMPLES = "examples"


class Layout(Strict):
    format: int = Field(description="Version of the layout of the workspace; this one is 1.")


def copy(source: Path, target: Path) -> None:
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))


def create(source: Path, directory: Path) -> int:
    """Args:
    source: the folder of Animonio itself, which holds the public dummies and examples.
    directory: the workspace to create.

    Returns the number of example projects in it.
    """
    missing = [
        file_problem(source / name, "is missing, so this is not the folder of Animonio")
        for name in (*DUMMIES, *(f"{EXAMPLES}/{name}" for name in OWN))
        if not (source / name).is_dir()
    ]
    if missing:
        raise CharacterError(missing)
    if directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
        message = "holds something already: name a new or an empty folder"
        raise CharacterError([file_problem(directory, message)])
    if directory.resolve().is_relative_to(source.resolve()):
        message = "lies in the folder of Animonio, where git could commit it: name one outside"
        raise CharacterError([file_problem(directory, message)])
    for name in FOLDERS:
        (directory / name).mkdir(parents=True)
    for name in DUMMIES:
        copy(source / name, directory / name)
    for name in OWN:
        copy(source / EXAMPLES / name, directory / name)
    examples = sorted((source / EXAMPLES).glob(f"*/{PROJECT}"))
    for example in examples:
        copy(example.parent, directory / PROJECTS / example.parent.name)
    textfile.write(directory / LAYOUT, f"format: {FORMAT}\n")
    return len(examples)


def refs(store: Path) -> list[str]:
    """Returns every frozen version in a store of characters or of environments."""
    companions = store / COMPANIONS
    return [
        f"{folder.relative_to(store).as_posix()}@v{number}"
        for holder in (store, companions)
        if holder.is_dir()
        for folder in sorted(holder.iterdir())
        if folder.is_dir() and folder != companions
        for number in versions(folder)
    ]


def project_problems(path: Path, stores: Stores) -> list[FileProblem]:
    try:
        return rehearse.unfrozen(load(path), stores)
    except SpecError as error:
        return located(path, error.problems)


def own_files(library: Library) -> tuple[list[Path], list[FileProblem]]:
    """Returns the actions, small movements, and situations in a workspace, or what is wrong with
    them."""
    try:
        every = [
            {(name, kind) for kind, files in shelf.owned.items() for name in files}
            for shelf in (library.actions, library.movements, library.situations)
        ]
        return owned(library, *every), []
    except CharacterError as error:
        return [], error.problems


def check(directory: Path) -> tuple[int, int, int]:
    """Returns the number of frozen versions, of actions, small movements, and situations, and of
    projects in a workspace without a problem."""
    path = directory / LAYOUT
    found = document(path, Layout).format
    if found != FORMAT:
        message = (
            f"format: is {found}, but this version of Animonio reads {FORMAT}: "
            "use the version that made this workspace or a newer one"
        )
        raise CharacterError([file_problem(path, message)])
    stores = Stores(directory / CHARACTERS, directory / ENVIRONMENTS, Library(directory))
    characters, environments = refs(stores.characters), refs(stores.environments)
    own, wrong = own_files(stores.library)
    projects = sorted((directory / PROJECTS).glob(f"*/{PROJECT}"))
    problems = [
        problem
        for found_problems in (
            *(frozen_characters.verify(stores.characters, ref) for ref in characters),
            *(frozen_environments.verify(stores.environments, ref) for ref in environments),
            wrong,
            *(project_problems(project, stores) for project in projects),
        )
        for problem in found_problems
    ]
    if problems:
        raise CharacterError(list(dict.fromkeys(problems)))
    return len(characters) + len(environments), len(own), len(projects)
