from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.spec.models import Project, Verification
    from animonio.stages.audio.loudness import Loudness
    from animonio.stages.qa.probe import Probed, Stream
    from animonio.stages.timeline.layout import Layout

VIDEO_CODEC = "h264"
AUDIO_CODEC = "aac"
SAMPLES = 5
SILENCE = re.compile(r"silence_end: (\S+) \| silence_duration: (\S+)")

type Span = tuple[float, float]


@dataclass(frozen=True)
class Findings:
    measured: tuple[str, ...]
    warnings: tuple[str, ...]
    failures: tuple[str, ...]

    def __add__(self, other: Findings) -> Findings:
        return Findings(
            self.measured + other.measured,
            self.warnings + other.warnings,
            self.failures + other.failures,
        )


def only(probed: Probed, kind: str) -> tuple[Stream | None, list[str]]:
    found = probed.of(kind)
    if len(found) == 1:
        return found[0], []
    return None, [f"{len(found)} {kind} streams, expected 1"]


def video_problems(video: Stream, project: Project, laid: Layout) -> list[str]:
    size = project.format
    problems = []
    if video.codec_name != VIDEO_CODEC:
        problems.append(f"video codec {video.codec_name}, expected {VIDEO_CODEC}")
    if (video.width, video.height) != (size.width, size.height):
        problems.append(
            f"video size {video.width}x{video.height}, expected {size.width}x{size.height}"
        )
    if video.r_frame_rate != f"{size.fps}/1":
        problems.append(f"frame rate {video.r_frame_rate}, expected {size.fps}/1")
    if video.nb_read_packets != laid.frames:
        problems.append(f"{video.nb_read_packets} frames, but the timeline has {laid.frames}")
    return problems


def streams(probed: Probed, project: Project, laid: Layout) -> Findings:
    video, failures = only(probed, "video")
    audio, missing = only(probed, "audio")
    failures += missing
    measured = []
    if video is not None:
        measured.append(
            f"video {video.codec_name} {video.width}x{video.height} at {video.r_frame_rate} fps, "
            f"{video.nb_read_packets} frames, {video.duration:.3f} s"
        )
        failures += video_problems(video, project, laid)
    if audio is not None:
        measured.append(f"audio {audio.codec_name}, {audio.duration:.3f} s")
        if audio.codec_name != AUDIO_CODEC:
            failures.append(f"audio codec {audio.codec_name}, expected {AUDIO_CODEC}")
    if (
        video is not None
        and audio is not None
        and abs(audio.duration - video.duration) > 1 / laid.fps
    ):
        failures.append(
            f"audio lasts {audio.duration:.3f} s and video {video.duration:.3f} s, "
            "more than one frame apart"
        )
    return Findings(tuple(measured), (), tuple(failures))


def loudness(measured: Loudness, project: Project) -> Findings:
    target, limits = project.loudness, project.verification
    integrated, ceiling = target.integrated_lufs, target.true_peak_dbtp
    line = (
        f"loudness {measured.integrated:.1f} LUFS, true peak {measured.true_peak:.1f} dBTP; "
        f"target {integrated:.1f} LUFS within {limits.integrated_tolerance:g} LU, "
        f"ceiling {ceiling:.1f} dBTP plus {limits.true_peak_tolerance:g} dB"
    )
    failures = []
    if abs(measured.integrated - integrated) > limits.integrated_tolerance:
        failures.append(
            f"integrated loudness {measured.integrated:.1f} LUFS misses {integrated:.1f} LUFS "
            f"by more than {limits.integrated_tolerance:g} LU"
        )
    if measured.true_peak > ceiling + limits.true_peak_tolerance:
        failures.append(
            f"true peak {measured.true_peak:.1f} dBTP rises above {ceiling:.1f} dBTP "
            f"by more than {limits.true_peak_tolerance:g} dB"
        )
    return Findings((line,), (), tuple(failures))


def detecting(silence_dbfs: float, seconds: float) -> str:
    return f"[0:a]silencedetect=noise={silence_dbfs}dB:duration={seconds}[out]"


def silences(stderr: str) -> list[Span]:
    return [(float(end) - float(length), float(end)) for end, length in SILENCE.findall(stderr)]


def remove(span: Span, excluded: Sequence[Span]) -> list[Span]:
    pieces = [span]
    for low, high in excluded:
        pieces = [
            piece
            for start, end in pieces
            for piece in ((start, min(end, low)), (max(start, high), end))
            if piece[1] > piece[0]
        ]
    return pieces


def without_speech(start: float, end: float, limit: float) -> str:
    return (
        f"no speech from {start:.2f} s to {end:.2f} s, {end - start:.2f} s, longer than {limit:g} s"
    )


def speech(found: Sequence[Span], laid: Layout, limits: Verification) -> Findings:
    excluded = [
        (scene.start / laid.fps, scene.end / laid.fps) for scene in laid.scenes if not scene.lines
    ]
    pieces = [piece for span in found for piece in remove(span, excluded)]
    warn, fail = limits.warn_silence, limits.fail_silence
    warnings = [
        without_speech(start, end, warn) for start, end in pieces if warn < end - start <= fail
    ]
    failures = [without_speech(start, end, fail) for start, end in pieces if end - start > fail]
    line = (
        f"speech: {len(warnings) + len(failures)} stretches without it longer than {warn:g} s "
        "outside scenes without lines"
    )
    return Findings((line,), tuple(warnings), tuple(failures))


def sampled(laid: Layout) -> list[float]:
    last = laid.frames - 1
    frames = sorted({round(index * last / (SAMPLES - 1)) for index in range(SAMPLES)})
    return [frame / laid.fps for frame in frames]


def identical(
    times: Sequence[float], forward: Sequence[bytes], backward: Sequence[bytes]
) -> Findings:
    failures = [
        f"the frame at {time:.3f} s differs between seeking forward and backward"
        for index, time in enumerate(times)
        if forward[index] != backward[index]
    ]
    line = f"determinism: {len(times)} sampled frames compared after seeking forward and backward"
    return Findings((line,), (), tuple(failures))
