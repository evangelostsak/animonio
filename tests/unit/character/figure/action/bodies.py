from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from animonio.character.figure.action.files import LIBRARY, Shelf
from animonio.character.figure.action.play import Posed
from animonio.character.figure.action.rig import Rig, rig
from animonio.character.figure.contract import (
    FOUR_LEGGED,
    SIDES,
    SKELETONS,
    TWO_LEGGED,
    Skeleton,
    Turn,
)
from animonio.character.figure.definition import Hand

type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]
type Point = tuple[float, float, float]

SHELF = Shelf(LIBRARY, None)
HANDS = {
    "relaxed": Hand(thumb=5, index=10, middle=15, little=20),
    "open": Hand(thumb=0, index=1, middle=2, little=3),
    "pointing": Hand(thumb=30, index=0, middle=80, little=85),
    "gripping": Hand(thumb=35, index=70, middle=75, little=80),
}
STILL: Turn = (0, 0, 0, 0)
ANKLE = 0.06
SOLE = ((-0.05, 0.015), (-0.04, 0), (0.07, 0), (0.1, 0.012), (0.11, 0.03), (0, 0.05))
SPINE: dict[str, Point] = {
    "hips": (0, 0.4, -0.15),
    "spine": (0, 0.405, -0.06),
    "chest": (0, 0.405, 0.06),
}
LEGS: dict[str, Point] = {
    "FrontShoulder": (0.062, 0.44, 0.11),
    "FrontUpper": (0.07, 0.335, 0.175),
    "FrontLower": (0.07, 0.225, 0.125),
    "FrontPaw": (0.07, 0.085, 0.14),
    "HindUpper": (0.066, 0.385, -0.15),
    "HindLower": (0.076, 0.25, -0.085),
    "HindHock": (0.072, 0.145, -0.195),
    "HindPaw": (0.072, 0.055, -0.18),
}
PAW = ((-0.033, 0.012), (-0.025, 0), (0.055, 0), (0.068, 0.02))
AXES = {"x": (1, 2), "y": (2, 0), "z": (0, 1)}


def given[Value](value: Value | None) -> Value:
    if value is None:
        message = "expected a value"
        raise AssertionError(message)
    return value


def about(axis: str, degrees: float) -> Array:
    """Args:
    axis: x to the left, y upwards, or z forwards.
    degrees: how far to turn.
    """
    first, second = AXES[axis]
    sine, cosine = np.sin(np.radians(degrees)), np.cos(np.radians(degrees))
    turned = np.eye(3)
    turned[first, first] = turned[second, second] = cosine
    turned[second, first], turned[first, second] = sine, -sine
    return turned


def turning(turn: Turn) -> Array:
    x, y, z, _ = turn
    return np.asarray(about("y", y) @ about("x", x) @ about("z", z))


@dataclass(frozen=True)
class Build:
    """Args:
    bones: where the hips and the bones that carry the legs start at rest, in metres.
    surface: the points around them at rest, in metres.
    skeleton: the skeleton that the bones belong to.
    """

    bones: dict[str, Point]
    surface: dict[str, Array]
    skeleton: Skeleton = SKELETONS[TWO_LEGGED]

    @property
    def rig(self) -> Rig:
        return rig(self.skeleton, self.bones, self.surface)

    def points(self, bone: str, shift: Point, turns: Mapping[str, Turn]) -> Array:
        """Returns where the points around a bone are in a pose."""
        chain = [bone]
        while (parent := self.skeleton.bones[chain[0]].parent) is not None:
            chain.insert(0, parent)
        places = {name: np.array(place) for name, place in self.bones.items()}
        place, turned = places["hips"] + shift, turning(turns.get("hips", STILL))
        for parent, child in pairwise(chain):
            place = place + turned @ (places[child] - places[parent])
            turned = turned @ turning(turns.get(child, STILL))
        return np.asarray((self.surface[bone] - places[bone]) @ turned.T + place)

    def foot(self, side: str, posed: Posed) -> Array:
        return self.points(self.skeleton.legs[side].foot, posed.shift, posed.turns)


def build(
    scale: float = 1, thigh: float = 1, shin: float = 1, wide: float = 1, long: float = 1
) -> Build:
    """Args:
    scale: how large the character is, as a share of one with legs of 40 cm.
    thigh, shin: how long the parts of its legs are, as shares of 20 cm.
    wide: how far its hips are from the middle, as a share of 6 cm.
    long: how long its feet are, as a share of 16 cm.
    """
    knee = ANKLE + 0.2 * shin
    hip = knee + 0.2 * thigh
    bones: dict[str, Point] = {"hips": (0, hip + 0.01, 0)}
    seat = [(0.05, hip - 0.05, -0.05), (-0.05, hip - 0.05, -0.05), (0, hip + 0.1, 0)]
    surface = {"hips": np.array(seat)}
    for side, sign in zip(SIDES, (1, -1), strict=True):
        across = 0.06 * wide
        bones |= {
            f"{side}UpperLeg": (sign * across, hip, 0),
            f"{side}LowerLeg": (sign * (across + 0.004), knee, 0.004),
            f"{side}Foot": (sign * (across + 0.006), ANKLE, -0.004),
        }
        ankle = sign * (across + 0.006)
        sole = [(ankle + x, up, ahead * long - 0.004) for x in (-0.03, 0.03) for ahead, up in SOLE]
        surface[f"{side}Foot"] = np.array(sole)
        back = [(sign * across, hip - 0.02, ahead) for ahead in (-0.05, 0.05)]
        surface[f"{side}UpperLeg"] = np.array(back)
    return Build(
        {name: (scale * x, scale * y, scale * z) for name, (x, y, z) in bones.items()},
        {name: scale * points for name, points in surface.items()},
    )


def dog(scale: float = 1, tall: float = 1, long: float = 1, wide: float = 1) -> Build:
    """Args:
    scale: how large the animal is, as a share of one whose hips are 40 cm high.
    tall, long, wide: how much taller, longer, and wider it is than one of its size.
    """
    bones = SPINE | {
        f"{side}{part}": (sign * x, y, z)
        for side, sign in zip(SIDES, (1, -1), strict=True)
        for part, (x, y, z) in LEGS.items()
    }
    surface = {
        "hips": np.array([(0, 0.302, -0.09), (0.06, 0.34, -0.21), (-0.06, 0.34, -0.21)]),
        "chest": np.array([(0, 0.292, 0.13), (0, 0.35, 0.19)]),
    }
    for side, sign in zip(SIDES, (1, -1), strict=True):
        surface[f"{side}HindUpper"] = np.array(
            [(sign * 0.075, 0.252, -0.115), (sign * 0.1, 0.35, -0.19)]
        )
        for paw in ("FrontPaw", "HindPaw"):
            across, _, ankle = LEGS[paw]
            surface[f"{side}{paw}"] = np.array(
                [
                    (sign * (across + x), up, ankle + ahead)
                    for x in (-0.02, 0.02)
                    for ahead, up in PAW
                ]
            )
    size = scale * np.array([wide, tall, long])
    return Build(
        {name: (x * size[0], y * size[1], z * size[2]) for name, (x, y, z) in bones.items()},
        {name: points * size for name, points in surface.items()},
        SKELETONS[FOUR_LEGGED],
    )
