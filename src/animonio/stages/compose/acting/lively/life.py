from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.character.figure.action.play import smooth
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import between
from animonio.stages.compose.tracks import moment

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from animonio.character.figure.glb import Point
    from animonio.spec.models import Scene, Setting
    from animonio.stages.timeline.layout import SceneTime

    type Toward = int | str | Point
    type Span = tuple[float, float]

FAR = (2.0, 5.0)
DEEP = (-3.0, 1.0)
RISES = 0.12
FALLS = 0.6
HOLDS = 0.5


@dataclass(frozen=True)
class Deed:
    """Args:
    starts, lasts: when a character does something on its own and for how long, in seconds since
        it came on screen.
    does: what it does.
    because: what made it do so; None for nothing but its situation.
    """

    starts: float
    lasts: float
    does: str
    because: str | None

    @property
    def ends(self) -> float:
        return self.starts + self.lasts


@dataclass(frozen=True)
class Sound:
    """Args:
    starts: when it plays, in seconds of the video.
    gain: how loud it is, from 0 to 1.
    asset: what it is called.
    place: where it seems to come from, in metres to the right, above the eyes, and towards the
        viewer.
    """

    starts: float
    gain: float
    asset: str
    place: Point


@dataclass(frozen=True)
class Speech:
    """Args:
    speaker: the character that speaks.
    starts, ends: when, in seconds of the video.
    """

    speaker: str
    starts: float
    ends: float


@dataclass(frozen=True)
class Reaction:
    """Args:
    starts: when it starts, in seconds since the character came on screen.
    strength: how strong it is; 1 is a start at something as loud as a voice.
    heard: whether a sound made it, and not somebody.
    toward: the number of the element that made it, or where the sound came from.
    because: what made it.
    """

    starts: float
    strength: float
    heard: bool
    toward: int | Point
    because: str

    @property
    def lasts(self) -> float:
        return RISES + HOLDS + self.strength

    def shows(self, time: float) -> float:
        """Returns how strongly the face shows it at a time, from 0 to 1."""
        since = time - self.starts
        falls = smooth((since - self.lasts) / FALLS)
        return min(1, self.strength) * smooth(since / RISES) * (1 - falls)


@dataclass(frozen=True)
class Life:
    """What happens in a scene that its characters notice.

    Args:
    key: starts every random choice of the scene.
    settings: the situations in the order of time, with when they start in seconds of the video.
    sounds: the sound effects.
    speeches: the lines that a character speaks.
    """

    key: str
    settings: Sequence[tuple[float, Setting]]
    sounds: Sequence[Sound]
    speeches: Sequence[Speech]

    def chance(self, number: int, what: str) -> random.Random:
        """Returns where the choices of one kind of a character come from, by its number."""
        return random.Random(f"{self.key}/{number}/{what}")  # noqa: S311


def life(seed: int, scene: Scene, timed: SceneTime, fps: int) -> Life:
    """Args:
    seed: the seed of the project.
    scene: the scene.
    timed: when it and its lines start and end.
    fps: the frame rate of the video.
    """
    key = f"{seed}/{scene.id}"
    ends = timed.end / fps
    settings = []
    for number, setting in enumerate(scene.situations):
        starts = moment(timed, setting.line, setting.after, fps)
        if starts >= ends:
            message = (
                f"scene {scene.id}: situations[{number}].after: starts {starts - ends:.2f} s after "
                "the scene has ended"
            )
            raise ComposeError(message)
        settings.append((starts, setting))
    settings.sort(key=lambda one: one[0])
    places = random.Random(f"{key}/sounds")  # noqa: S311
    sounds = []
    for sound in scene.sounds:
        side = places.choice((-1, 1)) * between(places, FAR)
        place = (side, 0.0, between(places, DEEP))
        starts = moment(timed, sound.line, sound.after, fps)
        sounds.append(Sound(starts, sound.gain, sound.asset, place))
    speakers = {line.id: line.speaker for line in scene.lines}
    speeches = [
        Speech(speaker, line.start / fps, line.end / fps)
        for line in timed.lines
        if (speaker := speakers[line.id]) is not None
    ]
    return Life(key, settings, sounds, speeches)


def surprised(
    face: Mapping[str, float], reactions: Sequence[Reaction], time: float
) -> dict[str, float]:
    """Args:
    face: how strongly each shape key shows without a reaction.
    reactions: what the character reacts to.
    time: the time to show, in seconds since the character came on screen.

    Returns how strongly each of them shows with the surprise of the reactions.
    """
    found = dict(face)
    for reaction in reactions:
        part = reaction.shows(time)
        if part > 0:
            found = {shape: (1 - part) * weight for shape, weight in found.items()}
            for shape in ("brows/surprised", "eyes/wide"):
                found[shape] = found.get(shape, 0) + part
    return found


def likely(chance: random.Random, part: float) -> bool:
    """Returns whether something happens that does in this part of all cases, from 0 to 1."""
    return chance.random() < part


def within(time: float, ends: float) -> bool:
    """Returns whether a time lies between the start and an end, in seconds."""
    return 0 <= time < ends


def later(time: float, pause: float) -> float:
    """Returns the time after a pause, in seconds."""
    return time + pause


def inside(deed: Deed, span: Span, apart: float) -> bool:
    """Returns whether a deed lies in a span and is over long enough before its end, in seconds."""
    return span[0] <= deed.starts and deed.ends + apart <= span[1]


def clear(deed: Deed, taken: Sequence[Span], apart: float) -> bool:
    """Returns whether a deed keeps its distance from all times that are taken, in seconds."""
    return all(deed.ends + apart <= starts or ends + apart <= deed.starts for starts, ends in taken)
