from __future__ import annotations

import json
from itertools import pairwise
from typing import TYPE_CHECKING

from animonio import textfile
from animonio.character.figure.contract import TWO_LEGGED

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.character.figure.action.play import Plan
    from animonio.stages.compose.acting.direct import Scenery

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
    """Returns when a foot of any 3D character on two legs comes down while the video shows it, in
    seconds of the video, in the order of time. Nobody hears paws."""
    found = []
    for number, role in scenery.roles.items():
        if role.figure.skeleton.kind != TWO_LEGGED:
            continue
        times = (role.enters + step for step in footfalls(scenery.performer(number).plan))
        found += [time for time in times if time < role.leaves]
    return sorted(found)


def write(sceneries: Mapping[str, Scenery], work: Path) -> None:
    """Args:
    sceneries: every scene with what its characters do, by its id.
    work: the work directory, which receives the steps of every scene.
    """
    found = {
        scene: [round(time, PLACES) for time in walked(scenery)]
        for scene, scenery in sceneries.items()
    }
    textfile.write(work / STEPS, json.dumps(found, indent=2) + "\n")
