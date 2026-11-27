from __future__ import annotations

import struct
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

if TYPE_CHECKING:
    from pathlib import Path

MAGIC = b"TRNSRTS\0"
TEXTURE_SECTION = b"TEX_SECT"
PNG = 0
PAIR = 2
WORD = struct.Struct(">I")
MAKE_AGAIN = "run animonio character rig again"
MOUTH_OPEN = "ParamMouthOpenY"
MOUTH_FORM = "ParamMouthForm"
EYES = ("ParamEyeLOpen", "ParamEyeROpen")
MOUTHS = {
    "A": (0.0, 0.0),
    "B": (0.2, 0.0),
    "C": (0.5, 0.2),
    "D": (1.0, 0.3),
    "E": (0.5, -0.4),
    "F": (0.25, -1.0),
    "G": (0.1, 0.4),
    "H": (0.4, 0.2),
    "X": (0.0, 0.0),
}

type Channel = Literal[
    "deform",
    "opacity",
    "transform.t.x",
    "transform.t.y",
    "transform.r.x",
    "transform.r.y",
    "transform.r.z",
]


class PuppetError(Exception):
    pass


class Read(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class Transform(Read):
    trans: tuple[float, float, float]
    rot: tuple[float, float, float]
    scale: tuple[float, float]


class Mesh(Read):
    verts: list[float]
    uvs: list[float]
    indices: list[int]


class Node(Read):
    type: Literal["Node"]
    uuid: int
    name: str
    enabled: bool
    zsort: float
    transform: Transform
    # Exception: nijilive leaves out children and masks when a node has none.
    children: list[Element] = []


class Part(Read):
    type: Literal["Part"]
    uuid: int
    name: str
    enabled: bool
    zsort: float
    transform: Transform
    mesh: Mesh
    textures: list[int]
    opacity: float
    blend_mode: str
    tint: tuple[float, float, float]
    screenTint: tuple[float, float, float]  # noqa: N815
    masks: list[object] = []
    children: list[Element] = []


class Physics(Read):
    type: Literal["SimplePhysics"]
    uuid: int
    name: str
    transform: Transform
    children: list[Element] = []


type Element = Annotated[Node | Part | Physics, Field(discriminator="type")]
Node.model_rebuild()
Part.model_rebuild()
Physics.model_rebuild()


class Binding(Read):
    node: int
    param_name: Channel
    values: list[list[object]]
    isSet: list[list[bool]]  # noqa: N815
    interpolate_mode: Literal["Linear"]


class Parameter(Read):
    uuid: int
    name: str
    is_vec2: Literal[False]
    min: tuple[float, float]
    max: tuple[float, float]
    defaults: tuple[float, float]
    axis_points: tuple[list[float], tuple[float]]
    merge_mode: Literal["Additive"]
    bindings: list[Binding]


class Payload(Read):
    nodes: Node
    param: list[Parameter]


@dataclass(frozen=True)
class Puppet:
    root: Node
    parameters: tuple[Parameter, ...]
    textures: tuple[bytes, ...]


def early(data: bytes) -> PuppetError:
    message = f"ends early, at byte {len(data)}; {MAKE_AGAIN}"
    return PuppetError(message)


def words(data: bytes, at: int) -> tuple[int, int]:
    if at + WORD.size > len(data):
        raise early(data)
    return WORD.unpack_from(data, at)[0], at + WORD.size


def chunk(data: bytes, at: int, size: int) -> tuple[bytes, int]:
    if at + size > len(data):
        raise early(data)
    return data[at : at + size], at + size


def container(data: bytes) -> tuple[bytes, tuple[bytes, ...]]:
    if not data.startswith(MAGIC):
        message = "is not a nijilive puppet: it does not start with TRNSRTS"
        raise PuppetError(message)
    size, at = words(data, len(MAGIC))
    payload, at = chunk(data, at, size)
    section, at = chunk(data, at, len(TEXTURE_SECTION))
    if section != TEXTURE_SECTION:
        message = f"has no texture section after its puppet; {MAKE_AGAIN}"
        raise PuppetError(message)
    count, at = words(data, at)
    textures: list[bytes] = []
    for number in range(count):
        size, at = words(data, at)
        encoding, at = chunk(data, at, 1)
        if encoding[0] != PNG:
            message = f"texture {number} is not a PNG image; {MAKE_AGAIN}"
            raise PuppetError(message)
        texture, at = chunk(data, at, size)
        textures.append(texture)
    return payload, tuple(textures)


def walk(node: Element) -> list[Element]:
    return [node, *(found for child in node.children for found in walk(child))]


def part_problems(part: Part, textures: int) -> list[str]:
    where = f"part {part.name!r}"
    problems = []
    if part.blend_mode != "Normal":
        problems.append(f"{where} blends with {part.blend_mode}, but animonio draws only Normal")
    if part.masks:
        problems.append(f"{where} is masked, which animonio cannot draw")
    if part.tint != (1, 1, 1) or part.screenTint != (0, 0, 0):
        problems.append(f"{where} is tinted, which animonio cannot draw")
    mesh = part.mesh
    vertices = len(mesh.verts) // 2
    if len(mesh.verts) % 2 or len(mesh.uvs) != len(mesh.verts):
        problems.append(f"{where} has {len(mesh.uvs) // 2} texture points for {vertices} vertices")
    if len(mesh.indices) % 3 or any(not 0 <= index < vertices for index in mesh.indices):
        problems.append(f"{where} has triangles that name no vertex of its mesh")
    if not part.textures or not 0 <= part.textures[0] < textures:
        problems.append(f"{where} names a texture that the puppet does not hold")
    return problems


def binding_problems(
    parameter: Parameter, binding: Binding, nodes: dict[int, Element]
) -> list[str]:
    where = f"parameter {parameter.name!r}"
    target = nodes.get(binding.node)
    if target is None or isinstance(target, Physics):
        return [f"{where} binds {binding.param_name} of node {binding.node}, which is not drawn"]
    if binding.param_name in {"deform", "opacity"} and not isinstance(target, Part):
        return [f"{where} binds {binding.param_name} of {target.name!r}, which is not a part"]
    return value_problems(where, parameter, binding, target)


def value_problems(
    where: str, parameter: Parameter, binding: Binding, target: Node | Part
) -> list[str]:
    points = len(parameter.axis_points[0])
    if len(binding.values) != points or any(len(column) != 1 for column in binding.values):
        return [f"{where} binds {target.name!r} with values for other axis points"]
    if not all(flag for column in binding.isSet for flag in column):
        return [f"{where} leaves keyforms of {target.name!r} unset, which animonio cannot draw"]
    cells = [column[0] for column in binding.values]
    if isinstance(target, Part) and binding.param_name == "deform":
        if all(offsets(cell, len(target.mesh.verts)) for cell in cells):
            return []
        return [f"{where} moves another number of vertices than {target.name!r} has"]
    if all(number(cell) for cell in cells):
        return []
    return [f"{where} binds {binding.param_name} of {target.name!r} to a non-number"]


def number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def offsets(cell: object, numbers: int) -> bool:
    return (
        isinstance(cell, list)
        and len(cell) * PAIR == numbers
        and all(
            isinstance(pair, list) and len(pair) == PAIR and all(map(number, pair)) for pair in cell
        )
    )


def parameter_problems(parameter: Parameter, nodes: dict[int, Element]) -> list[str]:
    axis = parameter.axis_points[0]
    if not axis or axis[0] < 0 or axis[-1] > 1 or any(b <= a for a, b in pairwise(axis)):
        return [f"parameter {parameter.name!r} has axis points outside 0 to 1 or not rising"]
    if parameter.max[0] <= parameter.min[0]:
        return [f"parameter {parameter.name!r} has no range between its minimum and maximum"]
    return [
        problem
        for binding in parameter.bindings
        for problem in binding_problems(parameter, binding, nodes)
    ]


def parse(data: bytes) -> Puppet:
    payload, textures = container(data)
    try:
        document = Payload.model_validate_json(payload)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(step) for step in first["loc"]) or "its JSON"
        message = f"holds a puppet that animonio cannot draw, at {where}: {first['msg']}"
        raise PuppetError(message) from None
    nodes = {node.uuid: node for node in walk(document.nodes)}
    problems = [
        problem
        for node in nodes.values()
        if isinstance(node, Part)
        for problem in part_problems(node, len(textures))
    ]
    problems += [
        problem for parameter in document.param for problem in parameter_problems(parameter, nodes)
    ]
    if problems:
        raise PuppetError("; ".join(problems))
    return Puppet(document.nodes, tuple(document.param), textures)


def read(path: Path) -> Puppet:
    try:
        data = path.read_bytes()
    except OSError as error:
        message = f"cannot be read: {error.strerror}"
        raise PuppetError(message) from None
    return parse(data)
