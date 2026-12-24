from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.character.figure.contract import RELAXED, SIDES
from animonio.character.figure.definition import bent, standing

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from animonio.character.figure.action.definition import Action, Contact, Pose
    from animonio.character.figure.contract import Turn
    from animonio.character.figure.definition import Hand

    type Key = tuple[float, float]

OTHER = {"left": "right", "right": "left"}
TURNS = ("x", "y", "z", "twist")
SHIFTS = ("left", "up", "ahead")
SWAPPED = ("y", "z", "twist", "left")


@dataclass(frozen=True)
class Track:
    """Args:
    keys: when each value is reached, in seconds, and the value, in the order of time.
    slopes: how fast the value changes at each of them, per second.
    """

    keys: tuple[Key, ...]
    slopes: tuple[float, ...]

    def at(self, time: float) -> float:
        first = bisect_right(self.keys, time, 1, len(self.keys) - 1, key=lambda key: key[0]) - 1
        (since, start), (until, end) = self.keys[first : first + 2]
        leaves, comes = self.slopes[first : first + 2]
        span = until - since
        part = (time - since) / span
        rest = 1 - part
        early = start + part * (2 * start + span * leaves)
        late = end + rest * (2 * end - span * comes)
        return rest**2 * early + part**2 * late


def slope(before: Key, here: Key, after: Key) -> float:
    """Returns a slope that keeps every value between its neighbours, so no turn passes a limit."""
    came = (here[1] - before[1]) / (here[0] - before[0])
    goes = (after[1] - here[1]) / (after[0] - here[0])
    return 2 * came * goes / (came + goes) if came * goes > 0 else 0


def track(keys: Sequence[Key], length: float, *, loop: bool) -> Track:
    if loop:
        before = [(time - length, value) for time, value in keys]
        after = [(time + length, value) for time, value in keys]
    else:
        before = [(keys[0][0] - length, keys[0][1])]
        after = [(keys[-1][0] + length, keys[-1][1])]
    every = (*before, *keys, *after)
    inner = (slope(*every[first : first + 3]) for first in range(len(every) - 2))
    return Track(every, (0, *inner, 0))


@dataclass(frozen=True)
class Touch:
    """Args:
    starts, flat, rises, ends: the seconds in which it touches the ground, rests on it, begins to
        leave it, and has left it.
    left, ahead: where a foot stands halfway, from its place at rest, in leg lengths.
    """

    starts: float
    flat: float
    rises: float
    ends: float
    left: float
    ahead: float

    @property
    def halfway(self) -> float:
        return (self.flat + self.rises) / 2


@dataclass(frozen=True)
class Motion:
    """Args:
    length: how long one round lasts, in seconds, with its mirrored half.
    loop: whether it starts again after its end.
    speed: how far the character moves forwards, in leg lengths per second.
    still: the turns that a bone keeps where no pose names them.
    turns: the track of every turn that a pose names, by its bone and axis.
    shifts: the track of every way in which a pose moves the hips, in leg lengths.
    touches: when each foot and the hips touch the ground, in the order of time, with those of the
        round before and the round after when it is a loop.
    """

    length: float
    loop: bool
    speed: float
    still: dict[str, Turn]
    turns: dict[tuple[str, str], Track]
    shifts: dict[str, Track]
    touches: dict[str, tuple[Touch, ...]]

    def phase(self, time: float) -> float:
        return time % self.length if self.loop else min(time, self.length)

    def turn(self, bone: str, time: float) -> Turn:
        moment = self.phase(time)
        kept = self.still.get(bone, (0, 0, 0, 0))
        x, y, z, twist = (
            self.turns[bone, axis].at(moment) if (bone, axis) in self.turns else kept[place]
            for place, axis in enumerate(TURNS)
        )
        return x, y, z, twist

    def shift(self, time: float) -> tuple[float, float, float]:
        moment = self.phase(time)
        left, up, ahead = (
            self.shifts[way].at(moment) if way in self.shifts else 0 for way in SHIFTS
        )
        return left, up, ahead


def mirrored(name: str) -> str:
    for side in SIDES:
        if name.startswith(side):
            return OTHER[side] + name.removeprefix(side)
    return name


def named(pose: Pose, hands: Mapping[str, Hand]) -> dict[tuple[str, str], float]:
    """Returns every turn that the pose names, by its bone and axis."""
    fingers = {
        (bone, axis): turn[place]
        for side, shape in pose.hands.items()
        for bone, turn in bent(hands[shape], side).items()
        for place, axis in enumerate(TURNS)
    }
    return fingers | {
        (bone, axis): value
        for bone, angles in pose.turns.items()
        for axis, value in angles
        if value is not None
    }


def touches(action: Action) -> dict[str, tuple[Touch, ...]]:
    def touch(contact: Contact, seconds: float, sign: int) -> Touch:
        return Touch(
            contact.starts + seconds,
            contact.flat + seconds,
            contact.rises + seconds,
            contact.ends + seconds,
            sign * contact.left,
            contact.ahead,
        )

    length = action.length
    found: dict[str, list[Touch]] = {}
    for start in (-length, 0, length) if action.loop else (0,):
        for contact in action.contacts:
            found.setdefault(contact.bone, []).append(touch(contact, start, 1))
            if action.mirrored:
                again = touch(contact, start + action.seconds, -1)
                found.setdefault(mirrored(contact.bone), []).append(again)
    return {
        bone: tuple(sorted(listed, key=lambda touch: touch.starts))
        for bone, listed in found.items()
    }


def motion(action: Action, hands: Mapping[str, Hand]) -> Motion:
    """Args:
    action: the action, checked.
    hands: the hand shapes of the character by name.
    """
    turns: dict[tuple[str, str], list[Key]] = {}
    shifts: dict[str, list[Key]] = {}
    for half in range(2 if action.mirrored else 1):
        for pose in action.poses:
            time = pose.at + half * action.seconds
            for (bone, axis), value in named(pose, hands).items():
                name, sign = (mirrored(bone), -1 if axis in SWAPPED else 1) if half else (bone, 1)
                turns.setdefault((name, axis), []).append((time, sign * value))
            for way, value in pose.hips or ():
                if value is not None:
                    sign = -1 if half and way in SWAPPED else 1
                    shifts.setdefault(way, []).append((time, sign * value))

    def tracks[Name](keys: dict[Name, list[Key]]) -> dict[Name, Track]:
        return {
            name: track(listed, action.length, loop=action.loop) for name, listed in keys.items()
        }

    return Motion(
        length=action.length,
        loop=action.loop,
        speed=action.speed,
        still=standing(hands[RELAXED]),
        turns=tracks(turns),
        shifts=tracks(shifts),
        touches=touches(action),
    )
