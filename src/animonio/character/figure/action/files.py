from __future__ import annotations

from dataclasses import dataclass
from functools import cache, cached_property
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


@dataclass(frozen=True, eq=False)
class Shelf:
    """The files of one sort for each skeleton, by their names.

    Args:
    library: the folder of Animonio, which holds one folder for each skeleton.
    workspace: the folder of a workspace that does so too, or None for Animonio alone.
    """

    library: Path
    workspace: Path | None

    @cached_property
    def shipped(self) -> dict[Kind, dict[str, Path]]:
        return {
            kind: {path.stem: path for path in (self.library / folder).rglob(f"*{SUFFIX}")}
            for kind, folder in FOLDERS.items()
        }

    @cached_property
    def owned(self) -> dict[Kind, dict[str, Path]]:
        """The files of the workspace. One that lies elsewhere than in the folder of a skeleton, or
        whose name Animonio uses already, is an error."""
        found: dict[Kind, dict[str, Path]] = {kind: {} for kind in SKELETONS}
        if self.workspace is None:
            return found
        folders: dict[Path, Kind] = {self.workspace / kind: kind for kind in SKELETONS}
        problems = []
        for path in sorted(self.workspace.rglob(f"*{SUFFIX}")):
            if path.parent not in folders:
                places = " or ".join(str(folder) for folder in folders)
                message = f"lies in no folder of a skeleton: move it into {places}"
                problems.append(file_problem(path, message))
                continue
            kind = folders[path.parent]
            taken = self.shipped[kind].get(path.stem)
            if taken is not None:
                message = f"has the name of {taken}, which comes with Animonio: rename it"
                problems.append(file_problem(path, message))
            found[kind][path.stem] = path
        if problems:
            raise CharacterError(problems)
        return found

    @cached_property
    def files(self) -> dict[Kind, dict[str, Path]]:
        return {kind: self.shipped[kind] | self.owned[kind] for kind in SKELETONS}

    def kinds(self, name: str, noun: str) -> list[Kind]:
        """Returns the skeletons that have a file with the name, at least one."""
        found = [kind for kind in SKELETONS if name in self.files[kind]]
        if not found:
            listed = ", ".join(sorted({known for files in self.files.values() for known in files}))
            message = f"is no {noun}, expected one of: {listed}"
            raise CharacterError([file_problem(Path(name), message)])
        return found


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


def read_action(path: Path, kind: Kind | None) -> Action:
    """Args:
    path: the action file.
    kind: the skeleton that it has to be made for, or None for any.
    """
    action = document(path, Action)
    if kind not in {None, action.skeleton}:
        message = f"is made for a {action.skeleton} character, and this one is {kind}"
        raise CharacterError([FileProblem(path, Problem("skeleton", message))])
    problems = action_problems(action)
    if problems:
        raise CharacterError(located(path, problems))
    return action


@cache
def shelved(shelf: Shelf, name: str, kind: Kind) -> Action:
    return read_action(shelf.files[kind][name], kind)


def load_action(name: str, kind: Kind, shelf: Shelf) -> Action:
    """Args:
    name: the name of an action, or the path of an action file that ends in .yml.
    kind: the skeleton of the character that plays it.
    shelf: the actions that have a name.
    """
    path = Path(name)
    if path.suffix == SUFFIX:
        return read_action(path, kind)
    if name not in shelf.files[kind]:
        listed = ", ".join(sorted(shelf.files[kind]))
        message = f"is no {kind} action, expected one of: {listed}"
        raise CharacterError([file_problem(path, message)])
    return shelved(shelf, name, kind)


def check_action(name: str, shelf: Shelf) -> None:
    """Args:
    name: the name of an action for one skeleton or both, or the path of an action file that ends
        in .yml.
    shelf: the actions that have a name.
    """
    if Path(name).suffix == SUFFIX:
        read_action(Path(name), None)
        return
    for kind in shelf.kinds(name, "action"):
        shelved(shelf, name, kind)
