from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

SECONDS = 0.5
SLIDE = 1.0
RISE = 0.06
POP = 0.6


@dataclass(frozen=True)
class State:
    opacity: float
    x: float
    y: float
    scale: float


REST = State(1.0, 0.0, 0.0, 1.0)
HIDDEN = State(0.0, 0.0, 0.0, 1.0)

type Motion = Callable[[float], State]


def ease_out(progress: float) -> float:
    return 1 - (1 - progress) ** 3


def fade_in(progress: float) -> State:
    return State(ease_out(progress), 0.0, 0.0, 1.0)


def rise(progress: float) -> State:
    eased = ease_out(progress)
    return State(eased, 0.0, RISE * (1 - eased), 1.0)


def slide_in_left(progress: float) -> State:
    return State(1.0, -SLIDE * (1 - ease_out(progress)), 0.0, 1.0)


def slide_in_right(progress: float) -> State:
    return State(1.0, SLIDE * (1 - ease_out(progress)), 0.0, 1.0)


def pop_in(progress: float) -> State:
    eased = ease_out(progress)
    return State(eased, 0.0, 0.0, POP + (1 - POP) * eased)


def reverse(enter: Motion) -> Motion:
    return lambda progress: enter(1 - progress)


ENTERS: dict[str, Motion] = {
    "fade-in": fade_in,
    "rise": rise,
    "slide-in-left": slide_in_left,
    "slide-in-right": slide_in_right,
    "pop-in": pop_in,
}
EXITS: dict[str, Motion] = {
    "fade-out": reverse(fade_in),
    "sink": reverse(rise),
    "slide-out-left": reverse(slide_in_left),
    "slide-out-right": reverse(slide_in_right),
    "pop-out": reverse(pop_in),
}
