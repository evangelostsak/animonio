from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

if TYPE_CHECKING:
    from pathlib import Path

EXECUTABLE = "rhubarb"
NAME = "Rhubarb Lip Sync"
VERSION = "1.14.0"
RECOGNIZER = "pocketSphinx"


class LipSyncError(Exception):
    pass


class MouthCue(BaseModel):
    model_config = ConfigDict(frozen=True)

    start: float
    end: float
    value: Literal["A", "B", "C", "D", "E", "F", "G", "H", "X"]


class Output(BaseModel):
    mouth_cues: list[MouthCue] = Field(alias="mouthCues")


def run(*arguments: str) -> bytes:
    try:
        return subprocess.run([EXECUTABLE, *arguments], capture_output=True, check=True).stdout
    except OSError as error:
        message = f"cannot run {EXECUTABLE}: {error.strerror}"
        raise LipSyncError(message) from None
    except subprocess.CalledProcessError as error:
        lines = error.stderr.decode(errors="replace").splitlines()
        detail = "; ".join(line.strip() for line in lines if line.strip())
        message = f"{EXECUTABLE} exited with status {error.returncode}"
        raise LipSyncError(f"{message}: {detail}" if detail else message) from None


def check_version() -> None:
    reported = run("--version").decode(errors="replace").strip()
    expected = f"{NAME} version {VERSION}"
    if reported != expected:
        message = f"{EXECUTABLE} --version reports {reported!r}, but animonio needs {expected}"
        raise LipSyncError(message)


def analyse(take: Path, dialog: Path, extended_shapes: str) -> bytes:
    return run(
        "--quiet",
        "--recognizer",
        RECOGNIZER,
        "--exportFormat",
        "json",
        "--dialogFile",
        str(dialog),
        "--extendedShapes",
        extended_shapes,
        str(take),
    )


def mouth_cues(data: bytes) -> list[MouthCue]:
    try:
        return Output.model_validate_json(data).mouth_cues
    except ValidationError:
        message = f"{EXECUTABLE} answered without mouth cues"
        raise LipSyncError(message) from None
