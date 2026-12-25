from __future__ import annotations

import json
from typing import TYPE_CHECKING

from animonio.character.figure.files import MODEL

if TYPE_CHECKING:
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


def published(figure: Figure) -> str:
    return f"characters/{figure.id}/{figure.directory.name}/{MODEL}"
