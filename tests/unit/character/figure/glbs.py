import json
import struct
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from animonio.character.figure.contract import BONES, SKELETONS, TWO_LEGGED, Kind

BLENDER = "5.3.1"
SCRIPT = b"print('build')\n"
PADDING = 4
# Exception: a quarter turn about x keeps every matrix exact, so the places compare without a delta.
QUARTER = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]

type Data = dict[str, Any]
type Point = tuple[float, float, float]


def place(position: int) -> Point:
    return position / 8, 1 + position / 4, -position / 2


def matrices(count: int) -> bytes:
    data = b""
    for position in range(count):
        world = np.eye(4)
        world[:3, :3] = QUARTER
        world[:3, 3] = place(position)
        data += np.linalg.inv(world).T.astype(np.float32).tobytes()
    return data


def binary() -> bytes:
    return bytes(3 * PADDING) + matrices(len(BONES))


def add_mesh(
    document: Data, group: str | None, triangles: int, low: Point, high: Point, **node: object
) -> Data:
    """Args:
    document: the glTF document that gets one more object with a mesh of its own.
    group: the group the object names, None for an object without one.
    triangles: how many triangles its only primitive has.
    low, high: the corners of the space it fills.
    node: further fields of its node, which follows the skeleton unless they say otherwise.

    Returns the node of the object, for further changes.
    """
    first = len(document["accessors"])
    document["accessors"] += [
        {"count": 3, "min": list(low), "max": list(high)},
        {"count": 3 * triangles},
    ]
    primitive = {"attributes": {"POSITION": first}, "indices": first + 1}
    document["meshes"].append({"primitives": [primitive]})
    made: Data = {
        "name": f"object-{len(document['meshes'])}",
        "mesh": len(document["meshes"]) - 1,
        "skin": 0,
        "extras": {} if group is None else {"group": group},
    } | node
    document["nodes"].append(made)
    return made


def skeleton(kind: Kind = TWO_LEGGED) -> Data:
    bones = SKELETONS[kind].bones
    names = list(bones)
    nodes: list[Data] = [{"name": name} for name in (*names, *SKELETONS[kind].empties)]
    for name, bone in bones.items():
        if bone.parent is not None:
            children = nodes[names.index(bone.parent)].setdefault("children", [])
            children.append(names.index(name))
    return {
        "scenes": [{"extras": {"blender": BLENDER}}],
        "nodes": nodes,
        "meshes": [],
        "accessors": [{"bufferView": 1, "byteOffset": PADDING, "count": len(names)}],
        "bufferViews": [{}, {"byteOffset": 2 * PADDING}],
        "skins": [{"joints": list(range(len(names))), "inverseBindMatrices": 0}],
        "buffers": [{}],
    }


def model(kind: Kind = TWO_LEGGED) -> Data:
    document = skeleton(kind)
    add_mesh(document, "body", 10, (-1, 0, -3), (1, 2, 1))
    document["meshes"][0]["extras"] = {"targetNames": list(SKELETONS[kind].shapes)}
    add_mesh(document, "body", 20, (-2, 1, -1), (0.5, 3, 2))
    add_mesh(document, "tunic", 5, (-1.5, 0.5, -1), (1.5, 1.5, 1))
    add_mesh(document, "coat", 6, (-1.5, 0.25, -1), (1.5, 1.5, 1))
    add_mesh(document, "hat", 7, (-1, 2, -1), (1, 4, 1))
    return document


def glb(document: Data, data: bytes, version: int = 2) -> bytes:
    text = json.dumps(document).encode()
    text += b" " * (-len(text) % 4)
    chunks = struct.pack("<I", len(text)) + b"JSON" + text
    chunks += struct.pack("<I", len(data)) + b"BIN\0" + data
    return b"glTF" + struct.pack("<II", version, 12 + len(chunks)) + chunks


def definition(**fields: object) -> Data:
    document: Data = {
        "name": "Doll",
        "kind": "3d",
        "input": {"description": "A doll"},
        "voice": {"engine": "speech", "model": "kokoro", "voice": "am_puck"},
        "expressions": {
            name: {"brows": name, "mouth": name}
            for name in ("happy", "sad", "surprised", "afraid", "determined")
        },
        "hands": {
            name: {"thumb": 5, "index": 10, "middle": 15, "little": 20}
            for name in ("relaxed", "open", "pointing", "gripping")
        },
    }
    return document | fields


def animal(**fields: object) -> Data:
    return definition(skeleton="four-legged", hands={}) | fields


def wardrobe(**fields: object) -> Data:
    document: Data = {
        "always": ["body"],
        "outfits": {
            "plain": {"shows": ["tunic"], "accessories": []},
            "winter": {"shows": ["tunic", "coat"], "accessories": ["hat"]},
        },
        "accessories": {"hat": {"shows": ["hat"], "hides": ["tunic"]}},
    }
    return document | fields


def write_figure(
    store: Path,
    character_id: str,
    document: Data | None = None,
    outfits: Data | None = None,
    gltf: Data | None = None,
) -> Path:
    directory = store / character_id
    folder = directory / "model"
    folder.mkdir(parents=True)
    (directory / "character.yml").write_text(
        yaml.safe_dump(document or definition()), encoding="utf-8"
    )
    (folder / "build.py").write_bytes(SCRIPT)
    (folder / "character.glb").write_bytes(glb(gltf or model(), binary()))
    (folder / "outfits.json").write_text(json.dumps(outfits or wardrobe()), encoding="utf-8")
    return directory
