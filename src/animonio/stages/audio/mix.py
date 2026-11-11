from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.stages.audio import graph
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.loudness import Loudness, measured, summary
from animonio.stages.speech.speak import TAKES
from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.spec.models import Loudness as Targets
    from animonio.spec.models import Project
    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.timeline.layout import Layout

MIX = "mix.wav"
PARTIAL = "mix.part.wav"
STEMS = "stems"
VOICE = "voice.wav"
MUSIC = "music.wav"
REFERENCE = -23.0
STEM_CODEC = ("-c:a", "pcm_f32le")
MIX_CODEC = ("-c:a", "pcm_s16le")
DISCARDED = ("-map", "[out]", "-f", "null", "-")


class MixError(Exception):
    pass


@dataclass(frozen=True)
class Margins:
    speaking: float | None
    between: float | None


@dataclass(frozen=True)
class Stems:
    voice: Path
    music: Path | None

    @property
    def paths(self) -> tuple[Path, ...]:
        return (self.voice,) if self.music is None else (self.voice, self.music)


@dataclass(frozen=True)
class Mixed:
    path: Path
    frames: int
    fps: int
    loudness: Loudness | None
    margins: Margins | None


def margin(value: float | None) -> str:
    return "not measurable" if value is None else f"{value:.1f} dB"


def describe(mixed: Mixed) -> str:
    text = f"{mixed.frames} frames at {mixed.fps} fps"
    loudness = mixed.loudness
    if loudness is None:
        return f"{text}, silent"
    text += f", {loudness.integrated:.1f} LUFS, {loudness.true_peak:.1f} dBTP"
    margins = mixed.margins
    if margins is None:
        return text
    return (
        f"{text}; voice above the music: {margin(margins.speaking)} while speaking, "
        f"{margin(margins.between)} between lines"
    )


def inputs(*paths: Path) -> list[str]:
    return [argument for path in paths for argument in ("-i", str(path))]


def measure(ffmpeg: FFmpeg, sources: list[str], chain: str) -> Loudness:
    return summary(ffmpeg([*sources, "-filter_complex", graph.measuring(chain), *DISCARDED]))


def gain(level: float, loudness: Loudness) -> float:
    return level - loudness.integrated if loudness.measurable else 0.0


def difference(voice: Loudness, music: Loudness) -> float | None:
    if voice.measurable and music.measurable:
        return voice.integrated - music.integrated
    return None


def placed(work: Path, laid: Layout) -> list[tuple[Path, int]]:
    takes: list[tuple[Path, int]] = []
    for line in (line for scene in laid.scenes for line in scene.lines):
        take = work / TAKES / f"{line.id}.wav"
        if not take.is_file():
            message = f"line {line.id}: no take at {take}; run animonio speak first"
            raise MixError(message)
        takes.append((take, graph.samples(line.start, laid.fps)))
    return takes


def music_level(ffmpeg: FFmpeg, source: Path, gain_factor: float) -> float:
    try:
        loudness = measure(ffmpeg, inputs(source), graph.conformed("[0:a]"))
    except FFmpegError as error:
        message = f"music {source}: {error}"
        raise MixError(message) from None
    return gain(REFERENCE + 20 * math.log10(gain_factor), loudness)


def stems(project: Project, directory: Path, work: Path, laid: Layout, ffmpeg: FFmpeg) -> Stems:
    length = graph.samples(laid.frames, laid.fps)
    takes = placed(work, laid)
    sources = inputs(*(take for take, _ in takes))
    voice = graph.speech([start for _, start in takes], length)
    level = gain(REFERENCE, measure(ffmpeg, sources, voice)) if takes else 0.0
    folder = work / STEMS
    folder.mkdir(exist_ok=True)
    spoken = ["-map", "[voice]", *STEM_CODEC, str(folder / VOICE)]
    if project.music is None:
        ffmpeg([*sources, "-filter_complex", graph.voice_alone(voice, level), *spoken])
        return Stems(folder / VOICE, None)
    source = directory / project.assets[project.music.asset]
    music = graph.bed(f"[{len(takes)}:a]", music_level(ffmpeg, source, project.music.gain))
    ffmpeg(
        [
            *sources,
            *("-stream_loop", "-1", "-i", str(source)),
            "-filter_complex",
            graph.voice_and_music(voice, level, music, length),
            *spoken,
            *("-map", "[music]", *STEM_CODEC, str(folder / MUSIC)),
        ]
    )
    return Stems(folder / VOICE, folder / MUSIC)


def normalize(targets: Targets, work: Path, made: Stems, length: int, ffmpeg: FFmpeg) -> Path:
    sources = inputs(*made.paths)
    mixed = graph.ALONE if made.music is None else graph.DUCKED
    first = graph.first_pass(mixed, targets)
    found = measured(ffmpeg([*sources, "-filter_complex", first, *DISCARDED]))
    second = graph.second_pass(
        mixed, targets, found if math.isfinite(found.input_i) else None, length
    )
    partial = work / PARTIAL
    ffmpeg([*sources, "-filter_complex", second, "-map", "[out]", *MIX_CODEC, str(partial)])
    return partial.replace(work / MIX)


def margins(laid: Layout, voice: Path, music: Path, ffmpeg: FFmpeg) -> Margins:
    spans = [
        (line.start / laid.fps, line.end / laid.fps)
        for scene in laid.scenes
        for line in scene.lines
    ]
    speaking = measure(ffmpeg, inputs(voice), graph.selecting(graph.within(spans)))
    under = measure(ffmpeg, inputs(music), graph.selecting(graph.within(spans)))
    between = measure(ffmpeg, inputs(music), graph.selecting(graph.outside(spans)))
    return Margins(difference(speaking, under), difference(speaking, between))


def mix(project: Project, directory: Path, work: Path, ffmpeg: FFmpeg) -> Mixed:
    """Args:
    project: the project whose takes and music are mixed.
    directory: the directory of the project file, which asset paths are relative to.
    work: the work directory that holds the takes and the timeline, and receives the stems
        and the mix.
    ffmpeg: runs FFmpeg with the given arguments and returns what it printed on standard error.

    Returns the mix with its measured loudness, None when it is silent, and the voice margins
    over the music, None without lines or without music.
    """
    laid = read(project, work)
    length = graph.samples(laid.frames, laid.fps)
    made = stems(project, directory, work, laid, ffmpeg)
    path = normalize(project.loudness, work, made, length, ffmpeg)
    final = measure(ffmpeg, inputs(path), graph.ALONE)
    spoken = any(scene.lines for scene in laid.scenes)
    music = made.music
    found = margins(laid, made.voice, music, ffmpeg) if spoken and music is not None else None
    return Mixed(path, laid.frames, laid.fps, final if final.measurable else None, found)
