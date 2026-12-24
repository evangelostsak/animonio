from __future__ import annotations

import base64
import json
import math
import shutil
import string
import tempfile
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

import numpy as np

from animonio import textfile
from animonio.character.figure.contract import (
    FIXED,
    FOUR_LEGGED,
    JAW,
    MOUTHS,
    PANT,
    REST_MOUTH,
    SIDES,
)
from animonio.character.figure.definition import bent, standing
from animonio.character.figure.files import MODEL, PROPS, read_model
from animonio.stages.compose.build import COMPOSITION, COPIED, INDEX, STATIC
from animonio.stages.compose.figure import THREE, import_map
from animonio.stages.compose.tracks import Video, motion

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

    from animonio.character.figure.contract import Bone, Skeleton, Turn
    from animonio.character.figure.files import Figure
    from animonio.character.figure.glb import Box, Model, Point
    from animonio.stages.qa.verify import Capture

    type Look = Callable[[float], tuple[Camera, ...]]
    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

WIDTH = 1920
GAP = 24
INNER_GAP = 6
HEADING = 92
LABEL = 40
FPS = 1
FOV = 26
AXES = ("x", "y", "z", "twist")
AZIMUTHS = {"x": 60, "y": 30, "z": 0, "twist": 20}
VIEWS = {"front": 0, "halfway between front and side": 45, "side": 90, "back": 180}
CLOTHES = ("front", "back")
AROUND = (0, 45)
FORWARD: Turn = (-90, 0, 0, 0)
ARMS = ("Shoulder", "UpperArm", "LowerArm")
FINGERS = ("Thumb", "Index1", "Index2", "Middle1", "Middle2", "Little1", "Little2")
LEGS = ("UpperLeg", "LowerLeg")
FRONT_LEGS = ("FrontShoulder", "FrontUpper", "FrontLower", "FrontPaw")
HIND_LEGS = ("HindUpper", "HindLower", "HindHock", "HindPaw")
PALM = -40
MUZZLE = 65
MIRROR = {"left": 1, "right": -1}
TINY = 1e-9
PLACES = 4
HAND_SCALE = 3
THING_SCALE = 3
FEET_SCALE = 0.4
IN_PLACE = (0, 0, 0)
REACH = 1.3
MIRRORED = "in degrees of the left side, which the right side mirrors"


@dataclass(frozen=True)
class Camera:
    """Args:
    target: the point in the middle of the picture, in metres.
    height: how much of the character the picture shows from top to bottom, in metres.
    azimuth: where the camera stands around the character, in degrees from its front to its left.
    elevation: how far above the target the camera stands, in degrees.
    """

    target: Point
    height: float
    azimuth: float
    elevation: float = 6


@dataclass(frozen=True)
class Frame:
    """Args:
    middle: how high the middle of the picture is, as a share of what is shown.
    height: how much the picture shows, as a share of what is shown.
    """

    middle: float
    height: float


@dataclass(frozen=True)
class Grid:
    columns: int
    height: int


WHOLE = Frame(0.5, 1.2)
UPPER = Frame(0.62, 0.86)
LOWER = Frame(0.33, 0.8)
HEAD = Frame(0.48, 1.25)
VIEW_GRID = Grid(4, 760)
FACE_GRID = Grid(6, 296)
SHAPE_GRID = Grid(2, 300)
THING_GRID = Grid(4, 440)
HELD_GRID = Grid(2, 440)
JOINT_GRID = Grid(6, 296)
HAND_GRID = Grid(4, 296)
ANIMAL_GRID = Grid(4, 440)
MUZZLE_GRID = Grid(4, 296)


@dataclass(frozen=True)
class Cell:
    """Args:
    label: what stands below the picture.
    groups: the groups of the model that show.
    cameras: where it is seen from, from left to right.
    turns: how far its bones turn.
    shapes: the shape keys that are on.
    shift: how far it is from its place.
    holds: what each hand holds, by its side.
    """

    label: str
    groups: frozenset[str]
    cameras: tuple[Camera, ...]
    turns: dict[str, Turn]
    shapes: tuple[str, ...] = ()
    shift: Point = IN_PLACE
    holds: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Page:
    title: str
    grid: Grid
    cells: tuple[Cell, ...]

    @property
    def tall(self) -> int:
        rows = -(-len(self.cells) // self.grid.columns)
        return HEADING + rows * (self.grid.height + LABEL + GAP)


@dataclass(frozen=True)
class Body:
    """Args:
    figure: the character.
    model: its model.
    groups: the groups of it that show.
    """

    figure: Figure
    model: Model
    groups: frozenset[str]

    def wearing(self, outfit: str, accessories: Sequence[str] | None) -> Body:
        return replace(self, groups=self.figure.wardrobe.worn(outfit, accessories))

    @property
    def skeleton(self) -> Skeleton:
        return self.figure.skeleton

    @property
    def four(self) -> bool:
        return self.skeleton.kind == FOUR_LEGGED

    @property
    def worn(self) -> list[Box]:
        return [box for group, box in self.model.boxes.items() if group in self.groups]

    @property
    def top(self) -> float:
        return max([self.model.bones["head"][1], *(box.high[1] for box in self.worn)])

    @property
    def long(self) -> tuple[float, float]:
        """Where a character on four legs ends behind and in front; nothing for one on two."""
        if not self.four:
            return 0, 0
        return min(box.low[2] for box in self.worn), max(box.high[2] for box in self.worn)

    @property
    def standing(self) -> dict[str, Turn]:
        return standing(self.skeleton, self.figure.definition.hands)


def dressed(figure: Figure) -> Body:
    """Returns the character in the first of its outfits."""
    groups = figure.wardrobe.worn(next(iter(figure.wardrobe.outfits)), None)
    return Body(figure, read_model(figure.model), groups)


def view(camera: Camera) -> dict[str, object]:
    distance = camera.height / 2 / math.tan(math.radians(FOV / 2))
    around, above = math.radians(camera.azimuth), math.radians(camera.elevation)
    away = [
        math.sin(around) * math.cos(above),
        math.sin(above),
        math.cos(around) * math.cos(above),
    ]
    target = np.array(camera.target)
    position = target + distance * np.array(away)
    return {
        "position": position.round(PLACES).tolist(),
        "target": target.round(PLACES).tolist(),
        "fov": FOV,
    }


def between(first: Point, second: Point) -> Point:
    x, y, z = np.mean([first, second], axis=0).tolist()
    return x, y, z


def upright(body: Body, frame: Frame, azimuth: float) -> Camera:
    back, front = body.long
    shown = max(body.top, front - back) * frame.height
    return Camera((0, body.top * frame.middle, (back + front) / 2), shown, azimuth)


def face(body: Body) -> tuple[Camera, ...]:
    """Returns the camera before the face, and one beside the muzzle of a character that has one."""
    _, neck, ahead = body.model.bones["head"]
    long = body.top - neck
    height = neck + long * HEAD.middle
    if not body.four:
        return (Camera((0, height, ahead), long * HEAD.height, 0, 0),)
    _, front = body.long
    target, shown = (0, height, (ahead + front) / 2), (long + front - ahead) * HEAD.height
    return Camera(target, shown, 0, 0), Camera(target, shown, MUZZLE, 0)


def hands(body: Body, azimuth: float) -> tuple[Camera, ...]:
    def close(side: str) -> Camera:
        wrist, tip = body.model.bones[f"{side}Hand"], body.model.bones[f"{side}Middle2"]
        height = math.dist(wrist, tip) * HAND_SCALE
        return Camera(between(wrist, tip), height, MIRROR[side] * azimuth)

    return close("right"), close("left")


def views(body: Body) -> Page:
    cells = [
        Cell(name, body.groups, (upright(body, WHOLE, azimuth),), body.standing)
        for name, azimuth in VIEWS.items()
    ]
    return Page("Views", ANIMAL_GRID if body.four else VIEW_GRID, tuple(cells))


def faces(body: Body) -> list[Page]:
    def page(title: str, shown: Iterable[tuple[str, tuple[str, ...]]]) -> Page:
        cells = [
            Cell(label, body.groups, face(body), body.standing, shapes) for label, shapes in shown
        ]
        return Page(title, MUZZLE_GRID if body.four else FACE_GRID, tuple(cells))

    expressions = body.figure.definition.expressions
    letters = [(letter.upper(), (f"mouth/{letter}",)) for letter in MOUTHS]
    more = [("pant", (PANT,))] if PANT in body.skeleton.shapes else []
    eyes = [
        (shape.replace("/", " "), (shape,))
        for shape in body.skeleton.shapes
        if shape.startswith(("eyes/", "look/"))
    ]
    return [
        page("Expressions", [(name, value.shapes) for name, value in expressions.items()]),
        page("Mouth shapes", [*letters, (REST_MOUTH.upper(), ()), *more]),
        page("Eyes", [("eyes open", ()), *eyes]),
    ]


def both_hands(body: Body) -> tuple[Camera, ...]:
    right, left = hands(body, 0)
    right_palm, left_palm = hands(body, PALM)
    return right, right_palm, left_palm, left


def formed(body: Body, shape: str) -> dict[str, Turn]:
    hand = body.figure.definition.hands[shape]
    return bent(hand, "left") | bent(hand, "right")


def hand_shapes(body: Body) -> Page:
    shapes, known = body.figure.definition.hands, body.skeleton.hand_shapes
    cells = [
        Cell(name, body.groups, both_hands(body), formed(body, name))
        for name in (*known, *(name for name in shapes if name not in known))
    ]
    return Page("Hand shapes, of the right and the left hand", SHAPE_GRID, tuple(cells))


def props(body: Body) -> Page:
    """Returns the page of the things that it can hold, up close and with the forearms forward."""
    around = tuple(upright(body, WHOLE, azimuth) for azimuth in AROUND)
    forward = body.standing | {f"{side}LowerArm": FORWARD for side in SIDES}
    cells = []
    for name, prop in body.figure.definition.props.items():
        grip, holds = formed(body, prop.hand), dict.fromkeys(SIDES, name)
        cells += [
            Cell(name, body.groups, both_hands(body), grip, holds=holds),
            Cell(f"{name}, forearms forward", body.groups, around, forward | grip, holds=holds),
        ]
    return Page("Things to hold, in both hands", HELD_GRID, tuple(cells))


def outside(body: Body, group: str) -> Camera:
    """Args:
    body: the character.
    group: a group worn on the body.

    Returns a camera that looks at the group from outside, straight at the nearest bone.
    """
    bones = {name: np.array(place) for name, place in body.model.bones.items()}
    box = body.model.boxes[group]
    middle = between(box.low, box.high)

    def nearest(start: Array, end: Array) -> Array:
        along = end - start
        share = np.dot(middle - start, along) / max(np.dot(along, along), TINY)
        return np.asarray(start + np.clip(share, 0, 1) * along)

    def distance(place: Array) -> float:
        return math.dist(middle, place)

    places = [
        nearest(bones[bone.parent], bones[name])
        for name, bone in body.skeleton.bones.items()
        if bone.parent is not None
    ]
    x, y, z = middle - min(places, key=distance)
    return Camera(
        middle,
        math.dist(box.low, box.high) * THING_SCALE,
        math.degrees(math.atan2(x, z)),
        math.degrees(math.atan2(y, math.hypot(x, z))),
    )


def always_worn(body: Body) -> Page:
    """Returns the page of the things that it always wears, each in the first outfit with it."""
    wardrobe = body.figure.wardrobe
    wearing = {
        thing: outfit
        for thing in wardrobe.wears
        for outfit in reversed(wardrobe.outfits)
        if thing in wardrobe.worn(outfit, [])
    }
    cells = [
        Cell(
            f"{thing}, outfit {outfit}",
            wardrobe.worn(outfit, []),
            (outside(body, thing),),
            {},
        )
        for thing, outfit in wearing.items()
    ]
    return Page("Always worn", THING_GRID, tuple(cells))


def clothes(title: str, worn: Iterable[tuple[str, Body]]) -> Page:
    """Returns a page of what it wears, by name, from the front and from the back."""
    cells = [
        Cell(
            f"{name}, {side}",
            one.groups,
            (upright(one, WHOLE, VIEWS[side]),),
            one.standing,
        )
        for name, one in worn
        for side in CLOTHES
    ]
    return Page(title, THING_GRID, tuple(cells))


def outfits(body: Body) -> Page:
    worn = ((name, body.wearing(name, None)) for name in body.figure.wardrobe.outfits)
    return clothes("Outfits", worn)


def accessories(body: Body) -> Page:
    wardrobe = body.figure.wardrobe
    worn = (
        (f"{name} with {outfit}", body.wearing(outfit, [name]))
        for name in wardrobe.accessories
        for outfit in wardrobe.outfits
    )
    return clothes("Accessories", worn)


def turn(axis: str, degrees: float) -> Turn:
    x, y, z, twist = (degrees if axis == name else 0 for name in AXES)
    return x, y, z, twist


def limits(bone: Bone) -> list[tuple[str, float]]:
    spans = {"x": bone.x, "y": bone.y, "z": bone.z, "twist": bone.twist}
    return [(axis, limit) for axis, span in spans.items() if span != FIXED for limit in span]


def mirrored(name: str, axis: str, degrees: float) -> dict[str, Turn]:
    other = degrees if axis == "x" else -degrees
    return {f"left{name}": turn(axis, degrees), f"right{name}": turn(axis, other)}


def limb(body: Body, title: str, grid: Grid, look: Look, names: Iterable[str]) -> Page:
    """Args:
    body: the character.
    title: what the page shows.
    grid: how the page lays out its cells.
    look: gives the cameras of a cell from the angle that shows the axis of the cell best.
    names: the bones, without their side.
    """
    cells = [
        Cell(
            f"{name} {axis} {degrees:g}°",
            body.groups,
            look(AZIMUTHS[axis]),
            mirrored(name, axis, degrees),
        )
        for name in names
        for axis, degrees in limits(body.skeleton.limbs[name])
    ]
    return Page(f"{title}, {MIRRORED}", grid, tuple(cells))


def trunk(body: Body) -> Page:
    cells = [
        Cell(
            f"{name} {axis} {degrees:g}°",
            body.groups,
            face(body) if name == JAW else (upright(body, WHOLE, AZIMUTHS[axis]),),
            {name: turn(axis, degrees)},
        )
        for name, bone in body.skeleton.trunk.items()
        for axis, degrees in limits(bone)
    ]
    return Page("Limits of the trunk, in degrees", JOINT_GRID, tuple(cells))


def animal_joints(body: Body) -> list[Page]:
    def head(_: float) -> tuple[Camera, ...]:
        return face(body)

    def legs(azimuth: float) -> tuple[Camera, ...]:
        return (upright(body, WHOLE, azimuth),)

    return [
        trunk(body),
        limb(body, "Limits of the ears", MUZZLE_GRID, head, ("Ear",)),
        limb(body, "Limits of the front legs", JOINT_GRID, legs, FRONT_LEGS),
        limb(body, "Limits of the hind legs", JOINT_GRID, legs, HIND_LEGS),
    ]


def joints(body: Body) -> list[Page]:
    def arms(azimuth: float) -> tuple[Camera, ...]:
        return (upright(body, UPPER, azimuth),)

    def palms(_: float) -> tuple[Camera, ...]:
        return hands(body, PALM)

    def legs(azimuth: float) -> tuple[Camera, ...]:
        return (upright(body, LOWER, azimuth),)

    def feet(azimuth: float) -> tuple[Camera, ...]:
        middle = between(body.model.bones["leftFoot"], body.model.bones["rightFoot"])
        return (Camera(middle, body.top * FEET_SCALE, azimuth),)

    return [
        trunk(body),
        limb(body, "Limits of the arms", JOINT_GRID, arms, ARMS),
        limb(body, "Limits of the hands", HAND_GRID, partial(hands, body), ("Hand",)),
        limb(body, "Limits of the fingers", HAND_GRID, palms, FINGERS),
        limb(body, "Limits of the legs", JOINT_GRID, legs, LEGS),
        limb(body, "Limits of the feet", JOINT_GRID, feet, ("Foot",)),
    ]


def pages(body: Body) -> list[Page]:
    """Returns every page with something on it, and those of the joints once for each outfit."""
    held = [hand_shapes(body), props(body)]
    worn = [always_worn(body), outfits(body), accessories(body)]
    turned = animal_joints if body.four else joints
    limits_of = [
        replace(page, title=f"{page.title}, outfit {name}")
        for name in body.figure.wardrobe.outfits
        for page in turned(body.wearing(name, None))
    ]
    listed = [views(body), *faces(body), *held, *worn, *limits_of]
    return [page for page in listed if page.cells]


def drawn(number: int, page: Page, video: Video) -> tuple[str, list[object]]:
    """Args:
    number: the frame that shows the page.
    page: the page.
    video: the size and frame rate of the composition.

    Returns the markup of the page and the frame data of everything on it.
    """
    shown = motion(number, number + 1, None, None, video)
    nodes: list[object] = [{"id": f"page-{number}", "motion": shown}]
    columns, height = page.grid.columns, page.grid.height
    wide = (WIDTH - GAP * (columns + 1)) // columns
    title = (
        f'<h1 style="position: absolute; left: {GAP}px; top: {GAP}px; font-size: 40px; '
        f'font-weight: normal">{page.title}</h1>'
    )
    parts = [title]
    for index, cell in enumerate(page.cells):
        left = GAP + index % columns * (wide + GAP)
        top = HEADING + index // columns * (height + LABEL + GAP)
        count = len(cell.cameras)
        width = (wide - INNER_GAP * (count - 1)) // count
        for place, camera in enumerate(cell.cameras):
            node = f"page-{number}-{index}-{place}"
            x = left + place * (width + INNER_GAP) + width / 2
            parts.append(
                f'<canvas id="{node}" class="element figure" '
                f'style="left: {x:g}px; top: {top + height / 2:g}px; '
                f'background: #eef3f5"></canvas>'
            )
            member = {
                "model": MODEL,
                "groups": sorted(cell.groups),
                "holds": {side: f"{PROPS}/{name}.glb" for side, name in cell.holds.items()},
                "motion": shown,
                "place": [(0, IN_PLACE)],
                "shift": [(0, cell.shift)],
                "turns": {bone: [(0, turned)] for bone, turned in cell.turns.items()},
                "shapes": {shape: [(0, 1)] for shape in cell.shapes},
            }
            stage = {
                "view": view(camera),
                "size": (width, height),
                "reach": (0, 0, REACH),
                "cast": [member],
            }
            nodes.append({"id": node, "motion": shown, "stage": stage})
        parts.append(
            f'<p style="position: absolute; left: {left}px; top: {top + height}px; '
            f"width: {wide}px; text-align: center; font-size: 26px; "
            f'line-height: {LABEL}px">{cell.label}</p>'
        )
    markup = (
        f'<section id="page-{number}" class="scene" style="background: #fff; color: #222">'
        f"{''.join(parts)}</section>"
    )
    return markup, nodes


def write(body: Body, listed: Sequence[Page], directory: Path) -> int:
    """Args:
    body: the character.
    listed: the pages, one for every frame.
    directory: where to write the composition; it must not exist yet.

    Returns the height of the composition, which is that of its longest page.
    """
    height = max(page.tall for page in listed)
    video = Video(FPS, WIDTH, height)
    made = [drawn(number, page, video) for number, page in enumerate(listed)]
    data = {
        "fps": FPS,
        "frames": len(listed),
        "nodes": [node for _, nodes in made for node in nodes],
    }
    files = {name: STATIC / name for name in (*COPIED, *THREE)} | {MODEL: body.figure.model}
    files |= {f"{PROPS}/{name}.glb": path for name, path in body.figure.props.items()}
    directory.mkdir()
    for published, origin in files.items():
        target = directory / published
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(origin, target)
    text = string.Template(textfile.read(STATIC / INDEX)).substitute(
        width=WIDTH,
        height=height,
        duration=len(listed),
        fps=FPS,
        nodes="\n".join(markup for markup, _ in made),
        data=json.dumps(data, separators=(",", ":")),
        libraries=import_map(),
    )
    textfile.write(directory / INDEX, text)
    return height


def picture(body: Body, listed: Sequence[Page], name: str, capture: Capture) -> str:
    """Args:
    body: the character.
    listed: the pages from top to bottom.
    name: what the sheet shows.
    capture: takes a composition, the seconds to show, and an output directory, and returns one
        PNG picture for each of them.

    Returns the pages as one SVG picture that holds everything it shows.
    """
    with tempfile.TemporaryDirectory() as workspace:
        composition = Path(workspace) / COMPOSITION
        height = write(body, listed, composition)
        times = [float(number) for number in range(len(listed))]
        shots = capture(composition, times, Path(workspace) / "pages")
        pictures = [base64.b64encode(shot.read_bytes()).decode() for shot in shots]
    tall = sum(page.tall for page in listed)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {tall}">',
        f"<title>{escape(name)}</title>",
    ]
    top = 0
    for number, page in enumerate(listed):
        lines.append(
            f'<svg y="{top}" width="{WIDTH}" height="{page.tall}" '
            f'viewBox="0 0 {WIDTH} {page.tall}"><title>{page.title}</title>'
            f'<image width="{WIDTH}" height="{height}" '
            f'href="data:image/png;base64,{pictures[number]}"/></svg>'
        )
        top += page.tall
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def render(figure: Figure, capture: Capture) -> str:
    """Args:
    figure: the character, checked.
    capture: draws the pages, as for a picture of them.

    Returns the contact sheet of the character.
    """
    body = dressed(figure)
    return picture(body, pages(body), figure.definition.name, capture)
