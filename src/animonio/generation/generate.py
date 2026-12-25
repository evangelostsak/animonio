from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

import yaml

from animonio import textfile
from animonio.character.freeze import digest
from animonio.environment.definition import Generated as Run
from animonio.environment.definition import Making
from animonio.environment.load import MADE
from animonio.generation.client import GenerationError, download, run, upload
from animonio.generation.workflow import GRAPH_SUFFIX, bind, values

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


def stored(engine: Generation, file: Path) -> str:
    try:
        data = file.read_bytes()
    except OSError as error:
        message = f"{file} cannot be read: {error.strerror}"
        raise GenerationError(message) from None
    return upload(engine, hashlib.sha256(data).hexdigest() + file.suffix.lower(), data)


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
    record = Making(
        generated=Run(
            workflow=workflow.path.name,
            sha256=digest(workflow.path.with_suffix(GRAPH_SUFFIX).read_bytes()),
            models=workflow.declaration.models,
            seed=request.seed,
            inputs=bound,
        )
    )
    text = yaml.safe_dump(record.model_dump(), sort_keys=False)  # pragma: no mutate
    textfile.write(output / MADE, text)
    return Generated(images)
