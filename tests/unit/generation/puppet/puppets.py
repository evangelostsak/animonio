import io
import json
import struct
from pathlib import Path
from typing import Any

from PIL import Image

from animonio.generation.puppet.model import MAGIC, TEXTURE_SECTION
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character

SIDE = 1000.0
QUAD = [0, 1, 2, 0, 2, 3]


def texture(size: tuple[int, int], box: tuple[int, int, int, int], colour: str) -> bytes:
    image = Image.new("RGBA", size)
    image.paste(colour, box)
    data = io.BytesIO()
    image.save(data, format="PNG")
    return data.getvalue()


def transform(x: float = 0.0, y: float = 0.0) -> dict[str, Any]:
    return {"trans": [x, y, 0.0], "rot": [0.0, 0.0, 0.0], "scale": [1.0, 1.0]}


def node(uuid: int, name: str, children: list[dict[str, Any]], **fields: Any) -> dict[str, Any]:
    return {
        "uuid": uuid,
        "name": name,
        "type": "Node",
        "enabled": True,
        "zsort": 0.0,
        "transform": transform(),
        "children": children,
    } | fields


def part(
    uuid: int, name: str, box: tuple[float, float, float, float], texture_index: int, **fields: Any
) -> dict[str, Any]:
    left, top, right, bottom = box
    return {
        "uuid": uuid,
        "name": name,
        "type": "Part",
        "enabled": True,
        "zsort": 0.0,
        "transform": transform(),
        "mesh": {
            "verts": [left, top, right, top, right, bottom, left, bottom],
            "uvs": [0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0],
            "indices": list(QUAD),
            "origin": [0.0, 0.0],
        },
        "textures": [texture_index, 4294967295, 4294967295],
        "opacity": 1.0,
        "blend_mode": "Normal",
        "tint": [1.0, 1.0, 1.0],
        "screenTint": [0.0, 0.0, 0.0],
        "mask_threshold": 0.5,
    } | fields


def physics(uuid: int) -> dict[str, Any]:
    return {
        "uuid": uuid,
        "name": "phys_ParamHairFront",
        "type": "SimplePhysics",
        "enabled": True,
        "zsort": 0.0,
        "transform": transform(),
        "param": 99,
        "model_type": "Pendulum",
    }


def binding(target: int, channel: str, values: list[Any]) -> dict[str, Any]:
    return {
        "node": target,
        "param_name": channel,
        "values": [[value] for value in values],
        "isSet": [[True] for _ in values],
        "interpolate_mode": "Linear",
    }


def parameter(
    uuid: int,
    name: str,
    limits: tuple[float, float, float],
    axis: list[float],
    bindings: list[dict[str, Any]],
) -> dict[str, Any]:
    low, high, default = limits
    return {
        "uuid": uuid,
        "name": name,
        "is_vec2": False,
        "min": [low, 0.0],
        "max": [high, 0.0],
        "defaults": [default, 0.0],
        "axis_points": [axis, [0.0]],
        "merge_mode": "Additive",
        "bindings": bindings,
    }


def still(count: int) -> list[list[float]]:
    return [[0.0, 0.0] for _ in range(count)]


def payload() -> dict[str, Any]:
    body = part(3, "12_torso", (300.0, -600.0, 700.0, -100.0), 0, zsort=-12.0)
    face = part(4, "24_face_base", (350.0, -900.0, 650.0, -600.0), 1, zsort=-24.0)
    mouth = part(5, "70_mouth", (450.0, -700.0, 550.0, -650.0), 2, zsort=-70.0)
    lash = part(6, "52_eye_closed_l", (400.0, -800.0, 450.0, -780.0), 3, zsort=-52.0)
    head = node(2, "head", [face, mouth, lash], transform=transform(0.0, -100.0))
    root = node(1, "Root", [node(7, "body", [body, head]), physics(8)])
    opened = [[0.0, 0.0], [0.0, 0.0], [0.0, 20.0], [0.0, 20.0]]
    return {
        "meta": {"name": "puppet", "version": "1.0-alpha"},
        "nodes": root,
        "param": [
            parameter(
                10,
                "ParamMouthOpenY",
                (0.0, 1.0, 0.0),
                [0.0, 1.0],
                [binding(5, "deform", [still(4), opened])],
            ),
            parameter(
                11,
                "ParamAngleZ",
                (-30.0, 30.0, 0.0),
                [0.0, 0.5, 1.0],
                [binding(2, "transform.r.z", [-0.35, 0.0, 0.35])],
            ),
            parameter(
                12,
                "ParamEyeLOpen",
                (0.0, 1.0, 1.0),
                [0.0, 1.0],
                [binding(6, "opacity", [1.0, 0.0])],
            ),
            parameter(13, "ParamHairFront", (-1.0, 1.0, 0.0), [0.0, 0.5, 1.0], []),
        ],
        "physics": {"pixelsPerMeter": 1000.0, "gravity": 9.8},
        "animations": {},
        "automation": [],
    }


def textures() -> list[bytes]:
    return [
        texture((8, 8), (0, 0, 8, 8), "#3366cc"),
        texture((8, 8), (2, 2, 6, 6), "#ffcc99"),
        texture((8, 8), (3, 4, 5, 5), "#cc3333"),
        texture((8, 8), (1, 1, 3, 2), "#222222"),
    ]


def inp(document: dict[str, Any], images: list[bytes], encoding: int = 0) -> bytes:
    text = json.dumps(document).encode()
    data = bytearray(MAGIC + struct.pack(">I", len(text)) + text)
    data += TEXTURE_SECTION + struct.pack(">I", len(images))
    for image in images:
        data += struct.pack(">I", len(image)) + bytes([encoding]) + image
    return bytes(data)


def puppet() -> bytes:
    return inp(payload(), textures())


def rig(directory: Path) -> Path:
    model = directory / "puppet" / "model.inp"
    model.parent.mkdir()
    model.write_bytes(puppet())
    return model


def write_puppet(store: Path, character_id: str) -> Path:
    directory = write_character(store, character_id, definition(kind="puppet"), EVERY_LAYER)
    rig(directory)
    return directory
