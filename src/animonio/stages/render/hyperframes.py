from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ValidationError

from animonio.stages.render.port import RenderError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.stages.render.port import Progress

EXECUTABLE = "hyperframes"
VERSION = "0.9.26"
PROGRESS = "@hf-progress "


class Capture(BaseModel):
    code: Literal["capture"]
    done: int
    total: int


class Shot(BaseModel):
    path: str


class Shots(BaseModel):
    frames: list[Shot]


def environment(cache: Path) -> dict[str, str]:
    return {**os.environ, "HYPERFRAMES_CACHE_DIR": str(cache)}


def failure(status: int, stderr: str) -> RenderError:
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    message = f"{EXECUTABLE} exited with status {status}"
    return RenderError(f"{message}: {lines[-1]}" if lines else message, stderr)


def check_version() -> None:
    try:
        result = subprocess.run([EXECUTABLE, "--version"], capture_output=True, check=True)
    except OSError as error:
        message = f"cannot run {EXECUTABLE}: {error.strerror}"
        raise RenderError(message) from None
    except subprocess.CalledProcessError as error:
        raise failure(error.returncode, error.stderr.decode(errors="replace")) from None
    reported = result.stdout.decode(errors="replace").strip()
    if reported != VERSION:
        message = f"{EXECUTABLE} --version reports {reported!r}, but animonio needs {VERSION}"
        raise RenderError(message)


def capture(line: str) -> Capture | None:
    if not line.startswith(PROGRESS):
        return None
    try:
        return Capture.model_validate_json(line.removeprefix(PROGRESS))
    except ValidationError:
        return None


@dataclass(frozen=True)
class HyperFrames:
    workers: int
    cache: Path

    def command(self, composition: Path, output: Path) -> list[str]:
        return [
            EXECUTABLE,
            "render",
            str(composition),
            "--output",
            str(output),
            "--format",
            "mp4",
            "--quality",
            "standard",
            "--workers",
            str(self.workers),
            "--no-low-memory-mode",
            "--no-browser-gpu",
            "--no-best-effort",
            "--strict",
        ]

    def render(self, composition: Path, output: Path, progress: Progress) -> None:
        check_version()
        with tempfile.TemporaryFile() as errors:
            with subprocess.Popen(
                self.command(composition, output),
                stdout=subprocess.PIPE,
                stderr=errors,
                env=environment(self.cache),
            ) as process:
                for line in process.stdout or ():
                    report = capture(line.decode(errors="replace"))
                    if report is not None:
                        progress(report.done, report.total)
            errors.seek(0)
            stderr = errors.read().decode(errors="replace")
        if process.returncode != 0:
            raise failure(process.returncode, stderr)


def snapshot(composition: Path, times: Sequence[float], output: Path, cache: Path) -> list[Path]:
    """Args:
    composition: the directory whose index.html is the root composition.
    times: the instants to capture, in seconds, in the order the browser seeks to them.
    output: the directory that receives one PNG file per instant.
    cache: the cache and lock directory of HyperFrames.

    Returns the PNG files in the order of times.
    """
    check_version()
    arguments = [
        EXECUTABLE,
        "snapshot",
        str(composition),
        "--at",
        ",".join(str(time) for time in times),
        "--no-end",
        "--keep",
        "--no-browser-gpu",
        "--json",
        "--output",
        str(output),
    ]
    try:
        result = subprocess.run(arguments, capture_output=True, check=True, env=environment(cache))
    except subprocess.CalledProcessError as error:
        raise failure(error.returncode, error.stderr.decode(errors="replace")) from None
    try:
        shots = Shots.model_validate_json(result.stdout)
    except ValidationError:
        message = f"{EXECUTABLE} snapshot answered without its frames"
        raise RenderError(message) from None
    if len(shots.frames) != len(times):
        message = f"{EXECUTABLE} snapshot captured {len(shots.frames)} of {len(times)} frames"
        raise RenderError(message)
    return [Path(shot.path) for shot in shots.frames]
