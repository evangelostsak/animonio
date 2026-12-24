from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.figure import glb
from animonio.character.figure.contract import (
    BODY,
    BONES,
    FEELINGS,
    HAND_SHAPES,
    MOST_TRIANGLES,
    SHAPES,
)
from animonio.character.figure.definition import Definition, Wardrobe
from animonio.character.load import DEFINITION, document
from animonio.spec.character import ModelSource
from animonio.spec.problems import Problem

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable
    from pathlib import Path

    from animonio.character.errors import FileProblem

FOLDER = "model"
MODEL = f"{FOLDER}/character.glb"
OUTFITS = f"{FOLDER}/outfits.json"
SCRIPT = f"{FOLDER}/build.py"
NO_RELEASE = (
    "does not say which Blender release built it; its script has to set the scene property blender"
)


@dataclass(frozen=True)
class Figure:
    id: str
    directory: Path
    definition: Definition
    wardrobe: Wardrobe

    @property
    def model(self) -> Path:
        return self.directory / MODEL

    @property
    def files(self) -> list[Path]:
        return [self.directory / name for name in (DEFINITION, MODEL, OUTFITS)]


def lacking(what: str, wanted: Iterable[str], found: Collection[str]) -> list[Problem]:
    missing = [name for name in wanted if name not in found]
    return [Problem("", f"lacks the {what} {', '.join(missing)}")] if missing else []


def definition_problems(definition: Definition, shapes: Collection[str]) -> list[Problem]:
    problems = [
        Problem(field, f"lacks {name}")
        for field, wanted, found in (
            ("expressions", FEELINGS, definition.expressions),
            ("hands", HAND_SHAPES, definition.hands),
        )
        for name in wanted
        if name not in found
    ]
    for name, expression in definition.expressions.items():
        for field, value in (("brows", expression.brows), ("mouth", expression.mouth)):
            if value is not None and f"{field}/{value}" not in shapes:
                message = f"the model has no shape key {field}/{value}"
                problems.append(Problem(f"expressions.{name}.{field}", message))
    return problems


def wardrobe_problems(wardrobe: Wardrobe, groups: Collection[str]) -> list[Problem]:
    problems = [] if BODY in wardrobe.always else [Problem("always", f"lacks {BODY}")]
    problems += [
        Problem(f"outfits.{name}.accessories", f"unknown accessory {accessory!r}")
        for name, outfit in wardrobe.outfits.items()
        for accessory in outfit.accessories
        if accessory not in wardrobe.accessories
    ]
    named = {"always": wardrobe.always}
    named |= {f"outfits.{name}.shows": outfit.shows for name, outfit in wardrobe.outfits.items()}
    for name, accessory in wardrobe.accessories.items():
        named[f"accessories.{name}.shows"] = accessory.shows
        named[f"accessories.{name}.hides"] = accessory.hides
    return problems + [
        Problem(field, f"the model has no group {group}")
        for field, listed in named.items()
        for group in listed
        if group not in groups
    ]


def weight_problems(wardrobe: Wardrobe, model: glb.Model) -> list[Problem]:
    counts = {
        name: sum(model.triangles[group] for group in wardrobe.worn(name))
        for name in wardrobe.outfits
    }
    return [
        Problem(
            f"outfits.{name}", f"shows {count:,} triangles, but at most {MOST_TRIANGLES:,} may show"
        )
        for name, count in counts.items()
        if count > MOST_TRIANGLES
    ]


def model_problems(model: glb.Model) -> list[Problem]:
    return [
        *lacking("bones", BONES, model.bones),
        *lacking("shape keys", SHAPES, model.shapes),
        *(Problem("", problem) for problem in model.problems),
        *([] if model.blender else [Problem("", NO_RELEASE)]),
    ]


def parsed[Found](path: Path, reader: Callable[[bytes], Found]) -> Found:
    try:
        return reader(path.read_bytes())
    except OSError as error:
        raise CharacterError([file_problem(path, f"cannot be read: {error.strerror}")]) from None
    except glb.GlbError as error:
        raise CharacterError([file_problem(path, str(error))]) from None


def read_model(path: Path) -> glb.Model:
    return parsed(path, glb.read)


def read_surface(figure: Figure, outfit: str) -> dict[str, glb.Array]:
    return parsed(figure.model, partial(glb.surface, groups=figure.wardrobe.worn(outfit)))


def open_figure(directory: Path, character_id: str) -> Figure:
    """Args:
    directory: the folder of the character or of one of its frozen versions.
    character_id: the id of the character.

    Returns the character without a check of its model.
    """
    definition = document(directory / DEFINITION, Definition)
    return Figure(character_id, directory, definition, document(directory / OUTFITS, Wardrobe))


def load_figure(directory: Path, character_id: str) -> Figure:
    figure = open_figure(directory, character_id)
    model = read_model(figure.model)
    problems: list[FileProblem] = []
    if not (directory / SCRIPT).is_file():
        problems.append(file_problem(directory / SCRIPT, "is missing"))
    problems += located(
        directory / DEFINITION, definition_problems(figure.definition, model.shapes)
    )
    problems += located(figure.model, model_problems(model))
    wardrobe = figure.wardrobe
    misfits = wardrobe_problems(wardrobe, model.triangles) or weight_problems(wardrobe, model)
    problems += located(directory / OUTFITS, misfits)
    if problems:
        raise CharacterError(problems)
    return figure


def source(figure: Figure) -> ModelSource:
    scripts = sorted((figure.directory / FOLDER).glob("*.py"))
    return ModelSource(
        blender=str(read_model(figure.model).blender),
        scripts={path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in scripts},
    )
