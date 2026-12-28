from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.rig import HIPS, Foot, apart, brought, rotation

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from typing import Protocol

    from animonio.character.figure.action.motion import Motion, Touch
    from animonio.character.figure.action.rig import Rig
    from animonio.character.figure.contract import Bone, Turn

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]
    type Values = tuple[float, ...]

    class Manner(Protocol):
        def __call__(self, time: float, *, walks: bool) -> Stance:
            """Returns how far the hips are moved, in leg lengths, and how far bones turn, besides
            what an action does at a time of the scene."""


ANKLE = 12
LOWERS = 0.5


@dataclass(frozen=True)
class Stance:
    """Args:
    hips: where the hips are from the place of the character, in metres.
    turns: the turn of every bone; those of the legs are only where the feet come from.
    """

    hips: Array
    turns: dict[str, Turn]


@dataclass(frozen=True)
class Posed:
    """Args:
    shift: how far the hips are from where they are at rest, in metres.
    turns: the turn of every bone, in degrees.
    """

    shift: tuple[float, float, float]
    turns: dict[str, Turn]


@dataclass(frozen=True)
class Shown:
    """Args:
    place: where the character is, in metres to the right and towards the viewer.
    heading: how far it is turned from the viewer to the right of the picture, in degrees.
    posed: its pose there.
    """

    place: tuple[float, float]
    heading: float
    posed: Posed


@dataclass(frozen=True)
class Cue:
    """Args:
    starts: when the action starts, in seconds.
    motion: the action.
    since: how far into the action it starts, in seconds.
    blend: how long the action before goes over into it, in seconds.
    """

    starts: float
    motion: Motion
    since: float
    blend: float

    def moment(self, time: float) -> float:
        return self.motion.phase(self.since + max(0.0, time - self.starts))


@dataclass(frozen=True)
class Step:
    """Args:
    starts, flat, rises, ends: the seconds in which a foot touches the ground, rests on it, begins
        to leave it, and has left it.
    x, z: where its ankle is while it rests, in metres.
    yaw: where it points, in degrees from the viewer to the right of the picture.
    arc: how high it is lifted on its way there besides what the leg does, in metres.
    """

    starts: float
    flat: float
    rises: float
    ends: float
    x: float
    z: float
    yaw: float
    arc: float


@dataclass(frozen=True)
class Move:
    """Args:
    starts, lasts: when the movement starts and how long it lasts, in seconds.
    ramp: how long it takes to reach its speed and to lose it again, in seconds.
    begins, ends: the values it goes from and to.
    """

    starts: float
    lasts: float
    ramp: float
    begins: Values
    ends: Values

    @property
    def until(self) -> float:
        return self.starts + self.lasts

    def part(self, time: float) -> float:
        gone = min(self.lasts, max(0.0, time - self.starts))
        left = self.lasts - gone
        whole = self.lasts - self.ramp
        if gone < self.ramp:
            return gone**2 / (2 * self.ramp) / whole
        if left < self.ramp:
            return 1 - left**2 / (2 * self.ramp) / whole
        return (gone - self.ramp / 2) / whole

    def at(self, time: float) -> Values:
        part = self.part(time)
        return tuple(
            begin + part * (self.ends[place] - begin) for place, begin in enumerate(self.begins)
        )


@dataclass(frozen=True)
class Ride:
    """A movement that goes as it likes in between.

    Args:
    times: when it comes by each of its values, in seconds.
    values: these values, one row for each time.
    """

    times: Array
    values: Array

    @property
    def starts(self) -> float:
        return float(self.times[0])

    @property
    def until(self) -> float:
        return float(self.times[-1])

    def at(self, time: float) -> Values:
        return tuple(float(np.interp(time, self.times, column)) for column in self.values.T)


@dataclass(frozen=True)
class Course:
    """Args:
    begins: the values before the first movement.
    moves: the movements in the order of time, none of which starts before the one before ends.
    """

    begins: Values
    moves: tuple[Move | Ride, ...]

    def at(self, time: float) -> Values:
        begun = bisect_right([move.starts for move in self.moves], time)
        return self.moves[begun - 1].at(time) if begun else self.begins


@dataclass(frozen=True)
class Plan:
    """Args:
    cues: the actions in the order in which they start; the first one is shown before it as well.
    places: where the character is, in metres to the right and towards the viewer.
    headings: how far it is turned from the viewer to the right of the picture, in degrees.
    steps: when and where each foot is on the ground, by its side, in the order of time.
    aims: when the character means to turn, in seconds, and the heading it means, in degrees, in
        the order of time.
    """

    cues: tuple[Cue, ...]
    places: Course
    headings: Course
    steps: dict[str, tuple[Step, ...]]
    aims: tuple[tuple[float, float], ...]


def smooth(part: float) -> float:
    kept = min(1.0, max(0.0, part))
    return kept * kept * (3 - 2 * kept)


def lifted(touch: Touch | Step, time: float) -> float:
    if time < touch.flat:
        return 1 - smooth((time - touch.starts) / (touch.flat - touch.starts))
    if time > touch.rises:
        return smooth((time - touch.rises) / (touch.ends - touch.rises))
    return 0


def current[Found: (Touch, Step)](touches: Sequence[Found], time: float) -> Found | None:
    return next((touch for touch in touches if touch.starts <= time <= touch.ends), None)


def mixed(first: Stance, second: Stance, part: float) -> Stance:
    turns: dict[str, Turn] = {}
    for bone, start in first.turns.items():
        end = second.turns[bone]
        x, y, z, twist = (one + part * (end[place] - one) for place, one in enumerate(start))
        turns[bone] = (x, y, z, twist)
    return Stance(first.hips + part * (second.hips - first.hips), turns)


def further(limits: Bone, turn: Turn, more: Turn) -> Turn:
    """Returns the turn of a bone and what comes on top of it, within the limits of the bone."""
    x, y, z, twist = (
        min(high, max(low, turn[place] + more[place]))
        for place, (low, high) in enumerate((limits.x, limits.y, limits.z, limits.twist))
    )
    return x, y, z, twist


def posed(rig: Rig, stance: Stance, feet: Mapping[str, Foot]) -> Posed:
    """Args:
    rig: the body of the character.
    stance: the hips and the turns, without a correction for the legs.
    feet: where the feet have to be, by the name of their leg.

    Returns the pose that puts all feet there, without a leg beyond its length.
    """
    feet = {side: rig.landed(side, foot) for side, foot in feet.items()}
    sinks = max(rig.drop(side, stance.hips, foot, stance.turns) for side, foot in feet.items())
    hips = stance.hips - np.array([0, sinks, 0])
    turns = dict(stance.turns)
    for side, foot in feet.items():
        turns |= rig.leg_turns(side, hips, foot, stance.turns)
    x, y, z = (hips - rig.hips).tolist()
    return Posed((x, y, z), turns)


@dataclass(frozen=True)
class Performer:
    """Args:
    rig: the body of the character.
    plan: what it does.
    manner: how it holds itself besides its actions; None plays them as they are.
    """

    rig: Rig
    plan: Plan
    manner: Manner | None = None

    def bent(self, cue: Cue, time: float) -> Stance:
        motion, moment, bones = cue.motion, cue.moment(time), self.rig.skeleton.bones
        turns = {bone: motion.turn(bone, moment) for bone in bones}
        place = self.rig.hips + self.rig.leg_length * np.array(motion.shift(moment))
        if self.manner is not None and motion.loose:
            more = self.manner(time, walks=motion.speed > 0)
            if HIPS in motion.loose:
                place = place + self.rig.leg_length * more.hips
            turns |= {
                bone: further(bones[bone], turns[bone], turn)
                for bone, turn in more.turns.items()
                if bone in motion.loose
            }
        touch = current(motion.touches.get(HIPS, ()), moment)
        if touch is not None:
            place[1] += (1 - lifted(touch, moment)) * (self.rig.seat_height(turns) - place[1])
        return Stance(place, turns)

    def playing(self, time: float) -> list[tuple[Cue, float]]:
        """Returns the actions at a time, each with how far those before have gone over into it."""
        cues = self.plan.cues
        begun = [cues[0], *(cue for cue in cues[1:] if cue.starts <= time)]
        first, *others = [
            cue
            for index, cue in enumerate(begun)
            if all(time - later.starts < later.blend for later in begun[index + 1 :])
        ]
        return [(first, 1), *((cue, smooth((time - cue.starts) / cue.blend)) for cue in others)]

    def stance(self, time: float) -> Stance:
        (first, _), *others = self.playing(time)
        found = self.bent(first, time)
        for cue, part in others:
            found = mixed(found, self.bent(cue, time), part)
        return found

    def face(self, time: float) -> dict[str, float]:
        """Returns how strongly the actions show each shape key."""
        found: dict[str, float] = {}
        for cue, part in self.playing(time):
            shapes = cue.motion.shapes(cue.moment(time))
            found = {
                shape: (1 - part) * found.get(shape, 0) + part * shapes.get(shape, 0)
                for shape in {**found, **shapes}
            }
        return found

    def turned(self, time: float) -> Array:
        (heading,) = self.plan.headings.at(time)
        return rotation(0, heading, 0)

    def place(self, time: float) -> Array:
        x, z = self.plan.places.at(time)
        return np.array([x, 0, z])

    def swung(self, side: str, time: float) -> Foot:
        """Returns where the poses alone would put the foot, on the ground of the scene."""
        stance, turned = self.stance(time), self.turned(time)
        foot = self.rig.foot(side, stance.hips, stance.turns)
        return Foot(self.place(time) + turned @ foot.place, turned @ foot.turned)

    def planted(self, side: str, step: Step, time: float) -> Foot:
        """Args:
        side: the side of the foot.
        step: when and where the foot is on the ground.
        time: a time in between.

        Returns the foot, which stays where it stands while the character moves on, and rolls over
        its sole while it comes down and leaves.
        """
        pitch = self.swung(side, time).pitch * lifted(step, time)
        height, rolled = self.rig.legs[side].sole.touch(pitch)
        yaw = math.radians(step.yaw)
        x, z = step.x + rolled * math.sin(yaw), step.z + rolled * math.cos(yaw)
        return Foot(np.array([x, height, z]), rotation(pitch, step.yaw, 0))

    def foot(self, side: str, time: float) -> Foot:
        """Returns the foot on the ground, or on its way from where it left to where it lands."""
        steps = self.plan.steps.get(side, ())
        step = current(steps, time)
        if step is not None:
            return self.planted(side, step, time)

        def lack(step: Step, at: float) -> Array:
            return apart(self.swung(side, at), self.planted(side, step, at))

        swung = self.swung(side, time)
        if not steps:
            return swung
        begun = bisect_right([step.starts for step in steps], time)
        earlier, later = steps[:begun], steps[begun:]
        if not earlier:
            return brought(swung, lack(later[0], later[0].starts))
        before = earlier[-1]
        way = lack(before, before.ends)
        if later:
            after = later[0]
            leaves = max(before.ends, after.starts - LOWERS)
            part = smooth((time - leaves) / (after.starts - leaves))
            way = way + part * (lack(after, after.starts) - way)
            way[1] += after.arc * 4 * part * (1 - part)
        return brought(swung, way)

    def at(self, time: float) -> Shown:
        """Args:
        time: the time to show, in seconds.

        Returns where the character is and how it stands. A foot that points elsewhere than the
        body takes the knee with it beyond what the ankle turns.
        """
        stance, turned, place = self.stance(time), self.turned(time), self.place(time)
        feet: dict[str, Foot] = {}
        turns = dict(stance.turns)
        for side, limb in self.rig.skeleton.legs.items():
            foot = self.foot(side, time)
            feet[side] = Foot(turned.T @ (foot.place - place), turned.T @ foot.turned)
            poses = self.rig.foot(side, stance.hips, stance.turns)
            aside = math.degrees(apart(poses, feet[side])[4])
            x, y, z, twist = turns[limb.upper]
            low, high = self.rig.skeleton.bones[limb.upper].y
            knee = y + aside - min(ANKLE, max(-ANKLE, aside))
            turns[limb.upper] = (x, min(high, max(low, knee)), z, twist)
        (x, z), (heading,) = self.plan.places.at(time), self.plan.headings.at(time)
        return Shown((x, z), heading, posed(self.rig, replace(stance, turns=turns), feet))
