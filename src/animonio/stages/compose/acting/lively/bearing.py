from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from animonio.character.figure.action.play import Stance, smooth
from animonio.character.figure.contract import FOUR_LEGGED, TAIL, TWO_LEGGED

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.character.figure.action.definition import Angles, Shift
    from animonio.character.figure.action.play import Cue
    from animonio.character.figure.contract import Kind, Turn
    from animonio.stages.compose.acting.lively.definition import Situation

    type Array = np.ndarray[tuple[int, ...], np.dtype[np.float64]]

CHANGE_SECONDS = 1.5
WAVES = (2.3, 3.7, 6.1)
SWAYS = 3
SHAKES = 7.0
ASIDE = 0.012
AHEAD = 0.008
SHAKEN: dict[Kind, dict[str, Turn]] = {
    TWO_LEGGED: {
        "leftUpperArm": (1, 0, 0, 0),
        "rightUpperArm": (-1, 0, 0, 0),
        "leftLowerArm": (-1, 0, 0, 0),
        "rightLowerArm": (1, 0, 0, 0),
        "chest": (0, 0.3, 0, 0),
    },
    FOUR_LEGGED: {
        "spine": (0, 0, 0.5, 0),
        "chest": (0, 0.3, -0.5, 0),
        "head": (0, 0.5, 0, 0),
        "tail1": (0.8, 0, 0, 0),
    },
}
WAGS = 2.1
LAGS = 0.7
CURLS = 0.7
LEAST_WAG = 0.4
EARS = 5.0
QUICK = 1.4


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
    kind: the skeleton of the character.
    over: the actions that its tail and its ears play on top of all others, in the order of time.
    """

    changes: Sequence[tuple[float, Situation]]
    lively: float
    phases: Sequence[float]
    kind: Kind = TWO_LEGGED
    over: Sequence[Cue] = ()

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

    def wagged(self, time: float, wag: float) -> dict[str, Array]:
        """Args:
        time: the time to show, in seconds since the character came on screen.
        wag: how far the tail wags to each side at most, in degrees.

        Returns the turns of the tail, whose end comes after its root, and of the ears.
        """
        far = wag * (LEAST_WAG + (1 - LEAST_WAG) * (1 + self.wave(time, 2)) / 2)
        beat = math.tau * WAGS * time + self.phases[0]
        turns = {
            bone: np.array([0, far * CURLS**place * math.sin(beat - LAGS * place), 0, 0])
            for place, bone in enumerate(TAIL)
        }
        for number, side in enumerate(("left", "right")):
            ear = self.lively * EARS * self.wave(QUICK * time, number)
            turns[f"{side}Ear"] = np.array([ear, 0, 0, 0])
        for cue in self.over:
            part = 1 if cue.starts <= 0 else smooth((time - cue.starts) / cue.blend)
            if not cue.motion.lasting:
                left = cue.starts + cue.motion.length - time
                part = min(part, smooth(left / cue.blend))
            for bone in {bone for bone, _ in cue.motion.turns}:
                turn = np.array(cue.motion.turn(bone, cue.moment(time)))
                turns[bone] = turns[bone] + part * (turn - turns[bone])
        return turns

    def __call__(self, time: float, *, walks: bool) -> Stance:
        hips = np.zeros(3)
        turns: dict[str, Array] = {}

        def add(bone: str, turn: Array) -> None:
            turns[bone] = turns.get(bone, np.zeros(4)) + turn

        sway = tremble = wag = 0.0
        for part, situation in self.parts(time):
            posture = situation.walk if walks else situation.stand
            hips += part * values(posture.hips)
            for bone, angles in posture.turns.items():
                add(bone, part * values(angles))
            sway += part * self.lively * situation.sway
            tremble += part * self.lively * situation.tremble
            wag += part * self.lively * situation.wag
        side, front, around = (self.wave(time, number) for number in range(SWAYS))
        hips += sway * np.array([ASIDE * side, 0, AHEAD * front])
        add("spine", sway * np.array([front / 2, 0, -side / 2, 0]))
        add("head", sway * np.array([0, around / 2, side / 2, 0]))
        shake = tremble * math.sin(math.tau * SHAKES * time) * (1 + around) / 2
        for bone, turn in SHAKEN[self.kind].items():
            add(bone, shake * np.array(turn))
        if self.kind == FOUR_LEGGED:
            for bone, more in self.wagged(time, wag).items():
                add(bone, more)
        return Stance(hips, {bone: tuple(turn.tolist()) for bone, turn in turns.items()})

    def face(self, time: float) -> dict[str, float]:
        """Returns how strongly each shape key shows while no expression does."""
        found: dict[str, float] = {}
        for part, situation in self.parts(time):
            for shape, weight in situation.face.items():
                found[shape] = found.get(shape, 0) + part * weight
        return found
