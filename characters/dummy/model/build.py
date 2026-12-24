# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the dummy, a wooden mannequin with the bones and shape keys of every 3D character.

Args:
    output: The GLB file to write.
"""

import math
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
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
    "strap": "#3f4a54",
    "case": "#b9c0c8",
    "shirt": "#7fa693",
    "belt": "#4f6f60",
    "coat": "#7a5a86",
    "trim": "#d9cfe0",
}
SIDES = {"left": 1, "right": -1}
FORWARD = (0.0, -1.0, 0.0)
UPWARD = (0.0, 0.0, 1.0)

HEAD = np.array([0.0, 0.0, 0.93])
HEAD_SIZE = np.array([0.136, 0.134, 0.165])
HEAD_TAPER = 0.10
PALM_THICKNESS = 0.016
STICK_RADIUS = 0.0095
SRGB_KNEE = 0.04045
SMALLEST_WEIGHT = 0.001
SHORTEST = 1e-9

type Array = np.ndarray
type Faces = list[tuple[int, ...]]
type Outline = tuple[list[tuple[float, float]], Faces]
type Place = Callable[[float, float, str], tuple[float, float]]
type Weights = Callable[[Array], dict[str, float]]


@dataclass(frozen=True)
class Look:
    """What an object is called, the group that shows or hides it, its colour, and its shading."""

    name: str
    group: str
    colour: str
    shading: str | None = None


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
    up: tuple[float, float, float]
    power: float


ROUND = Section(sides=14, up=FORWARD, power=2.0)
THIN = Section(sides=8, up=FORWARD, power=2.0)
BLOCK = Section(sides=20, up=FORWARD, power=2.4)
CLOTH = Section(sides=26, up=FORWARD, power=2.2)
SLEEVE = Section(sides=18, up=FORWARD, power=2.0)
FOOT = Section(sides=16, up=UPWARD, power=2.6)


@dataclass(frozen=True)
class Side:
    """The joints of one side of the body; left is the character's own left."""

    name: str
    sign: int

    def at(self, x: float, y: float, z: float) -> Array:
        return np.array([self.sign * x, y, z])

    @property
    def hip(self) -> Array:
        return self.at(0.056, 0, 0.395)

    @property
    def knee(self) -> Array:
        return self.at(0.065, -0.004, 0.235)

    @property
    def ankle(self) -> Array:
        return self.at(0.067, 0.004, 0.070)

    @property
    def shoulder(self) -> Array:
        return self.at(0.093, 0.004, 0.682)

    @property
    def down(self) -> Array:
        """The way the straight arm points at rest."""
        lean = math.radians(42)
        return self.at(math.sin(lean), 0, -math.cos(lean))

    @property
    def inwards(self) -> Array:
        """The way the palm faces at rest."""
        return np.cross(self.down, FORWARD) * self.sign

    @property
    def elbow(self) -> Array:
        return self.shoulder + self.down * 0.118

    @property
    def wrist(self) -> Array:
        return self.elbow + self.down * 0.108

    @property
    def palm(self) -> Array:
        return self.wrist + self.down * 0.030

    def fingers(self) -> dict[str, tuple[Array, Array, Array]]:
        """The root, the middle joint, and the tip of every finger."""
        joints = {}
        for name, offset, spread, length in (
            ("Index", 0.0215, 0.16, 0.034),
            ("Middle", 0.001, 0.0, 0.037),
            ("Little", -0.0195, -0.16, 0.030),
        ):
            root = self.palm + self.down * 0.022 + np.array(FORWARD) * offset
            way = self.down * math.cos(spread) + np.array(FORWARD) * math.sin(spread)
            joints[name] = (root, root + way * length * 0.55, root + way * length * 1.1)
        return joints

    def thumb(self) -> tuple[Array, Array]:
        root = self.palm - self.down * 0.006 + np.array(FORWARD) * 0.020
        return root, root + (self.down * 0.55 + np.array(FORWARD) * 0.83) * 0.034


def smooth(low: float, high: float, value: float) -> float:
    part = min(1.0, max(0.0, (value - low) / (high - low)))
    return part * part * (3 - 2 * part)


def rigid(bone: str) -> Weights:
    return lambda _: {bone: 1.0}


def trunk(vertex: Array) -> dict[str, float]:
    spine, chest = smooth(0.43, 0.51, vertex[2]), smooth(0.54, 0.64, vertex[2])
    return {"hips": 1 - spine, "spine": spine * (1 - chest), "chest": chest}


def bent_arm(side: Side) -> Weights:
    def weigh(vertex: Array) -> dict[str, float]:
        low = smooth(0.096, 0.140, float(np.dot(vertex - side.shoulder, side.down)))
        return {f"{side.name}UpperArm": 1 - low, f"{side.name}LowerArm": low}

    return weigh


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
    vertices = []
    for index, (centre, (wide, high)) in enumerate(zip(path, radii, strict=True)):
        ahead = path[min(index + 1, len(path) - 1)] - path[max(index - 1, 0)]
        ahead = ahead / np.linalg.norm(ahead)
        up = np.array(section.up) - ahead * np.dot(section.up, ahead)
        up /= np.linalg.norm(up)
        across = np.cross(ahead, up)
        for step in range(section.sides):
            turn = 2 * math.pi * step / section.sides
            c, s = (
                math.copysign(abs(value) ** (2 / section.power), value)
                for value in (math.cos(turn), math.sin(turn))
            )
            vertices.append(centre + across * wide * c + up * high * s)
    last = len(vertices) - section.sides
    faces = [
        *grid(len(path), section.sides, wrap=True),
        tuple(reversed(range(section.sides))),
        tuple(range(last, len(vertices))),
    ]
    table = np.array(vertices)
    return Solid(table, turned_out(table, faces), weights, {})


def upright(
    rings: Iterable[tuple[float, float, float]], section: Section, weights: Weights
) -> Solid:
    """Rings around the middle of the body, each with its height, half width, and half depth."""
    heights, wide, deep = zip(*rings, strict=True)
    path = [np.array([0.0, 0.0, height]) for height in heights]
    return loft(path, list(zip(wide, deep, strict=True)), section, weights)


def limb(start: Array, end: Array, widths: list[float], bone: str) -> Solid:
    """A turned wooden limb between two ball joints."""
    path = [start + (end - start) * part for part in np.linspace(0.12, 0.90, len(widths))]
    return loft(path, [(width, width) for width in widths], ROUND, rigid(bone))


def pill(start: Array, end: Array, width: float, bone: str) -> Solid:
    """A short stick with round ends."""
    way = (end - start) / np.linalg.norm(end - start)
    path, radii = [], []
    for point, angles in ((start, (-80, -45, 0)), (end, (0, 45, 80))):
        for angle in map(math.radians, angles):
            path.append(point + way * width * math.sin(angle))
            radii.append((width * math.cos(angle), width * math.cos(angle)))
    return loft(path, radii, THIN, rigid(bone))


def ellipsoid(centre: Array, size: Array, detail: tuple[int, int], bone: str) -> Solid:
    """A ball with its own width, depth, and height, and a number of rows and columns."""
    rows, columns = detail
    angles = [math.pi * (row + 0.05) / (rows - 0.9) for row in range(rows)]
    path = [centre + np.array([0, 0, -size[2] * math.cos(angle)]) for angle in angles]
    radii = [(size[0] * math.sin(angle), size[1] * math.sin(angle)) for angle in angles]
    return loft(path, radii, Section(columns, FORWARD, 2.0), rigid(bone))


def joint(centre: Array, radius: float, bone: str) -> Solid:
    return ellipsoid(centre, np.full(3, radius), (10, 14), bone)


def front_of_head(x: float, z: float) -> Array:
    height = (z - HEAD[2]) / HEAD_SIZE[2]
    taper = 1 + HEAD_TAPER * height
    deep = 1 - (x / (HEAD_SIZE[0] * taper)) ** 2 - height**2
    return np.array([x, -HEAD_SIZE[1] * taper * math.sqrt(deep), z])


def on_face(x: float, z: float, lift: float) -> Array:
    step = 0.001
    across = front_of_head(x + step, z) - front_of_head(x - step, z)
    above = front_of_head(x, z + step) - front_of_head(x, z - step)
    normal = np.cross(across, above)
    return front_of_head(x, z) + normal / np.linalg.norm(normal) * lift


def decal(outline: Outline, place: Place, lift: float, keys: list[str]) -> Solid:
    """A thin shape that lies on the face and moves with shape keys.

    Args:
        outline: Points in the unit square and the faces between them.
        place: Where a point lies on the face under a shape key; the empty key is at rest.
        lift: How far the shape stands off the face.
        keys: The shape keys that move it.
    """
    points, faces = outline

    def lay(key: str) -> Array:
        return np.array([on_face(*place(u, v, key), lift) for u, v in points])

    vertices = lay("")
    first, second, third = (vertices[index] for index in faces[-1][:3])
    if np.cross(second - first, third - first)[1] > 0:
        faces = [face[::-1] for face in faces]
    return Solid(vertices, faces, rigid("head"), {key: lay(key) for key in keys})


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


EYE_AT = (0.046, 0.932)
EYE_SIZE = (0.0235, 0.0275)
PUPIL_SIZE = (0.0125, 0.0150)
RIM = 0.0024
LIDS = {"eyes/closed": 0.0, "eyes/half": 0.5}
WIDENED = {"eyes/wide": 1.16}
GAZE = {
    "look/left": (0.0095, 0.0),
    "look/right": (-0.0095, 0.0),
    "look/up": (0.0, 0.0115),
    "look/down": (0.0, -0.0115),
}


def eye(side: Side, part: str) -> Place:
    def place(u: float, v: float, key: str) -> tuple[float, float]:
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
            closed = -0.0045 - 0.0055 * inside
            lid = closed + (high * inside - closed) * LIDS[key]
            top, bottom = min(top, lid + grow), min(bottom, lid)
            if not LIDS[key]:
                top, bottom = closed + grow * 0.6, closed - grow * 0.6
        level = (v / half + 1) / 2 if half > SHORTEST else 0.5
        return side.sign * EYE_AT[0] + x, EYE_AT[1] + bottom + (top - bottom) * level

    return place


BROWS = {
    "brows/happy": (0.007, 0.0),
    "brows/sad": (0.002, 0.30),
    "brows/surprised": (0.014, 0.0),
    "brows/afraid": (0.009, 0.32),
    "brows/determined": (-0.006, -0.38),
}


def brow(side: Side) -> Place:
    def place(u: float, v: float, key: str) -> tuple[float, float]:
        raised, tilt = BROWS.get(key, (0.0, 0.0))
        x = u * 0.0195
        z = EYE_AT[1] + 0.0440 + raised - tilt * x * side.sign + 0.0040 * (1 - u * u)
        thick = 0.0034 * math.sqrt(max(0.0, 1 - u**4)) + 0.0003
        return side.sign * EYE_AT[0] + x, z + v * thick

    return place


@dataclass(frozen=True)
class Mouth:
    """Half its width, how far the lips part up and down, its smile, and what shows inside."""

    wide: float
    up: float
    low: float
    smile: float
    teeth: float
    tongue: float


MOUTH_HEIGHT = 0.866
MOUTHS = {
    "": Mouth(0.022, 0.0006, 0.0006, 0.0050, 0.0, 0.0),
    "mouth/a": Mouth(0.020, 0.0010, 0.0010, 0.0, 0.0, 0.0),
    "mouth/b": Mouth(0.023, 0.0050, 0.0050, 0.0020, 1.0, 0.0),
    "mouth/c": Mouth(0.023, 0.0075, 0.0120, 0.0020, 0.35, 0.40),
    "mouth/d": Mouth(0.024, 0.0100, 0.0210, 0.0020, 0.25, 0.40),
    "mouth/e": Mouth(0.017, 0.0095, 0.0125, 0.0, 0.0, 0.30),
    "mouth/f": Mouth(0.010, 0.0070, 0.0075, 0.0, 0.0, 0.0),
    "mouth/g": Mouth(0.021, 0.0050, 0.0040, 0.0015, 0.75, 0.0),
    "mouth/h": Mouth(0.022, 0.0090, 0.0155, 0.0020, 0.25, 0.72),
    "mouth/happy": Mouth(0.033, 0.0035, 0.0150, 0.0130, 0.45, 0.0),
    "mouth/sad": Mouth(0.022, 0.0009, 0.0009, -0.0090, 0.0, 0.0),
    "mouth/surprised": Mouth(0.0135, 0.0110, 0.0145, 0.0, 0.0, 0.0),
    "mouth/afraid": Mouth(0.027, 0.0050, 0.0060, -0.0055, 1.0, 0.0),
    "mouth/determined": Mouth(0.022, 0.0013, 0.0013, -0.0015, 0.0, 0.0),
}


def mouth(part: str) -> Place:
    def place(u: float, v: float, key: str) -> tuple[float, float]:
        shape = MOUTHS[key]
        grow = 0.0020 if part == "rim" else 0.0
        full = math.sqrt(max(0.0, 1 - u * u))
        middle = shape.smile * (u * u - 0.35)
        top = middle + shape.up * full + grow * (0.3 + 0.7 * full)
        bottom = middle - shape.low * full - grow * (0.3 + 0.7 * full)
        if part == "teeth":
            bottom = top - (top - bottom) * shape.teeth
        if part == "tongue":
            top = bottom + (top - bottom) * shape.tongue * full
        return u * (shape.wide + grow), MOUTH_HEIGHT + bottom + (top - bottom) * (v + 1) / 2

    return place


@dataclass(frozen=True)
class Spot:
    """A place on a limb: its middle, its direction, the way out, its radius, and its bone."""

    centre: Array
    along: Array
    out: Array
    radius: float
    bone: str


def worn(spot: Spot, half: tuple[float, float], thick: float, power: float) -> Solid:
    """A plate that bends around a limb and whose rim sinks into it."""
    around = np.cross(spot.along, spot.out)
    around /= np.linalg.norm(around)
    out = np.cross(around, spot.along)
    points, faces = disc(5, 24)
    vertices = []
    for u, v in points:
        ring = math.hypot(u, v)
        c, s = (
            math.copysign(abs(value / ring) ** (2 / power), value) * ring if ring else 0.0
            for value in (u, v)
        )
        turn = s * half[1] / spot.radius
        height = (thick + 0.001) * math.sqrt(1 - min(1.0, ring) ** 6) - 0.001
        ray = out * math.cos(turn) + around * math.sin(turn)
        vertices.append(spot.centre + spot.along * c * half[0] + ray * (spot.radius + height))
    first, second, third = (vertices[index] for index in faces[0])
    if np.dot(np.cross(second - first, third - first), out) < 0:
        faces = [face[::-1] for face in faces]
    return Solid(np.array(vertices), faces, rigid(spot.bone), {})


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
    if look.shading:
        made["shading"] = look.shading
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


def make_torso() -> list[bpy.types.Object]:
    chest = [
        (0.572, 0.046, 0.036),
        (0.588, 0.070, 0.052),
        (0.625, 0.083, 0.060),
        (0.665, 0.086, 0.060),
        (0.695, 0.074, 0.052),
        (0.714, 0.044, 0.036),
    ]
    neck = [(0.700, 0.027, 0.027), (0.745, 0.024, 0.024), (0.790, 0.027, 0.027)]
    head = ellipsoid(HEAD, HEAD_SIZE, (18, 26), "head")
    head.vertices[:, :2] *= 1 + HEAD_TAPER * (head.vertices[:, 2:] - HEAD[2]) / HEAD_SIZE[2]
    pegs = [
        (on_face(0, 0.900, 0.002), (0.0095, 0.0095, 0.0085)),
        (HEAD + HEAD_SIZE * (0, 0, 1), (0.020, 0.020, 0.015)),
        *((HEAD + HEAD_SIZE * (sign, 0, 0), (0.012, 0.024, 0.024)) for sign in SIDES.values()),
    ]
    joints = [
        joint(np.array([0.0, 0.0, 0.537]), 0.052, "spine"),
        upright(neck, ROUND, rigid("neck")),
        *(ellipsoid(centre, np.array(size), (8, 14), "head") for centre, size in pegs),
    ]
    return [
        add_object(Look("head", "body", "wood", "clean"), [head]),
        add_object(Look("body", "body", "wood"), [upright(chest, BLOCK, rigid("chest"))]),
        add_object(Look("body-joints", "body", "joint"), joints),
    ]


def make_arms(sides: list[Side]) -> list[bpy.types.Object]:
    wood, joints = [], []
    for side in sides:
        upper, lower = f"{side.name}UpperArm", f"{side.name}LowerArm"
        wood += [
            limb(side.shoulder, side.elbow, [0.022, 0.027, 0.028, 0.028, 0.025, 0.021], upper),
            limb(side.elbow, side.wrist, [0.019, 0.024, 0.025, 0.023, 0.020, 0.016], lower),
        ]
        joints += [joint(side.shoulder, 0.032, upper), joint(side.elbow, 0.0255, lower)]
    return [
        add_object(Look("arms", "arms", "wood"), wood),
        add_object(Look("arms-joints", "arms", "joint"), joints),
    ]


def make_hands(sides: list[Side]) -> list[bpy.types.Object]:
    wood, joints = [], []
    for side in sides:
        hand = f"{side.name}Hand"
        path = [side.wrist + side.down * part for part in (0.010, 0.017, 0.036, 0.052, 0.060)]
        radii = [
            (0.014, 0.010),
            (0.024, 0.015),
            (0.030, PALM_THICKNESS),
            (0.029, 0.014),
            (0.022, 0.009),
        ]
        wood.append(loft(path, radii, Section(16, tuple(side.inwards), 2.4), rigid(hand)))
        for finger, (root, middle, tip) in side.fingers().items():
            wood += [
                pill(root, middle, 0.0098, f"{side.name}{finger}1"),
                pill(middle, tip, 0.0090, f"{side.name}{finger}2"),
            ]
        wood.append(pill(*side.thumb(), 0.0105, f"{side.name}Thumb"))
        joints.append(joint(side.wrist, 0.0185, hand))
    return [
        add_object(Look("hands", "hands", "wood"), wood),
        add_object(Look("hands-joints", "hands", "joint"), joints),
    ]


def make_legs(sides: list[Side]) -> list[bpy.types.Object]:
    foot = [
        (0.047, 0.018, 0.018, 0.013),
        (0.036, 0.027, 0.029, 0.027),
        (0.005, 0.030, 0.033, 0.030),
        (-0.035, 0.025, 0.037, 0.025),
        (-0.072, 0.019, 0.033, 0.019),
        (-0.090, 0.014, 0.018, 0.011),
    ]
    wood, joints = [], []
    for side in sides:
        upper, lower, sole = (f"{side.name}{part}" for part in ("UpperLeg", "LowerLeg", "Foot"))
        path = [np.array([side.ankle[0], y, z]) for y, z, _, _ in foot]
        wood += [
            limb(side.hip, side.knee, [0.030, 0.036, 0.037, 0.037, 0.035, 0.028], upper),
            limb(side.knee, side.ankle, [0.025, 0.032, 0.033, 0.029, 0.024, 0.019], lower),
            loft(path, [(wide, high) for _, _, wide, high in foot], FOOT, rigid(sole)),
        ]
        joints += [joint(side.knee, 0.031, lower), joint(side.ankle, 0.023, sole)]
    return [
        add_object(Look("legs", "legs", "wood"), wood),
        add_object(Look("legs-joints", "legs", "joint"), joints),
    ]


def make_face(sides: list[Side]) -> list[bpy.types.Object]:
    round_shape, brow_shape, mouth_shape = disc(4, 28), strip(3, 11), strip(5, 19)
    eye_parts = (("rim", "line", 0.0010), ("white", "white", 0.0018), ("pupil", "line", 0.0026))
    mouth_parts = (
        ("rim", "line", 0.0010),
        ("inside", "mouth", 0.0018),
        ("tongue", "tongue", 0.0026),
        ("teeth", "white", 0.0034),
    )
    eye_keys, mouth_keys = [*LIDS, *WIDENED, *GAZE], [key for key in MOUTHS if key]
    eyes = [
        add_object(
            Look(f"eye-{part}", "body", colour, "flat"),
            [decal(round_shape, eye(side, part), lift, eye_keys) for side in sides],
        )
        for part, colour, lift in eye_parts
    ]
    brows = add_object(
        Look("brows", "body", "line", "flat"),
        [decal(brow_shape, brow(side), 0.0016, list(BROWS)) for side in sides],
    )
    mouths = [
        add_object(
            Look(f"mouth-{part}", "body", colour, "flat"),
            [decal(mouth_shape, mouth(part), lift, mouth_keys)],
        )
        for part, colour, lift in mouth_parts
    ]
    return [*eyes, brows, *mouths]


def make_watch(side: Side) -> list[bpy.types.Object]:
    rings = [(0.0705, 0.0170), (0.0710, 0.0225), (0.0850, 0.0215), (0.0855, 0.0160)]
    bone = f"{side.name}LowerArm"
    strap = tube(side.elbow, side.down, rings, rigid(bone))
    wrist = Spot(side.elbow + side.down * 0.078, side.down, -side.inwards, 0.0218, bone)
    case, dial = worn(wrist, (0.015, 0.015), 0.0050, 2), worn(wrist, (0.011, 0.011), 0.0065, 2)
    return [
        add_object(Look("watch-strap", "watch", "strap"), [strap]),
        add_object(Look("watch-case", "watch", "case"), [case]),
        add_object(Look("watch-dial", "watch", "white"), [dial]),
    ]


def tube(start: Array, way: Array, rings: list[tuple[float, float]], weights: Weights) -> Solid:
    """Cloth around a limb; every ring is its distance from the start of the limb and its radius."""
    path = [start + way * along for along, _ in rings]
    return loft(path, [(radius, radius) for _, radius in rings], SLEEVE, weights)


def make_shorts(sides: list[Side]) -> list[bpy.types.Object]:
    waist = [
        (0.354, 0.028, 0.032),
        (0.356, 0.040, 0.040),
        (0.372, 0.062, 0.055),
        (0.408, 0.085, 0.066),
        (0.450, 0.086, 0.066),
        (0.482, 0.078, 0.062),
        (0.512, 0.066, 0.057),
        (0.513, 0.050, 0.045),
    ]
    dome = [
        (0.002 - 0.041 * math.cos(turn), 0.0004 + 0.0410 * math.sin(turn))
        for turn in np.linspace(0, math.pi / 2, 6)
    ]
    leg = [*dome, (0.050, 0.0420), (0.100, 0.0430), (0.101, 0.0340)]
    legs = [
        tube(
            side.hip,
            (side.knee - side.hip) / np.linalg.norm(side.knee - side.hip),
            leg,
            rigid(f"{side.name}UpperLeg"),
        )
        for side in sides
    ]
    cloth = [upright(waist, CLOTH, rigid("hips")), *legs]
    return [add_object(Look("shorts", "shorts", "belt"), cloth)]


def make_shirt() -> list[bpy.types.Object]:
    cloth = [
        (0.500, 0.076, 0.060),
        (0.501, 0.089, 0.070),
        (0.540, 0.088, 0.067),
        (0.600, 0.092, 0.069),
        (0.655, 0.095, 0.070),
        (0.680, 0.0915, 0.0670),
        (0.698, 0.0820, 0.0605),
        (0.711, 0.0680, 0.0530),
        (0.719, 0.0510, 0.0450),
        (0.723, 0.0380, 0.0380),
        (0.724, 0.0300, 0.0300),
    ]
    hem = [
        (0.496, 0.080, 0.062),
        (0.497, 0.0935, 0.0740),
        (0.512, 0.0930, 0.0735),
        (0.513, 0.084, 0.064),
    ]
    return [
        add_object(Look("shirt", "shirt", "shirt"), [upright(cloth, CLOTH, trunk)]),
        add_object(Look("shirt-hem", "shirt", "belt"), [upright(hem, CLOTH, trunk)]),
    ]


def make_sleeves(sides: list[Side], rings: list[tuple[float, float]]) -> list[Solid]:
    return [tube(side.shoulder, side.down, rings, bent_arm(side)) for side in sides]


def make_coat(sides: list[Side]) -> list[bpy.types.Object]:
    cloth = [
        (0.508, 0.086, 0.068),
        (0.509, 0.107, 0.086),
        (0.550, 0.104, 0.082),
        (0.600, 0.106, 0.081),
        (0.655, 0.106, 0.080),
        (0.692, 0.098, 0.074),
        (0.715, 0.076, 0.062),
        (0.728, 0.054, 0.050),
        (0.729, 0.040, 0.040),
    ]
    hem = [
        (0.504, 0.088, 0.070),
        (0.505, 0.112, 0.091),
        (0.527, 0.110, 0.089),
        (0.528, 0.096, 0.074),
    ]
    collar = [
        (0.712, 0.044, 0.044),
        (0.713, 0.060, 0.058),
        (0.752, 0.064, 0.062),
        (0.753, 0.050, 0.050),
    ]
    dome = [
        (0.006 - 0.046 * math.cos(turn), 0.0004 + 0.0425 * math.sin(turn))
        for turn in np.linspace(0, math.pi / 2, 6)
    ]
    sleeve = [
        *dome,
        (0.035, 0.0415),
        (0.065, 0.0400),
        (0.095, 0.0385),
        (0.118, 0.0375),
        (0.141, 0.0365),
        (0.175, 0.0350),
        (0.212, 0.0340),
        (0.213, 0.0240),
    ]
    cuff = [(0.194, 0.0300), (0.195, 0.0385), (0.221, 0.0385), (0.222, 0.0240)]
    buttons = ((0.675, 0.0780, "chest"), (0.620, 0.0810, "chest"), (0.560, 0.0820, "spine"))
    size = np.array([0.0085, 0.0045, 0.0085])
    return [
        add_object(
            Look("coat", "coat", "coat"),
            [upright(cloth, CLOTH, trunk), *make_sleeves(sides, sleeve)],
        ),
        add_object(
            Look("coat-trim", "coat", "trim"),
            [
                upright(hem, CLOTH, trunk),
                upright(collar, CLOTH, rigid("chest")),
                *make_sleeves(sides, cuff),
            ],
        ),
        add_object(
            Look("coat-buttons", "coat", "line"),
            [
                ellipsoid(np.array([0, -deep, height]), size, (6, 10), bone)
                for height, deep, bone in buttons
            ],
        ),
    ]


def make_hat() -> list[bpy.types.Object]:
    felt = [
        (1.018, 0.110, 0.108),
        (1.019, 0.176, 0.172),
        (1.024, 0.178, 0.174),
        (1.029, 0.172, 0.168),
        (1.030, 0.128, 0.126),
        (1.062, 0.123, 0.121),
        (1.086, 0.114, 0.112),
        (1.104, 0.098, 0.096),
        (1.117, 0.076, 0.074),
        (1.125, 0.048, 0.047),
        (1.128, 0.016, 0.016),
    ]
    band = [
        (1.029, 0.120, 0.118),
        (1.030, 0.1315, 0.1295),
        (1.052, 0.1275, 0.1255),
        (1.053, 0.116, 0.114),
    ]
    return [
        add_object(Look("hat", "hat", "coat"), [upright(felt, CLOTH, rigid("head"))]),
        add_object(Look("hat-band", "hat", "trim"), [upright(band, CLOTH, rigid("head"))]),
    ]


def bone_lines(sides: list[Side]) -> dict[str, tuple[Array, Array, str]]:
    """The head, tail, and parent of every bone."""

    def middle(height: float) -> Array:
        return np.array([0.0, 0.0, height])

    lines = {
        "hips": (middle(0.40), middle(0.47), ""),
        "spine": (middle(0.47), middle(0.58), "hips"),
        "chest": (middle(0.58), middle(0.72), "spine"),
        "neck": (middle(0.72), middle(0.775), "chest"),
        "head": (middle(0.775), middle(1.10), "neck"),
    }
    for side in sides:
        name = side.name
        toe = np.array([side.ankle[0], -0.075, 0.022])
        lines[f"{name}UpperLeg"] = (side.hip, side.knee, "hips")
        lines[f"{name}LowerLeg"] = (side.knee, side.ankle, f"{name}UpperLeg")
        lines[f"{name}Foot"] = (side.ankle, toe, f"{name}LowerLeg")
        lines[f"{name}Shoulder"] = (side.at(0.02, 0.004, 0.690), side.shoulder, "chest")
        lines[f"{name}UpperArm"] = (side.shoulder, side.elbow, f"{name}Shoulder")
        lines[f"{name}LowerArm"] = (side.elbow, side.wrist, f"{name}UpperArm")
        lines[f"{name}Hand"] = (side.wrist, side.wrist + side.down * 0.045, f"{name}LowerArm")
        for finger, (root, knuckle, tip) in side.fingers().items():
            lines[f"{name}{finger}1"] = (root, knuckle, f"{name}Hand")
            lines[f"{name}{finger}2"] = (knuckle, tip, f"{name}{finger}1")
        lines[f"{name}Thumb"] = (*side.thumb(), f"{name}Hand")
    return lines


def make_skeleton(sides: list[Side], objects: list[bpy.types.Object]) -> bpy.types.Object:
    armature = bpy.data.armatures.new("dummy")
    skeleton = bpy.data.objects.new("dummy", armature)
    bpy.context.collection.objects.link(skeleton)
    bpy.context.view_layer.objects.active = skeleton
    bpy.ops.object.mode_set(mode="EDIT")
    for name, (head, tail, parent) in bone_lines(sides).items():
        bone = armature.edit_bones.new(name)
        bone.head, bone.tail = head.tolist(), tail.tolist()
        if parent:
            bone.parent = armature.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    for made in objects:
        made.parent = skeleton
        made.modifiers.new("skeleton", "ARMATURE").object = skeleton
    return skeleton


def add_grip(side: Side, skeleton: bpy.types.Object) -> None:
    """An empty where the middle of a gripped stick lies: Z to the thumb, Y out of the palm."""
    grip = bpy.data.objects.new(f"{side.name}Grip", None)
    bpy.context.collection.objects.link(grip)
    grip.parent, grip.parent_type, grip.parent_bone = skeleton, "BONE", f"{side.name}Hand"
    axes = np.column_stack([np.cross(side.inwards, FORWARD), side.inwards, FORWARD])
    place = side.palm + side.inwards * (PALM_THICKNESS + STICK_RADIUS) + side.down * 0.012
    bpy.context.view_layer.update()
    grip.matrix_world = Matrix.LocRotScale(
        Vector(place.tolist()), Matrix(axes.tolist()), Vector((1, 1, 1))
    )


def start() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene["blender"] = bpy.app.version_string


def save(output: str) -> None:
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


def main(output: str) -> None:
    start()
    sides = [Side(name, sign) for name, sign in SIDES.items()]
    objects = [
        *make_torso(),
        *make_arms(sides),
        *make_hands(sides),
        *make_legs(sides),
        *make_face(sides),
        *make_watch(sides[0]),
        *make_shorts(sides),
        *make_shirt(),
        *make_coat(sides),
        *make_hat(),
    ]
    skeleton = make_skeleton(sides, objects)
    for side in sides:
        add_grip(side, skeleton)
    save(output)


if __name__ == "__main__":
    main(sys.argv[1])
