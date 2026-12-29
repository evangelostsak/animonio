from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.figure.files import Figure

MODULES = {
    "three": "three/three.module.js",
    "./utils/BufferGeometryUtils.js": "three/buffer-geometry-utils.js",
    "./utils/SkeletonUtils.js": "three/skeleton-utils.js",
}
THREE = (
    "figure.js",
    "paint.js",
    "world.js",
    "three/gltf-loader.js",
    "three/mit.txt",
    "three/outline-effect.js",
    "three/three.core.js",
    *MODULES.values(),
)


def import_map() -> str:
    imports = {name: f"./{path}" for name, path in MODULES.items()}
    return f'<script type="importmap">{json.dumps({"imports": imports})}</script>'


def published(figure: Figure, model: Path) -> str:
    """Args:
    figure: the frozen version of a character.
    model: its own model or that of something it holds.

    Returns where the composition holds the model.
    """
    return f"characters/{figure.id}/{figure.directory.name}/{model.relative_to(figure.directory)}"
