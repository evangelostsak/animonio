from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.character.figure.action.files import shelved
from animonio.character.figure.contract import FOUR_LEGGED, SKELETONS
from animonio.character.figure.files import Figure
from animonio.character.frozen import load_version, verify
from animonio.spec.acts import named
from animonio.spec.models import CharacterElement, Turn
from animonio.spec.problems import Problem, unknown
from animonio.stages.compose.acting.lively import files
from animonio.stages.compose.tracks import pose_layer

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.character.figure.action.files import Shelf
    from animonio.character.figure.contract import Kind
    from animonio.character.load import Character
    from animonio.spec import models as spec
    from animonio.spec.models import Act, Project, Scene
    from animonio.stages.compose.acting.lively.files import Library, Named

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


def dressed(project: Project, element: CharacterElement, figure: Figure) -> frozenset[str]:
    """Returns the groups of a 3D character that its outfit and accessories in a scene show."""
    character = project.characters[element.character]
    outfit = element.outfit or character.outfit or next(iter(figure.wardrobe.outfits))
    named = character.accessories if element.accessories is None else element.accessories
    return figure.wardrobe.worn(outfit, named)


def misused(path: str, used: dict[str, bool], message: str) -> list[Problem]:
    return [
        Problem(f"{path}.{field}", message.format(field=field))
        for field, wrong in used.items()
        if wrong
    ]


def clothes_problems(
    path: str, wearer: spec.Character | CharacterElement, ref: str, actor: Character | Figure
) -> list[Problem]:
    """Returns every outfit and accessory that a character lacks, of a project or of a scene."""
    if not isinstance(actor, Figure):
        used = {
            "outfit": wearer.outfit is not None,
            "accessories": wearer.accessories is not None,
        }
        message = f"{ref} is a {actor.definition.kind} character, and only a 3D character has"
        return misused(path, used, f"{message} {{field}}")
    wardrobe = actor.wardrobe
    problems = unknown(f"{path}.outfit", "outfit", wearer.outfit, wardrobe.outfits)
    for number, name in enumerate(wearer.accessories or []):
        at = f"{path}.accessories[{number}]"
        problems += unknown(at, "accessory", name, wardrobe.accessories)
    return problems


def standing(scene: Scene, actors: Cast) -> dict[str, Kind]:
    """Returns the skeleton of every 3D character of a scene, by the name it has there."""
    return {
        name: actor.skeleton.kind
        for name, (number, *_) in named(scene).items()
        if isinstance(element := scene.elements[number], CharacterElement)
        and isinstance(actor := actors[element.character], Figure)
    }


def owned(project: Project, actors: Cast, library: Library) -> list[Path]:
    """Args:
    project: the project.
    actors: the characters that it shows.
    library: the actions, small movements, and situations that have a name.

    Returns the files of the workspace that shape the video, checked: the actions of its 3D
    characters, and the situations that these are in, or that whoever a companion follows is in.
    """
    actions: Named = set()
    situations: Named = set()
    for scene in project.scenes:
        kinds = standing(scene, actors)
        played = [
            (act, actor.skeleton.kind)
            for element in scene.elements
            if isinstance(element, CharacterElement)
            and isinstance(actor := actors[element.character], Figure)
            for act in element.acts
        ]
        actions |= {(act.action, kind) for act, kind in played if act.action is not None}
        led = {act.follow.who for act, _ in played if act.follow is not None}
        for setting in scene.situations:
            meant = set(setting.who or kinds)
            legs = {kinds[name] for name in meant & kinds.keys()}
            legs |= {FOUR_LEGGED} if led & meant else set()
            situations |= {(name, kind) for name in setting.holds for kind in legs}
    return files.owned(library, actions, set(), situations)


def action_problems(
    path: str, action: str | None, ref: str, kind: Kind, shelf: Shelf
) -> list[Problem]:
    """Returns what is wrong with an action that a 3D character with a skeleton is to play."""
    if action is None or action in shelf.files[kind]:
        return []
    made = [other for other in SKELETONS if action in shelf.files[other]]
    if made:
        message = f"{action!r} is made for a {made[0]} character, and {ref} is {kind}"
        return [Problem(path, message)]
    return unknown(path, "action", action, shelf.files[kind])


def going_problems(path: str, act: Act, kind: Kind, shelf: Shelf) -> list[Problem]:
    """Returns whether an act goes somewhere with an action that stays, or the other way round."""
    if act.action is None or act.action not in shelf.files[kind]:
        return []
    goes = shelved(shelf, act.action, kind).speed > 0
    if goes and act.go is None:
        return [Problem(f"{path}.go", f"is required with {act.action}")]
    if act.go is not None and not goes:
        message = f"{act.action!r} goes nowhere, expected an action with a speed, such as walk"
        return [Problem(f"{path}.action", message)]
    return []


def figure_problems(
    path: str, element: CharacterElement, ref: str, figure: Figure, shelf: Shelf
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
    for side, name in element.holds.items():
        problems += unknown(f"{path}.holds.{side}", "thing", name, figure.definition.props)
    for number, act in enumerate(element.acts):
        at = f"{path}.acts[{number}]"
        kind = figure.skeleton.kind
        problems += action_problems(f"{at}.action", act.action, ref, kind, shelf)
        problems += going_problems(at, act, kind, shelf)
        problems += unknown(
            f"{at}.expression", "expression", act.expression, {NEUTRAL, *expressions}
        )
        problems += unknown(f"{at}.sound", "sound", act.sound, figure.definition.sounds)
        if kind == FOUR_LEGGED and act.hands:
            problems.append(Problem(f"{at}.hands", f"{ref} is {kind}, which has no hands"))
            continue
        for side, shape in act.hands.items():
            problems += unknown(f"{at}.hands.{side}", "hand shape", shape, hands)
            if side in element.holds:
                message = f"the {side} hand holds {element.holds[side]!r} for the whole scene"
                problems.append(Problem(f"{at}.hands.{side}", message))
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
        "holds": bool(element.holds),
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


def situation_problems(
    path: str, scene: Scene, kinds: dict[str, Kind], shelf: Shelf
) -> list[Problem]:
    """Returns every situation that does not exist, or not for the skeleton of somebody in it."""
    known = {name for made in shelf.files.values() for name in made}
    problems = []
    for number, setting in enumerate(scene.situations):
        for place, name in enumerate(setting.holds):
            at = f"{path}.situations[{number}].holds[{place}]"
            problems += unknown(at, "situation", name, known)
            lacking = [
                who
                for who in setting.who or kinds
                if name in known and who in kinds and name not in shelf.files[kinds[who]]
            ]
            if lacking:
                message = (
                    f"{name!r} has no file for a {kinds[lacking[0]]} character such as "
                    f"{lacking[0]!r}: write one, or name in who everybody that it is for"
                )
                problems.append(Problem(at, message))
    return problems


def scene_problems(path: str, scene: Scene, actors: Cast, shelf: Shelf) -> list[Problem]:
    """Returns every situation that does not exist, and everybody one is for or a companion follows
    who is no 3D character."""
    kinds = standing(scene, actors)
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
    return situation_problems(path, scene, kinds, shelf) + [
        Problem(at, f"{name!r} is not a 3D character") for at, name in meant if name not in kinds
    ]


def problems(project: Project, actors: Cast, library: Library) -> list[Problem]:
    """Args:
    project: the project.
    actors: the characters that it shows.
    library: the actions and situations that have a name.

    Returns everything that the project asks of a character which that character cannot do.
    """
    found: list[Problem] = []
    for name, actor in actors.items():
        character = project.characters[name]
        found += clothes_problems(f"characters.{name}", character, character.ref, actor)
    for index, scene in enumerate(project.scenes):
        found += scene_problems(f"scenes[{index}]", scene, actors, library.situations)
        for number, element in enumerate(scene.elements):
            if isinstance(element, CharacterElement):
                path, actor = f"scenes[{index}].elements[{number}]", actors[element.character]
                ref = project.characters[element.character].ref
                found += clothes_problems(path, element, ref, actor)
                if isinstance(actor, Figure):
                    found += figure_problems(path, element, ref, actor, library.actions)
                else:
                    found += flat_problems(path, element, ref, actor)
    return found
