from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from animonio.character.figure.action.motion import motion, varied
from animonio.character.figure.contract import BONES, SIDES
from animonio.stages.compose.acting.lively.files import movement
from animonio.stages.compose.acting.lively.life import Deed, clear, inside, later, likely, within
from animonio.stages.compose.schedule import between

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from random import Random

    from animonio.character.figure.action.motion import Motion
    from animonio.character.figure.action.play import Cue, Plan
    from animonio.stages.compose.acting.direct import Role
    from animonio.stages.compose.acting.lively.bearing import Bearing
    from animonio.stages.compose.acting.lively.life import Reaction, Span

ALL = frozenset(BONES)
LEGS = ("Leg", "Foot")
HEAD = {"neck", "head"}
LIFTED = 15.0
STARTLE = "startle"
STARTLED = 0.25
PACES = (0.85, 1.2)
SIZES = (0.88, 1.0)
PAUSES = (0.5, 1.5)
HALF = 0.5
APART = 0.4


@dataclass(frozen=True)
class Move:
    """Args:
    deed: when the character makes a small movement.
    motion: the movement.
    """

    deed: Deed
    motion: Motion


def small(made: Motion) -> Motion:
    """Returns a small movement that holds the arms that it lifts and the head, which a hand may
    touch, and leaves the rest of the body to the situation."""
    held: set[str] = set()
    for side in SIDES:
        lifts = [value for _, value in made.turns[f"{side}UpperArm", "x"].keys]
        if max(lifts) - min(lifts) > LIFTED:
            held |= {bone for bone in ALL if bone.startswith(side) and not bone.endswith(LEGS)}
            held |= HEAD
    return replace(made, loose=ALL - held)


def shown(plan: Plan) -> list[tuple[Cue, float]]:
    """Returns every action with the second in which the next one starts; the last never ends."""
    starts = [*(cue.starts for cue in plan.cues), math.inf]
    return [(cue, starts[index + 1]) for index, cue in enumerate(plan.cues)]


def idle_spans(plan: Plan, idle: Motion) -> list[Span]:
    """Returns when nothing is asked of the character, in seconds; the last time may never end."""
    return [(cue.starts + cue.blend, ends) for cue, ends in shown(plan) if cue.motion is idle]


def pick(chance: Random, shares: Mapping[str, float]) -> str:
    """Returns one of the names, each as often as its share says."""
    return chance.choices(list(shares), list(shares.values()))[0]


def moves(
    role: Role,
    bearing: Bearing,
    spans: Sequence[Span],
    reactions: Sequence[Reaction],
    chance: Random,
) -> list[Move]:
    """Args:
    role: the character.
    bearing: its situations.
    spans: when nothing is asked of it.
    reactions: what it reacts to.
    chance: where its choices come from.

    Returns the small movements that it makes in the spans, in the order of time.
    """
    kept: list[Move] = []

    def settle(name: str, starts: float, made: Motion, because: str | None) -> None:
        deed = Deed(starts, made.length, f"plays {name}", because)
        taken = [(move.deed.starts, move.deed.ends) for move in kept]
        if any(inside(deed, span, APART) for span in spans) and clear(deed, taken, APART):
            kept.append(Move(deed, small(made)))

    for reaction in reactions:
        if reaction.heard and reaction.strength >= STARTLED:
            started = motion(movement(STARTLE), role.hands)
            start = varied(started, 1, reaction.strength)
            settle(STARTLE, reaction.starts, start, reaction.because)
    drawn: list[str] = []
    time = between(chance, PAUSES) * bearing.at(0).movements.every
    while within(time, role.leaves - role.enters):
        movements = bearing.at(time).movements
        others = {name: part for name, part in movements.kinds.items() if name not in drawn[-1:]}
        name = pick(chance, others or movements.kinds)
        drawn.append(name)
        pace, size = between(chance, PACES), between(chance, SIZES)
        swapped, wanted = likely(chance, HALF), likely(chance, bearing.lively)
        if wanted:
            made = varied(motion(movement(name), role.hands), pace, size, swapped=swapped)
            settle(name, time, made, None)
        time = later(time, between(chance, PAUSES) * movements.every)
    return sorted(kept, key=lambda move: move.deed.starts)
