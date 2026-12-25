from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.stages.compose.motion import ENTERS, EXITS, HIDDEN, REST, SECONDS, State
from animonio.stages.compose.schedule import Schedule, breath

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from animonio.spec.models import Element
    from animonio.stages.timeline.layout import SceneTime

type Keys[V] = list[tuple[int, V]]

BODY = "body"
EYES_OPEN = "eyes-open"
EYES_CLOSED = "eyes-closed"
RESTING_MOUTHS = ("mouth/x", "mouth/a")


@dataclass(frozen=True)
class Video:
    fps: int
    width: int
    height: int


@dataclass(frozen=True)
class Spoken:
    start: int
    end: int
    shapes: tuple[tuple[float, str], ...]


def window(element: Element, timed: SceneTime) -> tuple[int, int]:
    """Returns the first frame that shows an element, and the one after the last."""
    lines = {line.id: line for line in timed.lines}
    start = timed.start if element.from_line is None else lines[element.from_line].start
    end = timed.end if element.until_line is None else lines[element.until_line].end
    return start, end


def moment(timed: SceneTime, line: str | None, after: float, fps: int) -> float:
    """Args:
    timed: when the scene and its lines start and end.
    line: the line from whose start it counts, or None for the start of the scene.
    after: how many seconds after that.
    fps: the frame rate of the video.

    Returns the time in seconds of the video.
    """
    starts = {one.id: one.start for one in timed.lines}
    return (timed.start if line is None else starts[line]) / fps + after


def steps[V](keys: Iterable[tuple[int, V]]) -> Keys[V]:
    latest = dict(keys)
    kept: Keys[V] = []
    for frame in sorted(latest):
        if not kept or kept[-1][1] != latest[frame]:
            kept.append((frame, latest[frame]))
    return kept


def at[V](keys: Keys[V], frame: int) -> V:
    return keys[bisect_right(keys, frame, key=lambda key: key[0]) - 1][1]


def placed(state: State, video: Video) -> list[float]:
    # Exception: adding 0.0 turns -0.0 into 0.0, so offsets never print as "-0.0".
    return [
        round(state.opacity, 4),
        round(state.x * video.width, 2) + 0.0,
        round(state.y * video.height, 2) + 0.0,
        round(state.scale, 4),
    ]


def motion(
    start: int, end: int, enter: str | None, leave: str | None, video: Video
) -> Keys[list[float]]:
    span = min(round(SECONDS * video.fps), (end - start) // 2)
    keys = [(0, HIDDEN), (start, REST)]
    if enter is not None:
        keys += [(start + index, ENTERS[enter]((index + 1) / span)) for index in range(span)]
    if leave is not None:
        keys += [(end - span + index, EXITS[leave](index / span)) for index in range(span)]
    keys.append((end, HIDDEN))
    return steps((frame, placed(state, video)) for frame, state in keys)


def pose_layer(pose: str | None) -> str:
    return BODY if pose is None else f"poses/{pose}"


def poses(first: str | None, switches: Iterable[tuple[int, str | None]]) -> Keys[str]:
    return steps([(0, pose_layer(first)), *((frame, pose_layer(pose)) for frame, pose in switches)])


def eyes(timing: Schedule) -> Keys[str]:
    keys = [(0, EYES_OPEN)]
    for closed, opened in timing.blinks:
        keys += [(closed, EYES_CLOSED), (opened, EYES_OPEN)]
    return steps(keys)


def resting_mouth(layers: Iterable[str]) -> str:
    return next(mouth for mouth in RESTING_MOUTHS if mouth in layers)


def mouth_layer(shape: str) -> str:
    return f"mouth/{shape.lower()}"


def mouths(lines: Sequence[Spoken], rest: str, fps: int) -> Keys[str]:
    keys = [(0, rest)]
    for line in lines:
        keys += [
            (line.start + round(start * fps), mouth_layer(shape)) for start, shape in line.shapes
        ]
        keys.append((line.end, rest))
    return steps(keys)


def clip_frames(start: int, end: int, count: int, *, loops: bool) -> Keys[int]:
    """Args:
    start: the first frame of the video that shows the clip.
    end: the frame of the video after the last one that shows it.
    count: how many frames the clip has at the frame rate of the video.
    loops: whether the clip starts again after its last frame instead of holding it.

    Returns the number of the clip's frame, counted from 1, from each video frame that changes it.
    """
    return steps(
        (start + index, 1 + (index % count if loops else min(index, count - 1)))
        for index in range(end - start)
    )


def breathing(timing: Schedule, start: int, end: int, fps: int) -> Keys[float]:
    return steps(
        [(0, 1.0), *((frame, round(breath(timing, frame, fps), 4)) for frame in range(start, end))]
    )
