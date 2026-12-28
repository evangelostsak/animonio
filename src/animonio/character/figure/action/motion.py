from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from animonio.character.figure.action.rig import HIPS
from animonio.character.figure.contract import SIDES, SKELETONS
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

    def later(self, seconds: float) -> Touch:
        times = (self.starts, self.flat, self.rises, self.ends)
        starts, flat, rises, ends = (time + seconds for time in times)
        return Touch(starts, flat, rises, ends, self.left, self.ahead)


def flat(touches: Sequence[Touch], time: float) -> bool:
    return any(touch.flat <= time <= touch.rises for touch in touches)


@dataclass(frozen=True)
class Motion:
    """Args:
    length: how long one round lasts, in seconds, with its mirrored half.
    loop: whether it starts again after its end.
    stays: whether it keeps its last pose in a scene.
    speed: how far the character moves forwards, in leg lengths per second.
    still: the turns that a bone keeps where no pose names them.
    turns: the track of every turn that a pose names, by its bone and axis.
    shifts: the track of every way in which a pose moves the hips, in leg lengths.
    touches: when each foot and the hips touch the ground, in the order of time, with those of the
        round before and the round after when it is a loop.
    feet: the bones that a character stands on.
    face: the track of every shape key that a pose names.
    over: whether it plays on top of other actions.
    loose: the bones that the manner of a character may turn further, and the hips if it may move
        them.
    """

    length: float
    loop: bool
    stays: bool
    speed: float
    still: dict[str, Turn]
    turns: dict[tuple[str, str], Track]
    shifts: dict[str, Track]
    touches: dict[str, tuple[Touch, ...]]
    feet: tuple[str, ...]
    face: dict[str, Track]
    over: bool = False
    loose: frozenset[str] = frozenset()

    @property
    def lasting(self) -> bool:
        """Whether it goes on until something else follows."""
        return self.loop or self.stays

    @property
    def stands(self) -> bool:
        """Whether all feet rest on the ground all the time and carry the whole body."""

        def rests(touches: Sequence[Touch]) -> bool:
            until = 0.0
            for touch in touches:
                if touch.flat <= until:
                    until = touch.rises
            return until >= self.length

        return HIPS not in self.touches and all(
            rests(self.touches.get(foot, ())) for foot in self.feet
        )

    def settles(self, time: float) -> float:
        """Args:
        time: seconds from the start of the action.

        Returns the first time from then on at which all feet rest on the ground, or that time when
        the action keeps one raised.
        """
        moment = self.phase(time)
        every = [self.touches.get(foot, ()) for foot in self.feet]
        later = sorted(max(moment, touch.flat) for touches in every for touch in touches)
        resting = (at for at in later if all(flat(touches, at) for touches in every))
        return time + next(resting, moment) - moment

    def unrolled(self, bone: str, since: float, until: float) -> list[Touch]:
        """Args:
        bone: a foot.
        since, until: seconds from the start of the action, over any number of rounds.

        Returns when the foot touches the ground in between, in the order of time.
        """
        touches = self.touches.get(bone, ())
        if not self.loop:
            return [touch for touch in touches if touch.ends > since and touch.starts <= until]
        found = [
            touch.later(number * self.length)
            for touch in touches
            if 0 <= touch.starts < self.length
            for number in range(
                math.floor((since - touch.ends) / self.length) + 1,
                math.floor((until - touch.starts) / self.length) + 1,
            )
        ]
        return sorted(found, key=lambda touch: touch.starts)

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

    def shapes(self, time: float) -> dict[str, float]:
        """Returns how strongly each shape key of its poses shows."""
        moment = self.phase(time)
        return {shape: track.at(moment) for shape, track in self.face.items()}


def mirrored(name: str) -> str:
    for side in SIDES:
        if name.startswith(side):
            return OTHER[side] + name.removeprefix(side)
    return name


def varied(motion: Motion, pace: float, size: float, *, swapped: bool = False) -> Motion:
    """Args:
    motion: the action.
    pace: how many times as fast it plays.
    size: how many times as far every turn and shift goes from where it is at the start.
    swapped: whether left and right change places.
    """

    def sign(name: str) -> int:
        return -1 if swapped and name in SWAPPED else 1

    def changed(track: Track, sign: int, size: float) -> Track:
        first = track.at(0)
        return Track(
            tuple(
                (time / pace, sign * (value + (size - 1) * (value - first)))
                for time, value in track.keys
            ),
            tuple(sign * size * pace * slope for slope in track.slopes),
        )

    def touched(touch: Touch) -> Touch:
        times = (touch.starts, touch.flat, touch.rises, touch.ends)
        starts, flat, rises, ends = (time / pace for time in times)
        return Touch(starts, flat, rises, ends, -touch.left if swapped else touch.left, touch.ahead)

    def side(name: str) -> str:
        return mirrored(name) if swapped else name

    return replace(
        motion,
        length=motion.length / pace,
        speed=motion.speed * pace,
        turns={
            (side(bone), axis): changed(track, sign(axis), size)
            for (bone, axis), track in motion.turns.items()
        },
        shifts={way: changed(track, sign(way), size) for way, track in motion.shifts.items()},
        touches={
            side(bone): tuple(touched(touch) for touch in touches)
            for bone, touches in motion.touches.items()
        },
        face={shape: changed(track, 1, 1) for shape, track in motion.face.items()},
        loose=frozenset(side(bone) for bone in motion.loose),
    )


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
        times = (contact.starts, contact.flat, contact.rises, contact.ends)
        return Touch(*times, sign * contact.left, contact.ahead).later(seconds)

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
    skeleton = SKELETONS[action.skeleton]
    turns: dict[tuple[str, str], list[Key]] = {}
    shifts: dict[str, list[Key]] = {}
    face: dict[str, list[Key]] = {}
    for half in range(2 if action.mirrored else 1):
        for pose in action.poses:
            time = pose.at + half * action.seconds
            for shape, weight in pose.face.items():
                face.setdefault(shape, []).append((time, weight))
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
        stays=action.stays,
        speed=action.speed,
        still=standing(skeleton, hands),
        turns=tracks(turns),
        shifts=tracks(shifts),
        touches=touches(action),
        feet=skeleton.feet,
        face=tracks(face),
        over=action.over,
        loose=skeleton.free,
    )
