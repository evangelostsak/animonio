from __future__ import annotations

import json
from typing import TYPE_CHECKING

from animonio import textfile
from animonio.spec.problems import SpecError
from animonio.stages.compose.acting import casting, surround
from animonio.stages.compose.acting.rehearse import sceneries, settled
from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.spec.models import Project
    from animonio.stages.compose.acting.direct import Scenery
    from animonio.stages.compose.inputs import Stores

    type Told = dict[str, list[dict[str, object]]]

ACTING = "acting.json"
PLACES = 2


def told(directed: Mapping[str, Scenery]) -> Told:
    """Args:
    directed: every scene with what its characters do, by its id.

    Returns what each 3D character does on its own in each scene, in the order of time and in
    seconds of the video.
    """
    found: Told = {}
    for scene, scenery in directed.items():
        deeds = [
            (role.enters + deed.starts, number, deed)
            for number, role in scenery.roles.items()
            for deed in scenery.deeds(number)
        ]
        deeds.sort(key=lambda one: one[:2])
        found[scene] = [
            {
                "character": scenery.label(number),
                "at": round(starts, PLACES),
                "seconds": round(deed.lasts, PLACES),
                "does": deed.does,
                "because": deed.because,
            }
            for starts, number, deed in deeds
        ]
    return found


def write(directed: Mapping[str, Scenery], work: Path) -> None:
    """Args:
    directed: every scene with what its characters do, by its id.
    work: the work directory, which receives what they do on their own.
    """
    textfile.write(work / ACTING, json.dumps(told(directed), indent=2) + "\n")


def lines(project: Project, stores: Stores, work: Path) -> list[str]:
    """Args:
    project: the project.
    stores: the directories that hold the frozen characters and environments.
    work: the work directory that holds the timeline.

    Returns one line for everything that a character does on its own.
    """
    laid = read(project, work)
    actors = casting.cast(project, stores.characters)
    worlds = surround.worlds(project, stores.environments)
    wrong = settled(project, actors, worlds)
    if wrong:
        raise SpecError(wrong)
    found = []
    for scene, deeds in told(sceneries(project, laid, actors, worlds)).items():
        for deed in deeds:
            because = "" if deed["because"] is None else f" because {deed['because']}"
            found.append(
                f"{scene}, {deed['at']:.2f} s: {deed['character']} {deed['does']} "
                f"for {deed['seconds']:.2f} s{because}"
            )
    return found
