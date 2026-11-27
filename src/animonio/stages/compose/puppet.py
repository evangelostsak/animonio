from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from PIL import Image, UnidentifiedImageError

from animonio.generation.puppet.model import (
    EYES,
    MOUTH_FORM,
    MOUTH_OPEN,
    MOUTHS,
    Part,
    Physics,
)
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import inhale
from animonio.stages.compose.tracks import steps

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Sequence

    from animonio.generation.puppet.model import Binding, Element, Node, Puppet
    from animonio.spec.models import Turn
    from animonio.stages.compose.schedule import Schedule
    from animonio.stages.compose.tracks import Keys, Spoken

UNITS = 1000.0
PLACES = 2
VALUE_PLACES = 4
UV_PLACES = 6
TURN_SECONDS = 0.4
REST = "X"
BREATH = "ParamBreath"
ANGLES = {
    "head_yaw": "ParamAngleX",
    "head_pitch": "ParamAngleY",
    "head_roll": "ParamAngleZ",
    "body_yaw": "ParamBodyAngleX",
    "body_pitch": "ParamBodyAngleY",
    "body_roll": "ParamBodyAngleZ",
}

type Data = dict[str, Any]


def rounded(values: Iterable[float], places: int) -> list[float]:
    # Exception: adding 0.0 turns -0.0 into 0.0, so the same puppet always prints the same JSON.
    return [round(value, places) + 0.0 for value in values]


def crop(data: bytes, uvs: Sequence[float], where: str) -> tuple[bytes, list[float]]:
    try:
        with Image.open(io.BytesIO(data)) as image:
            picture = image.convert("RGBA")
    except (OSError, UnidentifiedImageError):
        message = f"{where} has a texture that is no PNG image; run animonio character rig again"
        raise ComposeError(message) from None
    width, height = picture.size
    us = [u * width for u in uvs[0::2]]
    vs = [v * height for v in uvs[1::2]]
    left = max(0, math.floor(min(us)) - 1)
    top = max(0, math.floor(min(vs)) - 1)
    right = min(width, max(math.ceil(max(us)) + 1, left + 1))
    bottom = min(height, max(math.ceil(max(vs)) + 1, top + 1))
    output = io.BytesIO()
    picture.crop((left, top, right, bottom)).save(output, format="PNG")
    mapped = [
        value
        for u, v in zip(us, vs, strict=True)
        for value in ((u - left) / (right - left), (v - top) / (bottom - top))
    ]
    return output.getvalue(), rounded(mapped, UV_PLACES)


def flatten(root: Node) -> tuple[list[Data], list[tuple[Part, int]], dict[int, int]]:
    nodes: list[Data] = []
    found: list[tuple[float, int, Part, int]] = []
    indices: dict[int, int] = {}
    pending: list[tuple[Element, int, float]] = [(root, -1, 0.0)]
    while pending:
        node, parent, depth = pending.pop(0)
        if isinstance(node, Physics) or not node.enabled:
            continue
        index = len(nodes)
        indices[node.uuid] = index
        transform = node.transform
        nodes.append(
            {
                "parent": parent,
                "trans": rounded(transform.trans[:2], PLACES),
                "rot": rounded(transform.rot, VALUE_PLACES),
                "scale": rounded(transform.scale, VALUE_PLACES),
            }
        )
        z = depth + node.zsort
        if isinstance(node, Part):
            found.append((z, len(found), node, index))
        pending[0:0] = [(child, index, z) for child in node.children]
    drawn = [
        (part, index) for _, _, part, index in sorted(found, key=lambda item: (-item[0], item[1]))
    ]
    return nodes, drawn, indices


def binding(item: Binding, parts: dict[int, int], nodes: dict[int, int]) -> Data | None:
    cells = [column[0] for column in item.values]
    if item.param_name in {"deform", "opacity"}:
        if item.node not in parts:
            return None
        target = parts[item.node]
    elif item.node in nodes:
        target = nodes[item.node]
    else:
        return None
    if item.param_name == "deform":
        values: list[list[float]] | list[float] = [
            rounded((value for pair in cast("list[list[float]]", cell) for value in pair), PLACES)
            for cell in cells
        ]
    else:
        values = rounded(cast("list[float]", cells), VALUE_PLACES)
    return {"target": target, "kind": item.param_name.removeprefix("transform."), "values": values}


def model(puppet: Puppet, where: str) -> tuple[Data, list[bytes]]:
    nodes, drawn, indices = flatten(puppet.root)
    parts: list[Data] = []
    images: list[bytes] = []
    positions: dict[int, int] = {}
    for position, (part, node) in enumerate(drawn):
        image, uvs = crop(puppet.textures[part.textures[0]], part.mesh.uvs, where)
        images.append(image)
        positions[part.uuid] = position
        parts.append(
            {
                "node": node,
                "texture": f"textures/{position}.png",
                "verts": rounded(part.mesh.verts, PLACES),
                "uvs": uvs,
                "indices": part.mesh.indices,
                "opacity": round(part.opacity, VALUE_PLACES),
            }
        )
    parameters: dict[str, Data] = {
        parameter.name: {
            "min": parameter.min[0],
            "max": parameter.max[0],
            "default": parameter.defaults[0],
            "axis": parameter.axis_points[0],
            "bindings": [
                converted
                for item in parameter.bindings
                if (converted := binding(item, positions, indices)) is not None
            ],
        }
        for parameter in puppet.parameters
    }
    return {"units": UNITS, "nodes": nodes, "parts": parts, "params": parameters}, images


def mouth(lines: Sequence[Spoken], fps: int) -> dict[str, Keys[float]]:
    keys: list[tuple[int, str]] = [(0, REST)]
    for line in lines:
        keys += [(line.start + round(start * fps), shape) for start, shape in line.shapes]
        keys.append((line.end, REST))
    shapes = steps(keys)
    return {
        MOUTH_OPEN: steps((frame, MOUTHS[shape][0]) for frame, shape in shapes),
        MOUTH_FORM: steps((frame, MOUTHS[shape][1]) for frame, shape in shapes),
    }


def blinking(timing: Schedule) -> dict[str, Keys[float]]:
    keys = [(0, 1.0)]
    for closed, opened in timing.blinks:
        keys += [(closed, 0.0), (opened, 1.0)]
    eyes = steps(keys)
    return dict.fromkeys(EYES, eyes)


def breathing(timing: Schedule, start: int, end: int, fps: int) -> dict[str, Keys[float]]:
    keys = [(frame, round(inhale(timing, frame, fps), VALUE_PLACES)) for frame in range(start, end)]
    return {BREATH: steps([(0, 0.0), *keys])}


def ease(progress: float) -> float:
    return progress * progress * (3 - 2 * progress)


def turning(first: Turn, switches: Iterable[tuple[int, Turn]], fps: int) -> dict[str, Keys[float]]:
    span = max(1, round(TURN_SECONDS * fps))
    keys = {name: [(0, float(getattr(first, field)))] for field, name in ANGLES.items()}
    current = first
    for frame, turn in sorted(switches, key=lambda switch: switch[0]):
        for field, name in ANGLES.items():
            start, end = getattr(current, field), getattr(turn, field)
            keys[name] += [
                (frame + step, round(start + (end - start) * ease((step + 1) / span), VALUE_PLACES))
                for step in range(span)
            ]
        current = turn
    return {name: steps(values) for name, values in keys.items()}


@dataclass(frozen=True)
class Acting:
    lines: Sequence[Spoken]
    timing: Schedule
    window: tuple[int, int]
    turn: Turn
    turns: Sequence[tuple[int, Turn]]


def tracks(names: Collection[str], acting: Acting, fps: int) -> dict[str, Keys[float]]:
    start, end = acting.window
    every = (
        mouth(acting.lines, fps)
        | blinking(acting.timing)
        | breathing(acting.timing, start, end, fps)
        | turning(acting.turn, acting.turns, fps)
    )
    return {name: keys for name, keys in every.items() if name in names}
