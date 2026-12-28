from __future__ import annotations

import math
from copy import copy
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.motion import Touch, flat
from animonio.character.figure.action.play import LOWERS, Course, Cue, Move, Plan, Step
from animonio.character.figure.action.travel import TICK, Route, closing, entry, trip
from animonio.character.figure.contract import FOUR_LEGGED

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from animonio.character.figure.action.motion import Motion
    from animonio.character.figure.action.play import Ride
    from animonio.character.figure.action.rig import Rig
    from animonio.character.figure.action.travel import Trip

    type Ground = tuple[float, float]
    type Standing = tuple[float, float, float]
    type Face = Callable[[Ground], float]
    type Chase = Callable[[Planner, float, float], Order | None]

ALWAYS = math.inf
BLEND = 0.35
RISING = 0.9
AHEAD = 0.15
LEAST_DEGREES = 2.0
LEAST_WAY = 0.02
ASIDE = 15.0
MOST_DEGREES = 210.0
BEAT = 0.24
SWING = 0.2
ARC = 0.1
AIRBORNE = 0.12
LANDS = 0.04
STRAYS = 0.05
TRAILS = 0.45
RISEN = 0.4


@dataclass(frozen=True)
class Order:
    """Args:
    starts: when it starts, in seconds.
    motion: the action to play, or the gait to the goal; None goes on as before.
    goal: the place to go to, in metres to the right and towards the viewer.
    face: gives the heading that the character takes at a place, in degrees; None keeps the one
        that was ordered before.
    route: how a four-legged character goes to the goal; None goes there in the gait of motion.
    chase: gives the next order of a character that follows another, from the time from which on
        and the one until which it can carry it out; None follows nobody.
    """

    starts: float
    motion: Motion | None
    goal: Ground | None
    face: Face | None
    route: Route | None = None
    chase: Chase | None = None


def direction(start: Ground, end: Ground) -> float:
    """Returns the heading from one place to another, in degrees from the viewer to the right."""
    return math.degrees(math.atan2(end[0] - start[0], end[1] - start[1]))


def aside(rig: Rig, motion: Motion, side: str, time: float) -> float:
    return motion.turn(rig.skeleton.legs[side].upper, time)[1]


def foothold(rig: Rig, side: str, touch: Touch, yaw: float, stands: Standing) -> Step:
    """Args:
    rig: the body of the character.
    side: the name of the leg.
    touch: when the foot is on the ground, in seconds of the scene, and how the action moves it.
    yaw: how far it points to the left of the character, in degrees.
    stands: where the character is while the foot rests, in metres, and its heading.
    """
    across, towards, heading = stands
    rest_x, _, rest_z = rig.places[rig.skeleton.legs[side].foot]
    x, z = rest_x + rig.leg_length * touch.left, rest_z + rig.leg_length * touch.ahead
    sine, cosine = math.sin(math.radians(heading)), math.cos(math.radians(heading))
    return Step(
        touch.starts,
        touch.flat,
        touch.rises,
        touch.ends,
        x=across + cosine * x + sine * z,
        z=towards - sine * x + cosine * z,
        yaw=heading + yaw,
        arc=0,
    )


def alone(rig: Rig, motion: Motion) -> Plan:
    """Returns the plan of one round of an action that nothing comes before or after."""
    length, speed = motion.length, motion.speed * rig.leg_length
    way = Move(-length, 3 * length, 0, (0, -speed * length), (0, 2 * speed * length))
    steps = {
        side: tuple(
            foothold(
                rig,
                side,
                touch,
                aside(rig, motion, side, touch.halfway),
                (0, speed * touch.halfway, 0),
            )
            for touch in motion.touches.get(limb.foot, ())
        )
        for side, limb in rig.skeleton.legs.items()
    }
    cue = Cue(-length if motion.loop else 0, motion, 0, 0)
    return Plan((cue,), Course((0, 0), (way,)), Course((0,), ()), steps, ())


class Planner:
    def __init__(self, rig: Rig, idle: Motion, since: float, place: Ground, face: Face) -> None:
        """Args:
        rig: the body of the character.
        idle: the action that it plays while nothing else is asked.
        since: how far into that action it starts, in seconds.
        place: where it stands first, in metres to the right and towards the viewer.
        face: gives the heading that it takes at a place, in degrees.
        """
        self.rig = rig
        self.idle = idle
        self.since = since
        self.place = place
        self.face = face
        self.heading = face(place)
        self.cues: list[Cue] = []
        self.places: list[Move | Ride] = []
        self.headings: list[Move | Ride] = []
        self.steps: dict[str, list[Step]]
        self.aims: list[tuple[float, float]] = []
        self.arrived = 0.0
        self.turned = 0.0
        self.chased: list[Order] = []

    def tried(self) -> Planner:
        """Returns another one that goes on from here without a trace in this one."""
        other = copy(self)
        other.cues, other.places, other.headings = [*self.cues], [*self.places], [*self.headings]
        other.steps = {side: [*steps] for side, steps in self.steps.items()}
        other.aims, other.chased = [*self.aims], [*self.chased]
        return other

    def stand(self, side: str, lands: float, place: Ground, heading: float) -> Step:
        touch = Touch(lands, lands, ALWAYS, ALWAYS, 0, 0)
        yaw = aside(self.rig, self.idle, side, 0)
        return foothold(self.rig, side, touch, yaw, (*place, heading))

    def lift(self, side: str, rises: float, ends: float) -> None:
        self.steps[side][-1] = replace(self.steps[side][-1], rises=rises, ends=ends)

    def start(self, motion: Motion, at: float) -> float:
        """Returns how long the body takes to go over into the action, in seconds."""
        before = self.cues[-1]
        since = self.since if motion is self.idle else 0
        way = math.dist(before.motion.shift(before.moment(at)), motion.shift(since))
        blend = BLEND + RISING * way
        self.cues.append(Cue(at, motion, since, blend))
        if motion.stands and not before.motion.stands:
            self.gather(at + max(AHEAD, blend * RISEN))
        return blend

    def gather(self, leaves: float) -> None:
        """Args:
        leaves: when the first of them leaves the ground, in seconds.

        Brings the feet back under the body from where a rest has put them.
        """
        leg = self.rig.leg_length
        for beat in self.rig.skeleton.beats:
            steps = {
                side: self.stand(side, leaves + SWING, self.place, self.heading) for side in beat
            }
            away = [
                side
                for side, step in steps.items()
                if math.dist((step.x, step.z), (self.steps[side][-1].x, self.steps[side][-1].z))
                > STRAYS * leg
            ]
            for side in away:
                self.lift(side, leaves, leaves)
                self.steps[side].append(replace(steps[side], arc=ARC * leg))
            if away:
                self.turned = leaves + SWING
                leaves += BEAT

    def rest(self, at: float) -> float:
        """Args:
        at: when the character is to do something else, in seconds.

        Returns the first time from then on at which all of its feet rest on the ground, and plans
        their steps until then.
        """
        cue = self.cues[-1]
        later = cue.starts - cue.since
        settled = cue.motion.settles(at - later)
        lowered = settled + later
        if not cue.motion.stands:
            for side, limb in self.rig.skeleton.legs.items():
                touches = cue.motion.unrolled(limb.foot, cue.since, settled)
                if not touches:
                    self.lift(side, cue.starts, cue.starts)
                for index, touch in enumerate(touches):
                    if index == 0:
                        self.lift(side, touch.rises + later, touch.ends + later)
                        continue
                    yaw = aside(self.rig, cue.motion, side, touch.halfway)
                    moved = touch.later(later)
                    step = foothold(self.rig, side, moved, yaw, (*self.place, self.heading))
                    self.steps[side].append(step)
                on_ground = cue.motion.touches.get(limb.foot, ())
                if not flat(on_ground, cue.motion.phase(settled)):
                    lowered = settled + later + LOWERS
                    self.steps[side].append(self.stand(side, lowered, self.place, self.heading))
                self.lift(side, ALWAYS, ALWAYS)
        return lowered

    def finish(self, before: float) -> None:
        """Lets an action that plays once go over to idle if it ends before then."""
        cue = self.cues[-1]
        ends = cue.starts + cue.motion.length
        if not cue.motion.lasting and ends < before:
            self.start(self.idle, self.rest(ends))

    def upright(self, at: float) -> float:
        """Returns when the character stands and can move its feet."""
        if self.cues[-1].motion.stands:
            return at
        return max(at + self.start(self.idle, at) - BLEND, self.turned)

    def towards(self, heading: float) -> float:
        """Args:
        heading: a direction, in degrees.

        Returns it as the heading that the character reaches by the shorter way, or past the viewer
        where both are nearly as long.
        """
        near = math.remainder(heading - self.heading, 360)
        ways = [way for way in (near, near - math.copysign(360, near)) if abs(way) <= MOST_DEGREES]
        facing = {way: math.cos(math.radians(self.heading + way / 2)) for way in ways}
        return self.heading + max(ways, key=lambda way: facing[way])

    def turn(self, at: float, heading: float) -> float:
        """Args:
        at: when the first foot leaves the ground, in seconds.
        heading: where the character turns to, in degrees.

        Returns when all feet stand again.
        """
        skeleton = self.rig.skeleton
        beats = math.ceil(abs(heading - self.heading) / skeleton.pivot / BEAT)
        lasts = beats * BEAT + SWING
        move = Move(at, lasts, SWING, (self.heading,), (heading,))
        sides = skeleton.beats if heading > self.heading else skeleton.beats[::-1]
        for beat in range(beats + 1):
            leaves = at + beat * BEAT
            lands = leaves + SWING
            (halfway,) = move.at(lands + BEAT - SWING / 2) if beat < beats - 1 else (heading,)
            for side in sides[beat % 2]:
                self.lift(side, leaves, leaves)
                step = self.stand(side, lands, self.place, halfway)
                self.steps[side].append(replace(step, arc=ARC * self.rig.leg_length))
        self.headings.append(move)
        self.heading = heading
        return at + lasts

    def walk(self, at: float, goal: Ground, heading: float, gait: Motion) -> float:
        """Args:
        at: when the first foot leaves the ground, in seconds.
        goal: where the character goes, in metres.
        heading: the direction that it goes in, in degrees.
        gait: the walk or the run of a character on two legs.

        Returns when both feet stand at the goal.
        """
        ramp = gait.length / 2
        speed = gait.speed * self.rig.leg_length
        lead = "leftFoot" if heading > self.heading else "rightFoot"
        since = next(touch.rises for touch in gait.touches[lead] if touch.starts >= 0)
        later = at - since
        arrives = since + ramp / 2 + math.dist(self.place, goal) / speed
        landings: list[tuple[str, Touch]] = []
        for side, limb in self.rig.skeleton.legs.items():
            stood, *others = gait.unrolled(limb.foot, since, arrives + gait.length)
            self.lift(side, stood.rises + later, stood.ends + later)
            landings += [(side, touch) for touch in others]
        landings.sort(key=lambda landing: landing[1].starts)
        last = next(index for index, (_, touch) in enumerate(landings) if touch.halfway >= arrives)
        walking, turning = (landings[index][1].halfway + ramp / 2 - since for index in (last, 0))
        way = Move(at, walking, ramp, self.place, goal)
        turns = Move(at, turning, ramp, (self.heading,), (heading,))
        for side, touch in landings[:last]:
            yaw, moved = aside(self.rig, gait, side, touch.halfway), touch.later(later)
            x, z = way.at(moved.halfway)
            (halfway,) = turns.at(moved.halfway)
            self.steps[side].append(foothold(self.rig, side, moved, yaw, (x, z, halfway)))
        for side, touch in landings[last : last + 2]:
            step = self.stand(side, touch.flat + later, goal, heading)
            self.steps[side].append(replace(step, starts=touch.starts + later))
        self.cues.append(Cue(at, gait, since, BLEND))
        self.places.append(way)
        self.headings.append(turns)
        self.place, self.heading = goal, heading
        _, closing = landings[last + 1]
        self.start(self.idle, closing.starts + later)
        return closing.flat + later

    def ahead(self, side: str, at: float, found: Trip) -> float:
        """Returns how far the last step of a foot is before its place at rest at a time, in leg
        lengths."""
        step = self.steps[side][-1]
        (x, z), (heading,) = found.places.at(at), found.headings.at(at)
        _, _, rests = self.rig.places[self.rig.skeleton.legs[side].foot]
        turned = math.radians(heading)
        ahead = math.sin(turned) * (step.x - x) + math.cos(turned) * (step.z - z)
        return float(ahead - rests) / self.rig.leg_length

    def trails(self, side: str, at: float, until: float, found: Trip) -> float:
        """Args:
        side: the side of a foot on the ground.
        at: from when on it can leave the ground, in seconds.
        until: when it does at the latest, in seconds.
        found: how the character goes.

        Returns when it leaves, before the body has gone on too far for the leg to reach it.
        """
        times = np.arange(at, until, TICK).tolist()
        return next((time for time in times if self.ahead(side, time, found) <= -TRAILS), until)

    def tread(self, gait: Motion, at: float, until: float, found: Trip) -> None:
        """Args:
        gait: the gait that starts.
        at: when it does, in seconds.
        until: when the next one does, in seconds.
        found: how the character goes.

        Goes over from the feet as they are into the gait, and plans every step that begins in it.
        """
        legs = self.rig.skeleton.legs
        feet = {
            limb.foot: self.ahead(side, at, found) if self.steps[side][-1].ends > at else None
            for side, limb in legs.items()
        }
        since = entry(gait, feet, found.speed(at + AIRBORNE) / self.rig.leg_length)
        self.cues.append(Cue(at, gait, since, BLEND))
        lasts = until - at  # pragma: no mutate
        for side, limb in legs.items():
            touches = [
                touch.later(at - since) for touch in gait.unrolled(limb.foot, since, since + lasts)
            ]
            last = self.steps[side][-1]
            free = max(at, last.flat)
            if last.ends > at:
                if touches and touches[0].starts < free + AIRBORNE:
                    first = touches.pop(0)
                    rises = self.trails(side, free, max(free, first.rises), found)
                    self.lift(side, rises, rises + first.ends - first.rises)
                else:
                    self.lift(side, free, free)
            free = self.steps[side][-1].ends + AIRBORNE
            for touch in touches:
                if touch.flat < free:
                    if touch.rises <= free + LANDS:
                        continue
                    touch = replace(touch, flat=free + LANDS)  # noqa: PLW2901
                touch = replace(touch, starts=max(free, touch.starts))  # noqa: PLW2901
                if touch.starts >= until:
                    break
                yaw = aside(self.rig, gait, side, touch.halfway - at + since)
                (x, z), (heading,) = (
                    course.at(touch.halfway) for course in (found.places, found.headings)
                )
                self.steps[side].append(foothold(self.rig, side, touch, yaw, (x, z, heading)))
                free = touch.ends

    def travel(self, at: float, route: Route) -> float:
        """Args:
        at: when the character sets off, in seconds.
        route: how it goes.

        Returns when all of its feet stand again, at the goal or as far as it came in time.
        """
        found = trip(route, self.place, at, self.heading, self.rig.leg_length)
        if found is None:
            return at
        stood = {side: len(steps) for side, steps in self.steps.items()}
        _, last = found.gaits[-1]
        gaits = [*found.gaits, (closing(found) + last.length, last)]
        for (starts, gait), (until, _) in pairwise(gaits):
            self.tread(gait, starts, until, found)
        (x, z), (heading,) = found.places.at(ALWAYS), found.headings.at(ALWAYS)
        self.place, self.heading = (x, z), heading
        arriving = []
        for side, steps in self.steps.items():
            index = next(
                index
                for index, step in enumerate(steps)
                if index >= stood[side] and step.flat + step.rises >= 2 * found.closes
            )
            step = self.stand(side, steps[index].flat, self.place, heading)
            arriving.append(replace(step, starts=steps[index].starts))
            steps[index:] = arriving[-1:]
        self.places.append(found.places)
        self.headings.append(found.headings)
        self.start(self.idle, max(step.starts for step in arriving))
        return max(step.flat for step in arriving)

    def go(self, at: float, goal: Ground, gait: Motion, route: Route | None = None) -> None:
        """Args:
        at: when the character sets off, in seconds.
        goal: where it goes, in metres.
        gait: the gait that it goes in.
        route: how it goes there on four legs; None goes straight and in that gait only.
        """
        route = route or Route((goal,), (gait,))
        at = self.upright(self.rest(at))
        heading = self.towards(direction(self.place, route.points[0]))
        around = heading - self.heading
        if abs(around) > LEAST_DEGREES:
            self.aims.append((at, heading))
            at += AHEAD
        if abs(around) > ASIDE:
            at = self.turn(at, heading)
        four = self.rig.skeleton.kind == FOUR_LEGGED
        arrived = self.travel(at, route) if four else self.walk(at, goal, heading, gait)
        self.arrived = self.turned = arrived

    def follow(self, at: float, chase: Chase, until: float) -> None:
        """Args:
        at: when the character starts to follow, in seconds.
        chase: gives what it does next.
        until: when it has to do something else, in seconds.
        """
        while (order := chase(self, at, until)) is not None:
            self.chased.append(order)
            self.carry(order, order.starts)
            self.act(max(order.starts, self.arrived), None)
            at = max(order.starts, self.turned)

    def carry(self, order: Order, at: float) -> None:
        """Goes where an order says, if it says so."""
        self.face = order.face or self.face
        if order.goal is None or order.motion is None:
            return
        if math.dist(self.place, order.goal) > LEAST_WAY:
            self.go(at, order.goal, order.motion, order.route)

    def act(self, at: float, motion: Motion | None) -> None:
        """Args:
        at: when the character acts, in seconds.
        motion: the action to play; None goes on as before while the character turns.
        """
        heading = self.towards(self.face(self.place))
        turns = abs(heading - self.heading) > LEAST_DEGREES
        before = self.cues[-1].motion
        kept = before if before.stands or before.lasting else self.idle
        played = motion or kept
        if not turns and motion is None:
            return
        at = self.rest(at)
        if turns:
            self.aims.append((at, heading))
            at = self.upright(at)
        if turns and not played.stands:
            at = self.turned = self.turn(at + AHEAD, heading)
        if motion is not None or played is not self.cues[-1].motion:
            self.start(played, at)
        if turns and played.stands:
            self.turned = self.turn(at + AHEAD, heading)

    def begin(self, orders: Sequence[Order]) -> None:
        """Args:
        orders: what the character already does in the first frame.
        """
        motion, since = self.idle, self.since
        for order in orders:
            if order.goal is None:
                self.face = order.face or self.face
                motion = order.motion or motion
        if motion is not self.idle:
            since = 0
        goal = next((order.goal for order in orders if order.goal is not None), None)
        self.heading = self.face(self.place) if goal is None else direction(self.place, goal)
        self.cues.append(Cue(-motion.length if motion.stays else 0, motion, since, 0))
        self.steps = {
            side: [self.stand(side, -ALWAYS, self.place, self.heading)]
            for side in self.rig.skeleton.legs
        }

    def plan(self, orders: Sequence[Order], until: float) -> Plan:
        """Args:
        orders: what the character does, in the order of time; one that starts at 0 without a goal
            is already done then.
        until: the end of the scene, in seconds.
        """
        self.begin([order for order in orders if order.starts <= 0])
        place, heading = self.place, self.heading
        rest = [order for order in orders if order.starts > 0 or order.goal or order.chase]
        for index, order in enumerate(rest):
            standing = order.goal is None and order.face is None
            ready = self.arrived if standing and self.stands(order.motion) else self.turned
            at = max(order.starts, ready, self.cues[-1].starts)
            if at >= until:
                break
            self.finish(at)
            self.carry(order, at)
            if order.chase is not None:
                ends = min([until, *(later.starts for later in rest[index + 1 :])])
                self.follow(at, order.chase, ends)
                continue
            if order.goal is None:
                self.act(at, order.motion)
                continue
            following = [
                later
                for later in rest[index + 1 :]
                if later.starts <= self.arrived and (later.goal or later.face)
            ]
            if not following:
                self.act(max(at, self.arrived), None)
        self.finish(until)
        self.rest(until)
        return Plan(
            tuple(self.cues),
            Course(place, tuple(self.places)),
            Course((heading,), tuple(self.headings)),
            {side: tuple(steps) for side, steps in self.steps.items()},
            tuple(self.aims),
        )

    def stands(self, motion: Motion | None) -> bool:
        return motion is not None and motion.stands and self.cues[-1].motion.stands
