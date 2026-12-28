from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.stages.audio import ambience, effects, graph, sounds
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.loudness import Loudness, summary
from animonio.stages.audio.sounds import MixError
from animonio.stages.speech.speak import TAKES
from animonio.stages.timeline.layout import read

if TYPE_CHECKING:
    from collections.abc import Sequence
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
AMBIENCE = "ambience.wav"
EFFECTS = "effects.wav"
REFERENCE = -23.0
PASSES = 8
CLOSE = 0.125
STEM_CODEC = ("-c:a", "pcm_f32le")
MIX_CODEC = ("-c:a", "pcm_s16le")
DISCARDED = ("-map", "[out]", "-f", "null", "-")


@dataclass(frozen=True)
class Margins:
    speaking: float | None
    between: float | None


@dataclass(frozen=True)
class Stems:
    voice: Path
    music: Path | None
    ambience: Path | None
    effects: Path | None

    @property
    def paths(self) -> list[Path]:
        made = (self.voice, self.music, self.ambience, self.effects)
        return [path for path in made if path is not None]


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


def heard(ffmpeg: FFmpeg, source: Path, kind: str) -> Loudness:
    try:
        return measure(ffmpeg, inputs(source), graph.conformed("[0:a]"))
    except FFmpegError as error:
        message = f"{kind} {source}: {error}"
        raise MixError(message) from None


def bed_gain(level: float, loudness: Loudness) -> float:
    """Returns how much louder a bed is played, in dB, for its linear level in the project."""
    return gain(REFERENCE + 20 * math.log10(level), loudness)


@dataclass(frozen=True)
class Studio:
    """Args:
    project: the project whose sounds are mixed.
    directory: the directory of the project file, which asset paths are relative to.
    work: the work directory.
    laid: when its scenes and lines start and end.
    ffmpeg: runs FFmpeg.
    """

    project: Project
    directory: Path
    work: Path
    laid: Layout
    ffmpeg: FFmpeg

    @property
    def length(self) -> int:
        return graph.samples(self.laid.frames, self.laid.fps)

    def source(self, asset: str) -> Path:
        return self.directory / self.project.assets[asset]

    def stem(self, name: str) -> Path:
        return self.work / STEMS / name

    def voice(self) -> Path:
        takes = placed(self.work, self.laid)
        sources = inputs(*(take for take, _ in takes))
        spoken = graph.speech([start for _, start in takes], self.length)
        level = gain(REFERENCE, measure(self.ffmpeg, sources, spoken)) if takes else 0.0
        stem = self.stem(VOICE)
        stem.parent.mkdir(exist_ok=True)
        chain = graph.voice_alone(spoken, level)
        self.ffmpeg([*sources, "-filter_complex", chain, "-map", "[voice]", *STEM_CODEC, str(stem)])
        return stem

    def ducked(self, assets: Sequence[str], bed: str, name: str) -> Path:
        """Args:
        assets: the sounds that loop, which are the inputs after the voice.
        bed: the graph that makes one bed of them.
        name: the stem that receives it, ducked under the voice.
        """
        sources = inputs(self.stem(VOICE), *(self.source(asset) for asset in assets))
        chain = graph.ducked(bed, self.length)
        stem = self.stem(name)
        self.ffmpeg([*sources, "-filter_complex", chain, "-map", "[out]", *STEM_CODEC, str(stem)])
        return stem

    def music(self) -> Path | None:
        music = self.project.music
        if music is None:
            return None
        level = bed_gain(music.gain, heard(self.ffmpeg, self.source(music.asset), "music"))
        return self.ducked([music.asset], graph.bed("[1:a]", level, self.length), MUSIC)

    def ambience(self) -> Path | None:
        beds = ambience.beds(self.project, self.laid)
        if not beds:
            return None
        assets = [bed.ambience.asset for bed in beds]
        loudness = {
            asset: heard(self.ffmpeg, self.source(asset), "ambience") for asset in sorted({*assets})
        }
        chains = [
            ambience.chain(
                f"[{index}:a]", bed_gain(bed.ambience.gain, loudness[bed.ambience.asset]), bed
            )
            for index, bed in enumerate(beds, start=1)
        ]
        return self.ducked(assets, ambience.layered(chains, self.length), AMBIENCE)

    def effects(self) -> Path | None:
        used = sounds.effects(self.project)
        if not used and not sounds.called(self.project):
            return None
        strikes = effects.strikes(self.project, self.laid, self.work)
        made = effects.calls(self.project, self.work)
        sources = {asset: self.source(asset) for asset in used}
        sources |= {strike.asset: self.work / strike.asset for strike in made}
        stem = self.stem(EFFECTS)
        effects.play(strikes + made, sources, self.length, stem, self.ffmpeg)
        return stem

    def stems(self) -> Stems:
        return Stems(self.voice(), self.music(), self.ambience(), self.effects())


def normalize(targets: Targets, work: Path, made: Stems, length: int, ffmpeg: FFmpeg) -> Loudness:
    """Writes the mix at one gain under a limiter, which takes some loudness away, so the gain
    rises until the mix is close to its target.

    Returns the loudness of the mix.
    """
    sources = inputs(*made.paths)
    mixed = graph.summed(len(made.paths))
    partial = work / PARTIAL
    found = measure(ffmpeg, sources, mixed)
    level = 0.0
    for _ in range(PASSES):
        level += gain(targets.integrated_lufs, found)
        chain = graph.limited(mixed, level, targets.true_peak_dbtp, length)
        ffmpeg([*sources, "-filter_complex", chain, "-map", "[out]", *MIX_CODEC, str(partial)])
        found = measure(ffmpeg, inputs(partial), graph.ALONE)
        if abs(gain(targets.integrated_lufs, found)) < CLOSE:
            break
    partial.replace(work / MIX)
    return found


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
    project: the project whose takes, music, ambience, footsteps, and sound effects are mixed.
    directory: the directory of the project file, which asset paths are relative to.
    work: the work directory that holds the takes, the timeline, the times of the footsteps, and
        the sounds of the characters, and receives the stems and the mix.
    ffmpeg: runs FFmpeg with the given arguments and returns what it printed on standard error.

    Returns the mix with its measured loudness, None when it is silent, and the voice margins
    over the music, None without lines or without music.
    """
    laid = read(project, work)
    studio = Studio(project, directory, work, laid, ffmpeg)
    made = studio.stems()
    final = normalize(project.loudness, work, made, studio.length, ffmpeg)
    spoken = any(scene.lines for scene in laid.scenes)
    music = made.music
    found = margins(laid, made.voice, music, ffmpeg) if spoken and music is not None else None
    loudness = final if final.measurable else None
    return Mixed(work / MIX, laid.frames, laid.fps, loudness, found)
