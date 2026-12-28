from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING

from animonio.character.figure.action.plan import direction
from animonio.spec.acts import AHEAD, VIEWER
from animonio.stages.compose.acting.lively.life import Deed, clear, later, likely, within
from animonio.stages.compose.acting.lively.moves import HALF, PAUSES, pick, shown
from animonio.stages.compose.schedule import between

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from animonio.character.figure.action.play import Plan
    from animonio.stages.compose.acting.direct import Role, Scenery
    from animonio.stages.compose.acting.lively.life import Span, Toward
    from animonio.stages.compose.acting.space import Ground

DELAY = (0.15, 0.5)
LISTENS = (1.5, 4.0)
RESTS = (0.6, 1.6)
FOLLOWS = (1.0, 2.5)
GLANCES = (0.7, 2.2)
APART = 0.2
SEEN = 100.0
NEAR = 3.0
CHECKED = 0.25
AROUND = (25.0, 70.0)
UP = (-0.6, 1.0)
AWAY = 4.0
BEFORE = (-20.0, 20.0)
GROUND = 0.9
DOWN = -0.8


@dataclass(frozen=True)
class Look:
    """Args:
    deed: when the character glances there.
    toward: the number of an element, the viewer, or a point in metres whose height counts from its
        eyes.
    """

    deed: Deed
    toward: Toward


def blocked(role: Role, plan: Plan) -> list[Span]:
    """Returns when the author says where the character looks or what it plays, or when a small
    movement holds its head, in seconds. An action that stays leaves the head free once it has come
    to its last pose."""
    asked = [
        (one.starts - role.enters, one.act.look) for one in role.begun if one.act.look is not None
    ]
    found = [
        (starts, ends)
        for (starts, look), (ends, _) in pairwise([*asked, (math.inf, AHEAD)])
        if look != AHEAD
    ]
    for cue, ends in shown(plan):
        if "head" not in cue.motion.loose:
            done = cue.starts + cue.motion.length - cue.since
            found.append((cue.starts, min(done, ends) if cue.motion.stays else ends))
    return found


@dataclass(frozen=True)
class Watcher:
    """Args:
    scenery: the scene.
    number: the number of the element of the character that looks.
    plans: what every 3D character of the scene does.
    """

    scenery: Scenery
    number: int
    plans: Mapping[int, Plan]

    @property
    def role(self) -> Role:
        return self.scenery.roles[self.number]

    @property
    def leaves(self) -> float:
        return self.role.leaves - self.role.enters

    def spot(self, number: int, time: float) -> Ground:
        """Returns where a character is, at a time since this one came on screen, in metres."""
        since = self.role.enters - self.scenery.roles[number].enters
        x, z = self.plans[number].places.at(time + since)
        return x, z

    def others(self, time: float) -> list[int]:
        """Returns the others that are on screen at a time."""
        now = time + self.role.enters
        return [
            number
            for number, role in self.scenery.roles.items()
            if number != self.number and role.enters <= now < role.leaves
        ]

    def sees(self, toward: Toward, time: float) -> bool:
        """Returns whether its neck lets it look there from how it stands."""
        own = self.spot(self.number, time)
        if isinstance(toward, str):
            goal = self.scenery.frontal(own)
        elif isinstance(toward, int):
            goal = direction(own, self.spot(toward, time))
        else:
            goal = direction(own, (toward[0], toward[2]))
        (heading,) = self.plans[self.number].headings.at(time)
        return abs(math.remainder(goal - heading, 360)) <= SEEN

    def toward(self, number: int, starts: float, lasts: float, because: str | None) -> Look:
        return Look(Deed(starts, lasts, f"looks at {self.scenery.label(number)}", because), number)

    def reacting(self) -> Iterator[Look]:
        """Returns a look at whatever it reacts to."""
        for one in self.scenery.reactions(self.number):
            if isinstance(one.toward, int):
                yield self.toward(one.toward, one.starts, one.lasts, one.because)
            else:
                deed = Deed(one.starts, one.lasts, "looks where the sound came from", one.because)
                yield Look(deed, one.toward)

    def listening(self) -> Iterator[Look]:
        """Returns looks at everybody who speaks, with pauses in between."""
        chance = self.scenery.life.chance(self.number, "listening")
        for speech in self.scenery.life.speeches:
            time = max(speech.starts - self.role.enters, 0) + between(chance, DELAY)
            ends = min(speech.ends - self.role.enters, self.leaves)
            while within(time, ends):
                lasts = between(chance, LISTENS)
                for number in self.others(time):
                    if self.scenery.roles[number].element.character == speech.speaker:
                        because = f"{self.scenery.label(number)} speaks"
                        yield self.toward(number, time, lasts, because)
                time = later(time, lasts + between(chance, RESTS))

    def following(self) -> Iterator[Look]:
        """Returns a look at everybody who walks or runs by, once for each way."""
        chance = self.scenery.life.chance(self.number, "following")
        for number, plan in self.plans.items():
            since = self.scenery.roles[number].enters - self.role.enters
            for index, cue in enumerate(plan.cues):
                if number == self.number or cue.motion.speed == 0:
                    continue
                delay, lasts = between(chance, DELAY), between(chance, FOLLOWS)
                ends = plan.cues[index + 1].starts
                times = (
                    cue.starts + since + delay + CHECKED * step
                    for step in range(math.ceil((ends - cue.starts) / CHECKED))
                )
                for time in times:
                    seen = within(time, self.leaves) and number in self.others(time)
                    if seen and self.near(number, time):
                        because = f"{self.scenery.label(number)} moves"
                        yield self.toward(number, time, lasts, because)
                        break

    def near(self, number: int, time: float) -> bool:
        apart = math.dist(self.spot(self.number, time), self.spot(number, time))
        return apart <= NEAR and self.sees(number, time)

    def beside(self, time: float, aside: float, away: float, up: float) -> Toward:
        """Args:
        time: when it looks there, in seconds.
        aside: how far to its left, in degrees.
        away: how far from it, in metres.
        up: how far above its eyes, in metres.
        """
        x, z = self.spot(self.number, time)
        (heading,) = self.plans[self.number].headings.at(time)
        turned = math.radians(heading + aside)
        return x + away * math.sin(turned), up, z + away * math.cos(turned)

    def wandering(self) -> Iterator[Look]:
        """Returns the glances for no reason, as its situation has them."""
        chance = self.scenery.life.chance(self.number, "wandering")
        bearing = self.scenery.bearings[self.number]
        time = between(chance, PAUSES) * bearing.at(0).glances.every
        while within(time, self.leaves):
            glances, others = bearing.at(time).glances, self.others(time)
            shares = {
                VIEWER: glances.viewer,
                "others": glances.others if others else 0,
                "around": glances.around,
                "ground": glances.ground,
            }
            leader = self.scenery.leader(self.number, time)
            if leader is not None and leader in others:
                now = time + self.role.enters
                shares["leader"] = glances.others * self.scenery.closeness(leader, now).glances
            lasts, sign = between(chance, GLANCES), 1 if likely(chance, HALF) else -1
            aside, up = between(chance, AROUND), between(chance, UP)
            before, other = between(chance, BEFORE), chance.random()
            kind = pick(chance, shares)
            if kind in {"others", "leader"}:
                whom = [one for one in others if kind == "others" or one == leader]
                yield self.toward(whom[int(other * len(whom))], time, lasts, None)
            else:
                aims: dict[str, tuple[str, Toward]] = {
                    VIEWER: ("looks at the viewer", VIEWER),
                    "around": ("looks around", self.beside(time, sign * aside, AWAY, up)),
                    "ground": ("looks at the ground", self.beside(time, before, GROUND, DOWN)),
                }
                does, toward = aims[kind]
                yield Look(Deed(time, lasts, does, None), toward)
            time = later(time, between(chance, PAUSES) * glances.every)


def looks(scenery: Scenery, number: int, plans: Mapping[int, Plan]) -> list[Look]:
    """Args:
    scenery: the scene.
    number: the number of the element of a 3D character.
    plans: what every 3D character of the scene does.

    Returns where it looks on its own in the order of time: first of all at what it reacts to, then
    at who speaks, then at who comes by, and else around, but never against its acts.
    """
    watcher = Watcher(scenery, number, plans)
    chance = scenery.life.chance(number, "looks")
    lively = scenery.roles[number].element.lively
    taken = blocked(scenery.roles[number], plans[number])
    own = (*watcher.listening(), *watcher.following(), *watcher.wandering())
    kept = []
    for look in (*watcher.reacting(), *(look for look in own if likely(chance, lively))):
        if clear(look.deed, taken, APART) and watcher.sees(look.toward, look.deed.starts):
            kept.append(look)
            taken.append((look.deed.starts, look.deed.ends))
    return sorted(kept, key=lambda look: look.deed.starts)
