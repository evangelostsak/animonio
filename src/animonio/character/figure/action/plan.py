from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from animonio.character.figure.action.motion import OTHER, Touch
from animonio.character.figure.action.play import Course, Cue, Move, Plan, Step
from animonio.character.figure.contract import SIDES

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from animonio.character.figure.action.motion import Motion
    from animonio.character.figure.action.rig import Rig

    type Ground = tuple[float, float]
    type Standing = tuple[float, float, float]
    type Face = Callable[[Ground], float]

ALWAYS = math.inf
BLEND = 0.35
RISING = 0.9
AHEAD = 0.15
LEAST_DEGREES = 2.0
LEAST_WAY = 0.02
ASIDE = 15.0
MOST_DEGREES = 210.0
DEGREES_PER_SECOND = 200.0
BEAT = 0.24
SWING = 0.2
ARC = 0.1


@dataclass(frozen=True)
class Order:
    """Args:
    starts: when it starts, in seconds.
    motion: the action to play, or the gait to the goal; None goes on as before.
    goal: the place to go to, in metres to the right and towards the viewer.
    face: gives the heading that the character takes at a place, in degrees; None keeps the one
        that was ordered before.
    """

    starts: float
    motion: Motion | None
    goal: Ground | None
    face: Face | None


def direction(start: Ground, end: Ground) -> float:
    """Returns the heading from one place to another, in degrees from the viewer to the right."""
    return math.degrees(math.atan2(end[0] - start[0], end[1] - start[1]))


def aside(motion: Motion, side: str, time: float) -> float:
    return motion.turn(f"{side}UpperLeg", time)[1]


def foothold(rig: Rig, side: str, touch: Touch, yaw: float, stands: Standing) -> Step:
    """Args:
    rig: the body of the character.
    side: the side of the foot.
    touch: when the foot is on the ground, in seconds of the scene, and how the action moves it.
    yaw: how far it points to the left of the character, in degrees.
    stands: where the character is while the foot rests, in metres, and its heading.
    """
    across, towards, heading = stands
    rest_x, _, rest_z = rig.hips + rig.legs[side].ankle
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
                aside(motion, side, touch.halfway),
                (0, speed * touch.halfway, 0),
            )
            for touch in motion.touches.get(f"{side}Foot", ())
        )
        for side in SIDES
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
        self.places: list[Move] = []
        self.headings: list[Move] = []
        self.aims: list[tuple[float, float]] = []
        self.arrived = 0.0
        self.turned = 0.0

    def stand(self, side: str, lands: float, place: Ground, heading: float) -> Step:
        touch = Touch(lands, lands, ALWAYS, ALWAYS, 0, 0)
        return foothold(self.rig, side, touch, aside(self.idle, side, 0), (*place, heading))

    def lift(self, side: str, rises: float, ends: float) -> None:
        self.steps[side][-1] = replace(self.steps[side][-1], rises=rises, ends=ends)

    def start(self, motion: Motion, at: float) -> float:
        """Returns how long the body takes to go over into the action, in seconds."""
        before = self.cues[-1]
        since = self.since if motion is self.idle else 0
        way = math.dist(before.motion.shift(before.moment(at)), motion.shift(since))
        blend = BLEND + RISING * way
        self.cues.append(Cue(at, motion, since, blend))
        return blend

    def rest(self, at: float) -> float:
        """Args:
        at: when the character is to do something else, in seconds.

        Returns the first time from then on at which both of its feet rest on the ground, and plans
        their steps until then.
        """
        cue = self.cues[-1]
        later = cue.starts - cue.since
        settled = cue.motion.settles(at - later)
        if not cue.motion.stands:
            for side in SIDES:
                touches = cue.motion.unrolled(f"{side}Foot", cue.since, settled)
                for index, touch in enumerate(touches):
                    if index == 0:
                        self.lift(side, touch.rises + later, touch.ends + later)
                        continue
                    yaw = aside(cue.motion, side, touch.halfway)
                    moved = touch.later(later)
                    step = foothold(self.rig, side, moved, yaw, (*self.place, self.heading))
                    self.steps[side].append(step)
                self.lift(side, ALWAYS, ALWAYS)
        return settled + later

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
        return at + self.start(self.idle, at) - BLEND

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

        Returns when both feet stand again.
        """
        beats = math.ceil(abs(heading - self.heading) / DEGREES_PER_SECOND / BEAT)
        lasts = beats * BEAT + SWING
        move = Move(at, lasts, SWING, (self.heading,), (heading,))
        side = "left" if heading > self.heading else "right"
        for beat in range(beats + 1):
            leaves = at + beat * BEAT
            lands = leaves + SWING
            (halfway,) = move.at(lands + BEAT - SWING / 2) if beat < beats - 1 else (heading,)
            self.lift(side, leaves, leaves)
            step = self.stand(side, lands, self.place, halfway)
            self.steps[side].append(replace(step, arc=ARC * self.rig.leg_length))
            side = OTHER[side]
        self.headings.append(move)
        self.heading = heading
        return at + lasts

    def walk(self, at: float, goal: Ground, heading: float, gait: Motion) -> float:
        """Args:
        at: when the first foot leaves the ground, in seconds.
        goal: where the character goes, in metres.
        heading: the direction that it goes in, in degrees.
        gait: the walk or the run.

        Returns when both feet stand at the goal.
        """
        ramp = gait.length / 2
        speed = gait.speed * self.rig.leg_length
        lead = "leftFoot" if heading > self.heading else "rightFoot"
        since = next(touch.rises for touch in gait.touches[lead] if touch.starts >= 0)
        later = at - since
        arrives = since + ramp / 2 + math.dist(self.place, goal) / speed
        landings: list[tuple[str, Touch]] = []
        for side in SIDES:
            stood, *others = gait.unrolled(f"{side}Foot", since, arrives + gait.length)
            self.lift(side, stood.rises + later, stood.ends + later)
            landings += [(side, touch) for touch in others]
        landings.sort(key=lambda landing: landing[1].starts)
        last = next(index for index, (_, touch) in enumerate(landings) if touch.halfway >= arrives)
        walking, turning = (landings[index][1].halfway + ramp / 2 - since for index in (last, 0))
        way = Move(at, walking, ramp, self.place, goal)
        turns = Move(at, turning, ramp, (self.heading,), (heading,))
        for side, touch in landings[:last]:
            yaw, moved = aside(gait, side, touch.halfway), touch.later(later)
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

    def go(self, at: float, goal: Ground, gait: Motion) -> None:
        """Args:
        at: when the character sets off, in seconds.
        goal: where it goes, in metres.
        gait: the walk or the run.
        """
        at = self.upright(self.rest(at))
        heading = self.towards(direction(self.place, goal))
        around = heading - self.heading
        if abs(around) > LEAST_DEGREES:
            self.aims.append((at, heading))
            at += AHEAD
        if abs(around) > ASIDE:
            at = self.turn(at, heading)
        self.arrived = self.turned = self.walk(at, goal, heading, gait)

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
            since = motion.length if motion.stays else 0
        goal = next((order.goal for order in orders if order.goal is not None), None)
        self.heading = self.face(self.place) if goal is None else direction(self.place, goal)
        self.cues.append(Cue(0, motion, since, 0))
        self.steps: dict[str, list[Step]] = {
            side: [self.stand(side, -ALWAYS, self.place, self.heading)] for side in SIDES
        }

    def plan(self, orders: Sequence[Order], until: float) -> Plan:
        """Args:
        orders: what the character does, in the order of time; one that starts at 0 without a goal
            is already done then.
        until: the end of the scene, in seconds.
        """
        self.begin([order for order in orders if order.starts <= 0])
        place, heading = self.place, self.heading
        rest = [order for order in orders if order.starts > 0 or order.goal is not None]
        for index, order in enumerate(rest):
            standing = order.goal is None and order.face is None
            ready = self.arrived if standing and self.stands(order.motion) else self.turned
            at = max(order.starts, ready, self.cues[-1].starts)
            if at >= until:
                break
            self.finish(at)
            self.face = order.face or self.face
            if order.goal is None:
                self.act(at, order.motion)
                continue
            if order.motion is not None and math.dist(self.place, order.goal) > LEAST_WAY:
                self.go(at, order.goal, order.motion)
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
