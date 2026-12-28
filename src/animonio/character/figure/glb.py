from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from pydantic import BaseModel, ConfigDict, ValidationError

from animonio.character.figure.contract import SHADINGS

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Sequence

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

type Point = tuple[float, float, float]

MAGIC = b"glTF\x02\0\0\0"
HEADER = 20
NOT_GLB = "is not a GLB file of glTF 2.0"
NO_CHARACTER = "holds no glTF 2.0 character with a skeleton"
NEUTRAL_BONE = "neutral_bone"
JOINT_TYPES: dict[int | None, type[np.generic]] = {5121: np.uint8, 5123: np.uint16}


class GlbError(Exception):
    pass


class Part(BaseModel):
    model_config = ConfigDict(frozen=True)


class ObjectProperties(Part):
    group: str | None = None
    shading: str | None = None


class Node(Part):
    name: str = ""
    mesh: int | None = None
    skin: int | None = None
    children: tuple[int, ...] = ()
    extras: ObjectProperties = ObjectProperties()


class Primitive(Part):
    attributes: dict[str, int]
    indices: int


class MeshProperties(Part):
    targetNames: tuple[str, ...] = ()  # noqa: N815


class Mesh(Part):
    primitives: tuple[Primitive, ...]
    extras: MeshProperties = MeshProperties()


class Accessor(Part):
    bufferView: int | None = None  # noqa: N815
    componentType: int | None = None  # noqa: N815
    byteOffset: int = 0  # noqa: N815
    count: int
    min: tuple[float, ...] = ()
    max: tuple[float, ...] = ()


class BufferView(Part):
    byteOffset: int = 0  # noqa: N815


class Skin(Part):
    joints: tuple[int, ...]
    inverseBindMatrices: int  # noqa: N815


class Resource(Part):
    uri: str | None = None


class SceneProperties(Part):
    blender: str | None = None


class Scene(Part):
    extras: SceneProperties = SceneProperties()


class Document(Part):
    scenes: tuple[Scene, ...]
    nodes: tuple[Node, ...]
    meshes: tuple[Mesh, ...]
    accessors: tuple[Accessor, ...]
    bufferViews: tuple[BufferView, ...]  # noqa: N815
    skins: tuple[Skin, ...]
    buffers: tuple[Resource, ...]
    images: tuple[Resource, ...] = ()


@dataclass(frozen=True)
class Box:
    low: Point
    high: Point


@dataclass(frozen=True)
class Model:
    """Args:
    blender: the Blender release that built the model, when its script recorded one.
    bones: where every bone starts in the rest pose, in metres.
    shapes: the names of all shape keys.
    empties: the names of all places on it that hold no mesh and are no bones.
    triangles: how many triangles each group has.
    boxes: the space each group fills in the rest pose, in metres.
    problems: what its objects and files get wrong, one line each.
    """

    blender: str | None
    bones: dict[str, Point]
    shapes: frozenset[str]
    empties: frozenset[str]
    triangles: dict[str, int]
    boxes: dict[str, Box]
    problems: tuple[str, ...]


def split(data: bytes) -> tuple[bytes, bytes]:
    """Returns the JSON and the binary part of a GLB file."""
    if len(data) < HEADER or data[:8] != MAGIC:
        raise GlbError(NOT_GLB)
    end = HEADER + int.from_bytes(data[12:16], "little")
    return data[HEADER:end], data[end + 8 :]


def unpack(data: bytes) -> tuple[Document, bytes]:
    text, binary = split(data)
    try:
        return Document.model_validate_json(text), binary
    except ValidationError:
        raise GlbError(NO_CHARACTER) from None


def point(values: Sequence[float]) -> Point:
    x, y, z = (float(value) for value in values)
    return x, y, z


def offset(document: Document, accessor: Accessor) -> int:
    if accessor.bufferView is None:
        raise GlbError(NO_CHARACTER)
    return document.bufferViews[accessor.bufferView].byteOffset + accessor.byteOffset


def rest(document: Document, binary: bytes) -> dict[str, Point]:
    places: dict[str, Point] = {}
    for skin in document.skins:
        begins = offset(document, document.accessors[skin.inverseBindMatrices])
        # Exception: glTF stores matrices column by column, so numpy sees each one transposed and
        # finds the place of a bone in the last row of the inverse instead of its last column.
        count = len(skin.joints)
        matrices = np.frombuffer(binary, np.float32, 16 * count, begins)
        inverses = np.linalg.inv(matrices.reshape(count, 4, 4))
        for position, joint in enumerate(skin.joints):
            places[document.nodes[joint].name] = point(inverses[position, 3, :3].tolist())
    return places


def followers(document: Document) -> set[int]:
    pending = [joint for skin in document.skins for joint in skin.joints]
    found: set[int] = set()
    while pending:
        index = pending.pop()
        found.add(index)
        pending += document.nodes[index].children
    return found


def shading_problems(node: Node) -> list[str]:
    if node.extras.shading in {None, *SHADINGS}:
        return []
    known = ", ".join(SHADINGS)
    return [f"object {node.name} has the shading {node.extras.shading!r}, expected one of: {known}"]


def outside(resources: Iterable[Resource]) -> list[str]:
    return [
        f"loads {resource.uri} from outside the file"
        for resource in resources
        if resource.uri is not None and not resource.uri.startswith("data:")
    ]


def object_problems(document: Document) -> list[str]:
    carried = followers(document)
    problems: list[str] = []
    for index, node in enumerate(document.nodes):
        if node.mesh is None:
            continue
        if node.skin is None and index not in carried:
            problems.append(f"object {node.name} follows no bone")
        if node.extras.group is None:
            problems.append(f"object {node.name} names no group")
        problems += shading_problems(node)
    joints = (document.nodes[joint].name for skin in document.skins for joint in skin.joints)
    if NEUTRAL_BONE in joints:
        problems.append(f"has vertices without a bone, for which Blender added {NEUTRAL_BONE}")
    return problems


def united(boxes: Sequence[Box]) -> Box:
    return Box(
        point(np.min([box.low for box in boxes], axis=0).tolist()),
        point(np.max([box.high for box in boxes], axis=0).tolist()),
    )


def read(data: bytes) -> Model:
    document, binary = unpack(data)
    triangles: dict[str, int] = {}
    boxes: dict[str, list[Box]] = {}
    try:
        for node in document.nodes:
            group = node.extras.group
            if node.mesh is None or group is None:
                continue
            for primitive in document.meshes[node.mesh].primitives:
                count = document.accessors[primitive.indices].count // 3
                triangles[group] = triangles.get(group, 0) + count
                places = document.accessors[primitive.attributes["POSITION"]]
                boxes.setdefault(group, []).append(Box(point(places.min), point(places.max)))
        bones = rest(document, binary)
        return Model(
            blender=next((scene.extras.blender for scene in document.scenes), None),
            bones=bones,
            shapes=frozenset(name for mesh in document.meshes for name in mesh.extras.targetNames),
            empties=frozenset(node.name for node in document.nodes if node.mesh is None)
            - bones.keys(),
            triangles=triangles,
            boxes={group: united(found) for group, found in boxes.items()},
            problems=(
                *object_problems(document),
                *outside((*document.buffers, *document.images)),
            ),
        )
    except (IndexError, KeyError, ValueError):
        raise GlbError(NO_CHARACTER) from None


def surface(data: bytes, groups: Collection[str]) -> dict[str, Array]:
    """Args:
    data: the GLB file of a character, checked.
    groups: the groups that are shown.

    Returns where the vertices that follow each bone most are at rest, in metres, one row each. What
    a bone carries without a skin is left out.
    """
    document, binary = unpack(data)

    def rows(accessor: Accessor, kind: type[np.generic], width: int) -> Array:
        values = np.frombuffer(binary, kind, accessor.count * width, offset(document, accessor))
        return values.reshape(accessor.count, width)

    found: dict[str, list[Array]] = {}
    try:
        for node in document.nodes:
            if node.mesh is None or node.skin is None or node.extras.group not in groups:
                continue
            joints = document.skins[node.skin].joints
            for primitive in document.meshes[node.mesh].primitives:
                followed, weights, places = (
                    document.accessors[primitive.attributes[name]]
                    for name in ("JOINTS_0", "WEIGHTS_0", "POSITION")
                )
                most = rows(weights, np.float32, 4).argmax(axis=1)
                bones = rows(followed, JOINT_TYPES[followed.componentType], 4)
                leading = bones[np.arange(len(bones)), most]
                for joint in np.unique(leading).tolist():
                    name = document.nodes[joints[int(joint)]].name
                    follow = rows(places, np.float32, 3)[leading == joint]
                    found.setdefault(name, []).append(follow)
    except (IndexError, KeyError, ValueError):
        raise GlbError(NO_CHARACTER) from None
    return {bone: np.vstack(parts, dtype=np.float64) for bone, parts in found.items()}
