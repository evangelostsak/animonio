from __future__ import annotations

import math
from itertools import pairwise
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

from animonio.character.figure.action.motion import motion
from animonio.character.figure.action.plan import alone
from animonio.character.figure.action.play import Performer
from animonio.character.figure.action.rig import HIPS, rig
from animonio.character.figure.files import read_surface
from animonio.character.figure.sheet import Camera, Cell, Grid, Page, dressed, picture

if TYPE_CHECKING:
    from collections.abc import Iterable

    from animonio.character.figure.action.definition import Action
    from animonio.character.figure.action.motion import Motion
    from animonio.character.figure.action.rig import Rig
    from animonio.character.figure.files import Figure
    from animonio.character.figure.sheet import Body
    from animonio.stages.qa.verify import Capture

FRAMES = 8
GRID = Grid(FRAMES, 270)
ANIMAL_GRID = Grid(FRAMES, 200)
SPACE = 1.2
VIEWS = {"front": 0, "side": 90}
ARM = ("leftUpperArm", "leftLowerArm", "leftHand", "leftMiddle1", "leftMiddle2")


def moments(played: Motion) -> list[float]:
    """Args:
    played: the action.

    Returns the seconds that the sheet shows: a round without the start of the next one, or
    everything from the first to the last pose.
    """
    parts = FRAMES if played.loop else FRAMES - 1
    return [played.length * index / parts for index in range(FRAMES)]


def highest(body: Body) -> float:
    if body.four:
        back, front = body.long
        return max(body.top, front - back)
    bones = [body.model.bones[name] for name in ARM]
    arm = sum(math.dist(one, other) for one, other in pairwise(bones))
    return max(body.top, bones[0][1] + arm)


def middle(values: Iterable[float]) -> float:
    ordered = sorted(values)
    return (ordered[0] + ordered[-1]) / 2


def page(body: Body, made: Rig, title: str, played: Motion) -> Page:
    performer = Performer(made, alone(made, played))
    shown = {time: performer.at(time).posed for time in moments(played)}
    shifts = [pose.shift for pose in shown.values()]
    room = highest(body) + max(0, *(up for _, up, _ in shifts))
    across, _, depth = body.model.bones[HIPS]
    if body.four:
        depth = middle(body.long)
    target = (
        across + middle(left for left, _, _ in shifts),
        room / 2,
        depth + middle(ahead for _, _, ahead in shifts),
    )
    return Page(
        title,
        ANIMAL_GRID if body.four else GRID,
        tuple(
            Cell(
                f"{view}, {time:.2f} s",
                body.groups,
                (Camera(target, room * SPACE, azimuth),),
                pose.turns,
                shift=pose.shift,
            )
            for view, azimuth in VIEWS.items()
            for time, pose in shown.items()
        ),
    )


def render(figure: Figure, name: str, action: Action, capture: Capture) -> str:
    """Args:
    figure: the character that plays the action, checked.
    name: what the action is called.
    action: the action, checked.
    capture: takes a composition, the seconds to show, and an output directory, and returns one
        PNG picture for each of them.

    Returns an SVG picture with a row of frames from the front and one from the side.
    """
    body = dressed(figure)
    made = rig(body.skeleton, body.model.bones, read_surface(figure, body.groups))
    shown = page(body, made, escape(name), motion(action, figure.definition.hands))
    return picture(body, [shown], f"{name}, played by {figure.definition.name}", capture)
