import math
import unittest

from animonio.spec.models import TextElement
from animonio.stages.compose.motion import State
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import (
    Spoken,
    Video,
    at,
    breathing,
    clip_frames,
    eyes,
    moment,
    motion,
    mouth_layer,
    mouths,
    placed,
    pose_layer,
    poses,
    resting_mouth,
    steps,
    window,
)
from animonio.stages.timeline.layout import LineTime, SceneTime

VIDEO = Video(10, 64, 48)
HIDDEN = [0.0, 0.0, 0.0, 1.0]
REST = [1.0, 0.0, 0.0, 1.0]
TIMED = SceneTime("intro", 20, 80, (LineTime("a", 24, 44), LineTime("b", 48, 72)))


class WindowTest(unittest.TestCase):
    def test_an_element_is_shown_from_its_first_line_until_its_last_line(self) -> None:
        cases = [
            ({}, (20, 80)),
            ({"from_line": "b"}, (48, 80)),
            ({"until_line": "a"}, (20, 44)),
            ({"from_line": "a", "until_line": "b"}, (24, 72)),
        ]
        for fields, expected in cases:
            with self.subTest(fields=fields):
                element = TextElement.model_validate({"type": "text", "text": "Hi", **fields})
                self.assertEqual(window(element, TIMED), expected)


class MomentTest(unittest.TestCase):
    def test_a_moment_counts_from_the_start_of_the_scene_or_of_a_line(self) -> None:
        for line, after, expected in ((None, 0, 2), (None, 0.5, 2.5), ("a", 0, 2.4), ("b", 1, 5.8)):
            with self.subTest(line=line, after=after):
                self.assertAlmostEqual(moment(TIMED, line, after, 10), expected)


class StepsTest(unittest.TestCase):
    def test_keys_are_sorted_by_frame(self) -> None:
        self.assertEqual(steps([(5, "b"), (0, "a")]), [(0, "a"), (5, "b")])

    def test_the_last_key_of_a_frame_wins(self) -> None:
        self.assertEqual(steps([(0, "a"), (3, "b"), (3, "c")]), [(0, "a"), (3, "c")])

    def test_a_key_that_repeats_the_value_before_it_is_dropped(self) -> None:
        self.assertEqual(steps([(0, "a"), (3, "a"), (5, "b"), (7, "b")]), [(0, "a"), (5, "b")])


class AtTest(unittest.TestCase):
    def test_a_value_holds_from_its_frame_until_the_next(self) -> None:
        keys = [(0, "a"), (3, "b"), (5, "c")]
        self.assertEqual([at(keys, frame) for frame in (0, 2, 3, 4, 5, 9)], list("aabbcc"))


class ClipFramesTest(unittest.TestCase):
    def test_a_clip_plays_from_its_first_picture_and_is_cut_at_the_end(self) -> None:
        for loops in (False, True):
            with self.subTest(loops=loops):
                self.assertEqual(clip_frames(20, 23, 9, loops=loops), [(20, 1), (21, 2), (22, 3)])

    def test_a_short_clip_holds_its_last_picture(self) -> None:
        self.assertEqual(clip_frames(20, 26, 3, loops=False), [(20, 1), (21, 2), (22, 3)])

    def test_a_short_clip_loops(self) -> None:
        self.assertEqual(
            clip_frames(20, 27, 3, loops=True),
            [(20, 1), (21, 2), (22, 3), (23, 1), (24, 2), (25, 3), (26, 1)],
        )

    def test_a_single_picture_stays_either_way(self) -> None:
        self.assertEqual(clip_frames(5, 9, 1, loops=True), [(5, 1)])
        self.assertEqual(clip_frames(5, 9, 1, loops=False), [(5, 1)])


class PlacedTest(unittest.TestCase):
    def test_offsets_become_pixels_and_values_are_rounded(self) -> None:
        self.assertEqual(
            placed(State(0.123456, 0.5, 0.123456, 1.000049), VIDEO), [0.1235, 32.0, 5.93, 1.0]
        )

    def test_negative_zero_offsets_become_zero(self) -> None:
        values = placed(State(1.0, -0.0, -0.00001, 1.0), VIDEO)
        self.assertEqual([math.copysign(1, value) for value in values[1:3]], [1.0, 1.0])


class MotionTest(unittest.TestCase):
    def test_an_element_without_animations_cuts_in_and_out(self) -> None:
        self.assertEqual(motion(4, 24, None, None, VIDEO), [(0, HIDDEN), (4, REST), (24, HIDDEN)])

    def test_enter_and_exit_animations_last_half_a_second_each(self) -> None:
        self.assertEqual(
            motion(4, 24, "fade-in", "fade-out", VIDEO),
            [
                (0, HIDDEN),
                (4, [0.488, 0.0, 0.0, 1.0]),
                (5, [0.784, 0.0, 0.0, 1.0]),
                (6, [0.936, 0.0, 0.0, 1.0]),
                (7, [0.992, 0.0, 0.0, 1.0]),
                (8, REST),
                (20, [0.992, 0.0, 0.0, 1.0]),
                (21, [0.936, 0.0, 0.0, 1.0]),
                (22, [0.784, 0.0, 0.0, 1.0]),
                (23, [0.488, 0.0, 0.0, 1.0]),
                (24, HIDDEN),
            ],
        )

    def test_offsets_are_in_pixels_of_the_video(self) -> None:
        self.assertEqual(
            motion(0, 20, "slide-in-right", None, VIDEO)[0], (0, [1.0, 32.77, 0.0, 1.0])
        )
        self.assertEqual(motion(0, 20, "rise", None, VIDEO)[0], (0, [0.488, 0.0, 1.47, 1.0]))

    def test_animations_share_a_short_window_and_start_at_its_first_frame(self) -> None:
        self.assertEqual(motion(0, 3, "fade-in", "fade-out", VIDEO), [(0, REST), (3, HIDDEN)])
        self.assertEqual(
            motion(10, 14, "fade-in", "fade-out", VIDEO),
            [
                (0, HIDDEN),
                (10, [0.875, 0.0, 0.0, 1.0]),
                (11, REST),
                (13, [0.875, 0.0, 0.0, 1.0]),
                (14, HIDDEN),
            ],
        )

    def test_the_animation_length_follows_the_frame_rate(self) -> None:
        keys = motion(0, 100, "fade-in", None, Video(30, 64, 48))
        self.assertEqual([frame for frame, _ in keys], [*range(15), 100])


class PoseTest(unittest.TestCase):
    def test_no_pose_is_the_body_layer(self) -> None:
        self.assertEqual((pose_layer(None), pose_layer("wave")), ("body", "poses/wave"))

    def test_the_first_pose_holds_until_a_switch(self) -> None:
        self.assertEqual(
            poses("wave", [(28, None), (40, "point")]),
            [(0, "poses/wave"), (28, "body"), (40, "poses/point")],
        )


class EyesTest(unittest.TestCase):
    def test_eyes_close_for_every_blink(self) -> None:
        self.assertEqual(
            eyes(Schedule(((5, 7), (20, 21)), 4.0, 0.0)),
            [
                (0, "eyes-open"),
                (5, "eyes-closed"),
                (7, "eyes-open"),
                (20, "eyes-closed"),
                (21, "eyes-open"),
            ],
        )


class MouthTest(unittest.TestCase):
    def test_x_is_the_resting_mouth_when_the_character_has_it_and_a_otherwise(self) -> None:
        self.assertEqual(resting_mouth(["mouth/a", "mouth/x"]), "mouth/x")
        self.assertEqual(resting_mouth(["mouth/a", "mouth/b"]), "mouth/a")

    def test_a_shape_names_its_mouth_layer(self) -> None:
        self.assertEqual(mouth_layer("G"), "mouth/g")

    def test_each_line_shows_its_cues_from_its_start_and_rests_at_its_end(self) -> None:
        lines = [
            Spoken(4, 24, ((0.0, "X"), (0.5, "B"), (1.2, "G"))),
            Spoken(30, 36, ((0.0, "C"),)),
        ]
        self.assertEqual(
            mouths(lines, "mouth/x", 10),
            [
                (0, "mouth/x"),
                (9, "mouth/b"),
                (16, "mouth/g"),
                (24, "mouth/x"),
                (30, "mouth/c"),
                (36, "mouth/x"),
            ],
        )


class BreathingTest(unittest.TestCase):
    def test_every_frame_of_the_window_breathes(self) -> None:
        self.assertEqual(
            breathing(Schedule((), 4.0, 0.0), 10, 13, 10),
            [(0, 1.0), (10, 1.008), (11, 1.0079), (12, 1.0076)],
        )

    def test_a_window_from_the_first_frame_breathes_from_it(self) -> None:
        self.assertEqual(breathing(Schedule((), 4.0, math.pi / 2), 0, 1, 10), [(0, 1.008)])
