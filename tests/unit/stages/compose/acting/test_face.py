import unittest
from collections.abc import Mapping

from animonio.character.figure.definition import Expression
from animonio.stages.compose.acting.face import Mood, acted, blended, face, faces, softened
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import Spoken

HAPPY = Expression(brows="happy", eyes="half", mouth="happy")
SLEEPY = Expression(eyes="half")
STILL = Schedule((), 4.0, 0.0)


class FaceTest(unittest.TestCase):
    def assert_weights(self, found: Mapping[str, float], expected: Mapping[str, float]) -> None:
        self.assertEqual(set(found), set(expected))
        for name, weight in expected.items():
            self.assertAlmostEqual(found[name], weight, msg=name)

    def test_an_action_takes_the_place_of_the_others_on_its_part_of_the_face(self) -> None:
        own = {"eyes/half": 0.5, "eyes/wide": 0.25, "brows/sad": 0.4}
        for shown, expected in (
            ({}, own),
            (
                {"eyes/closed": 0.5},
                {"eyes/half": 0.25, "eyes/wide": 0.125, "brows/sad": 0.4, "eyes/closed": 0.5},
            ),
            (
                {"eyes/closed": 0.75, "eyes/half": 0.5},
                {"eyes/half": 0.5, "eyes/wide": 0, "brows/sad": 0.4, "eyes/closed": 0.75},
            ),
            (
                {"eyes/half": 0.5, "mouth/pant": 1},
                {"eyes/half": 0.75, "eyes/wide": 0.125, "brows/sad": 0.4, "mouth/pant": 1},
            ),
        ):
            with self.subTest(shown=shown):
                self.assert_weights(acted(own, shown), expected)

    def test_an_expression_from_the_start_is_there_at_once(self) -> None:
        self.assertEqual(blended([], {}, 3), {})
        self.assert_weights(
            blended([Mood(0, HAPPY)], {}, 0), {"brows/happy": 1, "eyes/half": 1, "mouth/happy": 1}
        )

    def test_a_later_expression_takes_over_and_what_both_share_stays(self) -> None:
        moods = [Mood(0, HAPPY), Mood(1, SLEEPY)]
        for time, left in ((1, 1), (1.15, 0.5), (1.3, 0)):
            with self.subTest(time=time):
                self.assert_weights(
                    blended(moods, {}, time),
                    {"brows/happy": left, "eyes/half": 1, "mouth/happy": left},
                )
        self.assert_weights(
            blended([Mood(0, SLEEPY), Mood(1, HAPPY)], {}, 1.15),
            {"brows/happy": 0.5, "eyes/half": 1, "mouth/happy": 0.5},
        )

    def test_neutral_takes_an_expression_off(self) -> None:
        moods = [Mood(0, SLEEPY), Mood(2, None)]
        self.assert_weights(blended(moods, {}, 2.15), {"eyes/half": 0.5})
        self.assert_weights(blended(moods, {}, 3), {"eyes/half": 0})

    def test_a_feeling_shows_until_an_expression_takes_its_place(self) -> None:
        own = {"eyes/half": 0.6, "brows/sad": 0.4}
        self.assert_weights(blended([], own, 3), own)
        moods = [Mood(1, HAPPY), Mood(3, None)]
        for time, part in ((0.5, 0), (1.15, 0.5), (2, 1), (3.15, 0.5), (4, 0)):
            with self.subTest(time=time):
                self.assert_weights(
                    blended(moods, own, time),
                    {
                        "eyes/half": 0.6 + 0.4 * part,
                        "brows/sad": 0.4 * (1 - part),
                        "brows/happy": part,
                        "mouth/happy": part,
                    },
                )

    def test_a_change_is_spread_over_the_frames_around_it(self) -> None:
        track = [(0, "a"), (10, "b")]
        for frame, expected in (
            (8, {"a": 1}),
            (9, {"a": 0.75, "b": 0.25}),
            (10, {"a": 0.25, "b": 0.75}),
            (11, {"b": 1}),
            (0, {"a": 1}),
        ):
            with self.subTest(frame=frame):
                self.assert_weights(softened(track, frame, 1), expected)
        self.assert_weights(softened(track, 9, 2), {"a": 6 / 9, "b": 3 / 9})
        self.assertEqual(softened(track, 9, 0), {"a": 1})
        self.assert_weights(softened([(0, "a"), (1, "b")], 0, 1), {"a": 0.75, "b": 0.25})

    def test_a_spoken_mouth_keeps_a_part_of_the_mood(self) -> None:
        moods = {"mouth/happy": 1.0, "brows/happy": 0.5}
        for name, lips, expected in (
            ("silent", {"mouth/x": 1.0}, {"mouth/happy": 1}),
            ("closed", {"mouth/a": 1.0}, {"mouth/happy": 0.75, "mouth/a": 1}),
            ("open", {"mouth/d": 1.0}, {"mouth/happy": 0.4, "mouth/d": 1}),
            (
                "between",
                {"mouth/x": 0.5, "mouth/d": 0.5},
                {"mouth/happy": 0.7, "mouth/d": 0.5},
            ),
        ):
            with self.subTest(name):
                self.assert_weights(
                    face(moods, lips, 0), {"brows/happy": 0.5, "eyes/closed": 0} | expected
                )

    def test_a_mood_with_the_shape_of_a_sound_never_opens_the_mouth_too_far(self) -> None:
        for lips, expected in (
            ({"mouth/d": 1.0}, 1),
            ({"mouth/d": 0.5, "mouth/x": 0.5}, 0.85),
            ({"mouth/x": 1.0}, 0.5),
        ):
            with self.subTest(lips=lips):
                self.assert_weights(
                    face({"mouth/d": 0.5}, lips, 0), {"mouth/d": expected, "eyes/closed": 0}
                )

    def test_a_blink_closes_eyes_that_an_expression_holds_otherwise(self) -> None:
        silent = {"mouth/x": 1.0}
        self.assert_weights(
            face({"eyes/wide": 0.8, "brows/sad": 1}, silent, 0.25),
            {"eyes/wide": 0.6, "eyes/closed": 0.25, "brows/sad": 1},
        )
        self.assert_weights(face({"eyes/closed": 1}, silent, 0.25), {"eyes/closed": 1})

    def test_a_character_speaks_and_blinks_in_every_expression(self) -> None:
        lines = [Spoken(20, 30, ((0.0, "X"), (0.2, "D")))]
        shapes = dict.fromkeys(HAPPY.shapes, 1.0)
        found = faces([shapes] * 25, lines, Schedule(((12, 14),), 4.0, 0.0), 10, 25)
        self.assertEqual(len(found), 25)
        closed = [weights["eyes/closed"] for weights in found]
        self.assertEqual(closed[:6], [0, 0.25, 0.75, 0.75, 0.25, 0])
        self.assertEqual(set(closed[6:]), {0})
        spoken = [weights.get("mouth/d", 0) for weights in found]
        self.assertEqual(spoken[13:22], [0, 0.25, 0.75, 1, 1, 0.75 + 0.25, 0.75, 0.25, 0])
        self.assertAlmostEqual(found[17]["mouth/happy"], 0.4)
        self.assertAlmostEqual(found[0]["mouth/happy"], 1)

    def test_every_frame_shows_its_own_feeling(self) -> None:
        moods = [{"eyes/half": number / 4} for number in range(3)]
        found = faces(moods, [], STILL, 50, 20)
        self.assertEqual([weights["eyes/half"] for weights in found], [0, 0.25, 0.5])

    def test_a_change_takes_as_long_at_every_frame_rate(self) -> None:
        lines = [Spoken(0, 100, ((0.5, "D"),))]
        for fps, before in ((10, 0), (50, 2)):
            with self.subTest(fps=fps):
                found = faces([{}] * 100, lines, STILL, 0, fps)
                begins = next(index for index, weights in enumerate(found) if "mouth/d" in weights)
                self.assertEqual(begins, fps // 2 - before)
