from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby, pairwise
from typing import TYPE_CHECKING

from animonio.stages.audio import graph

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.spec.models import Ambience, Project
    from animonio.stages.timeline.layout import Layout

HALF_CROSSFADE = graph.RATE // 2


@dataclass(frozen=True)
class Bed:
    """Args:
    ambience: what plays.
    start, end: the first sample that it is heard in, and the one after the last.
    rises, falls: how many samples it takes to come in and to go out.
    """

    ambience: Ambience
    start: int
    end: int
    rises: int
    falls: int


def beds(project: Project, laid: Layout) -> list[Bed]:
    """Args:
    project: the project.
    laid: when its scenes start and end.

    Returns the ambience of every scene, and one for scenes in a row that have the same. Where it
    changes, one fades over into the other, half of it before the cut and half after it.
    """
    edges = [0, *(graph.samples(timed.end, laid.fps) for timed in laid.scenes)]
    most = [min(HALF_CROSSFADE, (end - start) // 2) for start, end in pairwise(edges)]
    halves = [0, *(min(pair) for pair in pairwise(most)), 0]
    found = []
    first = 0
    for ambience, scenes in groupby(scene.ambience for scene in project.scenes):
        after = first + len(list(scenes))
        if ambience is not None:
            rises = 2 * halves[first] if first else most[0]
            start, end = edges[first] - halves[first], edges[after] + halves[after]
            found.append(Bed(ambience, start, end, rises, 2 * halves[after]))
        first = after
    return found


def chain(source: str, gain: float, bed: Bed) -> str:
    """Args:
    source: the pad of the sound that loops.
    gain: how much louder it is played, in dB.
    bed: when it is heard.
    """
    length = bed.end - bed.start
    # Exception: two sounds that have nothing in common keep their level through a crossfade only
    # with curves of equal power, and FFmpeg's default is a straight line.
    fades = f"afade=t=in:start_sample=0:nb_samples={bed.rises}:curve=qsin"
    if bed.falls:
        start = length - bed.falls
        fades += f",afade=t=out:start_sample={start}:nb_samples={bed.falls}:curve=qsin"
    placed = f"adelay=delays={bed.start}S:all=1"
    return f"{graph.bed(source, gain, length)},{fades},{placed}"


def layered(chains: Sequence[str], length: int) -> str:
    """Returns the sum of all beds, as long as the video."""
    named = "".join(f"{one}[b{index}];" for index, one in enumerate(chains))
    pads = "".join(f"[b{index}]" for index in range(len(chains)))
    summed = f"amix=inputs={len(chains)}:normalize=0:duration=longest"
    return f"{named}{pads}{summed},{graph.exact(length)}"
