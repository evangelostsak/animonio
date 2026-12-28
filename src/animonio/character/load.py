from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import ValidationError

from animonio.character import images, layers
from animonio.character.errors import CharacterError, file_problem, located
from animonio.generation.puppet import files as puppet
from animonio.spec.character import Definition
from animonio.spec.load import parse
from animonio.spec.models import CHARACTER_ID_PATTERN
from animonio.spec.problems import Problem, SpecError, from_validation_error

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic import BaseModel

DEFINITION = "character.yml"
COMPANIONS = "companions"
NOT_AN_ID = (
    "is not a character id: lowercase letters and digits joined by single hyphens, after "
    f"{COMPANIONS}/ for a companion"
)
HOLDS_COMPANIONS = "holds the companions, so no character can have this id"


@dataclass(frozen=True)
class Character:
    id: str
    directory: Path
    definition: Definition
    layers: dict[str, Path]
    puppet: dict[str, Path]

    @property
    def files(self) -> list[Path]:
        return [self.directory / DEFINITION, *self.layers.values(), *self.puppet.values()]


def document[M: BaseModel](path: Path, model: type[M]) -> M:
    try:
        return model.model_validate(parse(path))
    except SpecError as error:
        raise CharacterError(located(path, error.problems)) from None
    except ValidationError as error:
        raise CharacterError(located(path, from_validation_error(error))) from None


def definition(path: Path) -> Definition:
    return document(path, Definition)


def anchor_problems(character: Definition) -> list[Problem]:
    canvas = character.canvas
    return [
        Problem(
            f"anchors.{name}",
            f"({point.x:g}, {point.y:g}) lies outside the {canvas.width}x{canvas.height} canvas",
        )
        for name, point in character.anchors
        if point.x > canvas.width or point.y > canvas.height
    ]


def image_problems(path: Path, character: Definition) -> list[str]:
    try:
        image = images.read(path, character.layer_format)
    except OSError as error:
        return [f"cannot be read: {error.strerror}"]
    except images.ImageError as error:
        return [str(error)]
    canvas = character.canvas
    problems = []
    if (image.width, image.height) != (canvas.width, canvas.height):
        problems.append(
            f"is {image.width}x{image.height} pixels, but the canvas is "
            f"{canvas.width}x{canvas.height}"
        )
    if not image.alpha:
        problems.append(images.NO_ALPHA)
    return problems


def folder(store: Path, character_id: str) -> Path:
    directory = store / character_id
    if not re.fullmatch(CHARACTER_ID_PATTERN, character_id):
        raise CharacterError([file_problem(directory, NOT_AN_ID)])
    if character_id == COMPANIONS:
        raise CharacterError([file_problem(directory, HOLDS_COMPANIONS)])
    return directory


def load(store: Path, character_id: str) -> Character:
    directory = folder(store, character_id)
    path = directory / DEFINITION
    character = definition(path)
    found, problems = layers.find(directory, character.layer_format)
    rigged, misplaced = puppet.find(directory, character.kind)
    problems = located(path, anchor_problems(character)) + problems + misplaced
    problems += [
        file_problem(layer, problem)
        for layer in found.values()
        for problem in image_problems(layer, character)
    ]
    problems += puppet.problems(rigged)
    if problems:
        raise CharacterError(problems)
    return Character(character_id, directory, character, found, rigged)
