from __future__ import annotations

from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError, FileProblem, file_problem, located
from animonio.character.figure.action.definition import Action
from animonio.character.figure.action.motion import touches
from animonio.character.figure.action.rig import HIPS
from animonio.character.figure.contract import FOLDERS, SKELETONS
from animonio.character.load import document
from animonio.spec.problems import Problem, unknown

if TYPE_CHECKING:
    from collections.abc import Mapping

    from animonio.character.figure.action.definition import Angles, Pose
    from animonio.character.figure.contract import Kind, Skeleton

LIBRARY = Path(__file__).parent / "library"
SUFFIX = ".yml"


@cache
def shelf(kind: Kind) -> dict[str, Path]:
    """Returns the file of every action of the library for a skeleton, by the name of the action."""
    return {path.stem: path for path in sorted((LIBRARY / FOLDERS[kind]).rglob(f"*{SUFFIX}"))}


def library(kind: Kind) -> list[str]:
    return sorted(shelf(kind))


def pose_problems(where: str, pose: Pose, skeleton: Skeleton) -> list[Problem]:
    known = skeleton.hand_shapes
    return [
        *(
            problem
            for side, shape in pose.hands.items()
            for problem in unknown(f"{where}.hands.{side}", "hand shape", shape, known)
        ),
        *turn_problems(where, pose.turns, skeleton),
        *(
            problem
            for shape in pose.face
            for problem in unknown(f"{where}.face.{shape}", "shape key", shape, skeleton.shapes)
        ),
    ]


def turn_problems(where: str, turns: Mapping[str, Angles], skeleton: Skeleton) -> list[Problem]:
    problems = []
    for name, angles in turns.items():
        if name not in skeleton.bones:
            problems.append(Problem(f"{where}.turns.{name}", "unknown bone"))
            continue
        for axis, degrees in angles:
            low, high = getattr(skeleton.bones[name], axis)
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
    known = (*SKELETONS[action.skeleton].feet, HIPS)
    for index, contact in enumerate(action.contacts):
        problems += unknown(f"contacts[{index}].bone", "foot", contact.bone, known)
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


def over_problems(action: Action) -> list[Problem]:
    """Returns what an action that plays on top of others does besides turning tail and ears."""
    free = SKELETONS[action.skeleton].free
    if not action.over:
        return []
    problems = [Problem("contacts", "must be empty with over")] if action.contacts else []
    if action.speed:
        problems.append(Problem("speed", "must be 0 with over"))
    for index, pose in enumerate(action.poses):
        if pose.hips is not None:
            problems.append(Problem(f"poses[{index}].hips", "must be left out with over"))
        problems += [
            Problem(f"poses[{index}].turns.{bone}", "does not move on top of other actions")
            for bone in pose.turns
            if bone not in free
        ]
    return problems


def action_problems(action: Action) -> list[Problem]:
    skeleton = SKELETONS[action.skeleton]
    return [
        *contact_problems(action),
        *time_problems(action),
        *over_problems(action),
        *(
            problem
            for index, pose in enumerate(action.poses)
            for problem in pose_problems(f"poses[{index}]", pose, skeleton)
        ),
    ]


def read_action(path: Path) -> Action:
    action = document(path, Action)
    problems = action_problems(action)
    if problems:
        raise CharacterError(located(path, problems))
    return action


def load_action(name: str, kind: Kind) -> Action:
    """Args:
    name: the name of an action of the library, or the path of an action file that ends in .yml.
    kind: the skeleton of the character that plays it.
    """
    path = Path(name)
    if path.suffix != SUFFIX:
        if name not in shelf(kind):
            listed = ", ".join(library(kind))
            message = f"is no {kind} action of the library, expected one of: {listed}"
            raise CharacterError([file_problem(path, message)])
        return read_action(shelf(kind)[name])
    action = read_action(path)
    if action.skeleton != kind:
        message = f"is made for a {action.skeleton} character, and this one is {kind}"
        raise CharacterError([FileProblem(path, Problem("skeleton", message))])
    return action


def check_action(name: str) -> None:
    """Args:
    name: the name of an action of the library for one skeleton or both, or the path of an action
        file that ends in .yml.
    """
    if Path(name).suffix == SUFFIX:
        read_action(Path(name))
        return
    kinds = [kind for kind in SKELETONS if name in shelf(kind)]
    if not kinds:
        listed = ", ".join(sorted({known for kind in SKELETONS for known in shelf(kind)}))
        message = f"is no action of the library, expected one of: {listed}"
        raise CharacterError([file_problem(Path(name), message)])
    for kind in kinds:
        load_action(name, kind)


@cache
def gaits(kind: Kind) -> frozenset[str]:
    """Returns the actions of the library that take a character somewhere."""
    return frozenset(name for name in library(kind) if load_action(name, kind).speed > 0)
