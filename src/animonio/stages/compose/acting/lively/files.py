from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError, located
from animonio.character.figure.action.definition import Angles, Shift
from animonio.character.figure.action.files import SUFFIX, load_action, turn_problems
from animonio.character.figure.contract import SHAPES
from animonio.character.load import document
from animonio.spec.problems import Problem, unknown
from animonio.stages.compose.acting.lively.definition import (
    Gait,
    Glances,
    Movements,
    Posture,
    Situation,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from animonio.character.figure.action.definition import Action

SITUATIONS = Path(__file__).with_name("situations")
MOVEMENTS = Path(__file__).with_name("movements")
CALM = "calm"


def names(folder: Path) -> set[str]:
    return {path.stem for path in folder.glob(f"*{SUFFIX}")}


@cache
def movement(name: str) -> Action:
    return load_action(str(MOVEMENTS / f"{name}{SUFFIX}"))


def problems(situation: Situation) -> list[Problem]:
    known = names(MOVEMENTS)
    return [
        *(
            problem
            for where, posture in (("stand", situation.stand), ("walk", situation.walk))
            for problem in turn_problems(where, posture.turns)
        ),
        *(
            problem
            for shape in situation.face
            for problem in unknown(f"face.{shape}", "shape key", shape, SHAPES)
        ),
        *(
            problem
            for kind in situation.movements.kinds
            for problem in unknown(f"movements.kinds.{kind}", "small movement", kind, known)
        ),
    ]


def read(path: Path) -> Situation:
    situation = document(path, Situation)
    wrong = problems(situation)
    if wrong:
        raise CharacterError(located(path, wrong))
    return situation


def summed(ones: Iterable[Mapping[str, float]]) -> dict[str, float]:
    found: dict[str, float] = {}
    for one in ones:
        for name, value in one.items():
            found[name] = found.get(name, 0) + value
    return found


def given(values: Angles | Shift) -> dict[str, float]:
    return {name: value for name, value in values if value is not None}


def posture(ones: Sequence[Posture]) -> Posture:
    bones = {bone: None for one in ones for bone in one.turns}
    return Posture(
        hips=Shift(**summed(given(one.hips) for one in ones)),
        turns={
            bone: Angles(**summed(given(one.turns[bone]) for one in ones if bone in one.turns))
            for bone in bones
        },
    )


def together(ones: Sequence[Situation]) -> Situation:
    """Args:
    ones: situations that hold at the same time.

    Returns the one that they make: postures and kinds of movements add up, the slowest walk, the
    strongest feeling, and the shortest pause win.
    """
    walk = posture([one.walk for one in ones])
    glances = [one.glances for one in ones]
    return Situation(
        stand=posture([one.stand for one in ones]),
        walk=Gait(
            hips=walk.hips,
            turns=walk.turns,
            pace=min(one.walk.pace for one in ones),
            stride=min(one.walk.stride for one in ones),
        ),
        sway=max(one.sway for one in ones),
        tremble=max(one.tremble for one in ones),
        face={
            shape: max(one.face.get(shape, 0) for one in ones) for one in ones for shape in one.face
        },
        startle=max(one.startle for one in ones),
        glances=Glances(
            every=min(one.every for one in glances),
            viewer=sum(one.viewer for one in glances),
            others=sum(one.others for one in glances),
            around=sum(one.around for one in glances),
            ground=sum(one.ground for one in glances),
        ),
        movements=Movements(
            every=min(one.movements.every for one in ones),
            kinds=summed(one.movements.kinds for one in ones),
        ),
    )


@cache
def situation(*holds: str) -> Situation:
    """Args:
    holds: the names of situations of the library that hold together.
    """
    return together([read(SITUATIONS / f"{name}{SUFFIX}") for name in holds])
