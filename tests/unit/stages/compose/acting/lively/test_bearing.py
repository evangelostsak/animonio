import math
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import numpy as np

from animonio.character.figure.action.play import Cue, smooth
from animonio.character.figure.contract import FOUR_LEGGED, TAIL
from animonio.stages.compose.acting.lively.bearing import Bearing
from tests.unit.character.figure.action.test_motion import played
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.test_files import made

PHASES = [0.1 * number for number in range(1, 10)]
MINUTES = 300


def bearing(*changes: tuple[float, dict[str, Any]], lively: float = 1) -> Bearing:
    listed = [(starts, made(**fields)) for starts, fields in changes]
    return Bearing([(-math.inf, made()), *listed], lively, PHASES)


def bowed(degrees: float) -> dict[str, Any]:
    return {"stand": {"turns": {"head": {"x": degrees}}}}


class BearingTest(CloseTest):
    def test_the_last_situation_that_has_begun_holds(self) -> None:
        found = bearing((2, bowed(10)), (4, bowed(20)))
        for time, degrees in ((-5, None), (1.9, None), (2, 10), (3.9, 10), (4, 20), (9, 20)):
            with self.subTest(time=time):
                stand = found.at(time).stand
                self.assertEqual(stand.turns["head"].x if stand.turns else None, degrees)

    def test_a_situation_takes_over_within_a_second_and_a_half(self) -> None:
        found = bearing((2, bowed(10)))
        for time, degrees in ((2, 0), (2.75, 5), (3.5, 10), (9, 10)):
            with self.subTest(time=time):
                self.assertAlmostEqual(found(time, walks=False).turns["head"][0], degrees)

    def test_a_third_situation_takes_its_part_from_both_before(self) -> None:
        found = bearing((2, bowed(8)), (2.75, bowed(20)))
        self.assert_close([part for part, _ in found.parts(3.5)], (0.5, 0.5))
        parts = [part for part, _ in found.parts(3)]
        second, third = smooth(1 / 1.5), smooth(0.25 / 1.5)
        self.assert_close(parts, ((1 - second) * (1 - third), second * (1 - third), third))

    def test_a_situation_from_the_start_is_there_at_once(self) -> None:
        for starts in (0, -3):
            with self.subTest(starts=starts):
                found = bearing((starts, bowed(10)))
                self.assertEqual([part for part, _ in found.parts(0)], [1])
                self.assertEqual(found(0, walks=False).turns["head"][0], 10)
        soon = bearing((0.75, bowed(10)))
        self.assertAlmostEqual(soon(1.5, walks=False).turns["head"][0], 5)
        self.assertEqual(soon(0.75, walks=False).turns["head"][0], 0)

    def test_a_character_stands_and_walks_in_its_own_way_each(self) -> None:
        ways = {
            "stand": {
                "hips": {"up": -0.5, "ahead": 0.25},
                "turns": {"head": {"x": 10, "twist": 1}, "neck": {"z": 2}},
            },
            "walk": {"hips": {"left": 1}, "turns": {"spine": {"x": 20, "y": 3}}},
        }
        found = bearing((0, ways))
        standing, walking = found(5, walks=False), found(5, walks=True)
        self.assert_close(standing.hips, (0, -0.5, 0.25))
        self.assertEqual(standing.turns["head"], (10, 0, 0, 1))
        self.assertEqual(standing.turns["neck"], (0, 0, 2, 0))
        self.assertEqual(standing.turns["spine"], (0, 0, 0, 0))
        self.assert_close(walking.hips, (1, 0, 0))
        self.assertEqual(walking.turns["spine"], (20, 3, 0, 0))
        self.assertEqual(walking.turns["head"], (0, 0, 0, 0))
        halfway = bearing((2, ways))(2.75, walks=False)
        self.assert_close(halfway.hips, (0, -0.25, 0.125))
        self.assert_close(halfway.turns["neck"], (0, 0, 1, 0))

    def waves(self, time: float) -> list[float]:
        return [
            sum(
                math.sin(math.tau * time / period + PHASES[3 * number + place])
                for place, period in enumerate((2.3, 3.7, 6.1))
            )
            / 3
            for number in range(3)
        ]

    def test_an_unsteady_character_sways_in_three_ways(self) -> None:
        for lively, starts, part in ((1, 0, 1), (0.5, 0, 0.5), (0, 0, 0), (1, 4.25, 0.5)):
            with self.subTest(lively=lively, starts=starts):
                found = bearing((starts, {"sway": 4}), lively=lively)(5, walks=False)
                side, front, around = (4 * part * wave for wave in self.waves(5))
                self.assert_close(found.hips, (0.012 * side, 0, 0.008 * front))
                self.assert_close(found.turns["spine"], (front / 2, 0, -side / 2, 0))
                self.assert_close(found.turns["head"], (0, around / 2, side / 2, 0))

    def test_swaying_and_trembling_change_over_from_one_situation_to_the_next(self) -> None:
        time = 5 + 1 / 28
        ways = {"sway": 4, "tremble": 2}, {"sway": 2, "tremble": 1}
        found = bearing((0, ways[0]), (time - 0.75, ways[1]))(time, walks=False)
        side, _, around = self.waves(time)
        self.assertAlmostEqual(found.hips[0], 3 * 0.012 * side)
        self.assertAlmostEqual(found.turns["leftUpperArm"][0], 1.5 * (1 + around) / 2)

    def test_a_trembling_character_shakes_its_arms_and_never_further_than_said(self) -> None:
        time = 5 + 1 / 28
        for lively, starts, part in ((1, 0, 1), (0.5, 0, 0.5), (0, 0, 0), (1, time - 0.75, 0.5)):
            with self.subTest(lively=lively, starts=starts):
                found = bearing((starts, {"tremble": 2}), lively=lively)(time, walks=False)
                shake = 2 * part * (1 + self.waves(time)[2]) / 2
                self.assert_close(found.turns["leftUpperArm"], (shake, 0, 0, 0))
                self.assert_close(found.turns["rightUpperArm"], (-shake, 0, 0, 0))
                self.assert_close(found.turns["leftLowerArm"], (-shake, 0, 0, 0))
                self.assert_close(found.turns["rightLowerArm"], (shake, 0, 0, 0))
                self.assert_close(found.turns["chest"], (0, 0.3 * shake, 0, 0))
        shaking = bearing((0, {"tremble": 2}))
        turns = [shaking(frame / 25, walks=False).turns["leftUpperArm"][0] for frame in range(1000)]
        self.assertLessEqual(max(map(abs, turns)), 2)
        self.assertGreater(max(map(abs, turns)), 1.5)

    def test_the_swaying_does_not_repeat_within_five_minutes(self) -> None:
        found = bearing()
        path = [found.wave(step / 2, 0) for step in range(4 * MINUTES)]
        for later in range(2, 2 * MINUTES):
            most = max(abs(path[step + later] - path[step]) for step in range(60))
            self.assertGreater(most, 0.1, later / 2)
        self.assertLessEqual(max(map(abs, path)), 1)

    def test_a_person_has_no_tail_to_wag(self) -> None:
        turns = bearing((0, {"wag": 20}))(5, walks=False).turns
        self.assertEqual(set(turns) & {*TAIL, "leftEar", "rightEar"}, set())

    def animal(
        self, *changes: tuple[float, dict[str, Any]], lively: float = 1, over: Sequence[Cue] = ()
    ) -> Bearing:
        return replace(bearing(*changes, lively=lively), kind=FOUR_LEGGED, over=over)

    def test_a_trembling_animal_shakes_its_trunk(self) -> None:
        time = 5 + 1 / 28
        found = self.animal((0, {"tremble": 2}))(time, walks=False).turns
        shake = 1 + self.waves(time)[2]
        self.assert_close(found["spine"], (0, 0, 0.5 * shake, 0))
        self.assert_close(found["chest"], (0, 0.3 * shake, -0.5 * shake, 0))
        self.assert_close(found["head"], (0, 0.5 * shake, 0, 0))
        self.assert_close(found["tail1"], (0.8 * shake, 0, 0, 0))
        self.assertNotIn("leftUpperArm", found)

    def test_the_end_of_a_wagging_tail_comes_after_its_root(self) -> None:
        for lively, starts, part in ((1, 0, 1), (0.5, 0, 0.5), (0, 0, 0), (1, 4.25, 0.5)):
            with self.subTest(lively=lively, starts=starts):
                found = self.animal((starts, {"wag": 20}), lively=lively)(5, walks=False).turns
                far = 20 * part * (0.4 + 0.6 * (1 + self.waves(5)[2]) / 2)
                beat = math.tau * 2.1 * 5 + PHASES[0]
                for place, bone in enumerate(TAIL):
                    swing = far * 0.7**place * math.sin(beat - 0.7 * place)
                    self.assert_close(found[bone], (0, swing, 0, 0))

    def test_the_wagging_changes_over_from_one_situation_to_the_next(self) -> None:
        both = self.animal((0, {"wag": 20}), (4.25, {"wag": 10}))(5, walks=False).turns
        whole = self.animal((0, {"wag": 20}))(5, walks=False).turns
        self.assertAlmostEqual(both["tail2"][1], 0.75 * whole["tail2"][1])

    def test_the_ears_move_on_their_own_by_a_few_degrees(self) -> None:
        for lively in (1, 0.5):
            with self.subTest(lively=lively):
                found = self.animal(lively=lively)(5, walks=False).turns
                left, right, _ = self.waves(1.4 * 5)
                self.assert_close(found["leftEar"], (5 * lively * left, 0, 0, 0))
                self.assert_close(found["rightEar"], (5 * lively * right, 0, 0, 0))

    def test_an_action_on_top_takes_over_the_tail_and_gives_it_back(self) -> None:
        up = {"at": 0, "turns": {"tail1": {"x": -40}, "leftEar": {"y": 10}}}
        raised = played(skeleton="four-legged", over=True, seconds=2, poses=[up])
        kept = replace(raised, stays=True)
        for over, starts, time, part in (
            (raised, 3, 2.9, 0),
            (raised, 3, 3.25, 0.5),
            (raised, 3, 4, 1),
            (raised, 3, 4.75, 0.5),
            (raised, 3, 5, 0),
            (raised, 3, 9, 0),
            (raised, 0, 0, 1),
            (raised, 0.75, 1, 0.5),
            (raised, -1, 0.75, 0.5),
            (kept, 3, 3.25, 0.5),
            (kept, 3, 9, 1),
        ):
            with self.subTest(stays=over.stays, starts=starts, time=time):
                still = self.animal((0, {"wag": 20}))(time, walks=False).turns
                cues = [Cue(starts, over, 0, 0.5)]
                found = self.animal((0, {"wag": 20}), over=cues)(time, walks=False).turns
                for bone, turn in (("tail1", (-40, 0, 0, 0)), ("leftEar", (0, 10, 0, 0))):
                    expected = np.array(still[bone]) + part * np.subtract(turn, still[bone])
                    self.assert_close(found[bone], expected)
                self.assertEqual(found["tail2"], still["tail2"])

    def test_a_later_action_on_top_takes_over_from_the_one_before(self) -> None:
        cues = [
            Cue(
                starts,
                played(
                    skeleton="four-legged",
                    over=True,
                    loop=True,
                    poses=[{"at": 0, "turns": {"tail1": {"x": turn}}}],
                ),
                0,
                1,
            )
            for starts, turn in ((0, -40), (3, 20))
        ]
        found = self.animal(over=cues)
        for time, turn in ((2, -40), (3.5, -10), (4, 20)):
            with self.subTest(time=time):
                self.assertAlmostEqual(found(time, walks=False).turns["tail1"][0], turn)

    def test_the_face_shows_as_much_of_a_feeling_as_of_its_situation(self) -> None:
        found = bearing(
            (2, {"face": {"brows/sad": 0.5}}),
            (9, {"face": {"brows/sad": 1, "eyes/half": 0.5}}),
            lively=0,
        )
        for time, expected in (
            (2, {}),
            (2.75, {"brows/sad": 0.25}),
            (5, {"brows/sad": 0.5}),
            (9.75, {"brows/sad": 0.75, "eyes/half": 0.25}),
            (20, {"brows/sad": 1, "eyes/half": 0.5}),
        ):
            with self.subTest(time=time):
                self.assertEqual(found.face(time), expected)
