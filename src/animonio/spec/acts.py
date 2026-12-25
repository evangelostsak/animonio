from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.spec.models import CharacterElement
from animonio.spec.problems import Problem, unknown

if TYPE_CHECKING:
    from collections.abc import Collection

    from animonio.spec.models import Act, Element, Face, Look, Scene

VIEWER = "viewer"
AHEAD = "ahead"
FACES = (VIEWER, "left", "half-left", "half-right", "right", "away")
LOOKS = (AHEAD, VIEWER)


def name_of(element: Element) -> str | None:
    if element.id is None and isinstance(element, CharacterElement):
        return element.character
    return element.id


def named(scene: Scene) -> dict[str, list[int]]:
    """Returns the numbers of the elements that each name stands for."""
    found: dict[str, list[int]] = {}
    for index, element in enumerate(scene.elements):
        name = name_of(element)
        if name is not None:
            found.setdefault(name, []).append(index)
    return found


def id_problems(path: str, scene: Scene) -> list[Problem]:
    names = named(scene)
    problems = []
    for index, element in enumerate(scene.elements):
        if element.id in {*FACES, *LOOKS}:
            message = f"{element.id!r} is the name of a direction"
            problems.append(Problem(f"{path}.elements[{index}].id", message))
        elif element.id is not None and len(names[element.id]) > 1:
            message = f"{element.id!r} names more than one element of the scene"
            problems.append(Problem(f"{path}.elements[{index}].id", message))
    return problems


def target_problems(
    path: str,
    target: Face | Look | None,
    directions: Collection[str],
    names: dict[str, list[int]],
    own: int,
) -> list[Problem]:
    """Args:
    path: where the target is in the project file.
    target: a direction, the name of an element, or a place; None names nothing.
    directions: the directions that are known there.
    names: the numbers of the elements of the scene by their name.
    own: the number of the element that turns.
    """
    if not isinstance(target, str) or target in directions:
        return []
    if target not in names:
        return unknown(path, "name", target, [*directions, *names])
    if len(names[target]) > 1:
        return [Problem(path, f"{target!r} names more than one element, so give them an id")]
    return [Problem(path, f"{target!r} is the character itself")] if names[target] == [own] else []


def act_problems(path: str, act: Act, scene: Scene, own: int) -> list[Problem]:
    """Args:
    path: where the act is in the project file.
    act: something that a character does.
    scene: the scene of the character.
    own: the number of its element.
    """
    names = named(scene)
    return [
        *unknown(f"{path}.line", "line", act.line, [line.id for line in scene.lines]),
        *target_problems(f"{path}.face", act.face, FACES, names, own),
        *target_problems(f"{path}.look", act.look, LOOKS, names, own),
    ]


def acting(path: str, scene: Scene) -> list[Problem]:
    return id_problems(path, scene) + [
        problem
        for index, element in enumerate(scene.elements)
        if isinstance(element, CharacterElement)
        for number, act in enumerate(element.acts)
        for problem in act_problems(f"{path}.elements[{index}].acts[{number}]", act, scene, index)
    ]
