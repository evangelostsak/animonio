from __future__ import annotations

import math
import random
from dataclasses import dataclass

BLINK_SECONDS = 0.15
BLINK_GAP = (2.0, 5.0)
BREATH_PERIOD = (3.2, 4.2)
BREATH_DEPTH = 0.008


@dataclass(frozen=True)
class Schedule:
    blinks: tuple[tuple[int, int], ...]
    period: float
    phase: float


def between(generator: random.Random, bounds: tuple[float, float]) -> float:
    low, high = bounds
    return low + (high - low) * generator.random()


def gap(generator: random.Random, fps: int) -> int:
    return round(between(generator, BLINK_GAP) * fps)


def schedule(seed: int, key: str, start: int, end: int, fps: int) -> Schedule:
    generator = random.Random(f"{seed}/{key}")  # noqa: S311
    period = between(generator, BREATH_PERIOD)
    phase = between(generator, (0.0, math.tau))
    length = max(1, round(BLINK_SECONDS * fps))
    blinks: list[tuple[int, int]] = []
    closed = start + gap(generator, fps)
    while closed < end:
        blinks.append((closed, min(closed + length, end)))
        closed += length + gap(generator, fps)  # pragma: no mutate
    return Schedule(tuple(blinks), period, phase)


def wave(timing: Schedule, frame: int, fps: int) -> float:
    return math.sin(math.tau * frame / fps / timing.period + timing.phase)


def breath(timing: Schedule, frame: int, fps: int) -> float:
    return 1 + BREATH_DEPTH * wave(timing, frame, fps)


def inhale(timing: Schedule, frame: int, fps: int) -> float:
    return (1 + wave(timing, frame, fps)) / 2
