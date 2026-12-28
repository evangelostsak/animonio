from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from pydantic import BaseModel, TypeAdapter, ValidationError

from animonio import textfile
from animonio.stages.audio import graph
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.sounds import MixError, called
from animonio.stages.compose.acting.footsteps import STEPS
from animonio.stages.compose.acting.lively.calls import CALLS
from animonio.stages.compose.tracks import moment

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from animonio.spec.models import Project
    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.timeline.layout import Layout

    type Samples = np.ndarray[tuple[int, ...], np.dtype[np.float32]]

SAMPLE = np.dtype("<f4")
CHANNELS = 2
FRAME = np.dtype((SAMPLE, CHANNELS))
RAW = ("-f", "f32le")
# Exception: a step is too short for a loudness measurement, so effects are levelled by their peak.
PEAK = 10 ** (-9 / 20)


@dataclass(frozen=True)
class Strike:
    """Args:
    asset: the sound that plays.
    gain: its linear level.
    start: the sample of the video in which it starts.
    """

    asset: str
    gain: float
    start: int


class Made(BaseModel):
    """Args:
    at: when a character makes a sound, in seconds of the video.
    file: the sound, in the work directory.
    """

    at: float
    file: str


STEPS_FILE = TypeAdapter(dict[str, list[float]])
CALLS_FILE = TypeAdapter(dict[str, list[Made]])


def composed[Found](
    path: Path, form: TypeAdapter[dict[str, Found]], what: str, scenes: Sequence[str]
) -> dict[str, Found]:
    """Args:
    path: a file that animonio compose wrote.
    form: what it holds for each scene.
    what: how to call that in a message.
    scenes: the scenes to take from it.
    """
    if not path.is_file():
        message = f"no {what} at {path}; run animonio compose first"
        raise MixError(message)
    try:
        found = form.validate_json(textfile.read(path))
        return {scene: found[scene] for scene in scenes}
    except (ValidationError, KeyError):
        message = f"{path} lacks the {what} of a scene; run animonio compose again"
        raise MixError(message) from None


def walked(project: Project, work: Path) -> dict[str, list[float]]:
    """Returns when a foot comes down in every scene that names a footstep, in seconds."""
    scenes = [scene.id for scene in project.scenes if scene.footsteps is not None]
    return composed(work / STEPS, STEPS_FILE, "footsteps", scenes) if scenes else {}


def calls(project: Project, work: Path) -> list[Strike]:
    """Returns every sound that a character makes, each by its file in the work directory."""
    if not called(project):
        return []
    scenes = [scene.id for scene in project.scenes]
    found = composed(work / CALLS, CALLS_FILE, "character sounds", scenes)
    return [
        Strike(made.file, 1.0, round(made.at * graph.RATE))
        for scene in scenes
        for made in found[scene]
    ]


def strikes(project: Project, laid: Layout, work: Path) -> list[Strike]:
    """Args:
    project: the project.
    laid: when its scenes and lines start and end.
    work: the work directory that holds the times of the footsteps.

    Returns every footstep and sound effect of the video.
    """
    steps = walked(project, work)
    found = []
    for index, scene in enumerate(project.scenes):
        timed = laid.scenes[index]
        if scene.footsteps is not None:
            asset, gain = scene.footsteps.asset, scene.footsteps.gain
            found += [Strike(asset, gain, round(step * graph.RATE)) for step in steps[scene.id]]
        for number, sound in enumerate(scene.sounds):
            starts = moment(timed, sound.line, sound.after, laid.fps)
            late = starts - timed.end / laid.fps
            if late >= 0:
                at = f"scenes[{index}].sounds[{number}].after"
                message = f"{at}: starts {late:.2f} s after the scene has ended"
                raise MixError(message)
            found.append(Strike(sound.asset, sound.gain, round(starts * graph.RATE)))
    return found


def decoded(source: Path, raw: Path, ffmpeg: FFmpeg) -> Samples:
    """Args:
    source: the sound.
    raw: the file that receives its samples on the way.
    ffmpeg: runs FFmpeg.

    Returns the sound as 48 kHz stereo, with its loudest sample at the reference peak.
    """
    conformed = ["-filter_complex", f"{graph.conformed('[0:a]')}[out]", "-map", "[out]"]
    try:
        ffmpeg(["-i", str(source), *conformed, *RAW, "-c:a", "pcm_f32le", str(raw)])
    except FFmpegError as error:
        message = f"sound {source}: {error}"
        raise MixError(message) from None
    samples: Samples = np.fromfile(raw, FRAME)
    peak = float(np.abs(samples).max(initial=0))
    return samples * np.float32(PEAK / peak) if peak > 0 else samples


def lay(placed: Sequence[Strike], sounds: Mapping[str, Samples], length: int, raw: Path) -> None:
    """Args:
    placed: every footstep and sound effect.
    sounds: the samples of each sound by its asset.
    length: how long the video is, in samples.
    raw: the file that receives the sum of all of them, cut at the end of the video.
    """
    # Exception: the track lies in a file, because an hour of it would take 1.4 GB of memory.
    track = np.memmap(raw, SAMPLE, "w+", shape=(length, CHANNELS))
    for strike in placed:
        sound = sounds[strike.asset]
        room = track[strike.start : strike.start + len(sound)]
        room += np.float32(strike.gain) * sound[: len(room)]
    track.flush()


def play(
    placed: Sequence[Strike], sources: Mapping[str, Path], length: int, stem: Path, ffmpeg: FFmpeg
) -> None:
    """Args:
    placed: every footstep and sound effect.
    sources: the file of each sound by its asset.
    length: how long the video is, in samples.
    stem: the WAV file that receives all of them.
    ffmpeg: runs FFmpeg.
    """
    raw = stem.with_suffix(".raw")
    heard = sorted({strike.asset for strike in placed})
    sounds = {asset: decoded(sources[asset], raw, ffmpeg) for asset in heard}
    lay(placed, sounds, length, raw)
    form = [*RAW, "-ar", str(graph.RATE), "-ac", str(CHANNELS)]
    ffmpeg([*form, "-i", str(raw), "-c:a", "pcm_f32le", str(stem)])
    raw.unlink()
