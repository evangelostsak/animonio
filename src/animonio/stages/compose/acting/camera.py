from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.play import smooth
from animonio.environment.definition import Thing
from animonio.stages.compose.acting.space import AWAY, HALF, POSITION, UP
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.tracks import moment

if TYPE_CHECKING:
    from collections.abc import Mapping

    from animonio.character.figure.glb import Point
    from animonio.environment.definition import Edges, Spot
    from animonio.environment.load import World
    from animonio.spec.models import Scene, Shot
    from animonio.stages.compose.acting.direct import Scenery
    from animonio.stages.compose.acting.space import Space
    from animonio.stages.compose.acting.stage import Played
    from animonio.stages.timeline.layout import SceneTime

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

WIDE = "wide"
CLOSE = "close"
STATURE = 1.2
CUTS = {WIDE: 0.0, "medium": 0.36, CLOSE: 0.54}
ANIMAL_CUTS = {"medium": 0.1, CLOSE: 0.3}
TOPS = {WIDE: 0.12, "medium": 0.1, CLOSE: 0.1}
BOTTOMS = {WIDE: 0.88, "medium": 1.0, CLOSE: 1.0}
ABOVE_CAPTIONS = 0.8
SIDE = 0.05
HALF_WIDTH = 0.3
FOLLOW_SECONDS = 0.4
FOLLOW_REACH = 3
AXES = np.array([(1, 0, 0), (0, -AWAY, UP), (0, UP, AWAY)])
SIDES = ("left", "right", "front", "top")
TOP_MIDDLE, BOTTOM_MIDDLE = (0.5, 0), (0.5, 1)


@dataclass(frozen=True)
class Take:
    """Args:
    starts: when the camera starts to move there, in seconds of the video.
    ends: when the next one or the end of the scene comes, in seconds of the video.
    shot: what the project says.
    frame: how much of its subjects it shows.
    show: the names of its subjects; empty means every 3D character.
    """

    starts: float
    ends: float
    shot: Shot
    frame: str
    show: tuple[str, ...]


@dataclass(frozen=True)
class Filmed:
    """Args:
    scenery: the scene, in an environment.
    cast: every 3D character of the scene by the number of its element.
    timed: when the scene and its lines start and end.
    fps: the frame rate of the video.
    captions: whether captions are drawn into the video.
    world: the environment.
    """

    scenery: Scenery
    cast: Mapping[int, Played]
    timed: SceneTime
    fps: int
    captions: bool
    world: World

    @property
    def frames(self) -> range:
        return range(self.timed.start, self.timed.end)

    def index(self, time: float) -> int:
        """Returns the number of the frame of the scene that shows a time of the video."""
        return min(len(self.frames) - 1, round(time * self.fps) - self.timed.start)


def takes(scene: Scene, timed: SceneTime, fps: int) -> list[Take]:
    """Args:
    scene: the scene.
    timed: when it and its lines start and end.
    fps: the frame rate of the video.

    Returns what the camera does in the order of time, each with what it keeps of the one before.
    """
    begun = []
    for number, shot in enumerate(scene.camera):
        starts = moment(timed, shot.line, shot.after, fps)
        if starts >= timed.end / fps:
            late = starts - timed.end / fps
            message = (
                f"scene {scene.id}: camera[{number}].after: starts {late:.2f} s after the scene "
                "has ended"
            )
            raise ComposeError(message)
        begun.append((starts, shot))
    begun.sort(key=lambda one: one[0])
    frame: str = WIDE
    show: tuple[str, ...] = ()
    found = []
    ends = [*(starts for starts, _ in begun[1:]), timed.end / fps]
    for number, (starts, shot) in enumerate(begun):
        frame, show = shot.frame or frame, tuple(shot.show) or show
        found.append(Take(starts, ends[number], shot, frame, show))
    return found


def box(place: Point, height: float, low: float, half: float) -> list[Point]:
    """Args:
    place: the middle of the upper edge.
    height: how far below it the lower edge is.
    low: how far before it the lower edge is.
    half: how far the corners are to the left and to the right.
    """
    x, y, z = place
    return [
        (x + side, y - down, z + near)
        for side in (-half, half)
        for down, near in ((0, 0), (height, low))
    ]


def standing(spot: Spot, frame: str) -> list[Point]:
    """Returns the corners of a thing, or of someone who stands in a place."""
    lift, height = (spot.lift, spot.height) if isinstance(spot, Thing) else (0.0, STATURE)
    top = (spot.across, lift + height, -spot.depth)
    return box(top, height * (1 - CUTS[frame]), 0, height * HALF_WIDTH)


def shown(played: Played, frame: str, index: int) -> list[Point]:
    """Args:
    played: a 3D character.
    frame: how much of it is to be seen.
    index: the frame of the video; before and after its window it is where it was then.

    Returns the corners of what is to be seen of it.
    """
    start, end = played.role.window
    number = min(end - 1, max(start, index)) - start
    x, y, z = played.heads[number].place
    top, height = y + played.hair, played.height
    if frame == WIDE:
        across, near = played.shown[number].place
        if played.ends is not None:
            top = max(top, height + played.shown[number].posed.shift[1])
            heading = math.radians(played.shown[number].heading)
            return [
                corner
                for end in played.ends
                for corner in box(
                    (across + end * math.sin(heading), top, near + end * math.cos(heading)),
                    top,
                    0,
                    height * HALF_WIDTH,
                )
            ]
        return box((x, top, z), top, near - z, height * HALF_WIDTH + abs(across - x))
    cuts = CUTS if played.ends is None else ANIMAL_CUTS
    return box((x, top, z), height * (1 - cuts[frame]), 0, height * HALF_WIDTH)


def subjects(filmed: Filmed, take: Take) -> Array:
    """Returns every corner of the subjects of a take in each frame of the scene, in metres."""
    names, spots = filmed.scenery.names, filmed.scenery.spots
    acted = [names[name] for name in take.show if name in names]
    if not take.show:
        acted = list(filmed.cast)
    corners = [
        [shown(filmed.cast[number], take.frame, frame) for frame in filmed.frames]
        for number in acted
    ]
    corners += [
        [standing(spots[name], take.frame)] * len(filmed.frames)
        for name in take.show
        if name not in names
    ]
    return np.concatenate(corners, axis=1)


def fitted(points: Array, space: Space, frame: str, *, captions: bool) -> Array:
    """Args:
    points: the points that are to be seen, one row of them for each picture, in metres.
    space: the space of the scene.
    frame: how much of its subjects the picture shows, which says how near they are to its edges.
    captions: whether captions are drawn into the video.

    Returns where the camera stands for each picture: as near as it can while it sees every point.
    Where that leaves room above or below them, a wide picture keeps the lowest one at the lower
    edge of what is kept free, and any other the highest one at its upper edge.
    """
    across, up, away = np.moveaxis(points @ AXES.T, -1, 0)
    bottom = min(BOTTOMS[frame], ABOVE_CAPTIONS) if captions and frame == WIDE else BOTTOMS[frame]
    side = HALF * space.aspect * (1 - 2 * SIDE)
    high, low = HALF * (1 - 2 * TOPS[frame]), HALF * (1 - 2 * bottom)
    left, right = (across - side * away).max(axis=1), (across + side * away).min(axis=1)
    above, below = (up - high * away).max(axis=1), (up - low * away).min(axis=1)
    near = np.minimum((right - left) / (2 * side), (below - above) / (high - low))
    level = below + low * near if frame == WIDE else above + high * near
    return np.asarray(np.stack([(left + right) / 2, level, near], axis=1) @ AXES)


def smoothed(places: Array, fps: int) -> Array:
    """Returns a path without the small moves of the body that it follows."""
    reach = round(FOLLOW_REACH * FOLLOW_SECONDS * fps)
    steps = np.arange(-reach, reach + 1) / (FOLLOW_SECONDS * fps)
    weights = np.exp(-(steps**2) / 2)
    padded = np.pad(places, ((reach, reach), (0, 0)), mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, len(weights), axis=0)
    return np.asarray(windows @ (weights / weights.sum()))


def goal(filmed: Filmed, take: Take) -> Array:
    """Returns where the camera of a take is to be in each frame of the scene, in metres."""
    points, space = subjects(filmed, take), filmed.scenery.space
    if take.shot.follow:
        followed = fitted(points, space, take.frame, captions=filmed.captions)
        return smoothed(followed, filmed.fps)
    first, last = filmed.index(take.starts), filmed.index(take.ends)
    if take.frame != WIDE:
        first = last = min(last, filmed.index(take.starts + take.shot.seconds))
    seen = np.concatenate(points[first : last + 1])
    still = fitted(seen[None], space, take.frame, captions=filmed.captions)
    return np.repeat(still, len(filmed.frames), axis=0)


def path(filmed: Filmed) -> Array:
    """Returns how far the camera is from where it stands at rest in each frame of the scene."""
    timed = filmed.timed
    planned = takes(filmed.scenery.scene, timed, filmed.fps)
    place: Array = np.tile(np.array(POSITION), (len(filmed.frames), 1))
    for number, take in enumerate(planned):
        there = goal(filmed, take)
        already = number == 0 and take.starts == timed.start / filmed.fps
        seconds = 0 if already else take.shot.seconds
        parts = [arrived(frame / filmed.fps - take.starts, seconds) for frame in filmed.frames]
        place = place + np.array(parts)[:, None] * (there - place)
    return np.asarray(place - np.array(POSITION))


def arrived(since: float, seconds: float) -> float:
    """Returns how much of its way the camera has gone, from 0 to 1."""
    if seconds == 0:
        return float(since >= 0)
    return smooth(since / seconds)


def beyond(moved: Array, space: Space, edges: Edges) -> tuple[int, str, float] | None:
    """Args:
    moved: how far the camera is from where it stands at rest in each frame, in metres.
    space: the space of the scene.
    edges: the edges of its environment.

    Returns the frame in which the picture reaches farthest beyond an edge, the name of that edge,
    and how far, in metres; None when it always stays inside.
    """
    x, y, z = (moved + np.array(POSITION)).T
    _, up, away = space.ray(*TOP_MIDDLE)
    _, down, near = space.ray(*BOTTOM_MIDDLE)
    wall = -edges.back - z
    # Exception: the picture is widest where the ground meets the wall, or at its lower edge where
    # that line is below it.
    widest = np.minimum(-y * UP + wall * AWAY, wall / near)
    half = HALF * space.aspect * widest
    over = np.stack(
        [
            -edges.left - (x - half),
            x + half - edges.right,
            z - near * y / down - edges.front,
            y + up * wall / away - edges.top,
        ],
        axis=1,
    )
    frame, side = np.unravel_index(int(over.argmax()), over.shape)
    most = float(over[frame, side])
    return (int(frame), SIDES[int(side)], most) if most > 0 else None


def check(filmed: Filmed, moved: Array) -> str | None:
    """Args:
    filmed: the scene.
    moved: how far the camera is from where it stands at rest in each frame, in metres.

    Returns what the camera shows that is not there, or None.
    """
    found = beyond(moved, filmed.scenery.space, filmed.world.definition.edges)
    if found is None:
        return None
    frame, side, most = found
    scene = filmed.scenery.scene
    return (
        f"scene {scene.id}: {frame / filmed.fps:.2f} s after its start the camera shows "
        f"{most:.2f} m beyond the {side} edge of {scene.environment}"
    )
