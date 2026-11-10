from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

EXECUTABLE = "ffprobe"
ENTRIES = "stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_packets,duration"

type FFprobe = Callable[[Sequence[str]], str]


class ProbeError(Exception):
    pass


class Stream(BaseModel):
    codec_type: str
    codec_name: str
    width: int | None = None
    height: int | None = None
    r_frame_rate: str
    nb_read_packets: int
    duration: float


class Probed(BaseModel):
    streams: list[Stream]

    def of(self, kind: str) -> list[Stream]:
        return [stream for stream in self.streams if stream.codec_type == kind]


def run(arguments: Sequence[str]) -> str:
    """Args:
    arguments: the options and the file to describe, after the option that every run shares.

    Returns the standard output of the run, where ffprobe prints its description.
    """
    try:
        result = subprocess.run(
            [EXECUTABLE, "-v", "error", *arguments], capture_output=True, check=True
        )
    except OSError as error:
        message = f"cannot run {EXECUTABLE}: {error.strerror}"
        raise ProbeError(message) from None
    except subprocess.CalledProcessError as error:
        stderr = error.stderr.decode(errors="replace")
        lines = [line.strip() for line in stderr.splitlines() if line.strip()]
        message = f"{EXECUTABLE} exited with status {error.returncode}"
        raise ProbeError(f"{message}: {lines[-1]}" if lines else message) from None
    return result.stdout.decode(errors="replace")


def probe(ffprobe: FFprobe, video: Path) -> Probed:
    printed = ffprobe(["-count_packets", "-show_entries", ENTRIES, "-of", "json", str(video)])
    try:
        return Probed.model_validate_json(printed)
    except ValidationError:
        message = f"{EXECUTABLE} described {video} without the streams verification needs"
        raise ProbeError(message) from None
