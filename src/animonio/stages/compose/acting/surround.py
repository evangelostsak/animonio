from __future__ import annotations

import math
from typing import TYPE_CHECKING

from animonio.environment.frozen import load_version, verify
from animonio.stages.compose.clips import SUFFIX
from animonio.stages.compose.tracks import clip_frames

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.environment.definition import Light, Thing
    from animonio.environment.load import World
    from animonio.spec.models import Project
    from animonio.stages.timeline.layout import SceneTime

    type Node = dict[str, object]
    type Pictures = Mapping[str, Sequence[Path]]


def refs(project: Project) -> list[str]:
    """Returns the environment versions that the scenes of a project name."""
    return sorted({scene.environment for scene in project.scenes if scene.environment is not None})


def unfrozen(project: Project, environments: Path) -> list[FileProblem]:
    """Returns what is wrong with the environment versions that the project names."""
    return [problem for ref in refs(project) for problem in verify(environments, ref)]


def worlds(project: Project, environments: Path) -> dict[str, World]:
    """Returns the environments of a project by their version, such as forest@v1."""
    return {ref: load_version(environments, ref) for ref in refs(project)}


def clip_key(ref: str, name: str) -> str:
    # Exception: no asset id holds an @ or a dot, so a clip of an environment never shares the name
    # of a clip of the project.
    return f"{ref}.{name}"


def published(world: World, path: Path) -> str:
    folder = f"environments/{world.id}/{world.directory.name}"
    return f"{folder}/{path.relative_to(world.directory).as_posix()}"


def clip_folder(world: World, name: str) -> str:
    return f"environments/{world.id}/{world.directory.name}/clips/{name}"


def sunward(light: Light) -> list[float]:
    """Returns the way to the sun, 1 m long: to the right, up, and towards the viewer."""
    side, height = math.radians(light.side), math.radians(light.height)
    flat = math.cos(height)
    way = (flat * math.sin(side), math.sin(height), flat * math.cos(side))
    # Exception: adding 0.0 turns -0.0 into 0.0, so the same scene always prints the same JSON.
    return [round(value, 6) + 0.0 for value in way]


def drawn_thing(world: World, thing: Thing, pictures: Pictures, timed: SceneTime) -> Node:
    """Args:
    world: the environment.
    thing: one of its things.
    pictures: the pictures of each of its clips, by the name of the clip.
    timed: when the scene starts and ends.
    """
    node: Node = {
        "at": [thing.across, thing.lift, -thing.depth],
        "height": thing.height,
        "turn": thing.turn,
    }
    if thing.model is not None:
        return node | {"model": published(world, world.models[thing.model])}
    if thing.picture is not None:
        return node | {"picture": published(world, world.pictures[thing.picture])}
    name = str(thing.clip)
    loops, count = thing.after_end == "loop", len(pictures[name])
    frames = clip_frames(timed.start, timed.end, count, loops=loops)
    return node | {"clip": {"folder": clip_folder(world, name), "frames": frames}}


def surroundings(world: World, pictures: Pictures, timed: SceneTime) -> Node:
    """Args:
    world: the environment.
    pictures: the pictures of each of its clips, by the name of the clip.
    timed: when the scene starts and ends.

    Returns what the browser needs to draw the environment.
    """
    made = world.definition
    ground, backdrop, light = made.ground, made.backdrop, made.light

    def shown(name: str | None) -> str | None:
        return None if name is None else published(world, world.pictures[name])

    return {
        "ref": f"{world.id}@{world.directory.name}",
        "edges": made.edges.model_dump(),
        "ground": {
            "colour": ground.colour,
            "picture": shown(ground.picture),
            "tile": ground.tile,
        },
        "backdrop": {"colour": backdrop.colour, "picture": shown(backdrop.picture)},
        "light": {
            "sunward": sunward(light),
            **light.model_dump(exclude={"side", "height"}),
        },
        "things": [drawn_thing(world, thing, pictures, timed) for thing in made.things.values()],
    }


def files(world: World, pictures: Pictures) -> dict[str, Path]:
    """Args:
    world: the environment.
    pictures: the pictures of each of its clips, by the name of the clip.

    Returns every file that the browser loads, by its path in the composition.
    """
    whole = (*world.models.values(), *world.pictures.values())
    return {published(world, path): path for path in whole} | {
        f"{clip_folder(world, name)}/{number}{SUFFIX}": path
        for name, clip in pictures.items()
        for number, path in enumerate(clip, start=1)
    }
