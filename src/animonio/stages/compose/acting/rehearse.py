from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.character.figure.files import Figure
from animonio.spec.acts import Around, name_problems, named
from animonio.spec.models import CharacterElement
from animonio.spec.problems import Problem
from animonio.stages.compose.acting import casting, surround
from animonio.stages.compose.acting.camera import Filmed, check, path
from animonio.stages.compose.acting.direct import Role, Scenery, begun
from animonio.stages.compose.acting.lively.life import life
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.acting.stage import play
from animonio.stages.compose.schedule import schedule
from animonio.stages.compose.tracks import moment, window
from animonio.stages.timeline.layout import layout

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.environment.load import World
    from animonio.spec.models import Act, Project, Scene, Setting, Shot
    from animonio.stages.compose.acting.casting import Cast
    from animonio.stages.compose.acting.lively.files import Library
    from animonio.stages.compose.inputs import Stores
    from animonio.stages.timeline.layout import Layout, SceneTime

CHARACTERS_PER_SECOND = 14


@dataclass(frozen=True)
class Ensemble:
    """Args:
    actors: the characters that a project shows, by their id in it.
    worlds: the environments that it names, by their version.
    library: the actions, small movements, and situations that have a name.
    """

    actors: Cast
    worlds: Mapping[str, World]
    library: Library


def gathered(project: Project, stores: Stores) -> Ensemble:
    """Returns everything that the scenes of a project are made from; it has to be frozen."""
    return Ensemble(
        casting.cast(project, stores.characters),
        surround.worlds(project, stores.environments),
        stores.library,
    )


def unfrozen(project: Project, stores: Stores) -> list[FileProblem]:
    """Returns what is wrong with the characters and environments that the project names."""
    return casting.unfrozen(project, stores.characters) + surround.unfrozen(
        project, stores.environments
    )


def camera_problems(at: str, scene: Scene, actors: Cast) -> list[Problem]:
    """Returns what the camera of a scene is to show that it cannot frame."""
    figures = casting.standing(scene, actors)
    flat = named(scene).keys() - figures.keys()
    problems = [
        Problem(f"{at}.camera[{number}].show[{place}]", f"{name!r} is not a 3D character")
        for number, shot in enumerate(scene.camera)
        for place, name in enumerate(shot.show)
        if name in flat
    ]
    if scene.camera and not figures and not all(shot.show for shot in scene.camera):
        message = "the scene has no 3D character, so every shot needs show"
        problems.append(Problem(f"{at}.camera", message))
    return problems


def settled(project: Project, ensemble: Ensemble) -> list[Problem]:
    """Args:
    project: the project.
    ensemble: what its scenes are made from.

    Returns everything that it asks of them which they cannot do.
    """
    problems = casting.problems(project, ensemble.actors, ensemble.library)
    for index, scene in enumerate(project.scenes):
        if scene.environment is None:
            continue
        at, made = f"scenes[{index}]", ensemble.worlds[scene.environment].definition
        problems += name_problems(at, scene, Around(tuple(made.places), tuple(made.things)))
        problems += camera_problems(at, scene, ensemble.actors)
    return problems


def guessed(project: Project) -> dict[str, float]:
    """Returns about how long each line takes to say, in seconds."""
    return {
        line.id: len(line.text) / CHARACTERS_PER_SECOND
        for scene in project.scenes
        for line in scene.lines
    }


def shortened(scene: Scene, timed: SceneTime, fps: int) -> Scene:
    """Returns the scene without the acts, situations, and shots that a guessed time puts after its
    end."""

    def kept[One: (Act, Setting, Shot)](ones: list[One], end: int) -> list[One]:
        return [one for one in ones if moment(timed, one.line, one.after, fps) < end / fps]

    elements = [
        element.model_copy(update={"acts": kept(element.acts, window(element, timed)[1])})
        if isinstance(element, CharacterElement)
        else element
        for element in scene.elements
    ]
    situations, camera = kept(scene.situations, timed.end), kept(scene.camera, timed.end)
    return scene.model_copy(
        update={"elements": elements, "situations": situations, "camera": camera}
    )


def rehearsed(
    project: Project, scene: Scene, timed: SceneTime, ensemble: Ensemble
) -> dict[int, Role]:
    """Returns the 3D characters of a scene, who do everything but speak."""
    fps, roles = project.format.fps, {}
    for number, element in enumerate(scene.elements):
        if not isinstance(element, CharacterElement):
            continue
        figure = ensemble.actors[element.character]
        if not isinstance(figure, Figure):
            continue
        shown = window(element, timed)
        roles[number] = Role(
            element,
            figure,
            project.characters[element.character].outfit or next(iter(figure.wardrobe.outfits)),
            shown,
            fps,
            begun(f"elements[{number}]", element, timed, shown, fps),
            (),
            schedule(project.seed, f"element-{scene.id}-{number}", *shown, fps),
            ensemble.library,
        )
    return roles


def directed(project: Project, scene: Scene, timed: SceneTime, ensemble: Ensemble) -> Scenery:
    """Returns a scene with everything that its 3D characters do but speak."""
    roles = rehearsed(project, scene, timed, ensemble)
    space = Space(project.format.width / project.format.height)
    around = None if scene.environment is None else ensemble.worlds[scene.environment].definition
    return Scenery(
        space, scene, roles, life(project.seed, scene, timed, project.format.fps), around
    )


def sceneries(project: Project, laid: Layout, ensemble: Ensemble) -> dict[str, Scenery]:
    """Args:
    project: the project.
    laid: when its scenes and lines start and end.
    ensemble: what its scenes are made from.

    Returns every scene with everything that its 3D characters do but speak, by its id.
    """
    return {
        scene.id: directed(project, scene, laid.scenes[index], ensemble)
        for index, scene in enumerate(project.scenes)
    }


def edge_problems(project: Project, ensemble: Ensemble) -> list[Problem]:
    """Returns every scene whose camera shows something beyond its environment."""
    fps = project.format.fps
    laid = layout(project, guessed(project))
    problems = []
    for index, scene in enumerate(project.scenes):
        if scene.environment is None:
            continue
        timed, world = laid.scenes[index], ensemble.worlds[scene.environment]
        scenery = directed(project, shortened(scene, timed, fps), timed, ensemble)
        cast = {number: play(scenery, number) for number in scenery.roles}
        filmed = Filmed(scenery, cast, timed, fps, project.captions.burn_in, world)
        wrong = check(filmed, path(filmed))
        if wrong is not None:
            problems.append(Problem(f"scenes[{index}].camera", wrong))
    return problems


def owned(project: Project, stores: Stores) -> list[Path]:
    """Args:
    project: the project, whose characters and environments are frozen.
    stores: where these are, and what has a name.

    Returns the files of the workspace that shape its video. An unusable one raises an error with
    every problem of all of them.
    """
    actors = casting.cast(project, stores.characters)
    return casting.owned(project, actors, stores.library)


def problems(project: Project, stores: Stores) -> list[Problem]:
    """Args:
    project: the project, whose characters and environments are frozen, and whose files of the
        workspace are checked.
    stores: where these are, and what has a name.

    Returns everything that the project asks of them which they cannot do, or where the camera
    would show something beyond an environment, with times guessed from the length of each line.
    """
    ensemble = gathered(project, stores)
    return settled(project, ensemble) or edge_problems(project, ensemble)
