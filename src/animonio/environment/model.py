from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from animonio.character.figure.glb import (
    GlbError,
    Node,
    Part,
    Resource,
    Scene,
    outside,
    shading_problems,
    split,
)

NO_MODEL = "holds no glTF 2.0 model"


class Document(Part):
    scenes: tuple[Scene, ...]
    nodes: tuple[Node, ...]
    buffers: tuple[Resource, ...]
    images: tuple[Resource, ...] = ()


@dataclass(frozen=True)
class Model:
    """Args:
    blender: the Blender release that built the model, when its script recorded one.
    problems: what its objects and files get wrong, one line each.
    """

    blender: str | None
    problems: tuple[str, ...]


def read(data: bytes) -> Model:
    text, _ = split(data)
    try:
        document = Document.model_validate_json(text)
    except ValidationError:
        raise GlbError(NO_MODEL) from None
    objects = [node for node in document.nodes if node.mesh is not None]
    if not objects:
        raise GlbError(NO_MODEL)
    return Model(
        next((scene.extras.blender for scene in document.scenes), None),
        (
            *(problem for node in objects for problem in shading_problems(node)),
            *outside((*document.buffers, *document.images)),
        ),
    )
