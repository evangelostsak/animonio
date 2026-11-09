from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.stages.compose.build import COMPOSITION, INDEX
from animonio.stages.render.port import RenderError
from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from animonio.spec.models import Project
    from animonio.stages.render.port import Progress, Renderer

VIDEO = "video.mp4"
PARTIAL = "video.part.mp4"
CACHE = Path("cache", "hyperframes")


@dataclass(frozen=True)
class Rendered:
    path: Path
    frames: int
    fps: int


def render(project: Project, work: Path, renderer: Renderer, progress: Progress) -> Rendered:
    laid = read(project, work)
    composition = work / COMPOSITION
    if not (composition / INDEX).is_file():
        message = f"no composition at {composition}; run animonio compose first"
        raise RenderError(message)
    partial = work / PARTIAL
    partial.unlink(missing_ok=True)
    renderer.render(composition, partial, progress)
    return Rendered(partial.replace(work / VIDEO), laid.frames, laid.fps)
