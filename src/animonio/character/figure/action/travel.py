from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.play import Ride, smooth

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from animonio.character.figure.action.motion import Motion, Touch

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]
    type Ground = tuple[float, float]

TICK = 1 / 60
GRAIN = 0.02
CORNER = 0.6
GATHERS = 6.0
BRAKES = 8.0
SPINS = 1.8
SLOWEST = 0.02
CLOSE = 0.12
KEEPS = 24
LONGEST = 36_000
SHORTEST = 3
FAR = 1.5
NEAR = 1.1
SLACK = 0.15
DAWDLES = 0.4
TURNS = 0.5
PHASES = 32
LIFTS = 0.15
LIFTING = LIFTS**2
HANGING = 0.4**2


@dataclass(frozen=True)
class Route:
    """Args:
    points: where it leads, in metres to the right and towards the viewer; the last is the goal.
    gaits: the gaits that it may be gone in, from the slowest to the fastest.
    lead: where somebody is who is followed, at a time in seconds; None when nobody is.
    keeps: how far behind them the character stays, in metres.
    until: when the character has to stand again, in seconds.
    """

    points: tuple[Ground, ...]
    gaits: tuple[Motion, ...]
    lead: Callable[[float], Ground] | None = None
    keeps: float = 0
    until: float = math.inf


@dataclass(frozen=True)
class Trip:
    """Args:
    places: where the character is, in metres to the right and towards the viewer.
    headings: how far it is turned from the viewer to the right of the picture, in degrees.
    speeds: how fast it is at each of their times, in metres per second.
    gaits: when it changes to each of its gaits, in seconds, in the order of time.
    closes: when it is so near its goal that a foot that comes down can stay, in seconds.
    """

    places: Ride
    headings: Ride
    speeds: Array
    gaits: tuple[tuple[float, Motion], ...]
    closes: float

    def speed(self, time: float) -> float:
        return float(np.interp(time, self.places.times, self.speeds))


def rounded(points: Sequence[Ground]) -> Array:
    """Returns places along a way with rounded corners, a grain apart."""
    corners = [np.array(point) for point in points]
    ways = [corners[0]]
    for number, corner in enumerate(corners[1:-1]):
        come, goes = corner - corners[number], corners[number + 2] - corner
        cut = min(CORNER, *(float(np.linalg.norm(way)) / 2 for way in (come, goes)))
        first = corner - cut * come / np.linalg.norm(come)
        last = corner + cut * goes / np.linalg.norm(goes)
        parts = np.linspace(0, 1, 1 + math.ceil(2 * cut / GRAIN))[:, None]
        bow = (1 - parts) ** 2 * first + 2 * parts * (1 - parts) * corner + parts**2 * last
        ways += list(bow)
    ways.append(corners[-1])
    return np.vstack(
        [
            ways[0],
            *(
                np.linspace(start, end, 1 + math.ceil(float(np.linalg.norm(end - start)) / GRAIN))[
                    1:
                ]
                for start, end in pairwise(ways)
            ),
        ]
    )


def pace(route: Route, level: int, gap: float) -> int:
    """Returns the number of the gait that suits how far the character is behind somebody."""
    if gap > FAR * route.keeps + SLACK:
        return min(level + 1, len(route.gaits) - 1)
    return max(level - 1, 0) if gap < NEAR * route.keeps else level


def shown(speeds: Sequence[float], level: int, speed: float) -> int:
    """Returns the number of the gait that suits a speed: the next one from halfway to its own."""
    halfway = [(slower + faster) / 2 for slower, faster in pairwise(speeds)]
    least = sum(speed > one for one in halfway)
    most = sum(speed >= one * (1 - LIFTS) for one in halfway)
    return max(least, min(level, most))


def ridden(route: Route, way: Array, at: float, heading: float, leg: float) -> Trip:
    """Args:
    route: the route.
    way: places along it.
    at: when the character sets off, in seconds.
    heading: how it stands then, in degrees.
    leg: the length of its legs, in metres.
    """
    steps = np.linalg.norm(np.diff(way, axis=0), axis=1)
    along = np.concatenate([[0], steps.cumsum()])
    points = np.diff(way, axis=0)
    aims = np.unwrap(np.arctan2(points[:, 0], points[:, 1]))
    middles = (along[1:] + along[:-1]) / 2
    speeds = [gait.speed * leg for gait in route.gaits]
    length, brakes = float(along[-1]), 2 * BRAKES * leg
    bends = np.abs(np.diff(aims)) / np.diff(middles)
    slows = np.append(SPINS / np.maximum(bends, SPINS / speeds[-1]), 0)
    eases = np.minimum.accumulate((slows**2 + brakes * along[1:])[::-1])[::-1]
    spins = np.concatenate([[0], np.abs(np.diff(aims)).cumsum()])
    level = 0 if route.lead else len(speeds) - 1
    seen, changed, chosen = 0, 0, 0
    time, gone, speed = at, 0.0, 0.0
    gaits, rows = [(at, route.gaits[0])], [(at, 0.0, 0.0)]
    for tick in range(1, LONGEST):
        if length - gone <= SLOWEST * leg:
            break
        aim = speeds[level]
        if route.lead:
            here = (np.interp(gone, along, way[:, 0]), np.interp(gone, along, way[:, 1]))
            gap = math.dist(here, route.lead(time))
            if tick - chosen > KEEPS and (wanted := pace(route, level, gap)) != level:
                level, chosen = wanted, tick
            aim = speeds[level] * min(1, max(DAWDLES, gap / route.keeps))
        coming = int(np.searchsorted(along[1:-1], gone))
        aim = min(aim, math.sqrt(eases[coming] - brakes * gone))
        speed = min(max(aim, speed - BRAKES * leg * TICK), speed + GATHERS * leg * TICK)
        spun = np.interp(gone, middles, spins) + SPINS * TICK
        speed = min(speed, (float(np.interp(spun, spins, middles, right=length)) - gone) / TICK)
        time, gone = time + TICK, min(length, gone + speed * TICK)
        rows.append((time, gone, speed))
        if tick - changed >= KEEPS and (suits := shown(speeds, seen, speed)) != seen:
            seen, changed = suits, tick
            gaits.append((time, route.gaits[seen]))
    times, ways, fast = np.array([*rows, (time + TICK, length, 0.0)]).T
    places = np.column_stack([np.interp(ways, along, way[:, place]) for place in (0, 1)])
    first = math.degrees(aims[0])
    apart = math.remainder(heading - first, 360)
    left = np.array([apart * (1 - smooth((one - at) / TURNS)) for one in times])
    turned = np.degrees(np.interp(ways, middles, aims)) + (heading - apart - first) + left
    closes = float(times[int((ways >= length - CLOSE * leg).argmax())])
    return Trip(Ride(times, places), Ride(times, turned[:, None]), fast, tuple(gaits), closes)


def trip(route: Route, place: Ground, at: float, heading: float, leg: float) -> Trip | None:
    """Args:
    route: the route.
    place: where the character stands, in metres.
    at: when it sets off, in seconds.
    heading: how it stands then, in degrees.
    leg: the length of its legs, in metres.

    Returns how it goes, only so far that it can stand in time, or None when it cannot go at all.
    """
    way = rounded((place, *route.points))
    whole = ridden(route, way, at, heading, leg)
    if closing(whole) <= route.until:
        return whole

    def late(places: int) -> bool:
        return closing(ridden(route, way[:places], at, heading, leg)) > route.until

    sizes = range(SHORTEST, len(way))
    fitting = bisect_left(sizes, True, key=late)  # noqa: FBT003
    if fitting == 0:
        return None
    return ridden(route, way[: sizes[fitting - 1]], at, heading, leg)


def closing(found: Trip) -> float:
    """Returns when all feet stand at the end of a trip at the latest, in seconds."""
    _, last = found.gaits[-1]
    return found.closes + last.length


def cost(touches: Sequence[Touch], ahead: float | None, moment: float, speed: float) -> float:
    """Args:
    touches: when the foot is on the ground in a gait.
    ahead: how far it is before its place at rest now, in leg lengths; None in the air.
    moment: how far into the gait it starts, in seconds.
    speed: how fast the character is, in leg lengths per second.

    Returns how badly the foot fits, as the square of a way in leg lengths.
    """
    stands = next((one for one in touches if one.starts <= moment <= one.ends), None)
    if ahead is None:
        return 0 if stands is None else HANGING
    if stands is None:
        return LIFTING + max(0, ahead) ** 2
    return (ahead - stands.ahead - speed * (stands.halfway - moment)) ** 2


def entry(gait: Motion, feet: Mapping[str, float | None], speed: float) -> float:
    """Args:
    gait: a gait.
    feet: how far each foot on the ground is before its place at rest, in leg lengths, by its bone;
        None for one in the air.
    speed: how fast the character is, in leg lengths per second.

    Returns how far into the gait it starts, in seconds, so that its feet have the shortest way.
    """

    def total(moment: float) -> float:
        return sum(cost(gait.touches[bone], ahead, moment, speed) for bone, ahead in feet.items())

    return min((gait.length * number / PHASES for number in range(PHASES)), key=total)
