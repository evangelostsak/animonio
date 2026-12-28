from __future__ import annotations

import json
import platform
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio import __version__, textfile
from animonio.stages.captions.build import SRT, VTT, transcriber
from animonio.stages.compose.acting.lively.told import ACTING
from animonio.stages.lipsync import rhubarb
from animonio.stages.mux.mux import OUTPUT, POSTER
from animonio.stages.render import hyperframes

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.pipeline.stages import Outcome
    from animonio.pipeline.validate import Validated

SOURCES = {"video": OUTPUT, "srt": SRT, "vtt": VTT, "poster": POSTER}


@dataclass(frozen=True)
class Step:
    name: str
    status: str
    seconds: float
    log: Path | None


@dataclass(frozen=True)
class Failure:
    stage: str
    subject: Path
    message: str
    log: Path


@dataclass(frozen=True)
class Summary:
    project: Path
    work: Path
    seconds: float
    steps: tuple[Step, ...]
    valid: Validated | None
    verification: Outcome | None
    failure: Failure | None
    delivered: dict[str, Path] | None


def deliverables(output: Path) -> dict[str, Path]:
    return {
        "video": output,
        "srt": output.with_suffix(".srt"),
        "vtt": output.with_suffix(".vtt"),
        "poster": output.with_suffix(".png"),
    }


def report_path(output: Path) -> Path:
    return output.with_suffix(".render.json")


def models(valid: Validated) -> dict[str, object]:
    project, engines = valid.project, valid.engines
    using = transcriber(engines)
    return {
        "voices": {
            name: {
                **voice.model_dump(),
                "engine_model": engines.engines[voice.engine].models[voice.model],
            }
            for name, voice in project.voices.items()
        },
        "transcription": {**using.chosen.model_dump(), "engine_model": using.model},
        "lip_sync": rhubarb.RECOGNIZER,
    }


def acting(summary: Summary) -> object:
    """Returns what the 3D characters of each scene do on their own; None before the composition is
    there."""
    if not {("compose", "ran"), ("compose", "skipped")} & {
        (step.name, step.status) for step in summary.steps
    }:
        return None
    return json.loads(textfile.read(summary.work / ACTING))


def document(summary: Summary) -> dict[str, object]:
    valid, verification, failure = summary.valid, summary.verification, summary.failure
    delivered = summary.delivered
    return {
        "project": str(summary.project),
        "status": "succeeded" if delivered is not None else "failed",
        "seconds": round(summary.seconds, 3),
        "stages": [
            {
                "name": step.name,
                "status": step.status,
                "seconds": round(step.seconds, 3),
                "log": None if step.log is None else str(step.log),
            }
            for step in summary.steps
        ],
        "versions": {
            "animonio": __version__,
            "python": platform.python_version(),
            "ffmpeg": None if valid is None else valid.ffmpeg_version,
            "hyperframes": hyperframes.VERSION,
            "rhubarb": rhubarb.VERSION,
        },
        "models": None if valid is None else models(valid),
        "own_files": None if valid is None else valid.own_files,
        "acting": acting(summary),
        "verification": None
        if verification is None
        else {
            "measured": list(verification.summary),
            "warnings": list(verification.warnings),
            "failures": list(verification.failures),
        },
        "failure": None
        if failure is None
        else {
            "stage": failure.stage,
            "input": str(failure.subject),
            "message": failure.message,
            "log": str(failure.log),
        },
        "files": None
        if delivered is None
        else {name: str(path) for name, path in delivered.items()},
        "withheld": str(summary.work / OUTPUT)
        if verification is not None and verification.failures
        else None,
    }


def write_report(output: Path, summary: Summary) -> Path:
    path = report_path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    textfile.write(path, json.dumps(document(summary), indent=2) + "\n")
    return path
