from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Mapping

type Span = tuple[float, float]
type Turn = tuple[float, float, float, float]

SIDES = ("left", "right")
JAW = "jaw"
TAIL = ("tail1", "tail2", "tail3", "tail4")
FIXED: Span = (0, 0)
FINGER: Span = (-90, 0)
THUMB: Span = (-35, 0)


@dataclass(frozen=True)
class Bone:
    """Args:
    parent: the bone it hangs on; None for the hips, which carry all others.
    x, y, z: how far it turns about the axes of the character, in degrees from its rest pose.
    twist: how far it turns about its own length, in degrees from its rest pose.
    """

    parent: str | None
    x: Span = FIXED
    y: Span = FIXED
    z: Span = FIXED
    twist: Span = FIXED


TRUNK = {
    "hips": Bone(None, x=(-30, 30), y=(-45, 45), z=(-20, 20)),
    "spine": Bone("hips", x=(-20, 35), y=(-25, 25), z=(-20, 20)),
    "chest": Bone("spine", x=(-15, 20), y=(-25, 25), z=(-15, 15)),
    "neck": Bone("chest", x=(-20, 25), y=(-35, 35), z=(-20, 20)),
    "head": Bone("neck", x=(-25, 25), y=(-45, 45), z=(-25, 25)),
}
LIMBS = {
    "Shoulder": Bone("chest", y=(-15, 15), z=(-10, 25)),
    "UpperArm": Bone("Shoulder", x=(-160, 50), y=(-60, 60), z=(-30, 110), twist=(-60, 60)),
    "LowerArm": Bone("UpperArm", x=(-135, 0), y=(-90, 45), z=(-45, 60), twist=(-80, 80)),
    "Hand": Bone("LowerArm", x=(-45, 45), y=(-30, 30), z=(-60, 60)),
    "Thumb": Bone("Hand", y=THUMB),
    "Index1": Bone("Hand", z=FINGER),
    "Index2": Bone("Index1", z=FINGER),
    "Middle1": Bone("Hand", z=FINGER),
    "Middle2": Bone("Middle1", z=FINGER),
    "Little1": Bone("Hand", z=FINGER),
    "Little2": Bone("Little1", z=FINGER),
    "UpperLeg": Bone("hips", x=(-120, 45), y=(-30, 40), z=(-10, 45)),
    "LowerLeg": Bone("UpperLeg", x=(0, 135)),
    "Foot": Bone("LowerLeg", x=(-45, 40), y=(-20, 20), z=(-15, 15)),
}
ANIMAL_TRUNK = {
    "hips": Bone(None, x=(-65, 40), y=(-45, 45), z=(-30, 30)),
    "spine": Bone("hips", x=(-30, 35), y=(-30, 30), z=(-30, 30)),
    "chest": Bone("spine", x=(-25, 30), y=(-25, 25), z=(-30, 30)),
    "neck": Bone("chest", x=(-60, 80), y=(-60, 60), z=(-40, 40)),
    "head": Bone("neck", x=(-50, 60), y=(-50, 50), z=(-40, 40)),
    JAW: Bone("head", x=(0, 35)),
    "tail1": Bone("hips", x=(-90, 60), y=(-60, 60)),
    "tail2": Bone("tail1", x=(-60, 60), y=(-45, 45)),
    "tail3": Bone("tail2", x=(-60, 60), y=(-45, 45)),
    "tail4": Bone("tail3", x=(-60, 60), y=(-45, 45)),
}
ANIMAL_LIMBS = {
    "Ear": Bone("head", x=(-75, 45), y=(-45, 45), z=(-45, 45)),
    "FrontShoulder": Bone("chest", x=(-45, 45)),
    "FrontUpper": Bone("FrontShoulder", x=(-110, 90), y=(-25, 25), z=(-35, 35)),
    "FrontLower": Bone("FrontUpper", x=(-140, 35)),
    "FrontPaw": Bone("FrontLower", x=(-90, 120), y=(-25, 25), z=(-35, 35)),
    "HindUpper": Bone("hips", x=(-120, 80), y=(-30, 40), z=(-35, 45)),
    "HindLower": Bone("HindUpper", x=(-75, 130)),
    "HindHock": Bone("HindLower", x=(-120, 90)),
    "HindPaw": Bone("HindHock", x=(-90, 90), y=(-35, 35), z=(-35, 35)),
}


def mirrored(span: Span) -> Span:
    return -span[1], -span[0]


def limb(side: str, bone: Bone, limbs: Mapping[str, Bone]) -> Bone:
    """Args:
    side: the side of the limb.
    bone: the bone as it is on the left side, hanging on a bone without its side.
    limbs: every bone that both sides have.
    """
    parent = f"{side}{bone.parent}" if bone.parent in limbs else bone.parent
    if side == "left":
        return replace(bone, parent=parent)
    return Bone(parent, bone.x, mirrored(bone.y), mirrored(bone.z), mirrored(bone.twist))


def paired(trunk: Mapping[str, Bone], limbs: Mapping[str, Bone]) -> dict[str, Bone]:
    return {**trunk} | {
        f"{side}{name}": limb(side, bone, limbs) for side in SIDES for name, bone in limbs.items()
    }


BONES = paired(TRUNK, LIMBS)

FEELINGS = ("happy", "sad", "surprised", "afraid", "determined")
RELAXED = "relaxed"
HAND_SHAPES = (RELAXED, "open", "pointing", "gripping")
MOUTHS = ("a", "b", "c", "d", "e", "f", "g", "h")
REST_MOUTH = "x"
PANT = "mouth/pant"
LIDS = ("closed", "half", "wide")
SHAPES = (
    *(f"mouth/{shape}" for shape in (*MOUTHS, *FEELINGS)),
    *(f"brows/{feeling}" for feeling in FEELINGS),
    *(f"eyes/{lids}" for lids in LIDS),
    *(f"look/{way}" for way in ("left", "right", "up", "down")),
)

BODY = "body"
SHADINGS = ("clean", "soft", "flat")
MOST_TRIANGLES = 100_000

STANCE: dict[str, Turn] = {"leftUpperArm": (0, 0, -25, 0), "rightUpperArm": (0, 0, 25, 0)}


@dataclass(frozen=True)
class Limb:
    """A leg by its bones.

    Args:
    upper, lower: the bones that bend until the foot is where it has to be.
    hock: the bone between them and the foot, which keeps the angle to the upper one that the poses
        have; None without one.
    foot: the bone that stands on the ground.
    elbow: whether the joint between the upper and the lower bone points backwards.
    """

    upper: str
    lower: str
    hock: str | None
    foot: str
    elbow: bool = False


Kind = Literal["two-legged", "four-legged"]


@dataclass(frozen=True)
class Skeleton:
    """Args:
    kind: what a character with it is called.
    trunk, limbs: the bones in the middle, and those that both sides have, without their side.
    bones: all of them, with their side.
    shapes: the shape keys that a model has.
    empties: the places on the body that a model names for what it holds and wears.
    hand_shapes: the hand shapes that a character defines.
    calls: the sounds that a character defines when it makes any.
    legs: the legs by their name.
    beats: the legs that leave the ground together while it turns on the spot, in turns.
    pivot: how fast it turns on the spot, in degrees per second.
    seat: the bones that may rest on the ground besides the feet.
    stance: how the limbs hang from their rest pose while nothing moves them.
    free: the bones that move on top of every action.
    sight: how far neck and head turn to look at something, to a side and up or down, in degrees.
    """

    kind: Kind
    trunk: dict[str, Bone]
    limbs: dict[str, Bone]
    bones: dict[str, Bone]
    shapes: tuple[str, ...]
    empties: tuple[str, ...]
    hand_shapes: tuple[str, ...]
    calls: tuple[str, ...]
    legs: dict[str, Limb]
    beats: tuple[tuple[str, ...], ...]
    pivot: float
    seat: tuple[str, ...]
    stance: dict[str, Turn]
    free: frozenset[str]
    sight: tuple[float, float]

    @property
    def feet(self) -> tuple[str, ...]:
        return tuple(leg.foot for leg in self.legs.values())


TWO_LEGGED: Kind = "two-legged"
FOUR_LEGGED: Kind = "four-legged"
FOLDERS: dict[Kind, str] = {TWO_LEGGED: "two_legged", FOUR_LEGGED: "four_legged"}


def front(side: str) -> Limb:
    upper, lower, paw = (f"{side}Front{part}" for part in ("Upper", "Lower", "Paw"))
    return Limb(upper, lower, None, paw, elbow=True)


def hind(side: str) -> Limb:
    upper, lower, hock, paw = (f"{side}Hind{part}" for part in ("Upper", "Lower", "Hock", "Paw"))
    return Limb(upper, lower, hock, paw)


SKELETONS: dict[Kind, Skeleton] = {
    TWO_LEGGED: Skeleton(
        TWO_LEGGED,
        TRUNK,
        LIMBS,
        BONES,
        SHAPES,
        empties=("leftGrip", "rightGrip"),
        hand_shapes=HAND_SHAPES,
        calls=(),
        legs={
            side: Limb(f"{side}UpperLeg", f"{side}LowerLeg", None, f"{side}Foot") for side in SIDES
        },
        beats=(("left",), ("right",)),
        pivot=200,
        seat=("hips", "leftUpperLeg", "rightUpperLeg"),
        stance=STANCE,
        free=frozenset(),
        sight=(60, 30),
    ),
    FOUR_LEGGED: Skeleton(
        FOUR_LEGGED,
        ANIMAL_TRUNK,
        ANIMAL_LIMBS,
        paired(ANIMAL_TRUNK, ANIMAL_LIMBS),
        (*SHAPES, PANT),
        empties=("mouthGrip", "collarRing"),
        hand_shapes=(),
        calls=("bark", "whine"),
        legs={f"{side}Front": front(side) for side in SIDES}
        | {f"{side}Hind": hind(side) for side in SIDES},
        beats=(("leftFront", "rightHind"), ("rightFront", "leftHind")),
        pivot=130,
        seat=("hips", "chest", "leftHindUpper", "rightHindUpper"),
        stance={},
        free=frozenset({*TAIL, "leftEar", "rightEar"}),
        sight=(90, 55),
    ),
}
