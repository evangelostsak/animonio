from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.character.figure.action.files import gaits, library
from animonio.character.figure.contract import FOLDERS, FOUR_LEGGED, SKELETONS, TWO_LEGGED
from animonio.character.figure.files import Figure
from animonio.character.frozen import load_version, verify
from animonio.spec.acts import named
from animonio.spec.models import CharacterElement, Turn
from animonio.spec.problems import Problem, unknown
from animonio.stages.compose.acting.lively.files import SITUATIONS, names
from animonio.stages.compose.tracks import pose_layer

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.character.figure.contract import Kind
    from animonio.character.load import Character
    from animonio.spec.models import Project, Scene

    type Cast = dict[str, Character | Figure]

NEUTRAL = "neutral"
PUPPET = "puppet"
ON_THE_GROUND = 0.5


def unfrozen(project: Project, characters: Path) -> list[FileProblem]:
    """Args:
    project: the project.
    characters: the directory that holds the frozen character versions.

    Returns what is wrong with the versions that the project names.
    """
    return [
        problem
        for character in project.characters.values()
        for problem in verify(characters, character.ref)
    ]


def cast(project: Project, characters: Path) -> Cast:
    """Returns the characters that a scene of the project shows, by their id in the project."""
    drawn = {
        element.character
        for scene in project.scenes
        for element in scene.elements
        if isinstance(element, CharacterElement)
    }
    return {name: load_version(characters, project.characters[name].ref) for name in sorted(drawn)}


def misused(path: str, used: dict[str, bool], message: str) -> list[Problem]:
    return [
        Problem(f"{path}.{field}", message.format(field=field))
        for field, wrong in used.items()
        if wrong
    ]


def action_problems(path: str, action: str | None, ref: str, kind: Kind) -> list[Problem]:
    """Returns what is wrong with an action that a 3D character with a skeleton is to play."""
    if action is None or action in library(kind):
        return []
    made = [other for other in SKELETONS if action in library(other)]
    if made:
        message = f"{action!r} is made for a {made[0]} character, and {ref} is {kind}"
        return [Problem(path, message)]
    return unknown(path, "action", action, library(kind))


def figure_problems(
    path: str, element: CharacterElement, ref: str, figure: Figure
) -> list[Problem]:
    used = {
        "pose": element.pose is not None,
        "poses": bool(element.poses),
        "turn": element.turn != Turn(),
        "turns": bool(element.turns),
    }
    problems = misused(path, used, f"{ref} is a 3D character, which has no {{field}}")
    if element.y != ON_THE_GROUND:
        message = f"{ref} is a 3D character, which stands on the ground"
        problems.append(Problem(f"{path}.y", message))
    expressions, hands = figure.definition.expressions, figure.definition.hands
    for number, act in enumerate(element.acts):
        at = f"{path}.acts[{number}]"
        kind = figure.skeleton.kind
        problems += action_problems(f"{at}.action", act.action, ref, kind)
        if act.action in gaits(kind) and act.go is None:
            problems.append(Problem(f"{at}.go", f"is required with {act.action}"))
        if act.action in set(library(kind)) - gaits(kind) and act.go is not None:
            listed = ", ".join(sorted(gaits(kind)))
            message = f"{act.action!r} goes nowhere, expected one of: {listed}"
            problems.append(Problem(f"{at}.action", message))
        problems += unknown(
            f"{at}.expression", "expression", act.expression, {NEUTRAL, *expressions}
        )
        problems += unknown(f"{at}.sound", "sound", act.sound, figure.definition.sounds)
        if kind == FOUR_LEGGED and act.hands:
            problems.append(Problem(f"{at}.hands", f"{ref} is {kind}, which has no hands"))
            continue
        for side, shape in act.hands.items():
            problems += unknown(f"{at}.hands.{side}", "hand shape", shape, hands)
        if kind != FOUR_LEGGED and act.follow is not None:
            message = f"{ref} is {kind}, and only a {FOUR_LEGGED} character follows somebody"
            problems.append(Problem(f"{at}.follow", message))
    return problems


def flat_problems(
    path: str, element: CharacterElement, ref: str, character: Character
) -> list[Problem]:
    kind = character.definition.kind
    used = {
        "across": element.across is not None,
        "depth": element.depth != 0,
        "place": element.place is not None,
        "acts": bool(element.acts),
        "lively": element.lively != 1,
    }
    message = f"{ref} is a {kind} character, and only a 3D character has {{field}}"
    problems = misused(path, used, message)
    if not 0 <= element.x <= 1:
        message = f"must be from 0 to 1, as {ref} is a {kind} character"
        problems.append(Problem(f"{path}.x", message))
    if kind == PUPPET:
        used = {"pose": element.pose is not None, "poses": bool(element.poses)}
        message = f"{ref} is a puppet, which turns instead of switching poses"
        return problems + misused(path, used, message)
    used = {"turn": element.turn != Turn(), "turns": bool(element.turns)}
    message = f"{ref} is a {kind} character, and only a puppet turns"
    problems += misused(path, used, message)
    named = {"pose": element.pose} | {f"poses.{line}": it for line, it in element.poses.items()}
    return problems + [
        Problem(f"{path}.{field}", f"{ref} has no pose {pose!r}")
        for field, pose in named.items()
        if pose is not None and pose_layer(pose) not in character.layers
    ]


def scene_problems(path: str, scene: Scene, actors: Cast) -> list[Problem]:
    """Returns every situation that does not exist, and everybody one is for or a companion follows
    who is no 3D character."""
    figures = {
        name
        for name, (number, *_) in named(scene).items()
        if isinstance(element := scene.elements[number], CharacterElement)
        and isinstance(actors[element.character], Figure)
    }
    known = names(SITUATIONS / FOLDERS[TWO_LEGGED])
    meant = [
        (f"{path}.situations[{number}].who[{place}]", name)
        for number, setting in enumerate(scene.situations)
        for place, name in enumerate(setting.who)
    ] + [
        (f"{path}.elements[{index}].acts[{number}].follow.who", act.follow.who)
        for index, element in enumerate(scene.elements)
        if isinstance(element, CharacterElement)
        for number, act in enumerate(element.acts)
        if act.follow is not None
    ]
    return [
        problem
        for number, setting in enumerate(scene.situations)
        for place, name in enumerate(setting.holds)
        for problem in unknown(
            f"{path}.situations[{number}].holds[{place}]", "situation", name, known
        )
    ] + [
        Problem(at, f"{name!r} is not a 3D character") for at, name in meant if name not in figures
    ]


def problems(project: Project, actors: Cast) -> list[Problem]:
    """Args:
    project: the project.
    actors: the characters that it shows.

    Returns everything that the project asks of a character which that character cannot do.
    """
    found: list[Problem] = []
    for name, actor in actors.items():
        ref, outfit = project.characters[name].ref, project.characters[name].outfit
        path = f"characters.{name}.outfit"
        if isinstance(actor, Figure):
            found += unknown(path, "outfit", outfit, actor.wardrobe.outfits)
        elif outfit is not None:
            kind = actor.definition.kind
            message = f"{ref} is a {kind} character, and only a 3D character wears outfits"
            found.append(Problem(path, message))
    for index, scene in enumerate(project.scenes):
        found += scene_problems(f"scenes[{index}]", scene, actors)
        for number, element in enumerate(scene.elements):
            if isinstance(element, CharacterElement):
                path, actor = f"scenes[{index}].elements[{number}]", actors[element.character]
                ref = project.characters[element.character].ref
                if isinstance(actor, Figure):
                    found += figure_problems(path, element, ref, actor)
                else:
                    found += flat_problems(path, element, ref, actor)
    return found
