from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

type Progress = Callable[[int, int], None]


class RenderError(Exception):
    def __init__(self, message: str, output: str = "") -> None:
        """Args:
        message: what went wrong, in one line.
        output: everything the failed renderer printed on standard error, for the stage log.
        """
        super().__init__(message)
        self.output = output


class Renderer(Protocol):
    def render(self, composition: Path, output: Path, progress: Progress) -> None:
        """Args:
        composition: the directory whose index.html is the root composition.
        output: the MP4 file to write: silent H.264 yuv420p video in the composition's size,
            frame rate, and frame count.
        progress: called with the frames done and the total frames while frames are rendered.
        """
