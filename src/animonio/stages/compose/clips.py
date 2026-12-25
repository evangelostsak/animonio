from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import BaseModel, ValidationError

from animonio.character.errors import file_problem
from animonio.spec.models import Clip
from animonio.spec.problems import Problem
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.qa.probe import EXECUTABLE, ProbeError

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.environment.load import World
    from animonio.spec.models import Project
    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.qa.probe import FFprobe

# Exception: V instead of v leaves out the cover picture of an audio file, which v counts as video.
VIDEO = "V:0"
# Exception: FFmpeg's own VP8 and VP9 decoders silently drop the alpha channel; libvpx keeps it.
DECODERS = {"vp8": ("-c:v", "libvpx"), "vp9": ("-c:v", "libvpx-vp9")}
# Exception: at this quality a higher compression level triples the time without smaller pictures.
ENCODER = ("-c:v", "libwebp", "-quality", "95", "-compression_level", "0")
SUFFIX = ".webp"


class Stream(BaseModel):
    codec_name: str


class Streams(BaseModel):
    streams: list[Stream]


@dataclass(frozen=True)
class Tools:
    ffmpeg: FFmpeg
    ffprobe: FFprobe


@dataclass(frozen=True)
class Cut:
    """Args:
    name: the asset id of the clip.
    file: the video file.
    fps: the frame rate to bring the clip to.
    frames: how many frames to take from its start, at that frame rate.
    rate: the frame rate of the clip when its file is a pattern of numbered pictures.
    """

    name: str
    file: Path
    fps: int
    frames: int
    rate: float | None = None


def used(project: Project) -> list[str]:
    return sorted(
        {
            shown.asset
            for scene in project.scenes
            for shown in (scene.background_video, *scene.elements)
            if isinstance(shown, Clip)
        }
    )


def codec(ffprobe: FFprobe, file: Path) -> str | None:
    asked = ["-select_streams", VIDEO, "-show_entries", "stream=codec_name", "-of", "json"]
    try:
        streams = Streams.model_validate_json(ffprobe([*asked, str(file)])).streams
    except ValidationError:
        message = f"{EXECUTABLE} described {file} without the codec of its video"
        raise ProbeError(message) from None
    return streams[0].codec_name if streams else None


def problems(project: Project, directory: Path, ffprobe: FFprobe) -> list[Problem]:
    """Args:
    project: a project whose assets all exist.
    directory: the directory of the project file, which asset paths start from.
    ffprobe: runs ffprobe, only for the assets the project shows as clips.

    Returns one problem for every clip that is unreadable or holds no video.
    """
    found: list[Problem] = []
    for name in used(project):
        relative = project.assets[name]
        try:
            readable = codec(ffprobe, directory / relative) is not None
        except ProbeError as error:
            found.append(Problem(f"assets.{name}", f"{relative!r} is no readable video: {error}"))
            continue
        if not readable:
            found.append(Problem(f"assets.{name}", f"{relative!r} holds no video"))
    return found


def footage_problems(world: World, ffprobe: FFprobe) -> list[FileProblem]:
    """Returns one problem for every clip of an environment that is unreadable or no video."""
    found: list[FileProblem] = []
    for clip in world.clips.values():
        try:
            readable = codec(ffprobe, clip.source) is not None
        except ProbeError as error:
            found.append(file_problem(clip.source, f"is no readable video: {error}"))
            continue
        if not readable:
            found.append(file_problem(clip.source, "holds no video"))
    return found


def extract(tools: Tools, cut: Cut, target: Path) -> list[Path]:
    """Args:
    tools: runs FFmpeg and ffprobe.
    cut: the part of the clip to take.
    target: the directory to create for the pictures.

    Returns one picture per frame in playing order, fewer than asked for when the clip is shorter.
    """
    where = f"asset {cut.name}"
    try:
        name = codec(tools.ffprobe, cut.file)
    except ProbeError as error:
        message = f"{where}: {error}"
        raise ComposeError(message) from None
    if name is None:
        message = f"{where}: {cut.file} holds no video"
        raise ComposeError(message)
    target.mkdir()
    try:
        tools.ffmpeg(
            [
                *DECODERS.get(name, ()),
                *(() if cut.rate is None else ("-framerate", str(cut.rate))),
                *("-i", str(cut.file), "-map", f"0:{VIDEO}"),
                # Exception: round=up shows a clip frame from the first video frame at or after its
                # time, so every video frame gets the picture the clip shows at that instant.
                *("-vf", f"setpts=PTS-STARTPTS,fps={cut.fps}:round=up,format=bgra"),
                *("-frames:v", str(cut.frames), *ENCODER),
                str(target / f"%d{SUFFIX}"),
            ]
        )
    except FFmpegError as error:
        message = f"{where}: {error}"
        raise FFmpegError(message, error.output) from None
    count = len(list(target.iterdir()))
    if count == 0:
        message = f"{where}: {cut.file} has no frame that FFmpeg can decode"
        raise ComposeError(message)
    return [target / f"{number}{SUFFIX}" for number in range(1, count + 1)]
