from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.play import smooth
from animonio.character.figure.contract import FOUR_LEGGED, RELAXED
from animonio.character.figure.definition import bent
from animonio.character.figure.files import read_model
from animonio.stages.compose.acting.camera import check, path
from animonio.stages.compose.acting.direct import Sights
from animonio.stages.compose.acting.face import Mood, acted, blended, faces
from animonio.stages.compose.acting.gaze import carried, gaze
from animonio.stages.compose.acting.lively.calls import calls, opened, voiced
from animonio.stages.compose.acting.lively.follow import footprint
from animonio.stages.compose.acting.lively.life import surprised
from animonio.stages.compose.acting.space import VIEW
from animonio.stages.compose.figure import published
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.tracks import Video, motion, steps

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Mapping

    from animonio.character.figure.action.play import Shown
    from animonio.character.figure.contract import Turn
    from animonio.character.figure.glb import Point
    from animonio.stages.compose.acting.camera import Filmed
    from animonio.stages.compose.acting.direct import Role, Scenery
    from animonio.stages.compose.acting.gaze import Aims, Head
    from animonio.stages.compose.tracks import Keys

    type Node = dict[str, object]

HAND_SECONDS = 0.25
MARGIN = 1.3
MILLIMETRES = 1000
DEGREE_PLACES = 2
PLACES = 4


@dataclass(frozen=True)
class Played:
    """Args:
    role: what the character does.
    aims: when it means to turn and where to, from the seconds since it came on screen.
    shown: where it is and how it stands in each frame of its window.
    heads: its head in each of them.
    height: how high it is at rest with everything that it wears, in metres.
    hair: how far that reaches above the place where its head begins, in metres.
    ends: how far before its place the last and the first part of a body on four legs are, in
        metres; None on two legs.
    """

    role: Role
    aims: Aims
    shown: tuple[Shown, ...]
    heads: tuple[Head, ...]
    height: float
    hair: float
    ends: tuple[float, float] | None = None

    def head(self, time: float) -> Point:
        """Returns where its head is, or where it is first or last when it is not on screen."""
        start, end = self.role.window
        frame = min(end - 1, max(start, round(time * self.role.fps)))
        return self.heads[frame - start].place


def play(scenery: Scenery, number: int) -> Played:
    """Args:
    scenery: the scene.
    number: the number of the element of a 3D character.
    """
    role = scenery.roles[number]
    model = read_model(role.figure.model)
    bones = model.bones
    performer = scenery.performer(number)
    start, end = role.window
    shown = tuple(performer.at(frame / role.fps) for frame in range(end - start))
    heads = tuple(carried(role.figure.skeleton, bones, one) for one in shown)
    height = max(model.boxes[group].high[1] for group in role.groups)
    hair = height - bones["head"][1]
    if role.figure.skeleton.kind != FOUR_LEGGED:
        return Played(role, performer.plan.aims, shown, heads, height, hair)
    covers = footprint(role)
    ends = float(covers.middles[0]), float(covers.middles[-1])
    return Played(role, performer.plan.aims, shown, heads, height, hair, ends)


def rounded(values: Iterable[float], places: int) -> list[float]:
    # Exception: adding 0.0 turns -0.0 into 0.0, so the same scene always prints the same JSON.
    return [round(value, places) + 0.0 for value in values]


def held(role: Role, turns: Mapping[str, Turn], time: float) -> dict[str, Turn]:
    """Args:
    role: what the character does.
    turns: the turns of its action.
    time: seconds since the character came on screen.

    Returns the turns with the fingers bent as the acts say, or around the thing that a hand holds.
    """
    found = dict(turns)
    for one in role.begun:
        starts = one.starts - role.enters
        part = 1 if starts <= 0 else smooth((time - starts) / HAND_SECONDS)
        for side, shape in one.act.hands.items():
            goal = turns if shape is None else bent(role.hands[shape], side)
            for bone in bent(role.hands[RELAXED], side):
                x, y, z, twist = (
                    begin + part * (goal[bone][place] - begin)
                    for place, begin in enumerate(found[bone])
                )
                found[bone] = (x, y, z, twist)
    for side, name in role.element.holds.items():
        found |= bent(role.hands[role.figure.definition.props[name].hand], side)
    return found


def entrance(scenery: Scenery, played: Played) -> Keys[list[float]]:
    """Returns how the character comes on screen and leaves it: its opacity, how far it is from its
    place to the right and down, in millimetres, and its size."""
    role, element = played.role, played.role.element
    start, end = role.window

    def sized(shown: Shown) -> Video:
        height = scenery.space.height(-shown.place[1]) * MILLIMETRES
        return Video(role.fps, round(height * scenery.space.aspect), round(height))

    enters = motion(start, end, element.enter, None, sized(played.shown[0]))
    leaves = motion(start, end, None, element.exit, sized(played.shown[-1]))
    return enters[:-1] + [key for key in leaves if key[0] > start]


def member(
    scenery: Scenery, number: int, cast: Mapping[int, Played], moved: Callable[[float], Point]
) -> Node:
    """Args:
    scenery: the scene.
    number: the number of the element of the character.
    cast: every 3D character of the scene by the number of its element.
    moved: how far the camera is from where it stands at rest, at a time of the video.

    Returns what the browser needs to draw it, with a value from each frame on that changes one.
    """
    played = cast[number]
    role = played.role
    start, _ = role.window
    heads = {other: one.head for other, one in cast.items()}
    glances = scenery.glances(number, Sights(heads, moved))
    expressions = role.figure.definition.expressions
    moods = [
        Mood(one.starts - role.enters, expressions.get(one.act.expression))
        for one in role.begun
        if one.act.expression is not None
    ]
    bearing, reactions = scenery.bearings[number], scenery.reactions(number)
    performer, made = scenery.performer(number), calls(role)
    times = [index / role.fps for index in range(len(played.shown))]
    felt = [
        blended(
            moods,
            surprised(acted(bearing.face(time), performer.face(time)), reactions, time),
            time,
        )
        for time in times
    ]
    shapes = faces(felt, role.lines, role.timing, start, role.fps)
    turns: dict[str, list[tuple[int, list[float]]]] = {}
    for index, shown in enumerate(played.shown):
        time = times[index]
        look = gaze(played.heads[index], shown, played.aims, glances, time)
        part = opened(made, start + index, role.fps)
        posed = held(role, shown.posed.turns | look.turns, time)
        posed, shapes[index] = voiced(role, posed, shapes[index] | look.eyes, part)
        for bone, turn in posed.items():
            turns.setdefault(bone, []).append((start + index, rounded(turn, DEGREE_PLACES)))
    names = sorted({name for weights in shapes for name in weights})
    return {
        "model": published(role.figure, role.figure.model),
        "groups": sorted(role.groups),
        "holds": {side: published(role.figure, path) for side, path in role.held.items()},
        "motion": entrance(scenery, played),
        "place": steps(
            (start + index, rounded((*one.place, one.heading), PLACES))
            for index, one in enumerate(played.shown)
        ),
        "shift": steps(
            (start + index, rounded(one.posed.shift, PLACES))
            for index, one in enumerate(played.shown)
        ),
        "turns": {bone: steps(keys) for bone, keys in turns.items()},
        "shapes": {
            name: steps(
                (start + index, round(weights.get(name, 0), PLACES))
                for index, weights in enumerate(shapes)
            )
            for name in names
        },
    }


def reach(cast: Collection[Played]) -> list[float]:
    """Args:
    cast: the 3D characters of a scene.

    Returns the middle of the ground that they use, to the right and towards the viewer, and how
    far their shadows reach around it, in metres.
    """
    places = np.array([one.place for played in cast for one in played.shown])
    x, z = ((places.min(axis=0) + places.max(axis=0)) / 2).tolist()
    most = max(math.dist((x, z), place) for place in places.tolist())
    return rounded((x, z, most + MARGIN), PLACES)


def still(_: float) -> Point:
    return 0.0, 0.0, 0.0


def stage(scenery: Scenery, width: int, height: int) -> Node:
    """Args:
    scenery: the scene, without an environment.
    width, height: the size of the video, in pixels.

    Returns what the browser needs to draw the 3D characters of the scene in one picture.
    """
    cast = {number: play(scenery, number) for number in scenery.roles}
    return {
        "view": VIEW,
        "size": [width, height],
        "reach": reach(cast.values()),
        "cast": [member(scenery, number, cast, still) for number in cast],
    }


def filmed_stage(filmed: Filmed, video: Video, world: Node) -> Node:
    """Args:
    filmed: a scene in an environment.
    video: the size of the video.
    world: what the browser needs to draw the environment.

    Returns what the browser needs to draw the scene in one picture as its camera sees it.
    """
    scenery, start = filmed.scenery, filmed.timed.start
    ways = path(filmed)
    wrong = check(filmed, ways)
    if wrong is not None:
        raise ComposeError(wrong)

    def moved(time: float) -> Point:
        across, up, back = ways[filmed.index(time)].tolist()
        return across, up, back

    cast = filmed.cast
    return {
        "view": VIEW,
        "size": [video.width, video.height],
        "reach": reach(cast.values()) if cast else [0, 0, MARGIN],
        "cast": [member(scenery, number, cast, moved) for number in cast],
        "camera": steps(
            (start + index, rounded(way, PLACES)) for index, way in enumerate(ways.tolist())
        ),
        "world": world,
    }
