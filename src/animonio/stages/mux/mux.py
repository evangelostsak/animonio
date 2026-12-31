from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.stages.audio.level import inputs
from animonio.stages.audio.mix import MIX
from animonio.stages.captions.build import line_spans, write_captions
from animonio.stages.compose.inputs import words
from animonio.stages.render.video import VIDEO
from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.spec.models import Project
    from animonio.stages.audio.ffmpeg import FFmpeg

OUTPUT = "output.mp4"
PARTIAL = "output.part.mp4"
POSTER = "poster.png"
STREAMS = ("-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k")
FAST_START = ("-movflags", "+faststart")


class MuxError(Exception):
    pass


@dataclass(frozen=True)
class Muxed:
    video: Path
    srt: Path
    vtt: Path
    poster: Path


def required(path: Path, what: str, stage: str) -> Path:
    if not path.is_file():
        message = f"no {what} at {path}; run animonio {stage} first"
        raise MuxError(message)
    return path


def mux(project: Project, work: Path, ffmpeg: FFmpeg) -> Muxed:
    """Args:
    project: the project whose video, mix, and captions are put together.
    work: the work directory that holds the timeline, the words, the video, and the mix, and
        receives the captions, the MP4, and the poster.
    ffmpeg: runs FFmpeg with the given arguments and returns what it printed on standard error.

    Returns the MP4 with AAC audio, the SRT and WebVTT captions, and the poster PNG of the
    middle frame.
    """
    laid = read(project, work)
    video = required(work / VIDEO, "video", "video")
    mixed = required(work / MIX, "mix", "mix")
    lines = [line.id for scene in laid.scenes for line in scene.lines]
    srt, vtt = write_captions(project, work, line_spans(project, work), words(work, lines))
    partial = work / PARTIAL
    ffmpeg([*inputs(video, mixed), *STREAMS, *FAST_START, str(partial)])
    output = partial.replace(work / OUTPUT)
    middle = str(round(laid.frames // 2 / laid.fps, 6))
    poster = work / POSTER
    ffmpeg(["-ss", middle, "-i", str(video), "-frames:v", "1", "-update", "1", str(poster)])
    return Muxed(output, srt, vtt, poster)
