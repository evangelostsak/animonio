from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.stages.audio import graph
from animonio.stages.audio.loudness import summary

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.audio.loudness import Loudness

REFERENCE = -23.0
DISCARDED = ("-map", "[out]", "-f", "null", "-")


def inputs(*paths: Path) -> list[str]:
    return [argument for path in paths for argument in ("-i", str(path))]


def measure(ffmpeg: FFmpeg, sources: list[str], chain: str) -> Loudness:
    return summary(ffmpeg([*sources, "-filter_complex", graph.measuring(chain), *DISCARDED]))


def voice(ffmpeg: FFmpeg, source: Path) -> Loudness:
    """Returns the loudness of one spoken line, which can be as short as a single word."""
    return measure(ffmpeg, inputs(source), graph.repeated(graph.mono("[0:a]")))


def gain(level: float, loudness: Loudness) -> float:
    return level - loudness.integrated if loudness.measurable else 0.0
