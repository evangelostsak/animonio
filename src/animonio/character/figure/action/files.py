from __future__ import annotations

from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.figure.action.definition import Action
from animonio.character.figure.action.motion import touches
from animonio.character.figure.action.rig import HIPS
from animonio.character.figure.contract import BONES, HAND_SHAPES
from animonio.character.load import document
from animonio.spec.problems import Problem

if TYPE_CHECKING:
    from collections.abc import Mapping

    from animonio.character.figure.action.definition import Angles, Pose

LIBRARY = Path(__file__).parent / "library"
SUFFIX = ".yml"


def library() -> list[str]:
    return sorted(path.stem for path in LIBRARY.glob(f"*{SUFFIX}"))


def pose_problems(where: str, pose: Pose) -> list[Problem]:
    known = ", ".join(HAND_SHAPES)
    problems = [
        Problem(f"{where}.hands.{side}", f"unknown hand shape {shape!r}, expected one of: {known}")
        for side, shape in pose.hands.items()
        if shape not in HAND_SHAPES
    ]
    return problems + turn_problems(where, pose.turns)


def turn_problems(where: str, turns: Mapping[str, Angles]) -> list[Problem]:
    problems = []
    for name, angles in turns.items():
        if name not in BONES:
            problems.append(Problem(f"{where}.turns.{name}", "unknown bone"))
            continue
        for axis, degrees in angles:
            low, high = getattr(BONES[name], axis)
            if degrees is not None and not low <= degrees <= high:
                message = f"{degrees:g} is beyond the limits {low:g} to {high:g}"
                problems.append(Problem(f"{where}.turns.{name}.{axis}", message))
    return problems


def time_problems(action: Action) -> list[Problem]:
    times = [pose.at for pose in action.poses]
    problems = [
        Problem(f"poses[{index}].at", "must be later than the pose before")
        for index, (before, at) in enumerate(pairwise(times), start=1)
        if at <= before
    ]
    for index, at in enumerate(times):
        if at > action.seconds or (action.loop and at == action.seconds):
            message = "must lie before the end, where the loop starts again"
            if not action.loop:
                message = "lies after the end of the action"
            problems.append(Problem(f"poses[{index}].at", message))
    return problems


def contact_problems(action: Action) -> list[Problem]:
    problems = []
    for index, contact in enumerate(action.contacts):
        times = (contact.starts, contact.flat, contact.rises, contact.ends)
        if list(times) != sorted(times):
            message = "must not go back in time from starts over flat and rises to ends"
            problems.append(Problem(f"contacts[{index}]", message))
        elif not action.loop and contact.ends > action.seconds:
            problems.append(Problem(f"contacts[{index}].ends", "lies after the end of the action"))
        if contact.bone == HIPS and (contact.left, contact.ahead) != (0, 0):
            message = "the poses move the hips, so left and ahead are only for a foot"
            problems.append(Problem(f"contacts[{index}]", message))
    if not problems:
        for bone, found in touches(action).items():
            if any(after.starts < before.ends for before, after in pairwise(found)):
                message = f"{bone} touches the ground again before it has left it"
                problems.append(Problem("contacts", message))
    return problems


def action_problems(action: Action) -> list[Problem]:
    return [
        *contact_problems(action),
        *time_problems(action),
        *(
            problem
            for index, pose in enumerate(action.poses)
            for problem in pose_problems(f"poses[{index}]", pose)
        ),
    ]


def load_action(name: str) -> Action:
    """Args:
    name: the name of an action of the library, or the path of an action file that ends in .yml.
    """
    path = Path(name)
    if path.suffix != SUFFIX:
        if name not in library():
            message = f"is no action of the library, expected one of: {', '.join(library())}"
            raise CharacterError([file_problem(path, message)])
        path = LIBRARY / f"{name}{SUFFIX}"
    action = document(path, Action)
    problems = action_problems(action)
    if problems:
        raise CharacterError(located(path, problems))
    return action


@cache
def gaits() -> frozenset[str]:
    """Returns the actions of the library that take a character somewhere."""
    return frozenset(name for name in library() if load_action(name).speed > 0)
