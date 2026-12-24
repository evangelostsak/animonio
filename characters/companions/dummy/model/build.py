# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the dummy dog, a wooden toy with the bones and shape keys of every companion.

Args:
    output: The GLB file to write.
"""

import math
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import pairwise

import bpy
import numpy as np
from mathutils import Matrix, Vector

COLOURS = {
    "wood": "#d6c29a",
    "joint": "#a8794b",
    "line": "#3a2a1e",
    "white": "#ffffff",
    "mouth": "#7d3b36",
    "tongue": "#d98a80",
    "light": "#e8a79a",
    "dark": "#3c5f7a",
    "collar": "#b5453c",
    "metal": "#b9c0c8",
    "blanket": "#6f9a5c",
    "trim": "#e6e0c8",
}
SIDES = {"left": 1, "right": -1}
ACROSS = (1.0, 0.0, 0.0)
FORWARD = (0.0, -1.0, 0.0)
UPWARD = (0.0, 0.0, 1.0)
SRGB_KNEE = 0.04045
SMALLEST_WEIGHT = 0.001
SHORTEST = 1e-9

type Array = np.ndarray
type Faces = list[tuple[int, ...]]
type Outline = tuple[list[tuple[float, float]], Faces]
type Lay = Callable[[float, float, str], Array]
type Weights = Callable[[Array], dict[str, float]]
type Line = tuple[Array, Array, str]
type Point = tuple[float, float, float]
type Trunk = list[tuple[float, float, float, float]]

CENTRE_BONES: list[tuple[str, Point, Point, str]] = [
    ("hips", (0, 0.150, 0.400), (0, 0.060, 0.405), ""),
    ("spine", (0, 0.060, 0.405), (0, -0.060, 0.405), "hips"),
    ("chest", (0, -0.060, 0.405), (0, -0.170, 0.425), "spine"),
    ("neck", (0, -0.170, 0.425), (0, -0.235, 0.545), "chest"),
    ("head", (0, -0.235, 0.545), (0, -0.235, 0.745), "neck"),
    ("jaw", (0, -0.285, 0.570), (0, -0.420, 0.555), "head"),
    ("tail1", (0, 0.190, 0.440), (0, 0.270, 0.490), "hips"),
    ("tail2", (0, 0.270, 0.490), (0, 0.320, 0.570), "tail1"),
    ("tail3", (0, 0.320, 0.570), (0, 0.300, 0.660), "tail2"),
    ("tail4", (0, 0.300, 0.660), (0, 0.225, 0.700), "tail3"),
]
PAIRED_BONES: list[tuple[str, Point, Point, str]] = [
    ("Ear", (0.075, -0.235, 0.720), (0.095, -0.230, 0.830), "head"),
    ("FrontShoulder", (0.062, -0.110, 0.440), (0.070, -0.175, 0.335), "chest"),
    ("FrontUpper", (0.070, -0.175, 0.335), (0.070, -0.125, 0.225), "FrontShoulder"),
    ("FrontLower", (0.070, -0.125, 0.225), (0.070, -0.140, 0.085), "FrontUpper"),
    ("FrontPaw", (0.070, -0.140, 0.085), (0.070, -0.185, 0.020), "FrontLower"),
    ("HindUpper", (0.066, 0.150, 0.385), (0.076, 0.085, 0.250), "hips"),
    ("HindLower", (0.076, 0.085, 0.250), (0.072, 0.195, 0.145), "HindUpper"),
    ("HindHock", (0.072, 0.195, 0.145), (0.072, 0.180, 0.055), "HindLower"),
    ("HindPaw", (0.072, 0.180, 0.055), (0.072, 0.130, 0.018), "HindHock"),
]


def bone_lines() -> dict[str, Line]:
    """The head, tail, and parent of every bone; left is the dog's own left."""
    lines = {
        name: (np.array(head), np.array(tail), parent) for name, head, tail, parent in CENTRE_BONES
    }
    for side, sign in SIDES.items():
        mirror = np.array([sign, 1, 1])
        for part, head, tail, parent in PAIRED_BONES:
            above = parent if parent in lines else side + parent
            lines[side + part] = (mirror * head, mirror * tail, above)
    return lines


BONES = bone_lines()


@dataclass(frozen=True)
class Look:
    """What an object is called, the group that shows or hides it, and its colour."""

    name: str
    group: str
    colour: str


@dataclass(frozen=True)
class Solid:
    """One surface, the bones that move it, and its vertices under every shape key."""

    vertices: Array
    faces: Faces
    weights: Weights
    keys: dict[str, Array]


@dataclass(frozen=True)
class Section:
    """A cross-section: its number of sides, the way it calls up, and how square it is."""

    sides: int
    up: Point
    power: float


ROUND = Section(sides=14, up=ACROSS, power=2.0)
PAW = Section(sides=16, up=UPWARD, power=2.6)
EAR = Section(sides=14, up=FORWARD, power=2.2)
TONGUE = Section(sides=10, up=ACROSS, power=2.0)
CLOTH = Section(sides=26, up=ACROSS, power=2.0)
BLOCK_SIDES, BLOCK_POWER = 20, 2.4


def smooth(low: float, high: float, value: float) -> float:
    part = min(1.0, max(0.0, (value - low) / (high - low)))
    return part * part * (3 - 2 * part)


def rigid(bone: str) -> Weights:
    return lambda _: {bone: 1.0}


def trunk(vertex: Array) -> dict[str, float]:
    hips, chest = smooth(0.02, 0.10, vertex[1]), smooth(0.02, 0.10, -vertex[1])
    return {"hips": hips, "spine": 1 - hips - chest, "chest": chest}


def lips(vertex: Array) -> dict[str, float]:
    return {"head" if vertex[2] > SEAM else "jaw": 1.0}


def rounded(turn: float, power: float) -> tuple[float, float]:
    """A point on the unit circle, pushed out towards a square by a power above two."""
    across, above = (
        math.copysign(abs(value) ** (2 / power), value)
        for value in (math.cos(turn), math.sin(turn))
    )
    return across, above


def grid(rows: int, columns: int, *, wrap: bool) -> Faces:
    faces: Faces = []
    for row in range(rows - 1):
        near, far = row * columns, (row + 1) * columns
        for column in range(columns if wrap else columns - 1):
            after = (column + 1) % columns
            faces.append((near + column, near + after, far + after, far + column))
    return faces


def turned_out(vertices: Array, faces: Faces) -> Faces:
    """The same faces, all turned over when they enclose a negative volume."""
    volume = 0.0
    for first, *rest in faces:
        for second, third in pairwise(rest):
            volume += np.dot(vertices[first], np.cross(vertices[second], vertices[third]))
    return faces if volume > 0 else [face[::-1] for face in faces]


def skin(rings: list[Array], weights: Weights) -> Solid:
    """The surface through closed rings with the same number of points, with a lid on both ends."""
    vertices, sides = np.vstack(rings), len(rings[0])
    faces = [
        *grid(len(rings), sides, wrap=True),
        tuple(reversed(range(sides))),
        tuple(range(len(vertices) - sides, len(vertices))),
    ]
    return Solid(vertices, turned_out(vertices, faces), weights, {})


def loft(
    path: list[Array], radii: list[tuple[float, float]], section: Section, weights: Weights
) -> Solid:
    """Rings along a path, closed at both ends.

    Args:
        path: The centre of every ring.
        radii: The half width and the half height, towards the section's up, of every ring.
        section: The shape of the rings.
        weights: The bones that move a vertex.
    """
    rings = []
    for index, (centre, (wide, high)) in enumerate(zip(path, radii, strict=True)):
        ahead = path[min(index + 1, len(path) - 1)] - path[max(index - 1, 0)]
        ahead = ahead / np.linalg.norm(ahead)
        up = np.array(section.up) - ahead * np.dot(section.up, ahead)
        up /= np.linalg.norm(up)
        across = np.cross(ahead, up)
        ring = []
        for step in range(section.sides):
            c, s = rounded(2 * math.pi * step / section.sides, section.power)
            ring.append(centre + across * wide * c + up * high * s)
        rings.append(np.array(ring))
    return skin(rings, weights)


def limb(bone: str, widths: list[float], span: tuple[float, float]) -> Solid:
    """A turned wooden limb along a part of its bone."""
    start, end, _ = BONES[bone]
    path = [start + (end - start) * part for part in np.linspace(*span, len(widths))]
    return loft(path, [(width, width) for width in widths], ROUND, rigid(bone))


def ellipsoid(centre: Array, size: Array, detail: tuple[int, int], bone: str) -> Solid:
    """A ball with its own half width, depth, and height, and a number of rows and columns."""
    rows, columns = detail
    angles = [math.pi * (row + 0.05) / (rows - 0.9) for row in range(rows)]
    path = [centre + np.array([0, 0, -size[2] * math.cos(angle)]) for angle in angles]
    radii = [(size[0] * math.sin(angle), size[1] * math.sin(angle)) for angle in angles]
    return loft(path, radii, Section(columns, FORWARD, 2.0), rigid(bone))


def joint(bone: str, radius: float) -> Solid:
    """A ball around the point where a bone turns."""
    return ellipsoid(BONES[bone][0], np.full(3, radius), (9, 14), bone)


def edge_of_block(first: int, last: int) -> list[tuple[float, float]]:
    """The corners of a unit block between two of its sides, counted from the top of the back."""
    return [
        rounded(math.pi / 2 + 2 * math.pi * side / BLOCK_SIDES, BLOCK_POWER)
        for side in range(first, last)
    ]


def block(rings: Trunk, weights: Weights) -> Solid:
    """Upright rings along the back, each with its place, height, half width, and half height."""
    edge = edge_of_block(0, BLOCK_SIDES)
    loops = [np.array([(wide * c, y, z + high * s) for c, s in edge]) for y, z, wide, high in rings]
    return skin(loops, weights)


def sheet(rings: Trunk, steps: int, thick: float, weights: Weights) -> Solid:
    """A cloth or a coat of paint over the back, whose corners lie on those of a block.

    Args:
        rings: The outer side of the sheet, in the form that block takes.
        steps: How many sides of a block it reaches down on both sides.
        thick: How thick it is.
        weights: The bones that move a vertex.
    """
    edge = edge_of_block(-steps, steps + 1)
    loops = []
    for y, z, wide, high in rings:
        outer = [(wide * c, y, z + high * s) for c, s in edge]
        inner = [((wide - thick) * c, y, z + (high - thick) * s) for c, s in reversed(edge)]
        loops.append(np.array([*outer, *inner]))
    return skin(loops, weights)


def hoop(centre: Array, radius: float, thick: float, bone: str) -> Solid:
    """A ring that faces forward."""
    loops = []
    for turn in np.linspace(0, 2 * math.pi, 17):
        out = np.array([math.cos(turn), 0, math.sin(turn)])
        loops.append(
            np.array(
                [
                    centre
                    + out * (radius + thick * math.cos(side))
                    + [0, thick * math.sin(side), 0]
                    for side in np.linspace(0, 2 * math.pi, 8, endpoint=False)
                ]
            )
        )
    return skin(loops, rigid(bone))


HEAD = np.array([0.0, -0.248, 0.654])
HEAD_SIZE = np.array([0.104, 0.100, 0.106])


def on_head(x: float, z: float, lift: float) -> Array:
    """A point on the front of the head, seen from the front, that stands off by a lift."""

    def front(across: float, height: float) -> Array:
        deep = 1 - (across / HEAD_SIZE[0]) ** 2 - ((height - HEAD[2]) / HEAD_SIZE[2]) ** 2
        return np.array([across, HEAD[1] - HEAD_SIZE[1] * math.sqrt(deep), height])

    step = 0.001
    normal = np.cross(
        front(x + step, z) - front(x - step, z), front(x, z + step) - front(x, z - step)
    )
    return front(x, z) + normal / np.linalg.norm(normal) * lift


def decal(outline: Outline, lay: Lay, keys: list[str]) -> Solid:
    """A thin shape that lies on the face and moves with shape keys.

    Args:
        outline: Points in the unit square and the faces between them.
        lay: Where a point lies under a shape key; the empty key is at rest.
        keys: The shape keys that move it.
    """
    points, faces = outline

    def place(key: str) -> Array:
        return np.array([lay(u, v, key) for u, v in points])

    vertices = place("")
    backwards = sum(
        np.cross(vertices[second] - vertices[first], vertices[third] - vertices[first])[1]
        for first, second, third, *_ in faces
    )
    if backwards > 0:
        faces = [face[::-1] for face in faces]
    return Solid(vertices, faces, rigid("head"), {key: place(key) for key in keys})


def disc(rings: int, spokes: int) -> Outline:
    points = [(0.0, 0.0)]
    for ring in range(1, rings + 1):
        for spoke in range(spokes):
            turn = 2 * math.pi * spoke / spokes
            points.append((ring / rings * math.cos(turn), ring / rings * math.sin(turn)))
    middle = [(0, 1 + (spoke + 1) % spokes, 1 + spoke) for spoke in range(spokes)]
    around = [tuple(index + 1 for index in face) for face in grid(rings, spokes, wrap=True)]
    return points, [*middle, *around]


def strip(rows: int, columns: int) -> Outline:
    across = np.sin(np.linspace(-math.pi / 2, math.pi / 2, columns))
    points = [(float(u), float(v)) for v in np.linspace(-1, 1, rows) for u in across]
    return points, grid(rows, columns, wrap=False)


EYE_AT = (0.042, 0.674)
EYE_SIZE = (0.0205, 0.0240)
PUPIL_SIZE = (0.0112, 0.0134)
RIM = 0.0022
LIDS = {"eyes/closed": 0.0, "eyes/half": 0.5}
WIDENED = {"eyes/wide": 1.16}
GAZE = {
    "look/left": (0.0080, 0.0),
    "look/right": (-0.0080, 0.0),
    "look/up": (0.0, 0.0098),
    "look/down": (0.0, -0.0098),
}


def eye(sign: int, part: str, lift: float) -> Lay:
    def lay(u: float, v: float, key: str) -> Array:
        wide, high = (size * WIDENED.get(key, 1.0) for size in EYE_SIZE)
        grow = RIM if part == "rim" else 0.0
        (across, tall), (x, z) = (wide + grow, high + grow), (0.0, 0.0)
        if part == "pupil":
            (across, tall), (x, z) = PUPIL_SIZE, GAZE.get(key, (0.0, 0.0))
        half = math.sqrt(max(0.0, 1 - u * u))
        x += u * across
        top, bottom = z + tall * half, z - tall * half
        if key in LIDS:
            inside = math.sqrt(max(0.0, 1 - (x / (wide + RIM)) ** 2))
            closed = -0.0040 - 0.0048 * inside
            lid = closed + (high * inside - closed) * LIDS[key]
            top, bottom = min(top, lid + grow), min(bottom, lid)
            if not LIDS[key]:
                top, bottom = closed + grow * 0.6, closed - grow * 0.6
        level = (v / half + 1) / 2 if half > SHORTEST else 0.5
        return on_head(sign * EYE_AT[0] + x, EYE_AT[1] + bottom + (top - bottom) * level, lift)

    return lay


BROWS = {
    "brows/happy": (0.006, 0.0),
    "brows/sad": (0.002, 0.30),
    "brows/surprised": (0.012, 0.0),
    "brows/afraid": (0.008, 0.32),
    "brows/determined": (-0.005, -0.38),
}


def brow(sign: int) -> Lay:
    def lay(u: float, v: float, key: str) -> Array:
        raised, tilt = BROWS.get(key, (0.0, 0.0))
        x = u * 0.0165
        z = EYE_AT[1] + 0.0380 + raised - tilt * x * sign + 0.0035 * (1 - u * u)
        thick = 0.0031 * math.sqrt(max(0.0, 1 - u**4)) + 0.0003
        return on_head(sign * EYE_AT[0] + x, z + v * thick, 0.0016)

    return lay


@dataclass(frozen=True)
class Mouth:
    """How the muzzle forms a sound or a mood.

    Args:
        opened: How far the lower jaw turns down, in degrees.
        wide: The width of the lower jaw, as a share of its width at rest.
        corner: How far the painted lip runs back from the middle of the muzzle.
        smile: How high the corners of the lip rise; below zero its middle rises instead.
        teeth: How much of the upper teeth shows.
        tongue: How far the tongue comes out of the lower jaw.
        tip: How high the tip of the tongue rises.
        out: How far the tongue hangs out in front.
    """

    opened: float
    wide: float
    corner: float
    smile: float
    teeth: float
    tongue: float
    tip: float
    out: float


MOUTHS = {
    "": Mouth(0, 1.00, 0.140, 0.006, 1.0, 0.0, 0.0, 0.0),
    "mouth/a": Mouth(0, 1.00, 0.120, 0.000, 1.0, 0.0, 0.0, 0.0),
    "mouth/b": Mouth(8, 1.00, 0.135, 0.002, 1.0, 0.0, 0.0, 0.0),
    "mouth/c": Mouth(14, 1.00, 0.140, 0.002, 1.0, 1.0, 0.0, 0.0),
    "mouth/d": Mouth(24, 1.00, 0.145, 0.003, 1.0, 1.0, 0.0, 0.0),
    "mouth/e": Mouth(15, 0.84, 0.100, 0.000, 0.0, 0.8, 0.0, 0.0),
    "mouth/f": Mouth(8, 0.68, 0.070, 0.000, 0.0, 0.0, 0.0, 0.0),
    "mouth/g": Mouth(4, 1.00, 0.120, 0.001, 1.0, 0.0, 0.0, 0.0),
    "mouth/h": Mouth(16, 1.00, 0.140, 0.002, 1.0, 1.0, 0.026, 0.0),
    "mouth/happy": Mouth(15, 1.00, 0.158, 0.020, 1.0, 1.0, 0.0, 0.0),
    "mouth/sad": Mouth(0, 1.00, 0.125, -0.018, 1.0, 0.0, 0.0, 0.0),
    "mouth/surprised": Mouth(20, 0.76, 0.080, 0.000, 0.0, 0.0, 0.0, 0.0),
    "mouth/afraid": Mouth(7, 1.00, 0.140, -0.008, 1.0, 0.0, 0.0, 0.0),
    "mouth/determined": Mouth(0, 1.00, 0.140, -0.003, 1.0, 0.0, 0.0, 0.0),
    "mouth/pant": Mouth(19, 1.00, 0.158, 0.018, 1.0, 1.0, 0.0, 0.062),
}
MOUTH_KEYS = [key for key in MOUTHS if key]

SEAM = 0.572
HINGE = BONES["jaw"][0]
MUZZLE_POWER = 2.8
MUZZLE = [
    (-0.262, 0.059, 0.061, 0.028),
    (-0.330, 0.060, 0.062, 0.033),
    (-0.390, 0.058, 0.059, 0.032),
    (-0.435, 0.055, 0.056, 0.030),
    (-0.455, 0.049, 0.050, 0.026),
    (-0.465, 0.038, 0.039, 0.019),
]
JAW_LENGTH, JAW_WIDTH = 0.95, 0.92
LIP = np.array([(0.0, -0.4655), *((wide, y) for y, wide, _, _ in reversed(MUZZLE))])
REACH = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(LIP, axis=0), axis=1))])


def on_lip(distance: float, out: float, height: float) -> Array:
    """A point on the muzzle where it is sawn into two jaws.

    Args:
        distance: How far it lies from the middle of the front, positive to the dog's left.
        out: How far it stands off the wood; below zero it lies inside.
        height: How high it lies above the cut.
    """

    def at(reach: float) -> Array:
        return np.array([np.interp(reach, REACH, LIP[:, 0]), np.interp(reach, REACH, LIP[:, 1])])

    reach, step = abs(distance), 0.004
    along = at(reach + step) - at(max(0.0, reach - step))
    normal = np.array([along[1], -along[0]]) / np.linalg.norm(along)
    x, y = at(reach) + normal * out
    return np.array([math.copysign(x, distance), y, SEAM + height])


def lowered(points: Array, shape: Mouth) -> Array:
    """Points of the lower jaw after it narrows and turns down around its hinge."""
    turn = math.radians(shape.opened)
    ahead, above = HINGE[1] - points[:, 1], points[:, 2] - HINGE[2]
    return np.column_stack(
        [
            points[:, 0] * shape.wide,
            HINGE[1] - ahead * math.cos(turn) - above * math.sin(turn),
            HINGE[2] - ahead * math.sin(turn) + above * math.cos(turn),
        ]
    )


def arch(y: float, wide: float, high: float) -> Array:
    """Half a cross-section of the muzzle that stands on the cut, or hangs from it."""
    edge = [rounded(turn, MUZZLE_POWER) for turn in np.linspace(0, math.pi, 13)]
    return np.array([(wide * c, y, SEAM + high * s) for c, s in edge])


def keyed(build: Callable[[Mouth], Solid]) -> Solid:
    """A part of the mouth at rest, with its shape under every mouth key."""
    return replace(build(MOUTHS[""]), keys={key: build(MOUTHS[key]).vertices for key in MOUTH_KEYS})


def lower_jaw(shape: Mouth) -> Solid:
    back = MUZZLE[0][0]
    rings = [
        lowered(arch(back + (y - back) * JAW_LENGTH, wide * JAW_WIDTH, -below), shape)
        for y, wide, _, below in MUZZLE
    ]
    return skin(rings, rigid("jaw"))


def throat(shape: Mouth) -> Solid:
    """The dark inside, whose roof stays in the upper jaw while its floor follows the lower one."""
    rings = []
    for y, half in ((-0.284, 0.044), (-0.330, 0.044), (-0.390, 0.042), (-0.414, 0.039)):
        roof = np.array(
            [(half * shape.wide, y, SEAM + 0.012), (-half * shape.wide, y, SEAM + 0.012)]
        )
        floor = np.array([(-half, y, SEAM - 0.010), (half, y, SEAM - 0.010)])
        rings.append(np.vstack([roof, lowered(floor, shape)]))
    return skin(rings, lips)


def tongue(shape: Mouth) -> Solid:
    """A flat tongue that rests inside the lower jaw and can bend over its front."""
    level, bend, flat = SEAM - 0.012 + 0.017 * shape.tongue, 0.016, 0.134
    widths = (0.018, 0.025, 0.027, 0.027, 0.027, 0.027, 0.027, 0.027, 0.026, 0.024, 0.019, 0.008)
    path = []
    for part in np.linspace(0, 1, len(widths)):
        length = part * (0.118 + shape.out)
        over = max(0.0, length - flat)
        turn = min(over / bend, math.pi / 2)
        path.append(
            np.array(
                [
                    0.0,
                    -0.320 - min(length, flat) - bend * math.sin(turn),
                    level
                    + shape.tip * part**2
                    - bend * (1 - math.cos(turn))
                    - max(0.0, over - bend * math.pi / 2),
                ]
            )
        )
    made = loft(path, [(0.0055, wide) for wide in widths], TONGUE, rigid("jaw"))
    return replace(made, vertices=lowered(made.vertices, shape))


def teeth(shape: Mouth) -> Solid:
    """A row along the upper jaw that rests inside the lower one and can slip up out of sight."""
    raised = (1 - shape.teeth) * 0.015
    rings = [
        np.array(
            [
                on_lip(distance, out, height + raised)
                for out, height in (
                    (-0.016, 0.004),
                    (-0.016, -0.010),
                    (-0.021, -0.010),
                    (-0.021, 0.004),
                )
            ]
        )
        for distance in np.linspace(-0.110, 0.110, 21)
    ]
    return skin(rings, rigid("head"))


def lip(u: float, v: float, key: str) -> Array:
    shape = MOUTHS[key]
    height = shape.smile * abs(u) ** 3 if shape.smile > 0 else -shape.smile * (1 - u * u)
    sunk = 1 - (1 - (height / MUZZLE[1][2]) ** MUZZLE_POWER) ** (1 / MUZZLE_POWER)
    thick = 0.0019 * math.sqrt(max(0.0, 1 - u**6)) + 0.0002
    return on_lip(u * shape.corner, 0.0026 - sunk * MUZZLE[1][1], height + (v + 1) * thick)


def material(colour: str) -> bpy.types.Material:
    if colour in bpy.data.materials:
        return bpy.data.materials[colour]
    made = bpy.data.materials.new(colour)
    made.use_nodes = True
    code = COLOURS[colour].removeprefix("#")
    levels = [int(code[at : at + 2], 16) / 255 for at in (0, 2, 4)]
    linear = [
        level / 12.92 if level <= SRGB_KNEE else ((level + 0.055) / 1.055) ** 2.4
        for level in levels
    ]
    made.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*linear, 1)
    return made


def add_object(look: Look, solids: list[Solid]) -> bpy.types.Object:
    """Join solids into one object with a colour, a group, bone weights, and shape keys."""
    faces: Faces = []
    count = 0
    for solid in solids:
        faces += [tuple(index + count for index in face) for face in solid.faces]
        count += len(solid.vertices)
    mesh = bpy.data.meshes.new(look.name)
    mesh.from_pydata([vertex.tolist() for solid in solids for vertex in solid.vertices], [], faces)
    mesh.materials.append(material(look.colour))
    mesh.shade_smooth()
    made = bpy.data.objects.new(look.name, mesh)
    made["group"] = look.group
    bpy.context.collection.objects.link(made)
    shares = [solid.weights(vertex) for solid in solids for vertex in solid.vertices]
    for index, share in enumerate(shares):
        for bone, weight in share.items():
            if weight > SMALLEST_WEIGHT:
                members = made.vertex_groups.get(bone) or made.vertex_groups.new(name=bone)
                members.add([index], float(weight), "REPLACE")
    if solids[0].keys:
        made.shape_key_add(name="Basis")
    for key in solids[0].keys:
        block = made.shape_key_add(name=key)
        for index, vertex in enumerate(np.vstack([solid.keys[key] for solid in solids])):
            block.data[index].co = vertex.tolist()
    return made


CHEST: Trunk = [
    (-0.199, 0.408, 0.040, 0.050),
    (-0.191, 0.407, 0.061, 0.073),
    (-0.168, 0.404, 0.077, 0.094),
    (-0.130, 0.400, 0.086, 0.108),
    (-0.085, 0.401, 0.086, 0.107),
    (-0.058, 0.403, 0.077, 0.095),
    (-0.048, 0.404, 0.055, 0.068),
]
RUMP: Trunk = [
    (0.046, 0.404, 0.052, 0.064),
    (0.056, 0.404, 0.073, 0.090),
    (0.090, 0.405, 0.082, 0.103),
    (0.140, 0.408, 0.082, 0.100),
    (0.180, 0.414, 0.070, 0.083),
    (0.206, 0.420, 0.050, 0.058),
    (0.215, 0.424, 0.028, 0.032),
]
TAIL = {
    "tail1": [0.017, 0.022, 0.024, 0.023, 0.017],
    "tail2": [0.016, 0.021, 0.023, 0.022, 0.016],
    "tail3": [0.015, 0.020, 0.022, 0.020, 0.015],
    "tail4": [0.014, 0.019, 0.019, 0.015, 0.006],
}
EAR_SHAPE = [
    (0.05, 0.020, 0.010),
    (0.25, 0.030, 0.011),
    (0.50, 0.032, 0.011),
    (0.75, 0.028, 0.010),
    (0.98, 0.019, 0.008),
    (1.12, 0.010, 0.005),
    (1.16, 0.003, 0.002),
]


def ear(side: str, first: int, grow: float) -> Solid:
    """A flat ear from one of its rings up to the tip."""
    start, end, _ = BONES[f"{side}Ear"]
    rings = EAR_SHAPE[first:]
    return loft(
        [start + (end - start) * (part + grow) for part, _, _ in rings],
        [(wide + grow, thick + grow) for _, wide, thick in rings],
        EAR,
        rigid(f"{side}Ear"),
    )


def paw(bone: str, heel: float, high: float) -> list[Solid]:
    """A paw with three toes that stands on the ground.

    Args:
        bone: The bone that it follows.
        heel: Where it begins; it reaches forward from there.
        high: Half the height under the leg, which has to reach the lowest joint.
    """
    rings = [
        (0.000, high * 0.85, 0.014, high * 0.45),
        (-0.007, high * 0.95, 0.024, high * 0.88),
        (-0.028, high, 0.029, high),
        (-0.054, 0.026, 0.031, 0.026),
        (-0.072, 0.019, 0.029, 0.019),
        (-0.080, 0.016, 0.022, 0.013),
    ]
    x = BONES[bone][0][0]
    path = [np.array([x, heel + y, z]) for y, z, _, _ in rings]
    toes = [
        ellipsoid(
            np.array([x + across, heel - 0.078 + abs(across) * 0.35, 0.0145]),
            np.array([0.0112, 0.0170, 0.0145]),
            (7, 14),
            bone,
        )
        for across in (-0.0195, 0.0, 0.0195)
    ]
    return [loft(path, [ring[2:] for ring in rings], PAW, rigid(bone)), *toes]


def leg(side: str) -> tuple[list[Solid], list[Solid]]:
    """The wood and the joints of the front and the hind leg of one side."""
    wood = [
        limb(f"{side}FrontShoulder", [0.026, 0.035, 0.037, 0.036, 0.029], (-0.05, 0.90)),
        limb(f"{side}FrontUpper", [0.024, 0.030, 0.031, 0.028, 0.022], (0.14, 0.88)),
        limb(f"{side}FrontLower", [0.020, 0.025, 0.026, 0.024, 0.021, 0.017], (0.10, 0.92)),
        *paw(f"{side}FrontPaw", -0.112, 0.037),
        limb(f"{side}HindUpper", [0.036, 0.044, 0.045, 0.040, 0.033, 0.026], (0.05, 0.90)),
        limb(f"{side}HindLower", [0.024, 0.030, 0.030, 0.026, 0.021, 0.017], (0.10, 0.92)),
        limb(f"{side}HindHock", [0.017, 0.020, 0.020, 0.018, 0.016], (0.10, 0.90)),
        *paw(f"{side}HindPaw", 0.206, 0.030),
    ]
    joints = [
        joint(f"{side}{part}", radius)
        for part, radius in (
            ("FrontUpper", 0.034),
            ("FrontLower", 0.0275),
            ("FrontPaw", 0.0215),
            ("HindUpper", 0.043),
            ("HindLower", 0.0315),
            ("HindHock", 0.0230),
            ("HindPaw", 0.0205),
        )
    ]
    return wood, joints


def make_body() -> list[bpy.types.Object]:
    upper_jaw = skin([arch(y, wide, above) for y, wide, above, _ in MUZZLE], rigid("head"))
    wood = [
        block(CHEST, rigid("chest")),
        block(RUMP, rigid("hips")),
        limb("neck", [0.050, 0.056, 0.056, 0.053, 0.046], (0.16, 0.84)),
        ellipsoid(HEAD, HEAD_SIZE, (18, 28), "head"),
        upper_jaw,
        *(limb(bone, widths, (0.12, 0.90)) for bone, widths in TAIL.items()),
        *(ear(side, 0, 0.0) for side in SIDES),
    ]
    joints = [
        ellipsoid(np.array([0.0, 0.0, 0.403]), np.array([0.071, 0.075, 0.090]), (12, 20), "spine"),
        ellipsoid(
            np.array([0.0, -0.460, SEAM + 0.042]), np.array([0.019, 0.013, 0.014]), (8, 14), "head"
        ),
        joint("neck", 0.065),
        joint("head", 0.052),
        *(joint(bone, 0.0185) for bone in TAIL),
        *(joint(f"{side}Ear", 0.021) for side in SIDES),
    ]
    for side in SIDES:
        more_wood, more_joints = leg(side)
        wood += more_wood
        joints += more_joints
    return [
        add_object(Look("body", "body", "wood"), wood),
        add_object(Look("body-joints", "body", "joint"), joints),
        add_object(Look("mouth-jaw", "body", "wood"), [keyed(lower_jaw)]),
        add_object(Look("mouth-inside", "body", "mouth"), [keyed(throat)]),
        add_object(Look("mouth-tongue", "body", "tongue"), [keyed(tongue)]),
        add_object(Look("mouth-teeth", "body", "white"), [keyed(teeth)]),
    ]


def make_face() -> list[bpy.types.Object]:
    eye_parts = (("rim", "line", 0.0010), ("white", "white", 0.0018), ("pupil", "line", 0.0026))
    eye_keys = [*LIDS, *WIDENED, *GAZE]
    signs = SIDES.values()
    eyes = [
        add_object(
            Look(f"eye-{part}", "body", colour),
            [decal(disc(4, 28), eye(sign, part, lift), eye_keys) for sign in signs],
        )
        for part, colour, lift in eye_parts
    ]
    brows = add_object(
        Look("brows", "body", "line"),
        [decal(strip(3, 11), brow(sign), list(BROWS)) for sign in signs],
    )
    lip_line = add_object(Look("mouth-lip", "body", "line"), [decal(strip(3, 45), lip, MOUTH_KEYS)])
    return [*eyes, brows, lip_line]


def make_paint(shade: str) -> bpy.types.Object:
    """A coat of paint on the back, the ears, and the tail, in one of the two shades."""
    grow = 0.0016
    backs = [
        sheet(
            [(y, z, wide + grow, high + grow) for y, z, wide, high in rings[1:-1]],
            steps=3,
            thick=0.006,
            weights=rigid(bone),
        )
        for rings, bone in ((CHEST, "chest"), (RUMP, "hips"))
    ]
    tail = [
        limb(bone, [width + grow for width in TAIL[bone]], (0.105, 0.915))
        for bone in ("tail2", "tail4")
    ]
    ears = [ear(side, 2, grow) for side in SIDES]
    return add_object(Look(f"paint-{shade}", f"paint-{shade}", shade), [*backs, *tail, *ears])


COLLAR_RING = np.array([0.0, -0.2670, 0.4400])


def make_collar() -> list[bpy.types.Object]:
    start, end, _ = BONES["neck"]
    path = [start + (end - start) * part for part in (0.39, 0.40, 0.58, 0.59)]
    radii = [(radius, radius) for radius in (0.052, 0.0625, 0.0615, 0.052)]
    return [
        add_object(Look("collar", "collar", "collar"), [loft(path, radii, CLOTH, rigid("neck"))]),
        add_object(
            Look("collar-ring", "collar", "metal"), [hoop(COLLAR_RING, 0.0105, 0.0024, "neck")]
        ),
    ]


def make_blanket() -> list[bpy.types.Object]:
    cloth = [
        (-0.080, 0.403, 0.098, 0.116),
        (-0.040, 0.403, 0.099, 0.115),
        (0.000, 0.404, 0.100, 0.114),
        (0.050, 0.405, 0.103, 0.114),
        (0.105, 0.406, 0.107, 0.114),
    ]
    hems = [
        [(y - 0.007, z, wide + 0.002, high + 0.002), (y + 0.007, z, wide + 0.002, high + 0.002)]
        for y, z, wide, high in (cloth[0], cloth[-1])
    ]
    strap = [
        (-0.015, 0.403, 0.086, 0.092),
        (-0.014, 0.403, 0.095, 0.102),
        (0.014, 0.403, 0.095, 0.102),
        (0.015, 0.403, 0.086, 0.092),
    ]
    return [
        add_object(Look("blanket", "blanket", "blanket"), [sheet(cloth, 4, 0.005, trunk)]),
        add_object(
            Look("blanket-trim", "blanket", "trim"),
            [*(sheet(hem, 4, 0.009, trunk) for hem in hems), block(strap, trunk)],
        ),
    ]


def make_skeleton(objects: list[bpy.types.Object]) -> bpy.types.Object:
    armature = bpy.data.armatures.new("dummy-dog")
    skeleton = bpy.data.objects.new("dummy-dog", armature)
    bpy.context.collection.objects.link(skeleton)
    bpy.context.view_layer.objects.active = skeleton
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (head, tail, parent) in BONES.items():
        bone = armature.edit_bones.new(name)
        bone.head, bone.tail = head.tolist(), tail.tolist()
        if parent:
            bone.parent = armature.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    for made in objects:
        made.parent = skeleton
        made.modifiers.new("skeleton", "ARMATURE").object = skeleton
    return skeleton


def add_empty(name: str, bone: str, place: Matrix, skeleton: bpy.types.Object) -> None:
    empty = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(empty)
    empty.parent, empty.parent_type, empty.parent_bone = skeleton, "BONE", bone
    bpy.context.view_layer.update()
    empty.matrix_world = place


def placed(centre: Array, y: Point, z: Point) -> Matrix:
    """A place with its local Y and Z; X follows from both."""
    axes = np.column_stack([np.cross(y, z), y, z])
    return Matrix.LocRotScale(
        Vector(centre.tolist()), Matrix(axes.tolist()), Vector((1.0, 1.0, 1.0))
    )


def main(output: str) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene["blender"] = bpy.app.version_string
    objects = [
        *make_body(),
        *make_face(),
        make_paint("light"),
        make_paint("dark"),
        *make_collar(),
        *make_blanket(),
    ]
    skeleton = make_skeleton(objects)
    mouth = np.array([0.0, -0.395, SEAM])
    add_empty("mouthGrip", "head", placed(mouth, UPWARD, ACROSS), skeleton)
    add_empty("collarRing", "neck", placed(COLLAR_RING, FORWARD, UPWARD), skeleton)
    bpy.ops.export_scene.gltf(
        filepath=output,
        export_format="GLB",
        export_yup=True,
        export_skins=True,
        export_morph=True,
        export_morph_normal=False,
        export_animations=False,
        export_apply=False,
        export_extras=True,
    )


if __name__ == "__main__":
    main(sys.argv[1])
