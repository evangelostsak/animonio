from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from animonio.stages.audio.graph import ALONE
from animonio.stages.audio.level import DISCARDED, inputs, measure
from animonio.stages.audio.mix import STEMS, VOICE
from animonio.stages.compose.build import COMPOSITION, INDEX
from animonio.stages.qa import checks
from animonio.stages.qa.probe import probe
from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from animonio.spec.models import Project
    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.qa.checks import Findings
    from animonio.stages.qa.probe import FFprobe

SNAPSHOTS = Path("verify")
FORWARD = "forward"
BACKWARD = "backward"

type Capture = Callable[[Path, Sequence[float], Path], list[Path]]


class VerifyError(Exception):
    pass


@dataclass(frozen=True)
class Tools:
    ffmpeg: FFmpeg
    ffprobe: FFprobe
    capture: Capture


def required(path: Path, what: str, stage: str) -> Path:
    if not path.is_file():
        message = f"no {what} at {path}; run animonio {stage} first"
        raise VerifyError(message)
    return path


def verify(project: Project, work: Path, video: Path, tools: Tools) -> Findings:
    """Args:
    project: the project the video was rendered from.
    work: the work directory that holds the timeline, the voice stem, and the composition.
    video: the MP4 file to check.
    tools: runs ffmpeg and ffprobe, and captures frames of the composition at given instants.

    Returns what every check measured, with its warnings and failures.
    """
    laid = read(project, work)
    voice = required(work / STEMS / VOICE, "voice stem", "mix")
    composition = work / COMPOSITION
    required(composition / INDEX, "composition", "compose")
    if not video.is_file():
        message = f"no video at {video}"
        raise VerifyError(message)
    probed = probe(tools.ffprobe, video)
    findings = checks.streams(probed, project, laid)
    if probed.of("audio"):
        findings += checks.loudness(measure(tools.ffmpeg, inputs(video), ALONE), project)
    limits = project.verification
    detector = checks.detecting(project.speech.silence_dbfs, limits.warn_silence)
    printed = tools.ffmpeg([*inputs(voice), "-filter_complex", detector, *DISCARDED])
    findings += checks.speech(checks.silences(printed), laid, limits)
    times = checks.sampled(laid)
    snapshots = work / SNAPSHOTS
    forward = tools.capture(composition, times, snapshots / FORWARD)
    backward = tools.capture(composition, times[::-1], snapshots / BACKWARD)[::-1]
    return findings + checks.identical(
        times, [shot.read_bytes() for shot in forward], [shot.read_bytes() for shot in backward]
    )
