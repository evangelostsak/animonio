from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import cached_property
from itertools import islice
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.plan import Order
from animonio.character.figure.action.play import Course
from animonio.character.figure.action.travel import Route
from animonio.character.figure.contract import BODY, FOUR_LEGGED
from animonio.character.figure.files import read_model
from animonio.environment.definition import Thing
from animonio.stages.compose.schedule import between

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from animonio.character.figure.action.plan import Planner
    from animonio.character.figure.action.play import Plan
    from animonio.stages.compose.acting.direct import Role, Scenery
    from animonio.stages.compose.acting.space import Ground

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]
    type Way = tuple[float, tuple[Ground, ...]]

RATE = 12
THICK = 0.16
TRUNK = 0.12
WIDEST = 0.4
CIRCLES = 4
FARTHEST = 1.25
SLACK = 0.15
CLEAR = 0.05
NEARS = 0.05
FORESEES = 3.0
LEAST_SECONDS = 1.0
REACTS = (0.15, 0.45)
WAITS = (0.0, 0.8, 1.6)
ANGLES = (100.0, 130.0, 70.0, 155.0, 180.0, 45.0)
WIDER = (0.0, 0.25, 0.5)
VIAS = (0.7, 1.1)
TRIED = 18
INSIDE = 0.3
STILL = 1e-4
AGAINST = 40.0


@dataclass(frozen=True)
class Print:
    """What somebody covers of the ground, as circles along the middle.

    Args:
    middles: how far before the place of the character the middle of each circle is, in metres.
    half: how far each of them reaches, in metres.
    """

    middles: Array
    half: float

    def at(self, places: Array, headings: Array) -> Array:
        """Args:
        places: where the character is, one row for each time, in metres.
        headings: how far it is turned then, in degrees.

        Returns the middle of every circle at every time.
        """
        turned = np.radians(headings)
        ways = np.stack([np.sin(turned), np.cos(turned)], axis=1)
        return np.asarray(places[:, None] + self.middles[None, :, None] * ways[:, None])


def footprint(role: Role) -> Print:
    figure = role.figure
    boxes = read_model(figure.model).boxes
    worn = [boxes[group] for group in figure.wardrobe.worn(role.outfit)]
    if figure.skeleton.kind != FOUR_LEGGED:
        return Print(np.zeros(1), THICK * max(box.high[1] for box in worn))
    half = boxes[BODY].high[0]
    back, front = min(box.low[2] for box in worn), max(box.high[2] for box in worn)
    return Print(np.linspace(back + half, front - half, CIRCLES), half)


@dataclass(frozen=True)
class Trial:
    """Args:
    order: what the companion may do next.
    gap: how far it stays from everybody at the nearest, in metres; less than 0 when it touches.
    """

    order: Order
    gap: float


class Chase:
    def __init__(
        self,
        scenery: Scenery,
        number: int,
        who: int,
        distance: float,
        plans: Mapping[int, Plan],
    ) -> None:
        """Args:
        scenery: the scene.
        number: the number of the element of the companion.
        who: that of the character that it follows.
        distance: how far it stays from that character, in metres.
        plans: what everybody does whom it has to make way for.
        """
        self.scenery, self.number, self.who = scenery, number, who
        self.role = scenery.roles[number]
        self.distance = distance
        self.plans = plans
        self.chance = scenery.life.chance(number, f"follows {who}")
        self.gaits = scenery.gaits(number)
        self.shape = footprint(self.role)

    @cached_property
    def times(self) -> Array:
        """The times at which it watches the others, in seconds since it came on screen."""
        return np.arange(math.ceil((self.role.leaves - self.role.enters) * RATE) + 1) / RATE

    def lead(self, time: float) -> Ground:
        """Returns where the character that it follows is, in metres."""
        since = self.role.enters - self.scenery.roles[self.who].enters
        x, z = self.plans[self.who].places.at(time + since)
        return x, z

    @cached_property
    def track(self) -> Array:
        return np.array([self.lead(time) for time in self.times])

    @cached_property
    def moving(self) -> Array:
        """Whether that character goes on from each time to the next one."""
        ways = np.linalg.norm(np.diff(self.track, axis=0, append=self.track[-1:]), axis=1)
        return np.asarray(ways > STILL)

    @cached_property
    def keeps(self) -> Array:
        """How far it stays from that character at each time, as its situation has it."""
        changes = self.scenery.settings(self.who, FOUR_LEGGED)
        starts = np.array([since for since, _ in changes]) - self.role.enters
        nears = np.array([situation.following.distance for _, situation in changes])
        return np.asarray(self.distance * nears[np.searchsorted(starts, self.times, "right") - 1])

    @cached_property
    def others(self) -> list[tuple[Array, float]]:
        """The circles of everybody else at each time, far away while they are not on screen, and
        how far they reach."""
        found = []
        for number, plan in self.plans.items():
            role = self.scenery.roles[number]
            since = self.role.enters - role.enters
            shape = footprint(role)
            places = np.array([plan.places.at(time + since) for time in self.times])
            headings = np.array([plan.headings.at(time + since)[0] for time in self.times])
            circles = shape.at(places, headings)
            now = self.times + self.role.enters
            circles[(now < role.enters) | (now >= role.leaves)] = math.inf
            found.append((circles, shape.half))
        for spot in self.scenery.spots.values():
            if isinstance(spot, Thing) and spot.lift == 0:
                middle = np.array([[[spot.across, -spot.depth]]])
                half = min(WIDEST, TRUNK * spot.height)
                found.append((np.repeat(middle, len(self.times), axis=0), half))
        return found

    def gaps(self, circles: Array, first: int) -> Array:
        """Args:
        circles: the circles of the companion, one row for each time.
        first: the number of the first of these times.

        Returns how far it is from the nearest of the others at each of them, in metres.
        """
        found = np.full(len(circles), math.inf)
        for others, half in self.others:
            there = others[first : first + len(circles)]
            apart = np.linalg.norm(circles[:, :, None] - there[:, None], axis=-1)
            found = np.minimum(found, apart.min(axis=(1, 2)) - half - self.shape.half)
        return found

    def index(self, time: float) -> int:
        return min(len(self.times) - 1, max(0, math.ceil(time * RATE)))

    def due(self, planner: Planner, at: float, until: float) -> Iterator[tuple[int, bool]]:
        """Args:
        planner: what it does until then.
        at: from when on it can go somewhere, in seconds.
        until: when it has to do something else, in seconds.

        Returns when it falls too far behind or stands in the way of somebody, by the number of the
        time, with whether it is in the way.
        """
        first, last = self.index(at), self.index(until - LEAST_SECONDS)
        rows = len(self.times) - first
        standing = np.tile(np.array(planner.place), (rows, 1))
        gaps = self.gaps(self.shape.at(standing, np.full(rows, planner.heading)), first)
        apart = np.linalg.norm(self.track[first:] - standing, axis=1)
        far = apart > FARTHEST * self.keeps[first:] + SLACK
        soon = round(FORESEES * RATE)
        for number in range(last - first):
            coming = gaps[number : number + soon].min()
            if coming < CLEAR and coming < gaps[number] - NEARS:
                yield first + number, True
            elif far[number]:
                yield first + number, False

    def rest(self, index: int) -> int:
        """Returns the number of the time at which the character that it follows stands next."""
        return index + int(np.argmin(self.moving[index:]))

    def spots(self, planner: Planner, stands: int, keep: float) -> Iterator[Ground]:
        """Args:
        planner: what the companion does until then.
        stands: the number of the time at which the character that it follows stands.
        keep: how far it stays away, in metres.

        Returns where it may stand beside or behind that character, the best place first: on the
        side on which it already is.
        """
        x, z = self.track[stands].tolist()
        since = self.role.enters - self.scenery.roles[self.who].enters
        (heading,) = self.plans[self.who].headings.at(float(self.times[stands]) + since)
        turned = math.radians(heading)
        across = planner.place[0] - x, planner.place[1] - z
        left = across[0] * math.cos(turned) - across[1] * math.sin(turned)
        own = 1 if left > 0 else -1
        ahead = float(self.shape.middles[-1])
        for wider in WIDER:
            for side in (own, -own):
                for angle in ANGLES:
                    way = math.radians(heading + side * angle)
                    away = max(keep, ahead * abs(math.cos(math.radians(angle)))) + wider
                    spot = x + away * math.sin(way), z + away * math.cos(way)
                    stays = self.shape.at(np.array([spot]), np.array([heading]))
                    if self.inside(spot) and self.gaps(stays, stands)[0] >= CLEAR:
                        yield spot

    def inside(self, spot: Ground) -> bool:
        """Returns whether a place lies within the environment, if there is one."""
        if self.scenery.around is None:
            return True
        edges = self.scenery.around.edges
        x, z = spot
        return (
            INSIDE - edges.left <= x <= edges.right - INSIDE
            and INSIDE - edges.back <= z <= edges.front - INSIDE
        )

    def arrival(self, planner: Planner, order: Order, faces: float, at: float) -> Trial:
        """Args:
        planner: what the companion does until it has arrived.
        order: how it got there.
        faces: where it turns to there, in degrees.
        at: from when on it could go, in seconds.

        Returns what comes of it until a while after it has turned.
        """
        other = planner.tried()
        other.face = lambda _: faces
        other.act(max(order.starts, other.arrived), None)
        first, last = self.index(at), self.index(other.turned + FORESEES)
        now = self.times[first : last + 1]
        places = Course(other.places[0].at(0), tuple(other.places))
        headings = Course(other.headings[0].at(0), tuple(other.headings))
        went = np.array([places.at(time) for time in now])
        turned = np.array([headings.at(time)[0] for time in now])
        gap = float(self.gaps(self.shape.at(went, turned), first).min())
        return Trial(replace(order, face=other.face), gap)

    def tried(
        self, planner: Planner, at: float, way: Way, keep: float, ends: float
    ) -> Trial | None:
        """Args:
        planner: what the companion does until then.
        at: from when on it can go, in seconds.
        way: how long it waits before it does, and the way that it goes.
        keep: how far it stays from the character that it follows, in metres.
        ends: when it may go on from there, in seconds.

        Returns what comes of it until a while after it has arrived, or None when it cannot go.
        """
        wait, points = way
        starts = at + wait
        route = Route(points, self.gaits, self.lead, keep, ends)
        order = Order(starts, self.gaits[0], points[-1], None, route)
        other = planner.tried()
        other.carry(order, starts)
        if other.place == planner.place:
            return None
        since = self.role.enters - self.scenery.roles[self.who].enters
        (theirs,) = self.plans[self.who].headings.at(other.arrived + since)
        against = abs(math.remainder(other.heading - theirs, 360)) > AGAINST
        facings = (theirs, other.heading) if against else (other.heading,)
        trials = [self.arrival(other, order, faces, at) for faces in facings]
        return max(trials, key=lambda trial: min(CLEAR, trial.gap))

    def ways(self, planner: Planner, spot: Ground, index: int) -> Iterator[Way]:
        """Returns the ways to a place, each with how long the companion waits before it goes: the
        straight one first, then later, then around the character that it follows."""
        for wait in WAITS:
            yield wait, (spot,)
        x, z = self.track[index].tolist()
        goes = np.subtract(spot, planner.place)
        long = float(np.linalg.norm(goes))
        if long > STILL:
            across = goes[1] / long, -goes[0] / long
            for away in VIAS:
                for side in (1, -1):
                    via = x + side * away * across[0], z + side * away * across[1]
                    if self.inside(via):
                        yield 0, (via, spot)

    def __call__(self, planner: Planner, at: float, until: float) -> Order | None:
        """Args:
        planner: what the companion does until then.
        at: from when on it can do something else, in seconds.
        until: when it has to, in seconds.

        Returns how it goes to a place near the character that it follows as soon as it has to, on
        a way that is clear of everybody or, where there is none, as clear as it gets; None when it
        stays where it is.
        """
        blocked = 0
        ends = math.inf if until >= self.role.leaves - self.role.enters else until
        for index, crowded in self.due(planner, at, until):
            if index < blocked:
                continue
            starts = max(at, float(self.times[index]))
            starts += 0 if crowded else between(self.chance, REACTS)
            stands = self.rest(index)
            keep = float(self.keeps[stands])
            best: Trial | None = None
            for spot in islice(self.spots(planner, stands, keep), TRIED):
                for way in self.ways(planner, spot, index):
                    if starts + way[0] >= until:
                        continue
                    trial = self.tried(planner, starts, way, keep, ends)
                    if trial is not None and (best is None or trial.gap > best.gap):
                        best = trial
                    if best is not None and best.gap >= CLEAR:
                        return best.order
            if best is not None:
                return best.order
            blocked = index + RATE
        return None
