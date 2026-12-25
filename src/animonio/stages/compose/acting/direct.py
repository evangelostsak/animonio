from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING

from animonio.character.figure.action.files import load_action
from animonio.character.figure.action.motion import motion
from animonio.character.figure.action.plan import Order, Planner, direction
from animonio.character.figure.action.play import Performer
from animonio.environment.definition import Thing
from animonio.spec.acts import AHEAD, VIEWER, named
from animonio.spec.models import Place
from animonio.stages.compose.acting.gaze import Glance
from animonio.stages.compose.acting.space import POSITION
from animonio.stages.compose.acting.space import VIEWER as CAMERA
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.tracks import moment

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from animonio.character.figure.action.motion import Motion
    from animonio.character.figure.action.rig import Rig
    from animonio.character.figure.definition import Hand
    from animonio.character.figure.files import Figure
    from animonio.character.figure.glb import Point
    from animonio.environment.definition import Environment, Spot
    from animonio.spec.models import Act, CharacterElement, Face, Look, Scene
    from animonio.stages.compose.acting.space import Ground, Space
    from animonio.stages.compose.schedule import Schedule
    from animonio.stages.compose.tracks import Spoken
    from animonio.stages.timeline.layout import SceneTime

    type Heads = Mapping[int, Callable[[float], Point]]

IDLE = "idle"
WALK = "walk"
AWAY = "away"
MIDDLE = 0.5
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
    outfit: what it wears.
    window: the first frame that shows the character, and the one after the last.
    fps: the frame rate of the video.
    begun: what it does, in the order of time.
    lines: what it says, with its mouth shapes.
    timing: when it blinks, and how far into its idle action it starts.
    """

    element: CharacterElement
    figure: Figure
    outfit: str
    window: tuple[int, int]
    fps: int
    begun: tuple[Begun, ...]
    lines: Sequence[Spoken]
    timing: Schedule

    @property
    def enters(self) -> float:
        return self.window[0] / self.fps

    @property
    def leaves(self) -> float:
        return self.window[1] / self.fps

    @property
    def hands(self) -> Mapping[str, Hand]:
        return self.figure.definition.hands

    @cached_property
    def motions(self) -> dict[str, Motion]:
        names = {IDLE, WALK, *(one.act.action for one in self.begun if one.act.action)}
        return {name: motion(load_action(name), self.hands) for name in sorted(names)}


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
    around: the environment of the scene, if it has one.
    """

    space: Space
    scene: Scene
    roles: dict[int, Role]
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

    def looking(self, look: Look, enters: float, sights: Sights) -> Callable[[float, Point], Point]:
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

    def orders(self, number: int) -> list[Order]:
        role = self.roles[number]
        stops = iter(self.routes[number][1:])
        found = []
        for one in role.begun:
            act = one.act
            gait = None if act.go is None else WALK
            name = act.action or gait
            if name is None and act.face is None:
                continue
            found.append(
                Order(
                    one.starts - role.enters,
                    None if name is None else role.motions[name],
                    None if act.go is None else next(stops)[1],
                    None if act.face is None else self.facing(act.face, one.starts),
                )
            )
        return found

    def performer(self, number: int, rig: Rig) -> Performer:
        """Args:
        number: the number of the element of a 3D character.
        rig: the body of the character.
        """
        role = self.roles[number]
        idle = role.motions[IDLE]
        since = idle.length * role.timing.phase / math.tau
        _, place = self.routes[number][0]
        planner = Planner(rig, idle, since, place, self.frontal)
        return Performer(rig, planner.plan(self.orders(number), role.leaves - role.enters))

    def glances(self, number: int, sights: Sights) -> list[Glance]:
        role = self.roles[number]
        return [
            Glance(
                one.starts - role.enters,
                None if one.act.look == AHEAD else self.looking(one.act.look, role.enters, sights),
            )
            for one in role.begun
            if one.act.look is not None
        ]
