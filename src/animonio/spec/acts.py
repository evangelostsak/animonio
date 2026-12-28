from __future__ import annotations

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING

from animonio.spec.models import CharacterElement
from animonio.spec.problems import Problem, unknown

if TYPE_CHECKING:
    from collections.abc import Iterator

    from animonio.spec.models import Element, Scene

VIEWER = "viewer"
AHEAD = "ahead"
FACES = (VIEWER, "left", "half-left", "half-right", "right", "away")
LOOKS = (AHEAD, VIEWER)


@dataclass(frozen=True)
class Around:
    """Args:
    places: the names of the places of an environment.
    things: the names of its things.
    """

    places: tuple[str, ...]
    things: tuple[str, ...]


NOTHING = Around((), ())


@dataclass(frozen=True)
class Use:
    """Args:
    path: where the project file uses a name.
    name: the name.
    known: the names that are known there.
    own: the number of the element that uses it; None for the camera.
    """

    path: str
    name: str
    known: tuple[str, ...]
    own: int | None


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


def uses(path: str, scene: Scene, around: Around) -> Iterator[Use]:
    """Returns every name that the characters, the camera, and the situations of a scene use."""
    names = (*named(scene), *around.places, *around.things)
    for index, element in enumerate(scene.elements):
        if not isinstance(element, CharacterElement):
            continue
        at = f"{path}.elements[{index}]"
        if element.place is not None:
            yield Use(f"{at}.place", element.place, around.places, index)
        for number, act in enumerate(element.acts):
            for field, target, known in (
                ("go", act.go, around.places),
                ("face", act.face, (*FACES, *names)),
                ("look", act.look, (*LOOKS, *names)),
            ):
                if isinstance(target, str):
                    yield Use(f"{at}.acts[{number}].{field}", target, known, index)
            if act.follow is not None:
                known = tuple(named(scene))
                yield Use(f"{at}.acts[{number}].follow.who", act.follow.who, known, index)
    for number, shot in enumerate(scene.camera):
        for place, name in enumerate(shot.show):
            yield Use(f"{path}.camera[{number}].show[{place}]", name, names, None)
    for number, setting in enumerate(scene.situations):
        for place, name in enumerate(setting.who):
            at = f"{path}.situations[{number}].who[{place}]"
            yield Use(at, name, tuple(named(scene)), None)


def unclear(use: Use, names: dict[str, list[int]]) -> list[Problem]:
    """Returns what is wrong with a name that may stand for an element of the scene."""
    if len(names.get(use.name, ())) > 1:
        message = f"{use.name!r} names more than one element, so give them an id"
        return [Problem(use.path, message)]
    if names.get(use.name) == [use.own]:
        return [Problem(use.path, f"{use.name!r} is the character itself")]
    return []


def circle_problems(path: str, scene: Scene) -> list[Problem]:
    """Returns a problem when characters follow each other in a circle."""
    names = named(scene)
    leads = {
        name: {
            act.follow.who
            for number in numbers
            if isinstance(element := scene.elements[number], CharacterElement)
            for act in element.acts
            if act.follow is not None and act.follow.who != name
        }
        for name, numbers in names.items()
    }
    try:
        TopologicalSorter(leads).prepare()
    except CycleError as error:
        circle = sorted({*error.args[1]}, key=lambda name: names[name])
        message = f"{', '.join(circle)} follow each other in a circle"
        return [Problem(f"{path}.elements[{names[circle[0]][0]}].acts", message)]
    return []


def line_problems(path: str, scene: Scene) -> list[Problem]:
    lines = [line.id for line in scene.lines]
    asked = [
        (f"{path}.elements[{index}].acts[{number}].line", act.line)
        for index, element in enumerate(scene.elements)
        if isinstance(element, CharacterElement)
        for number, act in enumerate(element.acts)
    ]
    asked += [
        (f"{path}.camera[{number}].line", shot.line) for number, shot in enumerate(scene.camera)
    ]
    asked += [
        (f"{path}.situations[{number}].line", setting.line)
        for number, setting in enumerate(scene.situations)
    ]
    return [problem for at, line in asked for problem in unknown(at, "line", line, lines)]


def name_problems(path: str, scene: Scene, around: Around) -> list[Problem]:
    """Args:
    path: where the scene is in the project file.
    scene: the scene.
    around: the names of its environment.

    Returns every name that nothing in the scene has, and every one that has two meanings.
    """
    return [
        Problem(f"{path}.elements[{index}]", f"{name!r} is also the name of a {kind}")
        for name, numbers in named(scene).items()
        for index in numbers
        for kind, known in (("place", around.places), ("thing", around.things))
        if name in known
    ] + [
        problem
        for use in uses(path, scene, around)
        for problem in unknown(use.path, "name", use.name, use.known)
    ]


def acting(path: str, scene: Scene) -> list[Problem]:
    """Returns what is wrong without a look into the environment of the scene."""
    names = named(scene)
    problems = id_problems(path, scene) + line_problems(path, scene) + circle_problems(path, scene)
    problems += [problem for use in uses(path, scene, NOTHING) for problem in unclear(use, names)]
    if scene.environment is None:
        problems += name_problems(path, scene, NOTHING)
    return problems
