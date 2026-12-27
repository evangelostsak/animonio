from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.character.figure.action.play import smooth
from animonio.character.figure.contract import REST_MOUTH
from animonio.stages.compose.tracks import EYES_CLOSED, at, eyes, mouths

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from animonio.character.figure.definition import Expression
    from animonio.stages.compose.schedule import Schedule
    from animonio.stages.compose.tracks import Keys, Spoken

    type Weights = dict[str, float]

SILENT = f"mouth/{REST_MOUTH}"
CLOSED = "eyes/closed"
FEELING_SECONDS = 0.3
SOFT_SECONDS = 0.04
MOOD = 0.4
CLOSED_MOOD = {SILENT: 1.0, "mouth/a": 0.75}


@dataclass(frozen=True)
class Mood:
    """Args:
    starts: when the face begins to change, in seconds; it already has at 0.
    expression: what it shows then; None is neutral.
    """

    starts: float
    expression: Expression | None


def blended(moods: Sequence[Mood], own: Weights, time: float) -> Weights:
    """Args:
    moods: the expressions in the order of time.
    own: how strongly each shape key shows without an expression.
    time: the time to show, in seconds.

    Returns how strongly each shape key shows, from 0 to 1.
    """
    found = own
    for mood in moods:
        part = 1 if mood.starts <= 0 else smooth((time - mood.starts) / FEELING_SECONDS)
        shown = own if mood.expression is None else dict.fromkeys(mood.expression.shapes, 1.0)
        found = {
            name: found.get(name, 0) + part * (shown.get(name, 0) - found.get(name, 0))
            for name in {**found, **shown}
        }
    return found


def softened[Value](track: Keys[Value], frame: int, reach: int) -> dict[Value, float]:
    """Args:
    track: the value from each frame on that changes it.
    frame: the frame to show.
    reach: how many frames before and after it count as well, the farther the less.

    Returns how much of each value shows in the frame.
    """
    found: dict[Value, float] = {}
    for near in range(frame - reach, frame + reach + 1):
        value = at(track, max(0, near))
        found[value] = found.get(value, 0) + (reach + 1 - abs(near - frame)) / (reach + 1) ** 2
    return found


def face(moods: Weights, lips: Mapping[str, float], lids: float) -> Weights:
    """Args:
    moods: how strongly each shape key of the expressions shows.
    lips: how much of each mouth shape of the spoken line shows; the parts add up to 1.
    lids: how far a blink closes the eyes.

    Returns how strongly each shape key shows. A spoken mouth leaves a part of the expression's
    mouth, and a closed one most of it, so the corners of the mouth keep the mood.
    """
    kept = sum(part * CLOSED_MOOD.get(shape, MOOD) for shape, part in lips.items())
    found = {shape: part for shape, part in lips.items() if shape != SILENT}
    for name, weight in moods.items():
        share = kept if name.startswith("mouth/") else 1 - lids if name.startswith("eyes/") else 1
        found[name] = min(1, found.get(name, 0) + share * weight)
    found[CLOSED] = found.get(CLOSED, 0) + lids
    return found


def faces(
    moods: Sequence[Weights],
    lines: Sequence[Spoken],
    timing: Schedule,
    start: int,
    fps: int,
) -> list[Weights]:
    """Args:
    moods: how strongly each shape key of the feelings shows in each frame of the character.
    lines: the lines that the character speaks, with their mouth shapes.
    timing: when it blinks.
    start: the first frame that shows the character.
    fps: the frame rate of the video.

    Returns the shape keys of the face in each frame of the character.
    """
    reach = round(SOFT_SECONDS * fps)
    spoken, lids = mouths(lines, SILENT, fps), eyes(timing)
    return [
        face(
            shown,
            softened(spoken, frame, reach),
            softened(lids, frame, reach).get(EYES_CLOSED, 0),
        )
        for frame, shown in enumerate(moods, start=start)
    ]
