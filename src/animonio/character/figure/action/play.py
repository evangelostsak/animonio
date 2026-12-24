from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.rig import HIPS, Foot, apart, brought, rotation
from animonio.character.figure.contract import BONES, SIDES

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.character.figure.action.motion import Motion, Touch
    from animonio.character.figure.action.rig import Rig
    from animonio.character.figure.contract import Turn

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]


@dataclass(frozen=True)
class Stance:
    """Args:
    hips: where the hips are, in metres.
    turns: the turn of every bone; those of the legs are only where the feet come from.
    feet: where the feet are, by their side.
    """

    hips: Array
    turns: dict[str, Turn]
    feet: dict[str, Foot]


@dataclass(frozen=True)
class Posed:
    """Args:
    shift: how far the hips are from where they are at rest, in metres.
    turns: the turn of every bone, in degrees.
    """

    shift: tuple[float, float, float]
    turns: dict[str, Turn]


@dataclass(frozen=True)
class Cue:
    """Args:
    starts: when the action starts, in seconds.
    motion: the action.
    """

    starts: float
    motion: Motion


def smooth(part: float) -> float:
    kept = min(1.0, max(0.0, part))
    return kept * kept * (3 - 2 * kept)


def lifted(touch: Touch, time: float) -> float:
    if time < touch.flat:
        return 1 - smooth((time - touch.starts) / (touch.flat - touch.starts))
    if time > touch.rises:
        return smooth((time - touch.rises) / (touch.ends - touch.rises))
    return 0


def current(touches: Sequence[Touch], time: float) -> Touch | None:
    return next((touch for touch in touches if touch.starts <= time <= touch.ends), None)


@dataclass(frozen=True)
class Player:
    """Args:
    rig: the body of the character.
    motion: the action that it plays.
    """

    rig: Rig
    motion: Motion

    def hips(self, time: float, turns: dict[str, Turn]) -> Array:
        place = self.rig.hips + self.rig.leg_length * np.array(self.motion.shift(time))
        touch = current(self.motion.touches.get(HIPS, ()), time)
        if touch is not None:
            place[1] += (1 - lifted(touch, time)) * (self.rig.seat_height(turns) - place[1])
        return place

    def swung(self, side: str, time: float) -> Foot:
        named = (HIPS, "leftUpperLeg", "rightUpperLeg", f"{side}LowerLeg", f"{side}Foot")
        turns = {bone: self.motion.turn(bone, time) for bone in named}
        return self.rig.foot(side, self.hips(time, turns), turns)

    def planted(self, side: str, touch: Touch, time: float) -> Foot:
        """Args:
        side: the side of the foot.
        touch: when the foot is on the ground.
        time: a time in between.

        Returns the foot, which stays where it stands while the character moves on, points where the
        upper leg points halfway, and rolls over its sole while it comes down and leaves.
        """
        leg = self.rig.legs[side]
        pitch = self.swung(side, time).pitch * lifted(touch, time)
        _, yaw, _, _ = self.motion.turn(f"{side}UpperLeg", touch.halfway)
        height, rolled = leg.sole.touch(pitch)
        passed = self.motion.speed * (time - touch.halfway)
        x, _, z = self.rig.hips + leg.ankle
        x += self.rig.leg_length * touch.left + rolled * math.sin(math.radians(yaw))
        z += self.rig.leg_length * (touch.ahead - passed) + rolled * math.cos(math.radians(yaw))
        return Foot(np.array([x, height, z]), rotation(pitch, yaw, 0))

    def foot(self, side: str, time: float) -> Foot:
        """Returns the foot on the ground, or on its way from where it left to where it lands."""
        touches = self.motion.touches.get(f"{side}Foot", ())
        touch = current(touches, time)
        if touch is not None:
            return self.planted(side, touch, time)

        def lack(touch: Touch, at: float) -> Array:
            return apart(self.swung(side, at), self.planted(side, touch, at))

        swung = self.swung(side, time)
        if not touches:
            return swung
        begun = bisect_right([touch.starts for touch in touches], time)
        earlier, later = touches[:begun], touches[begun:]
        if not earlier:
            return brought(swung, lack(later[0], later[0].starts))
        before = earlier[-1]
        way = lack(before, before.ends)
        if later:
            part = smooth((time - before.ends) / (later[0].starts - before.ends))
            way = way + part * (lack(later[0], later[0].starts) - way)
        return brought(swung, way)

    def stance(self, time: float) -> Stance:
        moment = self.motion.phase(time)
        turns = {bone: self.motion.turn(bone, moment) for bone in BONES}
        return Stance(
            self.hips(moment, turns), turns, {side: self.foot(side, moment) for side in SIDES}
        )


def mixed(first: Stance, second: Stance, part: float) -> Stance:
    turns: dict[str, Turn] = {}
    for bone, start in first.turns.items():
        end = second.turns[bone]
        x, y, z, twist = (one + part * (end[place] - one) for place, one in enumerate(start))
        turns[bone] = (x, y, z, twist)
    feet = {
        side: brought(foot, part * apart(foot, second.feet[side]))
        for side, foot in first.feet.items()
    }
    return Stance(first.hips + part * (second.hips - first.hips), turns, feet)


def posed(rig: Rig, stance: Stance) -> Posed:
    """Returns the pose that puts both feet where they are, without a leg beyond its length."""
    waist = stance.turns[HIPS]
    feet = {side: rig.landed(side, foot) for side, foot in stance.feet.items()}
    sinks = max(rig.drop(side, stance.hips, foot, waist) for side, foot in feet.items())
    hips = stance.hips - np.array([0, sinks, 0])
    turns = dict(stance.turns)
    for side, foot in feet.items():
        turns |= rig.leg_turns(side, hips, foot, stance.turns)
    x, y, z = (hips - rig.hips).tolist()
    return Posed((x, y, z), turns)


def perform(rig: Rig, cues: Sequence[Cue], blend: float, time: float) -> Posed:
    """Args:
    rig: the body of the character.
    cues: the actions in the order in which they start.
    blend: how long one action goes over into the next one, in seconds.
    time: the time to show, in seconds.
    """
    first, *others = cues
    found = Player(rig, first.motion).stance(max(0.0, time - first.starts))
    for cue in others[: bisect_right([cue.starts for cue in others], time)]:
        since = time - cue.starts
        found = mixed(found, Player(rig, cue.motion).stance(since), smooth(since / blend))
    return posed(rig, found)
