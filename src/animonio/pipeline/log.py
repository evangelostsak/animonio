from __future__ import annotations

import shlex
from typing import TYPE_CHECKING

from animonio import textfile
from animonio.stages.audio.ffmpeg import EXECUTABLE

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from animonio.stages.audio.ffmpeg import FFmpeg

LOGS = "logs"


class Log:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(exist_ok=True)
        textfile.write(path, "")
        self.path = path

    def write(self, text: str) -> None:
        if not text:
            return
        textfile.append(self.path, text if text.endswith("\n") else f"{text}\n")


def log_path(work: Path, stage: str) -> Path:
    return work / LOGS / f"{stage}.log"


def logged(ffmpeg: FFmpeg, log: Log) -> FFmpeg:
    def run(arguments: Sequence[str]) -> str:
        log.write(f"$ {shlex.join([EXECUTABLE, *arguments])}")
        printed = ffmpeg(arguments)
        log.write(printed)
        return printed

    return run
