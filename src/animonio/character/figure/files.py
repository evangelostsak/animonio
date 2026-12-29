from __future__ import annotations

import hashlib
import wave
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.figure import glb
from animonio.character.figure.contract import (
    BODY,
    FEELINGS,
    MOST_TRIANGLES,
    SKELETONS,
    TWO_LEGGED,
)
from animonio.character.figure.definition import Definition, Wardrobe
from animonio.character.load import DEFINITION, document
from animonio.environment import model as thing
from animonio.spec.character import ModelSource
from animonio.spec.problems import Problem, unknown

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.character.figure.contract import Skeleton

FOLDER = "model"
MODEL = f"{FOLDER}/character.glb"
OUTFITS = f"{FOLDER}/outfits.json"
PROPS = f"{FOLDER}/props"
SCRIPT = f"{FOLDER}/build.py"
SOUNDS = "sounds/"
WAVE = ".wav"
SAMPLE = 2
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
    def skeleton(self) -> Skeleton:
        return SKELETONS[self.definition.skeleton]

    @property
    def props(self) -> dict[str, Path]:
        """The model of everything that it can hold, by its name."""
        return {name: self.directory / PROPS / f"{name}.glb" for name in self.definition.props}

    @property
    def files(self) -> list[Path]:
        sounds = sorted({sound.file for sound in self.definition.sounds.values()})
        named = (DEFINITION, MODEL, OUTFITS, *sounds)
        return [self.directory / name for name in named] + sorted(self.props.values())


def lacking(what: str, wanted: Iterable[str], found: Collection[str]) -> list[Problem]:
    missing = [name for name in wanted if name not in found]
    return [Problem("", f"lacks the {what} {', '.join(missing)}")] if missing else []


def definition_problems(definition: Definition, shapes: Collection[str]) -> list[Problem]:
    skeleton = SKELETONS[definition.skeleton]
    problems = [
        Problem(field, f"lacks {name}")
        for field, wanted, found in (
            ("expressions", FEELINGS, definition.expressions),
            ("hands", skeleton.hand_shapes, definition.hands),
            ("sounds", skeleton.calls if definition.sounds else (), definition.sounds),
        )
        for name in wanted
        if name not in found
    ]
    if skeleton.hand_shapes:
        for name, prop in definition.props.items():
            problems += unknown(f"props.{name}.hand", "hand shape", prop.hand, definition.hands)
    else:
        problems += [
            Problem(field, f"is only for a {TWO_LEGGED} character")
            for field, given in (("hands", definition.hands), ("props", definition.props))
            if given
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
    problems += [
        Problem(f"outfits.{name}.covers", f"wears does not list {group}")
        for name, outfit in wardrobe.outfits.items()
        for group in outfit.covers
        if group not in wardrobe.wears
    ]
    named = {"always": wardrobe.always, "wears": wardrobe.wears}
    named |= {f"outfits.{name}.shows": outfit.shows for name, outfit in wardrobe.outfits.items()}
    for name, accessory in wardrobe.accessories.items():
        named[f"accessories.{name}.shows"] = accessory.shows
        named[f"accessories.{name}.hides"] = accessory.hides
    problems += [
        Problem(field, f"the model has no group {group}")
        for field, listed in named.items()
        for group in listed
        if group not in groups
    ]
    shown = {group for name in wardrobe.outfits for group in wardrobe.worn(name, [])}
    shown |= {group for accessory in wardrobe.accessories.values() for group in accessory.shows}
    return problems + [
        Problem("", f"no outfit and no accessory shows the group {group}")
        for group in groups
        if group not in shown
    ]


def weight_problems(wardrobe: Wardrobe, model: glb.Model) -> list[Problem]:
    counts = {
        name: sum(model.triangles[group] for group in wardrobe.worn(name, None))
        for name in wardrobe.outfits
    }
    return [
        Problem(
            f"outfits.{name}", f"shows {count:,} triangles, but at most {MOST_TRIANGLES:,} may show"
        )
        for name, count in counts.items()
        if count > MOST_TRIANGLES
    ]


def sound_problem(path: Path) -> str | None:
    try:
        with wave.open(str(path)) as opened:
            if opened.getsampwidth() != SAMPLE:
                return "must have 16 bits per sample"
            return None if opened.getnframes() else "is empty"
    except OSError as error:
        return f"cannot be read: {error.strerror}"
    except (EOFError, wave.Error):
        return "is not a WAV file with uncompressed samples"


def sound_problems(directory: Path, definition: Definition) -> list[FileProblem]:
    problems: list[FileProblem] = []
    for name, sound in definition.sounds.items():
        path = directory / sound.file
        if not (sound.file.startswith(SOUNDS) and path.suffix == WAVE):
            wrong = Problem(f"sounds.{name}.file", f"must be a {WAVE} file below {SOUNDS}")
            problems += located(directory / DEFINITION, [wrong])
        elif (message := sound_problem(path)) is not None:
            problems.append(file_problem(path, message))
    return problems


def model_problems(model: glb.Model, skeleton: Skeleton) -> list[Problem]:
    return [
        *lacking("bones", skeleton.bones, model.bones),
        *lacking("shape keys", skeleton.shapes, model.shapes),
        *lacking("empties", skeleton.empties, model.empties),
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


def read_surface(figure: Figure, groups: frozenset[str]) -> dict[str, glb.Array]:
    return parsed(figure.model, partial(glb.surface, groups=groups))


def thing_problems(path: Path) -> list[FileProblem]:
    """Returns what is wrong with the model of something without bones, such as a tree or a prop."""
    try:
        found = parsed(path, thing.read)
    except CharacterError as error:
        return error.problems
    missing = [] if found.blender else [NO_RELEASE]
    return [file_problem(path, problem) for problem in (*found.problems, *missing)]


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
    problems += sound_problems(directory, figure.definition)
    problems += located(figure.model, model_problems(model, figure.skeleton))
    wardrobe = figure.wardrobe
    misfits = wardrobe_problems(wardrobe, model.triangles) or weight_problems(wardrobe, model)
    problems += located(directory / OUTFITS, misfits)
    problems += [problem for path in figure.props.values() for problem in thing_problems(path)]
    if problems:
        raise CharacterError(problems)
    return figure


def source(figure: Figure) -> ModelSource:
    scripts = sorted((figure.directory / FOLDER).glob("*.py"))
    return ModelSource(
        blender=str(read_model(figure.model).blender),
        scripts={path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in scripts},
    )
