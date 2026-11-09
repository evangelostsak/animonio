from __future__ import annotations

import io
import itertools
import math
import struct
import wave
from dataclasses import dataclass

CHANNELS = 1
SAMPLE_WIDTH = 2
FULL_SCALE = 32768


class AudioError(Exception):
    pass


@dataclass(frozen=True)
class Audio:
    rate: int
    samples: tuple[int, ...]

    @property
    def duration(self) -> float:
        return len(self.samples) / self.rate


def decode(data: bytes) -> Audio:
    try:
        with wave.open(io.BytesIO(data)) as reader:
            channels, width, rate = (
                reader.getnchannels(),
                reader.getsampwidth(),
                reader.getframerate(),
            )
            frames = reader.readframes(reader.getnframes())
    except EOFError:
        message = "ends inside its WAV header"
        raise AudioError(message) from None
    except wave.Error as error:
        message = f"is not a PCM WAV file: {error}"
        raise AudioError(message) from None
    if (channels, width) != (CHANNELS, SAMPLE_WIDTH):
        message = f"holds {channels}-channel {8 * width}-bit audio, not mono 16-bit audio"
        raise AudioError(message)
    return Audio(rate, struct.unpack_from(f"<{len(frames) // SAMPLE_WIDTH}h", frames))


def encode(audio: Audio) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(CHANNELS)
        writer.setsampwidth(SAMPLE_WIDTH)
        writer.setframerate(audio.rate)
        writer.writeframes(struct.pack(f"<{len(audio.samples)}h", *audio.samples))
    return buffer.getvalue()


def trim(audio: Audio, silence_dbfs: float, max_pause: float) -> Audio:
    level = math.ceil(FULL_SCALE * 10 ** (silence_dbfs / 20))
    loud = [index for index, sample in enumerate(audio.samples) if abs(sample) >= level]
    if not loud:
        message = f"holds no sound above {silence_dbfs:g} dBFS"
        raise AudioError(message)
    longest = round(max_pause * audio.rate)
    kept: list[int] = []
    for start, end in itertools.pairwise(loud):
        kept += audio.samples[start : start + 1 + min(end - start - 1, longest)]
    kept.append(audio.samples[loud[-1]])
    return Audio(audio.rate, tuple(kept))
