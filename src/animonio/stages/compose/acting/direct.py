from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from functools import cached_property
from graphlib import TopologicalSorter
from typing import TYPE_CHECKING, cast

from animonio.character.figure.action.files import shelved
from animonio.character.figure.action.motion import motion, varied
from animonio.character.figure.action.plan import BLEND, Order, Planner, direction
from animonio.character.figure.action.play import Cue, Performer
from animonio.character.figure.action.rig import rig
from animonio.character.figure.contract import FOUR_LEGGED, TWO_LEGGED
from animonio.character.figure.files import read_model, read_surface
from animonio.environment.definition import Thing
from animonio.spec.acts import AHEAD, VIEWER, name_of, named
from animonio.spec.models import Place
from animonio.stages.compose.acting.casting import NEUTRAL
from animonio.stages.compose.acting.gaze import Glance
from animonio.stages.compose.acting.lively.bearing import SWAYS, WAVES, Bearing
from animonio.stages.compose.acting.lively.files import CALM, situation
from animonio.stages.compose.acting.lively.follow import Chase
from animonio.stages.compose.acting.lively.life import Deed, Reaction, likely, within
from animonio.stages.compose.acting.lively.looks import looks
from animonio.stages.compose.acting.lively.moves import idle_spans, moves
from animonio.stages.compose.acting.space import POSITION
from animonio.stages.compose.acting.space import VIEWER as CAMERA
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import between
from animonio.stages.compose.tracks import moment

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from animonio.character.figure.action.motion import Motion
    from animonio.character.figure.action.play import Plan
    from animonio.character.figure.action.rig import Rig
    from animonio.character.figure.contract import Kind
    from animonio.character.figure.definition import Hand
    from animonio.character.figure.files import Figure
    from animonio.character.figure.glb import Point
    from animonio.environment.definition import Environment, Spot
    from animonio.spec.models import Act, CharacterElement, Face, Scene
    from animonio.spec.models import Look as Aim
    from animonio.stages.compose.acting.gaze import Target
    from animonio.stages.compose.acting.lively.definition import Following, Situation
    from animonio.stages.compose.acting.lively.files import Library
    from animonio.stages.compose.acting.lively.life import Life, Toward
    from animonio.stages.compose.acting.lively.looks import Look
    from animonio.stages.compose.acting.lively.moves import Move
    from animonio.stages.compose.acting.space import Ground, Space
    from animonio.stages.compose.schedule import Schedule
    from animonio.stages.compose.tracks import Spoken
    from animonio.stages.timeline.layout import SceneTime

    type Heads = Mapping[int, Callable[[float], Point]]

IDLE = "idle"
WALK = "walk"
GAITS: dict[Kind, tuple[str, ...]] = {
    TWO_LEGGED: (WALK,),
    FOUR_LEGGED: (WALK, "trot", "run"),
}
GOLDEN = 0.618
SPREAD = 0.1
AWAY = "away"
MIDDLE = 0.5
REACTS = (0.2, 0.5)
TURNED = 1.0
SEEN = 0.3
SIDES = {"left": -90.0, "half-left": -45.0, "half-right": 45.0, "right": 90.0}


def viewed(own: Ground) -> float:
    """Returns the heading at a place that faces the viewer, in degrees."""
    return direction(own, CAMERA)


@dataclass(frozen=True)
class Begun:
    """Args:
    starts: when the act starts, in seconds of the video.
    act: what the character does.
    """

    starts: float
    act: Act


@dataclass(frozen=True)
class Role:
    """Args:
    element: the element.
    figure: the frozen version of the character.
    groups: the groups of its model that its outfit and accessories show.
    window: the first frame that shows the character, and the one after the last.
    fps: the frame rate of the video.
    begun: what it does, in the order of time.
    lines: what it says, with its mouth shapes.
    timing: when it blinks, and how far into its idle action it starts.
    library: the actions, small movements, and situations that have a name.
    """

    element: CharacterElement
    figure: Figure
    groups: frozenset[str]
    window: tuple[int, int]
    fps: int
    begun: tuple[Begun, ...]
    lines: Sequence[Spoken]
    timing: Schedule
    library: Library

    @property
    def enters(self) -> float:
        return self.window[0] / self.fps

    @property
    def leaves(self) -> float:
        return self.window[1] / self.fps

    @property
    def hands(self) -> Mapping[str, Hand]:
        return self.figure.definition.hands

    @property
    def held(self) -> dict[str, Path]:
        """The model of the thing that each hand holds, by its side."""
        return {side: self.figure.props[name] for side, name in self.element.holds.items()}

    def expression(self, time: float) -> str | None:
        """Returns the expression that an act has it show at a time since it came on screen."""
        shown = [
            one.act.expression
            for one in self.begun
            if one.act.expression is not None and one.starts - self.enters <= time
        ]
        return shown[-1] if shown and shown[-1] != NEUTRAL else None

    @cached_property
    def motions(self) -> dict[str, Motion]:
        """The actions it plays. Only standing and the ways to go leave room for all of its manner;
        on four legs every other one still leaves the tail and the ears to it."""
        skeleton = self.figure.skeleton
        easy = (IDLE, *GAITS[skeleton.kind])
        names = {*easy, *(one.act.action for one in self.begun if one.act.action)}
        found = {
            name: motion(shelved(self.library.actions, name, skeleton.kind), self.hands)
            for name in sorted(names)
        }
        every = frozenset(skeleton.bones)
        return found | {name: replace(found[name], loose=every) for name in easy}

    @cached_property
    def body(self) -> Rig:
        bones = read_model(self.figure.model).bones
        return rig(self.figure.skeleton, bones, read_surface(self.figure, self.groups))


def begun(
    at: str, element: CharacterElement, timed: SceneTime, window: tuple[int, int], fps: int
) -> tuple[Begun, ...]:
    """Args:
    at: where the element is in the project file.
    element: the element.
    timed: when the scene and its lines start and end.
    window: the first frame that shows the character, and the one after the last.
    fps: the frame rate of the video.

    Returns the acts in the order of time; one from before the character is there starts with it.
    """
    start, end = window
    found = []
    for number, act in enumerate(element.acts):
        starts = moment(timed, act.line, act.after, fps)
        if starts >= end / fps:
            late = starts - end / fps
            message = f"{at}.acts[{number}].after: starts {late:.2f} s after the character has left"
            raise ComposeError(message)
        found.append((starts, act))
    found.sort(key=lambda one: one[0])
    return tuple(Begun(max(starts, start / fps), act) for starts, act in found)


@dataclass(frozen=True)
class Sights:
    """Args:
    heads: where the head of each 3D character is at a time, by the number of its element.
    moved: how far the camera is from where it stands at rest, at a time of the video.
    """

    heads: Heads
    moved: Callable[[float], Point]


@dataclass(frozen=True)
class Scenery:
    """Args:
    space: the space that the characters share.
    scene: the scene.
    roles: the 3D characters by the number of their element.
    life: what happens in the scene that they notice.
    around: the environment of the scene, if it has one.
    """

    space: Space
    scene: Scene
    roles: dict[int, Role]
    life: Life
    around: Environment | None = None

    @cached_property
    def names(self) -> dict[str, int]:
        return {name: numbers[0] for name, numbers in named(self.scene).items()}

    @cached_property
    def spots(self) -> dict[str, Spot]:
        """The places and the things of the environment."""
        if self.around is None:
            return {}
        return {**self.around.places, **self.around.things}

    def spotted(self, name: str) -> Ground:
        return self.spots[name].across, -self.spots[name].depth

    def frontal(self, own: Ground) -> float:
        """Returns the heading at a place that faces the viewer, in degrees."""
        # Exception: in an environment the camera comes to the character and never turns, so a
        # character that faces the camera at rest would look past the viewer.
        return viewed(own) if self.around is None else 0.0

    @cached_property
    def routes(self) -> dict[int, list[tuple[float, Ground]]]:
        """Where each 3D character stands first, and where it goes from when on."""
        found = {}
        for number, role in self.roles.items():
            element = role.element
            if element.place is None:
                place = self.space.stand(element, element.depth)
            else:
                place = self.spotted(element.place)
            stops = [(-math.inf, place)]
            for one in role.begun:
                if one.act.go is not None:
                    place = self.placed(one.act.go, place)
                    stops.append((one.starts, place))
            found[number] = stops
        return found

    def placed(self, place: Place | str, own: Ground) -> Ground:
        """Returns where a place is on the ground, at the depth of the character without its own."""
        if isinstance(place, str):
            return self.spotted(place)
        return self.space.stand(place, -own[1] if place.depth is None else place.depth)

    def stands(self, name: str, own: Ground, time: float) -> Ground:
        """Args:
        name: the name of an element, or of a place or thing of the environment.
        own: where the character is that wants to know.
        time: when it does, in seconds of the video.

        Returns where that is, or where it is going, in metres.
        """
        if name not in self.names:
            return self.spotted(name)
        number = self.names[name]
        if number in self.routes:
            stops = self.routes[number]
            return stops[bisect_right([starts for starts, _ in stops], time) - 1][1]
        element = self.scene.elements[number]
        x, _, z = self.space.before(element.x, element.y)
        if self.around is None:
            return x, z
        return own[0] + x, own[1] + z

    def facing(self, face: Face, time: float) -> Callable[[Ground], float]:
        """Args:
        face: where a character is to turn.
        time: when it is to, in seconds of the video.

        Returns the heading that it takes at a place, in degrees.
        """

        def heading(own: Ground) -> float:
            if isinstance(face, Place):
                return direction(own, self.placed(face, own))
            if face in SIDES:
                return SIDES[face]
            if face == VIEWER:
                return self.frontal(own)
            if face == AWAY:
                return self.frontal(own) + 180
            return direction(own, self.stands(face, own, time))

        return heading

    def looking(self, look: Aim, enters: float, sights: Sights) -> Callable[[float, Point], Point]:
        """Args:
        look: where a character looks; anything but ahead.
        enters: when the character comes on screen, in seconds of the video.
        sights: where the heads of the characters and the camera are.

        Returns the point it looks at, from the seconds since then and the place of its own head.
        """

        def named_target(name: str, now: float, own: Point) -> Point:
            if name in self.names and self.names[name] in sights.heads:
                return sights.heads[self.names[name]](now)
            if name == VIEWER or name in self.names:
                x, y, z = POSITION
                if name != VIEWER:
                    element = self.scene.elements[self.names[name]]
                    x, y, z = self.space.before(element.x, element.y)
                across, up, back = sights.moved(now)
                return x + across, y + up, z + back
            spot = self.spots[name]
            up = spot.lift + spot.height / 2 if isinstance(spot, Thing) else own[1]
            return spot.across, up, -spot.depth

        def target(time: float, own: Point) -> Point:
            if isinstance(look, str):
                return named_target(look, enters + time, own)
            depth = -own[2] if look.depth is None else look.depth
            if look.y is None or look.x is None:
                x, z = self.space.stand(look, depth)
                up = own[1] if look.y is None else self.space.behind(MIDDLE, look.y, depth)[1]
                return x, up, z
            return self.space.behind(look.x, look.y, depth)

        return target

    def leads(self, number: int) -> set[int]:
        """Returns whom a character follows at any time, by the numbers of their elements."""
        return {
            self.names[one.act.follow.who]
            for one in self.roles[number].begun
            if one.act.follow is not None
        }

    def leader(self, number: int, time: float) -> int | None:
        """Returns whom a character follows at a time since it came on screen."""
        found = None
        for one in self.roles[number].begun:
            if one.starts - self.roles[number].enters > time:
                break
            if one.act.follow is not None:
                found = self.names[one.act.follow.who]
            elif self.leaves(number, one.act):
                found = None
        return found

    def leaves(self, number: int, act: Act) -> bool:
        """Returns whether somebody who does this follows nobody any more."""
        played = None if act.action is None else self.motions[number][act.action]
        return act.go is not None or (played is not None and played.lasting and not played.over)

    def orders(self, number: int, plans: Mapping[int, Plan]) -> list[Order]:
        """Args:
        number: the number of the element of a 3D character.
        plans: what everybody does whom it has to make way for while it follows somebody.

        Returns what its acts have it do, in the order of time. It goes on following after an
        action that ends, and after it has turned.
        """
        role = self.roles[number]
        gaits = GAITS[role.figure.skeleton.kind]
        stops = iter(self.routes[number][1:])
        found: list[Order] = []
        chase: Chase | None = None
        for one in role.begun:
            act = one.act
            if act.follow is not None:
                who = self.names[act.follow.who]
                chase = Chase(self, number, who, act.follow.distance, plans)
                found.append(Order(one.starts - role.enters, None, None, None, chase=chase))
                continue
            if self.leaves(number, act):
                chase = None
            gait = None if act.go is None else WALK
            name = act.action or gait
            if name is None and act.face is None:
                continue
            starts = one.starts - role.enters
            played = None if name is None else self.motions[number][name]
            if played is not None and played.over:
                if act.face is None:
                    continue
                played = None
            found = [order for order in found if order.chase is None or order.starts <= starts]
            found.append(
                Order(
                    starts,
                    self.gait(number, name, starts) if name in gaits else played,
                    None if act.go is None else next(stops)[1],
                    None if act.face is None else self.facing(act.face, one.starts),
                )
            )
            if chase is not None:
                resumes = starts + (TURNED if played is None else played.length)
                found.append(Order(resumes, None, None, None, chase=chase))
        return found

    def label(self, number: int) -> str:
        """Returns what a 3D character is called, with its number where others share the name."""
        element = self.roles[number].element
        name = name_of(element) or element.character
        shared = len(named(self.scene)[name]) > 1
        return f"{name} (elements[{number}])" if shared else name

    @cached_property
    def motions(self) -> dict[int, dict[str, Motion]]:
        """The actions of each 3D character. Those on four legs each play them at their own pace and
        every other one with left and right swapped, so that no two of them move in step."""
        found = {number: role.motions for number, role in self.roles.items()}
        four = [
            number
            for number, role in self.roles.items()
            if role.figure.skeleton.kind == FOUR_LEGGED
        ]
        for rank, number in enumerate(four):
            share = (self.life.chance(0, "pace").random() + rank * GOLDEN) % 1
            pace, swapped = 1 + SPREAD * (2 * share - 1), rank % 2 == 1
            found[number] = {
                name: varied(played, pace, 1, swapped=swapped)
                for name, played in found[number].items()
            }
        return found

    def settings(self, number: int, kind: Kind) -> list[tuple[float, Situation]]:
        """Args:
        number: the number of the element of a 3D character.
        kind: the skeleton whose situations to take, which is another one than that of the
            character for somebody who follows it.

        Returns the situations that hold for it, with the seconds of the video from which on. One
        without a file for the skeleton leaves it calm.
        """
        library = self.roles[number].library
        made = library.situations.files[kind]

        def held(names: Sequence[str]) -> Situation:
            return situation(library, kind, *([name for name in names if name in made] or [CALM]))

        changes = [
            (starts, held(setting.holds))
            for starts, setting in self.life.settings
            if not setting.who or number in {self.names[name] for name in setting.who}
        ]
        return [(-math.inf, held([CALM])), *changes]

    def closeness(self, number: int, time: float) -> Following:
        """Returns how a companion behaves that follows a character at a time of the video."""
        changes = self.settings(number, FOUR_LEGGED)
        return [holds for starts, holds in changes if starts <= time][-1].following

    @cached_property
    def bearings(self) -> dict[int, Bearing]:
        """How each 3D character holds itself in the situations of the scene."""
        found = {}
        for number, role in self.roles.items():
            kind = role.figure.skeleton.kind
            changes = [
                (starts - role.enters, holds) for starts, holds in self.settings(number, kind)
            ]
            chance = self.life.chance(number, "swaying")
            phases = [math.tau * chance.random() for _ in range(SWAYS * len(WAVES))]
            over = [
                Cue(one.starts - role.enters, played, 0, BLEND)
                for one in role.begun
                if one.act.action is not None
                and (played := self.motions[number][one.act.action]).over
            ]
            found[number] = Bearing(changes, role.element.lively, phases, kind, over)
        return found

    def gaits(self, number: int) -> tuple[Motion, ...]:
        """Returns the gaits of a character, from the slowest to the fastest, at its own pace."""
        names = GAITS[self.roles[number].figure.skeleton.kind]
        return tuple(self.motions[number][name] for name in names)

    def gait(self, number: int, name: str, starts: float) -> Motion:
        """Args:
        number: the number of the element of a 3D character.
        name: a gait of the library.
        starts: when it sets off, in seconds since it came on screen.

        Returns the gait as its situation has it.
        """
        walk = self.bearings[number].at(starts).walk
        paced = varied(self.motions[number][name], walk.pace, 1)
        return replace(paced, speed=paced.speed * walk.stride)

    def noticeable(self, number: int, act: Act) -> list[str]:
        """Returns what the others notice of an act: a sound, or else an action on the spot."""
        if act.sound is not None:
            return [f"makes the sound {act.sound}"]
        if act.action is None or act.go is not None or self.motions[number][act.action].over:
            return []
        return [f"plays {act.action}"]

    def reactions(self, number: int) -> list[Reaction]:
        """Returns what a character reacts to in the order of time: the sound effects, and the
        actions and sounds that the others are asked for."""
        own, chance = self.roles[number], self.life.chance(number, "reactions")
        noticed: list[tuple[float, float, bool, int | Point, str]] = [
            (sound.starts, sound.gain, True, sound.place, f"sound {sound.asset}")
            for sound in self.life.sounds
        ]
        noticed += [
            (one.starts, SEEN, False, other, f"{self.label(other)} {does}")
            for other, role in self.roles.items()
            for one in role.begun
            if other != number and one.starts > role.enters
            for does in self.noticeable(other, one.act)
        ]
        found = []
        for starts, strength, heard, toward, because in noticed:
            time = starts - own.enters + between(chance, REACTS)
            wanted = likely(chance, own.element.lively)
            if wanted and within(time, own.leaves - own.enters):
                startle = self.bearings[number].at(time).startle if heard else 1
                found.append(Reaction(time, strength * startle, heard, toward, because))
        return sorted(found, key=lambda reaction: reaction.starts)

    @cached_property
    def performances(self) -> dict[int, tuple[Performer, list[Move], list[Deed]]]:
        """What each 3D character does, and the small movements in it that it makes on its own, and
        the ways that it goes after somebody."""
        found: dict[int, tuple[Performer, list[Move], list[Deed]]] = {}
        for number in TopologicalSorter(self.waits).static_order():
            role, bearing = self.roles[number], self.bearings[number]
            plans = {other: performer.plan for other, (performer, _, _) in found.items()}
            asked = self.orders(number, plans)
            plan, chased = self.planned(number, asked)
            spans = idle_spans(plan, self.motions[number][IDLE])
            chance = self.life.chance(number, "moves")
            own = moves(role, bearing, spans, self.reactions(number), chance)
            orders = [order for order in asked if order.chase is None] + chased
            orders += [Order(one.deed.starts, one.motion, None, None) for one in own]
            plan, _ = self.planned(number, sorted(orders, key=lambda order: order.starts))
            ways = [self.way(number, order, plan) for order in chased]
            found[number] = (Performer(role.body, plan, bearing), own, ways)
        return dict(sorted(found.items()))

    @cached_property
    def waits(self) -> dict[int, set[int]]:
        """Whose plan each 3D character waits for before it makes its own: those who follow somebody
        make way for everybody else and for the followers before them."""
        leads = {number: self.leads(number) for number in self.roles}
        alone = {number for number, whom in leads.items() if not whom}
        return {number: alone | whom if whom else set() for number, whom in leads.items()}

    def way(self, number: int, order: Order, plan: Plan) -> Deed:
        """Args:
        number: the number of the element of a character that follows somebody.
        order: one of the ways that it goes after them.
        plan: everything that it does.
        """
        who = cast("int", self.leader(number, order.starts))  # pragma: no mutate
        ends = next(move.until for move in plan.places.moves if move.until > order.starts)
        return Deed(order.starts, ends - order.starts, f"goes after {self.label(who)}", None)

    def planned(self, number: int, orders: list[Order]) -> tuple[Plan, list[Order]]:
        """Returns what a character does, and how it goes where it follows somebody."""
        role = self.roles[number]
        idle = self.motions[number][IDLE]
        since = idle.length * role.timing.phase / math.tau
        _, place = self.routes[number][0]
        planner = Planner(role.body, idle, since, place, self.frontal)
        return planner.plan(orders, role.leaves - role.enters), planner.chased

    def performer(self, number: int) -> Performer:
        performer, _, _ = self.performances[number]
        return performer

    @cached_property
    def looks(self) -> dict[int, list[Look]]:
        """Where each 3D character looks on its own."""
        plans = {number: performer.plan for number, (performer, _, _) in self.performances.items()}
        return {number: looks(self, number, plans) for number in self.roles}

    def deeds(self, number: int) -> list[Deed]:
        """Returns everything that a character does on its own, in the order of time."""
        role, (_, own, ways) = self.roles[number], self.performances[number]
        surprises = [
            Deed(one.starts, one.lasts, "looks surprised", one.because)
            for one in self.reactions(number)
            if role.expression(one.starts) is None
        ]
        seen = (look.deed for look in self.looks[number])
        found = [*(move.deed for move in own), *ways, *seen, *surprises]
        return sorted(found, key=lambda deed: deed.starts)

    def sighted(self, toward: Toward, enters: float, sights: Sights) -> Target:
        """Args:
        toward: where a character looks on its own.
        enters: when it comes on screen, in seconds of the video.
        sights: where the heads of the characters and the camera are.
        """
        if isinstance(toward, str):
            return self.looking(toward, enters, sights)
        if isinstance(toward, int):
            return lambda time, _: sights.heads[toward](enters + time)
        x, up, z = toward
        return lambda _, own: (x, own[1] + up, z)

    def glances(self, number: int, sights: Sights) -> list[Glance]:
        role = self.roles[number]
        found = [
            Glance(
                one.starts - role.enters,
                None if one.act.look == AHEAD else self.looking(one.act.look, role.enters, sights),
            )
            for one in role.begun
            if one.act.look is not None
        ]
        for look in self.looks[number]:
            target = self.sighted(look.toward, role.enters, sights)
            found += [Glance(look.deed.starts, target), Glance(look.deed.ends, None)]
        return sorted(found, key=lambda glance: glance.starts)
