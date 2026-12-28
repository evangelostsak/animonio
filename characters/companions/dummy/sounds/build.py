"""Synthesise the sounds of the dummy dog.

Args:
    output: The folder to write bark.wav, whine.wav, and howl.wav to.
"""

import math
import random
import sys
import wave
from array import array
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path

RATE = 24_000
LOUDEST = 32_767
PEAK = 0.6
SOFT = 0.012

type Curve = list[tuple[float, float]]


def between(curve: Curve, time: float) -> float:
    """The value of a curve through points of time and value."""
    for (since, start), (until, end) in pairwise(curve):
        if time <= until:
            return start + (end - start) * max(0.0, time - since) / (until - since)
    return curve[-1][1]


def voice(pitch: Curve, loudness: Curve, harmonics: list[float], breath: float) -> list[float]:
    """A throat that swings with its harmonics.

    Args:
        pitch: The frequency in Hz over the seconds.
        loudness: The level over the seconds, whose last point ends the sound.
        harmonics: How strong the fundamental and each of its multiples are.
        breath: How much noise is mixed in.
    """
    noise, phase, held = random.Random(7), 0.0, 0.0  # noqa: S311
    samples = []
    for number in range(round(loudness[-1][0] * RATE)):
        time = number / RATE
        phase += math.tau * between(pitch, time) / RATE
        tone = sum(level * math.sin((place + 1) * phase) for place, level in enumerate(harmonics))
        held += 0.35 * (noise.uniform(-1, 1) - held)
        samples.append(between(loudness, time) * (tone + breath * held))
    return samples


def bark() -> list[float]:
    pitch = [(0.0, 330.0), (0.05, 520.0), (0.2, 250.0)]
    loudness = [(0.0, 0.0), (SOFT, 1.0), (0.09, 0.8), (0.2, 0.0)]
    once = voice(pitch, loudness, [1.0, 0.8, 0.6, 0.45, 0.3], breath=1.2)
    return [*once, *([0.0] * round(0.14 * RATE)), *once]


def whine() -> list[float]:
    pitch = [(0.0, 760.0), (0.3, 1080.0), (0.55, 960.0), (0.9, 640.0)]
    loudness = [(0.0, 0.0), (0.12, 0.7), (0.5, 0.6), (0.9, 0.0)]
    return voice(pitch, loudness, [1.0, 0.25, 0.08], breath=0.15)


def howl() -> list[float]:
    pitch = [(0.0, 300.0), (0.5, 560.0), (1.6, 580.0), (2.4, 380.0)]
    loudness = [(0.0, 0.0), (0.25, 0.9), (1.7, 0.8), (2.4, 0.0)]
    return voice(pitch, loudness, [1.0, 0.45, 0.2, 0.08], breath=0.2)


SOUNDS: dict[str, Callable[[], list[float]]] = {"bark": bark, "whine": whine, "howl": howl}


def write(path: Path, samples: list[float]) -> None:
    most = max(abs(sample) for sample in samples)
    data = array("h", (round(sample / most * PEAK * LOUDEST) for sample in samples))
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(data.tobytes())


def main(output: str) -> None:
    for name, made in SOUNDS.items():
        write(Path(output) / f"{name}.wav", made())


if __name__ == "__main__":
    main(sys.argv[1])
