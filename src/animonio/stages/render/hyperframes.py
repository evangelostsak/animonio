from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ValidationError

from animonio.stages.render.port import RenderError

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.stages.render.port import Progress

EXECUTABLE = "hyperframes"
VERSION = "0.9.26"
PROGRESS = "@hf-progress "


class Capture(BaseModel):
    code: Literal["capture"]
    done: int
    total: int


def failure(status: int, stderr: str) -> RenderError:
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    message = f"{EXECUTABLE} exited with status {status}"
    return RenderError(f"{message}: {lines[-1]}" if lines else message)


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
        environment = {**os.environ, "HYPERFRAMES_CACHE_DIR": str(self.cache)}
        with tempfile.TemporaryFile() as errors:
            with subprocess.Popen(
                self.command(composition, output),
                stdout=subprocess.PIPE,
                stderr=errors,
                env=environment,
            ) as process:
                for line in process.stdout or ():
                    report = capture(line.decode(errors="replace"))
                    if report is not None:
                        progress(report.done, report.total)
            errors.seek(0)
            stderr = errors.read().decode(errors="replace")
        if process.returncode != 0:
            raise failure(process.returncode, stderr)
