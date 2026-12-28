from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.play import smooth
from animonio.character.figure.action.rig import rotation

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from animonio.character.figure.action.play import Shown
    from animonio.character.figure.contract import Skeleton, Turn
    from animonio.character.figure.glb import Point

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]
    type Aims = Sequence[tuple[float, float]]
    type Target = Callable[[float, Point], Point]

TRUNK = ("hips", "spine", "chest", "neck", "head")
CHEST = 2
SHARES = {"neck": 0.4, "head": 0.6}
SEEN = (20.0, 10.0)
HEAD_LATE = 0.08
HEAD_SECONDS = 0.4
EYE_SECONDS = 0.12
SIDEWAYS = 110.0
BEHIND = 150.0
EYE_REACH = (30.0, 20.0)
EYES = (("look/left", "look/right"), ("look/down", "look/up"))


@dataclass(frozen=True)
class Glance:
    """Args:
    starts: when the character begins to look there, in seconds; it already does at 0.
    target: gives the point it looks at from the time and the place of its own head, in metres;
        None looks ahead.
    """

    starts: float
    target: Target | None


@dataclass(frozen=True)
class Head:
    """Args:
    skeleton: the skeleton of the character.
    place: where the head begins, in metres.
    chest: how the chest that carries it is turned in the scene, as a rotation.
    """

    skeleton: Skeleton
    place: Point
    chest: Array


@dataclass(frozen=True)
class Gaze:
    """Args:
    turns: the turns of the neck and the head.
    eyes: how far the eyes look to each side, from 0 to 1, by the name of the shape key.
    """

    turns: dict[str, Turn]
    eyes: dict[str, float]


def carried(skeleton: Skeleton, bones: Mapping[str, Point], shown: Shown) -> Head:
    """Args:
    skeleton: the skeleton of the character.
    bones: where every bone starts at rest, in metres.
    shown: where the character is and how it stands.
    """
    turned = [rotation(0, shown.heading, 0)]
    place = np.array([shown.place[0], 0, shown.place[1]])
    place = place + turned[0] @ np.add(bones[TRUNK[0]], shown.posed.shift)
    for bone, following in pairwise(TRUNK):
        turned.append(turned[-1] @ rotation(*shown.posed.turns[bone][:3]))
        place = place + turned[-1] @ np.subtract(bones[following], bones[bone])
    x, y, z = place.tolist()
    return Head(skeleton, (x, y, z), turned[1 + CHEST])


def ahead(shown: Shown, aims: Aims, time: float, seconds: float) -> Array:
    """Args:
    shown: where the character is and how it stands.
    aims: when it means to turn and where to, in the order of time.
    time: the time to show, in seconds.
    seconds: how long the look takes to get there.

    Returns how far it looks to its left and down from where its body is turned, in degrees: to
    where it is about to turn.
    """
    begun = bisect_right([starts for starts, _ in aims], time)
    if not begun:
        return np.zeros(2)
    starts, heading = aims[begun - 1]
    return np.array([smooth((time - starts) / seconds) * (heading - shown.heading), 0])


def towards(head: Head, target: Point, own: Array) -> Array:
    """Args:
    head: the head and the chest that carries it.
    target: the point to look at, in metres.
    own: how far the action turns the head to its left and down, in degrees.

    Returns how far the head has to turn to see the point, or what the action does where the point
    lies behind the character.
    """
    x, y, z = head.chest.T @ np.subtract(target, head.place)
    yaw, pitch = math.degrees(math.atan2(x, z)), -math.degrees(math.atan2(y, math.hypot(x, z)))
    seen = 1 - smooth((abs(yaw) - SIDEWAYS) / (BEHIND - SIDEWAYS))
    return np.asarray(own + seen * (np.array([yaw, pitch]) - own))


def aimed(
    skeleton: Skeleton, turns: Mapping[str, Turn], own: Array, head: Array, eyes: Array
) -> Gaze:
    """Args:
    skeleton: the skeleton of the character.
    turns: the turns of the action.
    own: how far they turn the head to its left and down, in degrees.
    head, eyes: how far the head and the eyes are to turn, in degrees.
    """
    more = np.clip(head, np.negative(skeleton.sight), skeleton.sight) - own
    made: dict[str, Turn] = {}
    for bone, share in SHARES.items():
        x, y, z, twist = turns[bone]
        (down, up), (right, left) = skeleton.bones[bone].x, skeleton.bones[bone].y
        yaw, pitch = min(left, max(right, y + share * more[0])), x + share * more[1]
        made[bone] = (min(up, max(down, pitch)), float(yaw), z, twist)
    reached = np.array([sum(made[bone][axis] for bone in SHARES) for axis in (1, 0)])
    parts = np.clip((eyes - reached) / EYE_REACH, -1, 1).tolist()
    looks: dict[str, float] = {}
    for place, (more_name, less_name) in enumerate(EYES):
        looks |= {more_name: max(0.0, parts[place]), less_name: max(0.0, -parts[place])}
    return Gaze(made, looks)


def current(glances: Sequence[Glance], time: float) -> Sequence[Glance]:
    """Returns the glances that have begun, from the last one on that the head has come to."""
    begun = bisect_right(glances, max(0, time), key=lambda glance: glance.starts)
    come = bisect_right(
        glances, max(0, time - HEAD_LATE - HEAD_SECONDS), key=lambda glance: glance.starts
    )
    return glances[max(0, come - 1) : begun]


def gaze(head: Head, shown: Shown, aims: Aims, glances: Sequence[Glance], time: float) -> Gaze:
    """Args:
    head: the head and the chest that carries it.
    shown: where the character is and how it stands.
    aims: when it means to turn and where to, in the order of time.
    glances: where it looks, in the order of time.
    time: the time to show, in seconds.

    Returns how the neck, the head, and the eyes turn: the eyes first, and the head after them.
    """
    turns = shown.posed.turns
    own = np.array([sum(turns[bone][axis] for bone in SHARES) for axis in (1, 0)])
    late = time - HEAD_LATE
    head_way = own + ahead(shown, aims, late, HEAD_SECONDS)
    eye_way = own + ahead(shown, aims, time, EYE_SECONDS)
    first_head, first_eye = head_way, eye_way
    for glance in current(glances, time):
        head_goal, eye_goal = first_head, first_eye
        if glance.target is not None:
            eye_goal = towards(head, glance.target(time, head.place), own)
            head_goal = eye_goal - np.clip((eye_goal - own) / 2, np.negative(SEEN), SEEN)
        already = glance.starts <= 0
        turned = 1 if already else smooth((late - glance.starts) / HEAD_SECONDS)
        seen = 1 if already else smooth((time - glance.starts) / EYE_SECONDS)
        head_way = head_way + turned * (head_goal - head_way)
        eye_way = eye_way + seen * (eye_goal - eye_way)
    return aimed(head.skeleton, turns, own, head_way, eye_way)
