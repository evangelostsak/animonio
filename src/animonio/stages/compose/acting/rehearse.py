from __future__ import annotations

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

    from animonio.character.errors import FileProblem
    from animonio.environment.load import World
    from animonio.spec.models import Act, Project, Scene, Setting, Shot
    from animonio.stages.compose.acting.casting import Cast
    from animonio.stages.compose.inputs import Stores
    from animonio.stages.timeline.layout import Layout, SceneTime

CHARACTERS_PER_SECOND = 14


def unfrozen(project: Project, stores: Stores) -> list[FileProblem]:
    """Returns what is wrong with the characters and environments that the project names."""
    return casting.unfrozen(project, stores.characters) + surround.unfrozen(
        project, stores.environments
    )


def camera_problems(at: str, scene: Scene, actors: Cast) -> list[Problem]:
    """Returns what the camera of a scene is to show that it cannot frame."""
    figures = {
        name
        for name, numbers in named(scene).items()
        for element in [scene.elements[numbers[0]]]
        if isinstance(element, CharacterElement) and isinstance(actors[element.character], Figure)
    }
    flat = set(named(scene)) - figures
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


def settled(project: Project, actors: Cast, worlds: Mapping[str, World]) -> list[Problem]:
    """Args:
    project: the project.
    actors: the characters that it shows.
    worlds: the environments that it names.

    Returns everything that it asks of them which they cannot do.
    """
    problems = casting.problems(project, actors)
    for index, scene in enumerate(project.scenes):
        if scene.environment is None:
            continue
        at, made = f"scenes[{index}]", worlds[scene.environment].definition
        problems += name_problems(at, scene, Around(tuple(made.places), tuple(made.things)))
        problems += camera_problems(at, scene, actors)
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


def rehearsed(project: Project, scene: Scene, timed: SceneTime, actors: Cast) -> dict[int, Role]:
    """Returns the 3D characters of a scene, who do everything but speak."""
    fps, roles = project.format.fps, {}
    for number, element in enumerate(scene.elements):
        if not isinstance(element, CharacterElement):
            continue
        figure = actors[element.character]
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
        )
    return roles


def directed(
    project: Project, scene: Scene, timed: SceneTime, actors: Cast, worlds: Mapping[str, World]
) -> Scenery:
    """Returns a scene with everything that its 3D characters do but speak."""
    roles = rehearsed(project, scene, timed, actors)
    space = Space(project.format.width / project.format.height)
    around = None if scene.environment is None else worlds[scene.environment].definition
    return Scenery(
        space, scene, roles, life(project.seed, scene, timed, project.format.fps), around
    )


def sceneries(
    project: Project, laid: Layout, actors: Cast, worlds: Mapping[str, World]
) -> dict[str, Scenery]:
    """Args:
    project: the project.
    laid: when its scenes and lines start and end.
    actors: the characters that it shows.
    worlds: the environments that it names.

    Returns every scene with everything that its 3D characters do but speak, by its id.
    """
    return {
        scene.id: directed(project, scene, laid.scenes[index], actors, worlds)
        for index, scene in enumerate(project.scenes)
    }


def edge_problems(project: Project, actors: Cast, worlds: Mapping[str, World]) -> list[Problem]:
    """Returns every scene whose camera shows something beyond its environment."""
    fps = project.format.fps
    laid = layout(project, guessed(project))
    problems = []
    for index, scene in enumerate(project.scenes):
        if scene.environment is None:
            continue
        timed, world = laid.scenes[index], worlds[scene.environment]
        scenery = directed(project, shortened(scene, timed, fps), timed, actors, worlds)
        cast = {number: play(scenery, number) for number in scenery.roles}
        filmed = Filmed(scenery, cast, timed, fps, project.captions.burn_in, world)
        wrong = check(filmed, path(filmed))
        if wrong is not None:
            problems.append(Problem(f"scenes[{index}].camera", wrong))
    return problems


def problems(project: Project, stores: Stores) -> list[Problem]:
    """Args:
    project: the project, whose characters and environments are frozen.
    stores: where these are.

    Returns everything that the project asks of them which they cannot do, or where the camera
    would show something beyond an environment, with times guessed from the length of each line.
    """
    actors = casting.cast(project, stores.characters)
    worlds = surround.worlds(project, stores.environments)
    return settled(project, actors, worlds) or edge_problems(project, actors, worlds)
