# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the models of the forest: a tree, a pine, a bush, a rock, and a fence.

Args:
    output: The folder to write one GLB file per model to.
"""

import math
import sys
from collections.abc import Callable
from pathlib import Path

import bpy
import numpy as np

COLOURS = {
    "bark": "#8a6242",
    "leaf": "#5f9e52",
    "light": "#7cb862",
    "needle": "#3f7f5c",
    "stone": "#a3a39b",
    "moss": "#86a866",
    "plank": "#c09a68",
}
SRGB_KNEE = 0.04045
AROUND = 20

type Array = np.ndarray
type Ring = tuple[tuple[float, float, float], float]


def linear(colour: str) -> tuple[float, ...]:
    parts = [int(colour[place : place + 2], 16) / 255 for place in (1, 3, 5)]
    return (
        *(part / 12.92 if part <= SRGB_KNEE else ((part + 0.055) / 1.055) ** 2.4 for part in parts),
        1.0,
    )


def add(name: str, colour: str, vertices: Array, faces: list[tuple[int, ...]]) -> None:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices.tolist(), [], faces)
    material = bpy.data.materials.get(colour) or bpy.data.materials.new(colour)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = linear(COLOURS[colour])
    mesh.materials.append(material)
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    made = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(made)


def tube(name: str, colour: str, rings: list[Ring], sides: int) -> None:
    """Level rings above each other, closed at both ends.

    Args:
        name: The name of the object.
        colour: The name of its colour.
        rings: The middle and the radius of every ring, from the lowest.
        sides: How many corners a ring has.
    """
    turns = [2 * math.pi * side / sides for side in range(sides)]
    vertices = np.array(
        [
            (x + radius * math.cos(turn), y + radius * math.sin(turn), z)
            for (x, y, z), radius in rings
            for turn in turns
        ]
    )
    faces: list[tuple[int, ...]] = [
        (
            low * sides + side,
            low * sides + (side + 1) % sides,
            (low + 1) * sides + (side + 1) % sides,
            (low + 1) * sides + side,
        )
        for low in range(len(rings) - 1)
        for side in range(sides)
    ]
    faces += [tuple(reversed(range(sides))), tuple(range(len(vertices) - sides, len(vertices)))]
    add(name, colour, vertices, faces)


def ball(
    name: str, colour: str, middle: tuple[float, float, float], size: tuple[float, float, float]
) -> None:
    """A lumpy ball with its own width, depth, and height, always lumpy in the same way and flat
    where it would reach below the ground."""
    levels = 12
    rows = [math.pi * (level + 0.04) / (levels - 0.92) for level in range(levels)]
    ways = np.array(
        [
            (math.sin(row) * math.cos(turn), math.sin(row) * math.sin(turn), -math.cos(row))
            for row in rows
            for turn in (2 * math.pi * side / AROUND for side in range(AROUND))
        ]
    )
    phase = np.array(middle) * 7
    lumps = 1 + 0.05 * np.sin(ways[:, 0] * 5 + phase[0]) * np.sin(ways[:, 1] * 5 + phase[1] + 1)
    lumps += 0.04 * np.sin(ways[:, 2] * 6 + phase[2])
    vertices = np.array(middle) + ways * lumps[:, None] * np.array(size)
    vertices[:, 2] = np.maximum(vertices[:, 2], 0)
    faces: list[tuple[int, ...]] = [
        (
            level * AROUND + side,
            level * AROUND + (side + 1) % AROUND,
            (level + 1) * AROUND + (side + 1) % AROUND,
            (level + 1) * AROUND + side,
        )
        for level in range(levels - 1)
        for side in range(AROUND)
    ]
    faces += [
        tuple(reversed(range(AROUND))),
        tuple(range(len(vertices) - AROUND, len(vertices))),
    ]
    add(name, colour, vertices, faces)


def box(name: str, colour: str, middle: tuple[float, float, float], size: Array) -> None:
    x, y, z = (np.array([-0.5, 0.5]) * side for side in size)
    vertices = np.array([(a, b, c) for a in x for b in y for c in z]) + np.array(middle)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    add(name, colour, vertices, faces)
    bpy.data.objects[name].data.polygons.foreach_set("use_smooth", [False] * 6)


def tree() -> None:
    trunk = [
        ((0.0, 0.0, 0.0), 0.26),
        ((0.0, 0.0, 0.12), 0.19),
        ((0.03, 0.0, 0.7), 0.15),
        ((0.0, 0.0, 1.3), 0.13),
        ((-0.05, 0.0, 1.9), 0.10),
    ]
    tube("trunk", "bark", trunk, 12)
    ball("left", "leaf", (-0.62, 0.05, 1.95), (0.72, 0.66, 0.56))
    ball("right", "leaf", (0.62, 0.1, 2.05), (0.74, 0.68, 0.6))
    ball("front", "leaf", (0.02, -0.4, 2.0), (0.66, 0.5, 0.5))
    ball("top", "light", (0.0, 0.05, 2.62), (0.82, 0.74, 0.66))


def pine() -> None:
    tube("trunk", "bark", [((0, 0, 0), 0.16), ((0, 0, 0.15), 0.11), ((0, 0, 0.9), 0.09)], 10)
    for number, (low, high, wide) in enumerate(
        ((0.55, 1.6, 0.85), (1.2, 2.2, 0.68), (1.8, 2.8, 0.48))
    ):
        rings = [
            ((0.0, 0.0, low + 0.06), wide * 0.55),
            ((0.0, 0.0, low), wide),
            ((0.0, 0.0, low + 0.08), wide * 0.96),
            ((0.0, 0.0, (low + high) / 2), wide * 0.48),
            ((0.0, 0.0, high), 0.02),
        ]
        tube(f"needles-{number}", "needle", rings, AROUND)


def bush() -> None:
    ball("left", "leaf", (-0.36, 0.0, 0.14), (0.38, 0.34, 0.34))
    ball("right", "leaf", (0.38, 0.03, 0.12), (0.36, 0.32, 0.31))
    ball("middle", "light", (0.0, -0.05, 0.24), (0.42, 0.36, 0.44))


def rock() -> None:
    ball("stone", "stone", (0.0, 0.0, 0.1), (0.48, 0.36, 0.34))
    ball("moss", "moss", (-0.1, 0.02, 0.34), (0.27, 0.22, 0.11))


def fence() -> None:
    for number, across in enumerate((-0.9, 0.0, 0.9)):
        box(f"post-{number}", "bark", (across, 0.0, 0.45), np.array([0.11, 0.11, 0.9]))
    for number, height in enumerate((0.36, 0.68)):
        box(f"plank-{number}", "plank", (0.0, -0.09, height), np.array([2.2, 0.05, 0.13]))


MODELS: tuple[Callable[[], None], ...] = (tree, pine, bush, rock, fence)


def main(output: str) -> None:
    for model in MODELS:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene["blender"] = bpy.app.version_string
        model()
        bpy.ops.export_scene.gltf(
            filepath=str(Path(output) / f"{model.__name__}.glb"),
            export_format="GLB",
            export_yup=True,
            export_animations=False,
            export_extras=True,
        )


if __name__ == "__main__":
    main(sys.argv[1])
