import dataclasses
import unittest

from hypothesis import given
from hypothesis import strategies as st

from animonio.stages.compose.motion import (
    ENTERS,
    EXITS,
    HIDDEN,
    REST,
    State,
    ease_out,
    fade_in,
    pop_in,
    reverse,
    rise,
    slide_in_left,
    slide_in_right,
)

PROGRESS = st.floats(min_value=0, max_value=1)
PAIRS = {
    "fade-out": "fade-in",
    "sink": "rise",
    "slide-out-left": "slide-in-left",
    "slide-out-right": "slide-in-right",
    "pop-out": "pop-in",
}


def approx(state: State) -> tuple[float, ...]:
    return tuple(round(value, 9) for value in dataclasses.astuple(state))


def linear(progress: float) -> State:
    return State(progress, 0.0, 0.0, 1.0)


class StateTest(unittest.TestCase):
    def test_rest_is_opaque_in_place_and_hidden_is_transparent_in_place(self) -> None:
        self.assertEqual(REST, State(1.0, 0.0, 0.0, 1.0))
        self.assertEqual(HIDDEN, State(0.0, 0.0, 0.0, 1.0))


class EaseOutTest(unittest.TestCase):
    def test_eases_from_0_to_1_and_slows_down_towards_the_end(self) -> None:
        self.assertEqual([ease_out(0), ease_out(0.5), ease_out(1)], [0, 0.875, 1])


class EnterTest(unittest.TestCase):
    def test_the_library_names_every_enter_animation(self) -> None:
        self.assertEqual(
            ENTERS,
            {
                "fade-in": fade_in,
                "rise": rise,
                "slide-in-left": slide_in_left,
                "slide-in-right": slide_in_right,
                "pop-in": pop_in,
            },
        )

    def test_every_enter_animation_starts_away_from_rest(self) -> None:
        self.assertEqual(
            [approx(enter(0)) for enter in ENTERS.values()],
            [(0, 0, 0, 1), (0, 0, 0.06, 1), (1, -1, 0, 1), (1, 1, 0, 1), (0, 0, 0, 0.6)],
        )

    def test_every_enter_animation_eases_halfway_in(self) -> None:
        self.assertEqual(
            [approx(enter(0.5)) for enter in ENTERS.values()],
            [
                (0.875, 0, 0, 1),
                (0.875, 0, 0.0075, 1),
                (1, -0.125, 0, 1),
                (1, 0.125, 0, 1),
                (0.875, 0, 0, 0.95),
            ],
        )

    def test_every_enter_animation_ends_at_rest(self) -> None:
        self.assertEqual([enter(1) for enter in ENTERS.values()], [REST] * len(ENTERS))


class ExitTest(unittest.TestCase):
    def test_every_exit_animation_plays_its_enter_animation_backwards(self) -> None:
        self.assertEqual(list(EXITS), list(PAIRS))
        for leave, enter in PAIRS.items():
            for progress in (0, 0.25, 1):
                with self.subTest(leave=leave, progress=progress):
                    self.assertEqual(EXITS[leave](progress), ENTERS[enter](1 - progress))

    def test_reverse_runs_progress_from_1_to_0(self) -> None:
        self.assertEqual(reverse(linear)(0.25), linear(0.75))


class PurityTest(unittest.TestCase):
    @given(PROGRESS)
    def test_every_animation_is_a_pure_function_of_its_progress(self, progress: float) -> None:
        for motion in (*ENTERS.values(), *EXITS.values()):
            state = motion(progress)
            self.assertEqual(motion(progress), state)
            self.assertTrue(0 <= state.opacity <= 1)
            self.assertTrue(0 < state.scale <= 1)
