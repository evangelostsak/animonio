from pathlib import Path
from typing import Any

import yaml

from animonio.environment.frozen import freeze, load_version
from animonio.environment.load import World, load_world
from tests.unit.character.figure.glbs import BLENDER, SCRIPT, glb
from tests.unit.character.samples.drawings import png, svg

type Data = dict[str, Any]

DIGEST = "a" * 64
DRAWN: Data = {"drawn": "By hand"}
GENERATED: Data = {
    "generated": {
        "workflow": "scene.yml",
        "sha256": DIGEST,
        "models": {"flux.safetensors": DIGEST},
        "seed": 7,
        "inputs": {"prompt": "A mill", "steps": 4, "strength": 0.5},
    }
}


def definition(**fields: object) -> Data:
    document: Data = {
        "name": "Meadow",
        "edges": {"left": 9, "right": 8, "back": 7, "front": 3, "top": 5},
        "ground": {"colour": "#80b070", "picture": "grass", "tile": 2},
        "backdrop": {"colour": "#a0d0f0", "picture": "sky"},
        "light": {
            "side": 30,
            "height": 45,
            "colour": "#fff0d0",
            "strength": 2,
            "sky": "#ffffff",
            "bounce": "#d0e0b0",
            "fill": 1.5,
            "shadow": 0.25,
        },
        "places": {"gate": {"across": -2, "depth": 1}, "well": {"across": 1.5, "depth": 0.5}},
        "things": {
            "oak": {"model": "tree", "across": -1, "depth": 3, "height": 2.5, "turn": 40},
            "sign": {"picture": "sign", "across": 2, "depth": 1, "height": 0.5, "lift": 0.75},
            "brook": {"clip": "brook", "across": 0, "depth": -1, "height": 1},
            "mill": {
                "clip": "mill",
                "across": 3,
                "depth": 4,
                "height": 2,
                "fps": 12,
                "after_end": "hold",
            },
        },
    }
    return document | fields


def model(**node: object) -> Data:
    """Returns the document of a model with one object, whose node gets further fields."""
    return {
        "scenes": [{"extras": {"blender": BLENDER}}],
        "nodes": [{"name": "empty"}, {"name": "crown", "mesh": 0} | node],
        "meshes": [{"primitives": []}],
        "buffers": [{}],
    }


def write_yaml(path: Path, document: Data) -> None:
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def write_world(store: Path, environment_id: str, document: Data | None = None) -> Path:
    directory = store / environment_id
    for name, data in {
        "models/build.py": SCRIPT,
        "models/tree.glb": glb(model(), b""),
        "pictures/grass.png": png(8, 4, 2, []),
        "pictures/sky.svg": svg(64, 32, "sky"),
        "pictures/sign.svg": svg(20, 10, "sign"),
        "clips/brook.mp4": b"brook",
        "clips/mill/mill-1.png": b"one",
        "clips/mill/mill-2.png": b"two",
        "clips/mill/mill-3.png": b"three",
    }.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    write_yaml(directory / "environment.yml", document or definition())
    for name in ("pictures/grass", "pictures/sky", "pictures/sign", "clips/brook"):
        write_yaml(directory / f"{name}.yml", DRAWN)
    write_yaml(directory / "clips/mill/made.yml", GENERATED)
    return directory


def frozen_world(store: Path, environment_id: str, document: Data | None = None) -> World:
    """Returns the first frozen version of a new environment."""
    write_world(store, environment_id, document)
    freeze(load_world(store, environment_id))
    return load_version(store, f"{environment_id}@v1")
