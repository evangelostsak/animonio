from __future__ import annotations

from dataclasses import dataclass
from functools import cache, cached_property, partial
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError, located
from animonio.character.figure.action.definition import Angles, Shift
from animonio.character.figure.action.files import LIBRARY, Shelf, shelved, turn_problems
from animonio.character.figure.action.motion import flat, touches
from animonio.character.figure.contract import SKELETONS
from animonio.character.load import document
from animonio.spec.problems import Problem, unknown
from animonio.stages.compose.acting.lively.definition import (
    Following,
    Gait,
    Glances,
    Movements,
    Posture,
    Situation,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from animonio.character.errors import FileProblem
    from animonio.character.figure.action.definition import Action, Pose
    from animonio.character.figure.contract import Kind

    type Named = set[tuple[str, Kind]]

ACTIONS = "actions"
MOVEMENTS = "movements"
SITUATIONS = "situations"
CALM = "calm"


@dataclass(frozen=True, eq=False)
class Library:
    """The actions, small movements, and situations that have a name. Each file is read once, so
    everything that shares a library works with the same content.

    Args:
    workspace: the workspace whose own files stand next to those of Animonio, or None for Animonio
        alone.
    """

    workspace: Path | None

    def shelf(self, library: Path, name: str) -> Shelf:
        return Shelf(library, None if self.workspace is None else self.workspace / name)

    @cached_property
    def actions(self) -> Shelf:
        return self.shelf(LIBRARY, ACTIONS)

    @cached_property
    def movements(self) -> Shelf:
        return self.shelf(Path(__file__).with_name(MOVEMENTS), MOVEMENTS)

    @cached_property
    def situations(self) -> Shelf:
        return self.shelf(Path(__file__).with_name(SITUATIONS), SITUATIONS)


def values(pose: Pose) -> dict[str, float | str]:
    """Returns everything that a pose sets, by its path in the pose."""
    return (
        {f"hips.{way}": value for way, value in pose.hips or () if value is not None}
        | {f"hands.{side}": shape for side, shape in pose.hands.items()}
        | {
            f"turns.{bone}.{axis}": value
            for bone, angles in pose.turns.items()
            for axis, value in angles
            if value is not None
        }
        | {f"face.{shape}": weight for shape, weight in pose.face.items()}
    )


def movement_problems(made: Action) -> list[Problem]:
    """Returns what keeps an action from playing in the middle of standing, as a small movement
    does."""
    wrong = [
        Problem(field, f"must be {off}, as a small movement plays once and on the spot")
        for field, off in (
            ("over", "false"),
            ("loop", "false"),
            ("stays", "false"),
            ("mirrored", "false"),
            ("speed", "0"),
        )
        if getattr(made, field)
    ]
    resting = touches(made)
    wrong += [
        Problem("contacts", f"{foot} must rest on the ground at the start and at the end")
        for foot in SKELETONS[made.skeleton].feet
        if not all(flat(resting.get(foot, ()), time) for time in (0, made.length))
    ]
    first: dict[str, float | str] = {}
    last: dict[str, float | str] = {}
    for pose in made.poses:
        first = values(pose) | first
        last |= values(pose)
    return wrong + [
        Problem("poses", f"{name} begins at {value} and ends at {last[name]}, which must be equal")
        for name, value in first.items()
        if value != last[name]
    ]


@cache
def movement(name: str, kind: Kind, library: Library) -> Action:
    made = shelved(library.movements, name, kind)
    wrong = movement_problems(made)
    if wrong:
        raise CharacterError(located(library.movements.files[kind][name], wrong))
    return made


def problems(situation: Situation, kind: Kind, library: Library) -> list[Problem]:
    known, skeleton = library.movements.files[kind], SKELETONS[kind]
    return [
        *(
            problem
            for where, posture in (("stand", situation.stand), ("walk", situation.walk))
            for problem in turn_problems(where, posture.turns, skeleton)
        ),
        *(
            problem
            for shape in situation.face
            for problem in unknown(f"face.{shape}", "shape key", shape, skeleton.shapes)
        ),
        *(
            problem
            for name in situation.movements.kinds
            for problem in unknown(f"movements.kinds.{name}", "small movement", name, known)
        ),
    ]


def read(path: Path, kind: Kind, library: Library) -> Situation:
    situation = document(path, Situation)
    wrong = problems(situation, kind, library)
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
    strongest feeling, the shortest pause, the calmest tail, and the nearest follower win.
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
        wag=min(one.wag for one in ones),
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
        following=Following(
            distance=min(one.following.distance for one in ones),
            glances=max(one.following.glances for one in ones),
        ),
    )


@cache
def situation(library: Library, kind: Kind, *holds: str) -> Situation:
    """Args:
    library: the situations that have a name.
    kind: the skeleton of the character that is in them.
    holds: the names of situations that hold together.
    """
    files = library.situations.files[kind]
    return together([read(files[name], kind, library) for name in holds])


def check_situation(name: str, library: Library) -> None:
    """Args:
    name: the name of a situation for one skeleton or both, which is checked with its small
        movements.
    library: the situations that have a name.
    """
    for kind in library.situations.kinds(name, "situation"):
        for small in situation(library, kind, name).movements.kinds:
            movement(small, kind, library)


def owned(library: Library, actions: Named, movements: Named, situations: Named) -> list[Path]:
    """Args:
    library: everything that has a name.
    actions, movements, situations: names, each with a skeleton. Those that the workspace has no
        file for are left out, and the small movements of its situations are added.

    Returns the files of the workspace with these names, checked. Every problem of all of them, and
    every name that the workspace shares with Animonio, is reported at once.
    """
    found: list[Path] = []
    problems: list[FileProblem] = []

    def check[Made](
        shelf: Shelf, names: Named, load: Callable[[str, Kind], Made]
    ) -> list[tuple[Kind, Made]]:
        made = []
        try:
            files = shelf.owned
        except CharacterError as error:
            problems.extend(error.problems)
            return []
        for name, kind in sorted(names):
            if name in files[kind]:
                found.append(files[kind][name])
                try:
                    made.append((kind, load(name, kind)))
                except CharacterError as error:
                    problems.extend(error.problems)
        return made

    check(library.actions, actions, partial(shelved, library.actions))
    held = check(library.situations, situations, lambda name, kind: situation(library, kind, name))
    small = {(name, kind) for kind, one in held for name in one.movements.kinds}
    check(library.movements, movements | small, lambda name, kind: movement(name, kind, library))
    if problems:
        raise CharacterError(list(dict.fromkeys(problems)))
    return found
