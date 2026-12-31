from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.stages.audio import graph, level
from animonio.stages.speech import audio
from animonio.stages.speech.audio import AudioError

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.stages.audio.ffmpeg import FFmpeg
    from animonio.stages.speech.audio import Audio

CEILING = -1.0
WAV = ("-map", "[out]", "-c:a", "pcm_s16le")


def read(ffmpeg: FFmpeg, recording: Path, converted: Path) -> Audio:
    """Args:
    ffmpeg: runs FFmpeg.
    recording: a sound file in any format that FFmpeg reads.
    converted: where the mono WAV file of the recording is written.

    Returns the recording as loud as every other take, or as close to it as its peaks allow.
    """
    loudness = level.voice(ffmpeg, recording)
    if not loudness.measurable:
        message = "holds no sound that is loud enough to measure"
        raise AudioError(message)
    louder = min(level.gain(level.REFERENCE, loudness), CEILING - loudness.true_peak)
    chain = f"{graph.mono('[0:a]')},volume={louder:.2f}dB[out]"
    ffmpeg([*level.inputs(recording), "-filter_complex", chain, *WAV, str(converted)])
    return audio.decode(converted.read_bytes())
