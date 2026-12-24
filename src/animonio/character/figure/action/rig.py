from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.contract import SIDES

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from animonio.character.figure.contract import Turn
    from animonio.character.figure.glb import Point

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

HIPS = "hips"
SEAT = (HIPS, "leftUpperLeg", "rightUpperLeg")
REACH = 0.998


def rotation(x: float, y: float, z: float) -> Array:
    """Args:
    x, y, z: degrees about the axes of the character, in the order y, x, z of the contract.
    """
    (sx, sy, sz), (cx, cy, cz) = np.sin(np.radians([x, y, z])), np.cos(np.radians([x, y, z]))
    return np.array(
        [
            [cy * cz + sy * sx * sz, sy * sx * cz - cy * sz, sy * cx],
            [cx * sz, cx * cz, -sx],
            [cy * sx * sz - sy * cz, sy * sz + cy * sx * cz, cy * cx],
        ]
    )


def angles(turned: Array) -> tuple[float, float, float]:
    x = math.asin(min(1.0, max(-1.0, -turned[1, 2])))
    y = math.atan2(turned[0, 2], turned[2, 2])
    z = math.atan2(turned[1, 0], turned[1, 1])
    return math.degrees(x), math.degrees(y), math.degrees(z)


def about(axis: Array) -> Array:
    """Args:
    axis: the axis of a rotation, as long as its angle in radians.
    """
    angle = float(np.linalg.norm(axis))
    if angle == 0:
        return np.eye(3)
    x, y, z = axis / angle
    across = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.asarray(
        np.eye(3) + math.sin(angle) * across + (1 - math.cos(angle)) * across @ across
    )


def axis(turned: Array) -> Array:
    """Returns the axis of a rotation of less than half a turn, as long as its angle in radians."""
    skewed = (turned - turned.T) / 2
    found = np.array([skewed[2, 1], skewed[0, 2], skewed[1, 0]])
    sine = float(np.linalg.norm(found))
    return found * math.atan2(sine, (turned.trace() - 1) / 2) / sine if sine > 0 else found


def hull(points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """Args:
    points: points of the sole seen from the side, each as forwards and upwards.

    Returns the corners of the lower edge around all of them, from the heel to the toes.
    """
    corners: list[tuple[float, float]] = []
    for ahead, up in sorted(set(points)):
        while len(corners) > 1:
            (first, low), (second, high) = corners[-2:]
            if (second - first) * (up - low) > (high - low) * (ahead - first):
                break
            corners.pop()
        corners.append((ahead, up))
    return corners


@dataclass(frozen=True)
class Sole:
    """Args:
    ahead, up: the corners of its lower edge seen from the side, from the ankle, heel first.
    along: how far each corner is along that edge from where the foot stands on when it is flat.
    """

    ahead: Array
    up: Array
    along: Array

    def touch(self, pitch: float) -> tuple[float, float]:
        """Args:
        pitch: how far the foot is tipped onto its toes, in degrees.

        Returns how high the ankle is above the ground that the sole just touches, and how far
        forwards it is once the sole has rolled there from lying flat without sliding.
        """
        turned = math.radians(pitch)
        heights = self.up * math.cos(turned) - self.ahead * math.sin(turned)
        lowest = int(heights.argmin())
        forwards = self.up[lowest] * math.sin(turned) + self.ahead[lowest] * math.cos(turned)
        return -float(heights[lowest]), float(self.along[lowest] - forwards)


def sole(points: Sequence[tuple[float, float]]) -> Sole:
    ahead, up = np.array(hull(points)).T
    stretch = np.concatenate([[0], np.hypot(np.diff(ahead), np.diff(up)).cumsum()])
    stands = int(up.argmin())
    return Sole(ahead, up, stretch - stretch[stands] + ahead[stands])


@dataclass(frozen=True)
class Leg:
    """Args:
    hip: where the leg begins, from the hips.
    thigh: from there to the knee.
    shin: from the knee to the ankle.
    foot: the points around the foot, from the ankle.
    sole: the sole of the foot.
    """

    hip: Array
    thigh: Array
    shin: Array
    foot: Array
    sole: Sole

    @property
    def ankle(self) -> Array:
        return self.hip + self.thigh + self.shin

    @property
    def length(self) -> float:
        return float(np.linalg.norm(self.thigh) + np.linalg.norm(self.shin))

    @property
    def straight(self) -> float:
        """How many degrees the knee turns from its rest until the leg is straight."""
        (_, up, ahead), (_, lower_up, lower_ahead) = self.thigh, self.shin
        across = ahead * lower_up - up * lower_ahead
        return max(0.0, math.degrees(math.atan2(across, up * lower_up + ahead * lower_ahead)))

    def end(self, knee: float) -> Array:
        return np.asarray(self.thigh + rotation(knee, 0, 0) @ self.shin)

    @property
    def longest(self) -> float:
        return REACH * float(np.linalg.norm(self.end(self.straight)))

    def solve(self, target: Array, yaw: float) -> tuple[Turn, Turn]:
        """Args:
        target: where the ankle has to be, from the hip in the frame of the hips.
        yaw: how far the knee points aside, in degrees.

        Returns the turns of the upper and the lower leg.
        """
        (across, up, ahead), (lower_across, lower_up, lower_ahead) = self.thigh, self.shin
        along = up * lower_up + ahead * lower_ahead
        aside = ahead * lower_up - up * lower_ahead
        wanted = target @ target - self.thigh @ self.thigh - self.shin @ self.shin
        share = (wanted / 2 - across * lower_across) / math.hypot(along, aside)
        bend = math.degrees(math.atan2(aside, along) + math.acos(min(1.0, max(-1.0, share))))
        knee = max(0.0, bend)
        x, y, z = self.end(knee)
        aim_x, aim_y, aim_z = rotation(0, -yaw, 0) @ target
        width = math.hypot(x, y)
        roll = -math.acos(min(1.0, max(-1.0, aim_x / width))) - math.atan2(y, x)
        raised = x * math.sin(roll) + y * math.cos(roll)
        pitch = math.degrees(math.atan2(aim_z, aim_y) - math.atan2(z, raised))
        return (math.remainder(pitch, 360), yaw, math.degrees(roll), 0), (knee, 0, 0, 0)


@dataclass(frozen=True)
class Foot:
    """Args:
    place: where the ankle is, in metres.
    turned: how the foot is turned against the ground, as a rotation.
    """

    place: Array
    turned: Array

    @property
    def pitch(self) -> float:
        """How far it is tipped onto its toes, in degrees, beyond a right angle as well."""
        return math.degrees(math.atan2(-self.turned[1, 2], self.turned[1, 1]))


def apart(one: Foot, other: Foot) -> Array:
    """Returns what brings one foot to the other: metres, and the axis of a rotation."""
    return np.concatenate([other.place - one.place, axis(other.turned @ one.turned.T)])


def brought(foot: Foot, way: Array) -> Foot:
    return Foot(foot.place + way[:3], about(way[3:]) @ foot.turned)


@dataclass(frozen=True)
class Rig:
    """Args:
    hips: where the hips are at rest, in metres.
    legs: the legs by their side.
    seat: the surface around the seat, from the bone it follows most, by that bone.
    """

    hips: Array
    legs: dict[str, Leg]
    seat: dict[str, Array]

    @property
    def leg_length(self) -> float:
        return sum(leg.length for leg in self.legs.values()) / len(self.legs)

    def foot(self, side: str, hips: Array, turns: Mapping[str, Turn]) -> Foot:
        """Args:
        side: the side of the foot.
        hips: where the hips are, in metres.
        turns: the turns of the hips and of the leg.
        """
        leg = self.legs[side]
        waist = rotation(*turns[HIPS][:3])
        upper = waist @ rotation(*turns[f"{side}UpperLeg"][:3])
        lower = upper @ rotation(*turns[f"{side}LowerLeg"][:3])
        place = hips + waist @ leg.hip + upper @ leg.thigh + lower @ leg.shin
        return Foot(place, lower @ rotation(*turns[f"{side}Foot"][:3]))

    def landed(self, side: str, foot: Foot) -> Foot:
        """Returns the foot, lifted as far as a part of it would be below the ground."""
        lowest = float((self.legs[side].foot @ foot.turned[1]).min())
        x, y, z = foot.place
        return Foot(np.array([x, max(y, -lowest), z]), foot.turned)

    def leg_turns(
        self, side: str, hips: Array, foot: Foot, turns: Mapping[str, Turn]
    ) -> dict[str, Turn]:
        """Args:
        side: the side of the leg.
        hips: where the hips are, in metres.
        foot: where the foot has to be.
        turns: the turns of the hips and of the upper leg, whose yaw is kept.

        Returns the turns of the leg that put the foot there.
        """
        leg = self.legs[side]
        waist = rotation(*turns[HIPS][:3])
        target = waist.T @ (foot.place - hips) - leg.hip
        upper, lower = leg.solve(target, turns[f"{side}UpperLeg"][1])
        above = waist @ rotation(*upper[:3]) @ rotation(*lower[:3])
        return {
            f"{side}UpperLeg": upper,
            f"{side}LowerLeg": lower,
            f"{side}Foot": (*angles(above.T @ foot.turned), 0),
        }

    def drop(self, side: str, hips: Array, foot: Foot, waist: Turn) -> float:
        """Args:
        side: the side of the leg.
        hips: where the hips are, in metres.
        foot: where the foot has to be.
        waist: the turn of the hips.

        Returns how far the hips have to sink until the leg reaches the foot, in metres.
        """
        leg = self.legs[side]
        x, y, z = hips + rotation(*waist[:3]) @ leg.hip - foot.place
        below = math.sqrt(max(0.0, leg.longest**2 - x**2 - z**2))
        return max(0.0, float(y) - below)

    def seat_height(self, turns: Mapping[str, Turn]) -> float:
        """Args:
        turns: the turns of the hips and of the upper legs.

        Returns how high the hips are above the ground that they sit on, in metres.
        """
        waist = rotation(*turns[HIPS][:3])
        heights = []
        for bone, points in self.seat.items():
            turned, start = waist, np.zeros(3)
            if bone != HIPS:
                turned = waist @ rotation(*turns[bone][:3])
                start = waist @ self.legs[bone.removesuffix("UpperLeg")].hip
            heights.append(float((points @ turned.T + start)[:, 1].min()))
        return -min(heights)


def rig(bones: Mapping[str, Point], surface: Mapping[str, Array]) -> Rig:
    """Args:
    bones: where every bone starts at rest, in metres.
    surface: the vertices that follow each bone most at rest, in metres. A foot without any stands
        on the ground below its ankle, and a seat without any is where its bone starts.
    """
    places = {name: np.array(place) for name, place in bones.items()}
    legs = {}
    for side in SIDES:
        hip, knee, ankle = (places[f"{side}{bone}"] for bone in ("UpperLeg", "LowerLeg", "Foot"))
        below = np.array([[ankle[0], 0, ankle[2]]])
        points = surface.get(f"{side}Foot", below) - ankle
        legs[side] = Leg(
            hip=hip - places[HIPS],
            thigh=knee - hip,
            shin=ankle - knee,
            foot=points,
            sole=sole([(float(ahead), float(up)) for _, up, ahead in points]),
        )
    seat = {bone: surface.get(bone, places[bone][None]) - places[bone] for bone in SEAT}
    return Rig(places[HIPS], legs, seat)
