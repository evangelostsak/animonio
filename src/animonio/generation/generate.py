from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from animonio.generation.client import GenerationError, download, run, upload
from animonio.generation.workflow import bind, values

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from animonio.generation.client import Progress
    from animonio.generation.workflow import Value, Workflow
    from animonio.spec.engines import Generation


@dataclass(frozen=True)
class Request:
    workflow: Workflow
    inputs: Sequence[tuple[str, str]]
    seed: int


@dataclass(frozen=True)
class Generated:
    images: dict[str, list[Path]]


def stored(engine: Generation, image: Path) -> str:
    try:
        data = image.read_bytes()
    except OSError as error:
        message = f"{image} cannot be read: {error.strerror}"
        raise GenerationError(message) from None
    return upload(engine, hashlib.sha256(data).hexdigest() + image.suffix.lower(), data)


def generate(
    request: Request,
    engine: Generation,
    output: Path,
    progress: Callable[[Progress], None],
) -> Generated:
    workflow = request.workflow
    bound: dict[str, Value] = {
        name: stored(engine, value) if isinstance(value, Path) else value
        for name, value in values(workflow, request.inputs).items()
    }
    saved = run(engine, bind(workflow, bound, request.seed), progress)
    output.mkdir(parents=True, exist_ok=True)
    images: dict[str, list[Path]] = {}
    for name, declared in workflow.declaration.outputs.items():
        files = saved.get(declared.node)
        if not files:
            message = f"output {name}: node {declared.node} saved no image"
            raise GenerationError(message)
        images[name] = []
        for index, file in enumerate(files, start=1):
            path = output / f"{name}-{index}{PurePosixPath(file.filename).suffix}"
            path.write_bytes(download(engine, file))
            images[name].append(path)
    return Generated(images)
