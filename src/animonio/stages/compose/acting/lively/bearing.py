from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.play import Stance, smooth

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.character.figure.action.definition import Angles, Shift
    from animonio.stages.compose.acting.lively.definition import Situation

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

CHANGE_SECONDS = 1.5
WAVES = (2.3, 3.7, 6.1)
SWAYS = 3
SHAKES = 7.0
ASIDE = 0.012
AHEAD = 0.008
SHAKEN = {
    "leftUpperArm": (1, 0, 0, 0),
    "rightUpperArm": (-1, 0, 0, 0),
    "leftLowerArm": (-1, 0, 0, 0),
    "rightLowerArm": (1, 0, 0, 0),
    "chest": (0, 0.3, 0, 0),
}


def values(given: Angles | Shift) -> Array:
    return np.array([value or 0 for _, value in given])


@dataclass(frozen=True)
class Bearing:
    """How a character holds itself while it stands and walks, whatever its actions are.

    Args:
    changes: the situations that hold from each time on, in seconds since the character came on
        screen and in the order of time; the first one holds from ever.
    lively: how much of the swaying and trembling it does, from 0 to 1.
    phases: where each wave of its swaying starts, in radians.
    """

    changes: Sequence[tuple[float, Situation]]
    lively: float
    phases: Sequence[float]

    def at(self, time: float) -> Situation:
        return [situation for starts, situation in self.changes if starts <= time][-1]

    def parts(self, time: float) -> list[tuple[float, Situation]]:
        """Returns how much of each situation shows; the parts add up to 1."""
        found: list[tuple[float, Situation]] = []
        for starts, situation in self.changes:
            part = 1 if starts <= 0 else smooth((time - starts) / CHANGE_SECONDS)
            found = [((1 - part) * kept, one) for kept, one in found] + [(part, situation)]
        return [(part, situation) for part, situation in found if part > 0]

    def wave(self, time: float, number: int) -> float:
        """Returns how far one of the ways of swaying goes, from -1 to 1. Its three waves come
        together again only after 86 minutes, so nobody sees a loop."""
        first = number * len(WAVES)
        return sum(
            math.sin(math.tau * time / period + self.phases[first + place])
            for place, period in enumerate(WAVES)
        ) / len(WAVES)

    def __call__(self, time: float, *, walks: bool) -> Stance:
        hips = np.zeros(3)
        turns: dict[str, Array] = {}

        def add(bone: str, turn: Array) -> None:
            turns[bone] = turns.get(bone, np.zeros(4)) + turn

        sway = tremble = 0.0
        for part, situation in self.parts(time):
            posture = situation.walk if walks else situation.stand
            hips += part * values(posture.hips)
            for bone, angles in posture.turns.items():
                add(bone, part * values(angles))
            sway += part * self.lively * situation.sway
            tremble += part * self.lively * situation.tremble
        side, front, around = (self.wave(time, number) for number in range(SWAYS))
        hips += sway * np.array([ASIDE * side, 0, AHEAD * front])
        add("spine", sway * np.array([front / 2, 0, -side / 2, 0]))
        add("head", sway * np.array([0, around / 2, side / 2, 0]))
        shake = tremble * math.sin(math.tau * SHAKES * time) * (1 + around) / 2
        for bone, turn in SHAKEN.items():
            add(bone, shake * np.array(turn))
        return Stance(hips, {bone: tuple(turn.tolist()) for bone, turn in turns.items()})

    def face(self, time: float) -> dict[str, float]:
        """Returns how strongly each shape key shows while no expression does."""
        found: dict[str, float] = {}
        for part, situation in self.parts(time):
            for shape, weight in situation.face.items():
                found[shape] = found.get(shape, 0) + part * weight
        return found
