import math
import random
import unittest

from hypothesis import given
from hypothesis import strategies as st

from animonio.stages.compose.schedule import Schedule, between, breath, gap, schedule

PERIOD = 3.2114979305515927
PHASE = 2.978903783245754


class Half(random.Random):
    def random(self) -> float:
        return 0.5


class BetweenTest(unittest.TestCase):
    def test_scales_the_next_random_number_into_the_bounds(self) -> None:
        self.assertEqual(between(Half(), (2.0, 5.0)), 3.5)


class GapTest(unittest.TestCase):
    def test_a_gap_between_blinks_is_2_to_5_seconds_in_whole_frames(self) -> None:
        self.assertEqual(gap(Half(), 10), 35)


class ScheduleTest(unittest.TestCase):
    def test_the_seed_and_the_key_fix_the_blinks_and_the_breathing(self) -> None:
        self.assertEqual(
            schedule(3, "element-intro-0", 0, 60, 10), Schedule(((36, 38),), PERIOD, PHASE)
        )

    def test_another_seed_or_key_gives_another_schedule(self) -> None:
        self.assertEqual(
            schedule(4, "element-intro-0", 0, 60, 10),
            Schedule(((33, 35),), 3.5920201731281676, 1.4068961537375928),
        )
        self.assertNotEqual(
            schedule(3, "element-intro-1", 0, 60, 10), schedule(3, "element-intro-0", 0, 60, 10)
        )

    def test_blinks_follow_each_other_until_the_window_ends(self) -> None:
        self.assertEqual(schedule(7, "key", 0, 300, 30).blinks, ((129, 133), (264, 268)))

    def test_blinks_start_after_the_window_starts(self) -> None:
        self.assertEqual(schedule(3, "element-intro-0", 100, 160, 10).blinks, ((136, 138),))

    def test_a_blink_is_cut_at_the_end_of_the_window(self) -> None:
        self.assertEqual(schedule(3, "element-intro-0", 0, 37, 10).blinks, ((36, 37),))

    def test_a_blink_due_at_the_end_of_the_window_is_dropped(self) -> None:
        self.assertEqual(schedule(3, "element-intro-0", 0, 36, 10).blinks, ())

    def test_a_blink_lasts_at_least_one_frame(self) -> None:
        blinks = schedule(3, "element-intro-0", 0, 12, 1).blinks
        self.assertEqual(blinks, ((4, 5), (9, 10)))

    @given(st.integers(min_value=0), st.integers(min_value=1, max_value=120))
    def test_gaps_and_breathing_stay_within_their_bounds(self, seed: int, fps: int) -> None:
        timing = schedule(seed, "key", 0, 60 * fps, fps)
        self.assertTrue(3.2 <= timing.period <= 4.2)
        self.assertTrue(0 <= timing.phase <= math.tau)
        opened = [0, *(end for _, end in timing.blinks)]
        for (closed, _), previous in zip(timing.blinks, opened, strict=False):
            self.assertTrue(round(2 * fps) <= closed - previous <= round(5 * fps))


class BreathTest(unittest.TestCase):
    def test_breathing_swings_the_body_by_0_8_percent_once_a_period(self) -> None:
        timing = Schedule((), 4.0, 0.0)
        self.assertEqual(
            [round(breath(timing, frame, 10), 9) for frame in (0, 10, 20, 30)],
            [1.0, 1.008, 1.0, 0.992],
        )

    def test_the_phase_shifts_the_swing(self) -> None:
        self.assertEqual(round(breath(Schedule((), 4.0, math.pi / 2), 0, 10), 9), 1.008)
