import math

import numpy as np

from animonio.character.figure.action.play import Posed, Shown, smooth
from animonio.character.figure.action.rig import rotation
from animonio.character.figure.contract import (
    BONES,
    FOUR_LEGGED,
    SKELETONS,
    TWO_LEGGED,
    Skeleton,
    Turn,
)
from animonio.stages.compose.acting.gaze import (
    Gaze,
    Glance,
    Head,
    ahead,
    aimed,
    carried,
    current,
    gaze,
    towards,
)
from tests.unit.character.figure.action.test_rig import CloseTest

PLACES = {
    "hips": (0.0, 1.0, 0.0),
    "spine": (0.0, 1.2, 0.0),
    "chest": (0.0, 1.4, 0.0),
    "neck": (0.0, 1.7, 0.0),
    "head": (0.0, 1.8, 0.1),
}
PERSON, ANIMAL = SKELETONS[TWO_LEGGED], SKELETONS[FOUR_LEGGED]
HEAD = Head(PERSON, (0, 1, 0), np.eye(3))
STILL: Turn = (0, 0, 0, 0)


def shown(heading: float = 0, **turns: Turn) -> Shown:
    posed = Posed((0.1, 0, 0.2), dict.fromkeys(BONES, STILL) | turns)
    return Shown((2, -3), heading, posed)


def beside(yaw: float, pitch: float = 0) -> tuple[float, float, float]:
    """Returns a point in the direction that the head at rest sees at these angles."""
    side, down = math.radians(yaw), math.radians(pitch)
    return (
        2 * math.sin(side) * math.cos(down),
        1 - 2 * math.sin(down),
        2 * math.cos(side) * math.cos(down),
    )


def look(starts: float, yaw: float, pitch: float = 0) -> Glance:
    return Glance(starts, lambda _, __: beside(yaw, pitch))


class HeadTest(CloseTest):
    def test_the_head_is_carried_by_the_place_the_heading_and_the_trunk(self) -> None:
        found = carried(ANIMAL, PLACES, shown(90))
        self.assertIs(found.skeleton, ANIMAL)
        self.assert_close(found.place, (2.3, 1.8, -3.1))
        self.assert_close(found.chest, rotation(0, 90, 0))

    def test_every_bone_of_the_trunk_moves_the_head(self) -> None:
        for bone, place, bent in (
            ("hips", (2.1, 0.9, -2.0), True),
            ("spine", (2.1, 1.1, -2.2), True),
            ("chest", (2.1, 1.3, -2.4), True),
            ("neck", (2.1, 1.6, -2.7), False),
            ("head", (2.1, 1.8, -2.7), False),
        ):
            with self.subTest(bone=bone):
                found = carried(PERSON, PLACES, shown(0, **{bone: (90, 0, 0, 0)}))
                self.assert_close(found.place, place)
                self.assert_close(found.chest, rotation(90 if bent else 0, 0, 0))


class WayTest(CloseTest):
    def test_a_look_ahead_goes_where_the_body_is_about_to_turn(self) -> None:
        aims = [(1, 50), (3, -30)]
        for time, yaw in ((0.9, 0), (1, 0), (1.2, 20), (1.4, 40), (2.9, 40), (3.2, -20), (9, -40)):
            with self.subTest(time=time):
                self.assert_close(ahead(shown(10), aims, time, 0.4), (yaw, 0))
        self.assert_close(ahead(shown(10), [], 5, 0.4), (0, 0))

    def test_a_point_is_seen_from_the_chest(self) -> None:
        own = np.array([5.0, 6.0])
        for target, expected in (
            ((0, 1, 2), (0, 0)),
            ((1, 1, 1), (45, 0)),
            ((-1, 1, 1), (-45, 0)),
            ((0, 2, 1), (0, -45)),
            ((3, 0, 4), (math.degrees(math.atan2(3, 4)), math.degrees(math.atan2(1, 5)))),
        ):
            with self.subTest(target=target):
                self.assert_close(towards(HEAD, target, own), expected)
        aside = Head(PERSON, (0, 1, 0), rotation(0, 90, 0))
        self.assert_close(towards(aside, (2, 1, 0), own), (0, 0))

    def test_a_point_behind_the_character_is_not_looked_at(self) -> None:
        own = np.array([10.0, 6.0])
        for yaw, expected in (
            (110, (110, 0)),
            (-110, (-110, 0)),
            (130, (70, 3)),
            (-130, (-60, 3)),
            (150, (10, 6)),
            (180, (10, 6)),
        ):
            with self.subTest(yaw=yaw):
                self.assert_close(towards(HEAD, beside(yaw), own), expected)


class AimedTest(CloseTest):
    def aimed(
        self,
        head: tuple[float, float],
        eyes: tuple[float, float],
        neck_turn: Turn = STILL,
        head_turn: Turn = STILL,
        skeleton: Skeleton = PERSON,
    ) -> Gaze:
        turns = {"neck": neck_turn, "head": head_turn, "chest": STILL}
        own = np.array([neck_turn[1] + head_turn[1], neck_turn[0] + head_turn[0]])
        return aimed(skeleton, turns, own, np.array(head), np.array(eyes))

    def test_the_neck_and_the_head_share_the_way_and_the_eyes_do_the_rest(self) -> None:
        found = self.aimed((28, 16), (43, 6), (1, 2, 3, 4), (5, 6, 7, 8))
        self.assertEqual(set(found.turns), {"neck", "head"})
        self.assert_close(found.turns["neck"], (5, 10, 3, 4))
        self.assert_close(found.turns["head"], (11, 18, 7, 8))
        self.assertEqual(set(found.eyes), {"look/left", "look/right", "look/down", "look/up"})
        self.assertAlmostEqual(found.eyes["look/left"], 0.5)
        self.assertAlmostEqual(found.eyes["look/up"], 0.5)
        self.assertEqual((found.eyes["look/right"], found.eyes["look/down"]), (0, 0))

    def test_the_eyes_look_to_the_other_sides_and_no_further_than_they_can(self) -> None:
        found = self.aimed((0, 0), (-15, 5)).eyes
        self.assertEqual((found["look/left"], found["look/right"]), (0, 0.5))
        self.assertEqual((found["look/down"], found["look/up"]), (0.25, 0))
        far = self.aimed((0, 0), (-90, 90)).eyes
        self.assertEqual((far["look/right"], far["look/down"]), (1, 1))

    def test_the_head_turns_no_further_than_is_comfortable(self) -> None:
        for sign in (1, -1):
            with self.subTest(sign=sign):
                found = self.aimed((sign * 90, sign * 45), (0, 0)).turns
                self.assert_close(found["neck"], (sign * 12, sign * 24, 0, 0))
                self.assert_close(found["head"], (sign * 18, sign * 36, 0, 0))

    def test_an_animal_turns_its_head_further(self) -> None:
        for sign in (1, -1):
            with self.subTest(sign=sign):
                far = (sign * 170, sign * 80)
                found = self.aimed(far, (0, 0), skeleton=ANIMAL).turns
                self.assert_close(found["neck"], (sign * 22, sign * 36, 0, 0))
                self.assert_close(found["head"], (sign * 33, sign * 50, 0, 0))

    def test_no_bone_passes_its_limits(self) -> None:
        for neck, head, goal, expected in (
            ((0, 30, 0, 0), (0, -30, 0, 0), (60, 0), (35, 6)),
            ((0, -30, 0, 0), (0, 30, 0, 0), (60, 0), (-6, 45)),
            ((0, -30, 0, 0), (0, 30, 0, 0), (-60, 0), (-35, -6)),
            ((0, 30, 0, 0), (0, -30, 0, 0), (-60, 0), (6, -45)),
        ):
            with self.subTest(neck=neck, goal=goal):
                turns = self.aimed(goal, goal, neck, head).turns
                self.assert_close((turns["neck"][1], turns["head"][1]), expected)
        for neck, head, goal, expected in (
            ((20, 0, 0, 0), (-20, 0, 0, 0), (0, 30), (25, -2)),
            ((-20, 0, 0, 0), (20, 0, 0, 0), (0, 30), (-8, 25)),
            ((-15, 0, 0, 0), (15, 0, 0, 0), (0, -30), (-20, -3)),
            ((20, 0, 0, 0), (-20, 0, 0, 0), (0, -30), (8, -25)),
        ):
            with self.subTest(neck=neck, goal=goal):
                turns = self.aimed(goal, goal, neck, head).turns
                self.assert_close((turns["neck"][0], turns["head"][0]), expected)


class CurrentTest(CloseTest):
    def test_only_glances_that_still_move_the_head_count(self) -> None:
        glances = [look(starts, 0) for starts in (0, 1, 1.25, 5)]
        for time, first, last in (
            (-1, 0, 1),
            (0, 0, 1),
            (0.9, 0, 1),
            (1, 0, 2),
            (1.3, 0, 3),
            (1.47, 0, 3),
            (1.49, 1, 3),
            (1.74, 2, 3),
            (5, 2, 4),
            (9, 3, 4),
        ):
            with self.subTest(time=time):
                self.assertEqual(current(glances, time), glances[first:last])
        early = [look(starts, 0) for starts in (0, 0.25, 0.5)]
        self.assertEqual(current(early, 0.6), early)
        self.assertEqual(current(glances[1:], 0.5), [])


class GazeTest(CloseTest):
    def angles(self, found: Gaze) -> tuple[float, float, float, float]:
        """Returns how far the head turns to its left and down, and where the eyes look."""
        yaw, pitch = (sum(turn[axis] for turn in found.turns.values()) for axis in (1, 0))
        eyes = found.eyes
        return (
            yaw,
            pitch,
            30 * (eyes["look/left"] - eyes["look/right"]),
            20 * (eyes["look/down"] - eyes["look/up"]),
        )

    def test_without_a_look_the_head_does_what_the_action_does(self) -> None:
        body = shown(40, neck=(1, 2, 3, 4), head=(5, 6, 7, 8))
        found = gaze(HEAD, body, [], [], 3)
        self.assertEqual(found.turns, {"neck": (1, 2, 3, 4), "head": (5, 6, 7, 8)})
        self.assertEqual(set(found.eyes.values()), {0})

    def test_the_eyes_turn_before_the_head_and_the_head_before_the_body(self) -> None:
        for time, head, eyes in ((1.06, 0, 7.5), (1.12, 15 * smooth(0.1), 15), (1.48, 15, 15)):
            with self.subTest(time=time):
                found = self.angles(gaze(HEAD, shown(), [(1, 15)], [], time))
                self.assert_close(found, (head, 0, eyes - head, 0))

    def test_the_eyes_take_half_of_the_way_to_a_point_but_only_so_far(self) -> None:
        for yaw, pitch, head_yaw, head_pitch in (
            (30, 0, 15, 0),
            (0, -16, 0, -8),
            (70, 0, 50, 0),
            (-70, 0, -50, 0),
            (0, 36, 0, 26),
        ):
            with self.subTest(yaw=yaw, pitch=pitch):
                found = self.angles(gaze(HEAD, shown(), [], [look(0, yaw, pitch)], 0))
                self.assert_close(found, (head_yaw, head_pitch, yaw - head_yaw, pitch - head_pitch))

    def test_a_look_starts_from_where_the_action_holds_the_head(self) -> None:
        body = shown(head=(0, 10, 0, 0))
        self.assert_close(self.angles(gaze(HEAD, body, [], [look(0, 30)], 0)), (20, 0, 10, 0))

    def test_a_later_look_moves_the_eyes_first_and_takes_over_from_the_one_before(self) -> None:
        glances = [look(0, -30), look(2, 30)]
        for time, head, eyes in (
            (1.9, -15, -30),
            (2.06, -15, 0),
            (2.12, -15 + 30 * smooth(0.1), 30),
            (2.28, 0, 30),
            (2.48, 15, 30),
        ):
            with self.subTest(time=time):
                found = self.angles(gaze(HEAD, shown(), [], glances, time))
                self.assert_close(found, (head, 0, min(30, eyes - head), 0))

    def test_a_look_soon_after_the_start_is_not_there_before(self) -> None:
        for time, eyes in ((0.5, 0), (0.62, 30)):
            with self.subTest(time=time):
                head = 15 * smooth(0.1) if time > 0.6 else 0
                found = self.angles(gaze(HEAD, shown(), [], [look(0.5, 30)], time))
                self.assert_close(found, (head, 0, eyes - head, 0))

    def test_a_look_ahead_goes_back_to_where_the_body_turns(self) -> None:
        glances = [look(0, -30), Glance(2, None)]
        found = self.angles(gaze(HEAD, shown(), [(1, 15)], glances, 2.28))
        self.assert_close(found, (0, 0, 15, 0))
        found = self.angles(gaze(HEAD, shown(), [(1, 15)], glances, 9))
        self.assert_close(found, (15, 0, 0, 0))

    def test_a_target_is_asked_for_the_time_and_the_place_of_the_head(self) -> None:
        asked: list[tuple[float, object]] = []

        def target(time: float, own: tuple[float, float, float]) -> tuple[float, float, float]:
            asked.append((time, own))
            return own[0], own[1], own[2] + 1

        gaze(HEAD, shown(), [], [Glance(0, target)], 4)
        self.assertEqual(asked, [(4, (0, 1, 0))])
