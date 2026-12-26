from __future__ import annotations

import re
from dataclasses import dataclass

from animonio.stages.audio.ffmpeg import EXECUTABLE, FFmpegError

GATE = -70.0
EBUR128 = "ebur128=peak=true:framelog=quiet"
SUMMARY = re.compile(r"Summary:.*?\bI:\s+(\S+) LUFS.*?\bPeak:\s+(\S+) dBFS", re.DOTALL)


@dataclass(frozen=True)
class Loudness:
    integrated: float
    true_peak: float

    @property
    def measurable(self) -> bool:
        return self.integrated > GATE


def summary(stderr: str) -> Loudness:
    found = SUMMARY.findall(stderr)
    if not found:
        message = f"{EXECUTABLE} printed no loudness summary"
        raise FFmpegError(message)
    integrated, peak = found[-1]
    return Loudness(float(integrated), float(peak))
