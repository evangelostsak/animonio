from __future__ import annotations

import json
from itertools import pairwise
from typing import TYPE_CHECKING

from animonio import textfile
from animonio.character.figure.action.rig import rig
from animonio.character.figure.files import read_model, read_surface
from animonio.stages.compose.acting.direct import Scenery
from animonio.stages.compose.acting.rehearse import rehearsed
from animonio.stages.compose.acting.space import Space

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.character.figure.action.play import Plan
    from animonio.environment.load import World
    from animonio.spec.models import Project
    from animonio.stages.compose.acting.casting import Cast
    from animonio.stages.timeline.layout import Layout

STEPS = "steps.json"
PLACES = 4


def footfalls(plan: Plan) -> list[float]:
    """Returns when a foot comes down on the way somewhere, in seconds, in the order of time."""
    return sorted(
        step.starts
        for cue, following in pairwise(plan.cues)
        if cue.motion.speed
        for steps in plan.steps.values()
        for step in steps
        if cue.starts < step.starts <= following.starts
    )


def walked(scenery: Scenery) -> list[float]:
    """Returns when a foot of any 3D character comes down while the video shows it, in seconds of
    the video, in the order of time."""
    found = []
    for number, role in scenery.roles.items():
        body = rig(read_model(role.figure.model).bones, read_surface(role.figure, role.outfit))
        times = (role.enters + step for step in footfalls(scenery.performer(number, body).plan))
        found += [time for time in times if time < role.leaves]
    return sorted(found)


def write(
    project: Project, laid: Layout, actors: Cast, worlds: Mapping[str, World], work: Path
) -> None:
    """Args:
    project: the project.
    laid: when its scenes and lines start and end.
    actors: the characters that it shows.
    worlds: the environments that it names.
    work: the work directory, which receives the steps of every scene.
    """
    space = Space(project.format.width / project.format.height)
    found = {}
    for index, scene in enumerate(project.scenes):
        roles = rehearsed(project, scene, laid.scenes[index], actors)
        around = None if scene.environment is None else worlds[scene.environment].definition
        steps = walked(Scenery(space, scene, roles, around))
        found[scene.id] = [round(time, PLACES) for time in steps]
    textfile.write(work / STEPS, json.dumps(found, indent=2) + "\n")
