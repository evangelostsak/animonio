import math
import random
import unittest

import numpy as np

from animonio.character.figure.action.files import load_action
from animonio.character.figure.action.motion import Motion, Touch, motion
from animonio.character.figure.action.play import (
    Cue,
    Player,
    Stance,
    current,
    lifted,
    mixed,
    perform,
    posed,
    smooth,
)
from animonio.character.figure.action.rig import Foot, rotation
from animonio.character.figure.contract import BONES, Turn
from tests.unit.character.figure.action.bodies import HANDS, STILL, Array, build
from tests.unit.character.figure.action.test_motion import contact, played
from tests.unit.character.figure.action.test_rig import CloseTest

MADE = build()
RIG = MADE.rig
LENGTH = RIG.leg_length
REST = RIG.hips + RIG.legs["left"].ankle


def lengths(left: float, up: float, ahead: float) -> Array:
    return LENGTH * np.array([left, up, ahead])


class TimeTest(unittest.TestCase):
    def test_a_change_starts_and_ends_gently(self) -> None:
        self.assertEqual(
            [smooth(part) for part in (-1, 0, 0.25, 0.5, 0.75, 1, 2)],
            [0, 0, 0.15625, 0.5, 0.84375, 1, 1],
        )

    def test_a_foot_is_lifted_until_it_is_flat_and_after_it_rises(self) -> None:
        touch = Touch(1, 2, 3, 5, 0, 0)
        self.assertEqual(
            [lifted(touch, time) for time in (1, 1.25, 1.5, 2, 2.5, 3, 3.5, 4, 5)],
            [1, 0.84375, 0.5, 0, 0, 0, 0.15625, 0.5, 1],
        )
        self.assertEqual(lifted(Touch(1, 1, 5, 5, 0, 0), 1), 0)
        self.assertEqual(lifted(Touch(1, 1, 5, 5, 0, 0), 5), 0)

    def test_the_current_touch_includes_its_first_and_last_moment(self) -> None:
        first, second = Touch(1, 1, 2, 2, 0, 0), Touch(3, 3, 4, 4, 0, 0)
        for time, expected in ((0.9, None), (1, first), (2, first), (2.5, None), (4, second)):
            with self.subTest(time=time):
                self.assertEqual(current((first, second), time), expected)


class PlayerTest(CloseTest):
    def test_the_hips_move_by_leg_lengths(self) -> None:
        player = Player(RIG, played(poses=[{"at": 0, "hips": {"left": 1, "up": 2, "ahead": -1}}]))
        self.assert_close(player.hips(0, {}), RIG.hips + lengths(1, 2, -1))

    def test_a_seat_comes_down_to_the_ground_and_rests_on_it(self) -> None:
        player = Player(
            RIG,
            played(
                contacts=[contact("hips", 0.5, 1, 1.5, 2)],
                poses=[{"at": 0, "hips": {"left": 0.5, "up": 1}}],
            ),
        )
        turns = dict.fromkeys(BONES, STILL)
        high, seat = RIG.hips[1] + LENGTH, RIG.seat_height(turns)
        for time, height in (
            (0.4, high),
            (0.5, high),
            (0.75, (high + seat) / 2),
            (1, seat),
            (1.25, seat),
            (1.75, (high + seat) / 2),
            (2, high),
        ):
            with self.subTest(time=time):
                self.assert_close(player.hips(time, turns), (LENGTH / 2, height, 0))

    def test_a_swinging_foot_follows_the_hips_and_its_leg(self) -> None:
        turns: dict[str, Turn] = {
            "hips": (5, 6, 7, 0),
            "rightUpperLeg": (-30, 0, 0, 0),
            "rightLowerLeg": (50, 0, 0, 0),
            "rightFoot": (10, 0, 0, 0),
        }
        named = {
            bone: dict(zip(("x", "y", "z", "twist"), turn, strict=True))
            for bone, turn in turns.items()
        }
        swing = {"at": 0, "hips": {"up": 0.1}, "turns": named}
        found = Player(RIG, played(poses=[swing])).swung("right", 0)
        expected = RIG.foot("right", RIG.hips + lengths(0, 0.1, 0), turns)
        self.assert_close(found.place, expected.place)
        self.assert_close(found.turned, expected.turned)

    def test_a_foot_on_the_ground_moves_back_as_the_character_moves_on(self) -> None:
        player = Player(
            RIG,
            played(
                speed=0.5,
                contacts=[contact("leftFoot", 0, 0, 2, 2, left=0.25, ahead=0.5)],
                poses=[{"at": 0, "turns": {"leftUpperLeg": {"y": 30}, "hips": {"y": 10}}}],
            ),
        )
        for time, ahead in ((0, 1), (1, 0.5), (2, 0)):
            with self.subTest(time=time):
                foot = player.foot("left", time)
                self.assert_close(foot.place, REST + lengths(0.25, 0, ahead))
                self.assert_close(foot.turned, rotation(0, 30, 0))

    def test_a_foot_rolls_over_its_sole_in_the_direction_it_points(self) -> None:
        player = Player(
            RIG,
            played(
                contacts=[contact("leftFoot", 0, 0.5, 1, 2)],
                poses=[{"at": 0, "turns": {"leftUpperLeg": {"y": 30}, "leftFoot": {"x": 40}}}],
            ),
        )
        for time, pitch in ((0, 40), (0.25, 20), (0.75, 0), (1.5, 20), (2, 40)):
            with self.subTest(time=time):
                height, rolled = RIG.legs["left"].sole.touch(pitch)
                foot = player.foot("left", time)
                across, ahead = rolled * math.sin(math.pi / 6), rolled * math.cos(math.pi / 6)
                self.assert_close(foot.place, (REST[0] + across, height, REST[2] + ahead))
                self.assert_close(foot.turned, rotation(pitch, 30, 0))

    def test_a_foot_in_the_air_leaves_and_lands_where_it_touches_the_ground(self) -> None:
        contacts = [
            contact("leftFoot", 0.5, 0.5, 0.75, 0.75, left=1),
            contact("leftFoot", 1.25, 1.25, 1.5, 1.5, ahead=2),
        ]
        poses = [{"at": 0, "turns": {"leftUpperLeg": {"x": -20}}}]
        player = Player(RIG, played(contacts=contacts, poses=poses))
        free = player.swung("left", 0)
        first, second = player.foot("left", 0.6), player.foot("left", 1.3)
        for name, time, expected in (
            ("before the first", 0.1, first.place),
            ("just left", 0.75 + 1e-9, first.place),
            ("halfway", 1, (first.place + second.place) / 2),
            ("a quarter", 0.875, first.place + 0.15625 * (second.place - first.place)),
            ("just before landing", 1.25 - 1e-9, second.place),
            ("after the last", 1.9, second.place),
        ):
            with self.subTest(name):
                foot = player.foot("left", time)
                np.testing.assert_allclose(foot.place, expected, atol=1e-7)
                np.testing.assert_allclose(foot.turned, np.eye(3), atol=1e-7)
        self.assertGreater(abs(free.place - first.place).max(), 0.1)

    def test_a_foot_that_never_touches_the_ground_swings_freely(self) -> None:
        player = Player(RIG, played(poses=[{"at": 0, "turns": {"leftUpperLeg": {"x": -20}}}]))
        found, free = player.foot("left", 1), player.swung("left", 1)
        self.assert_close(found.place, free.place)
        self.assert_close(found.turned, free.turned)

    def test_a_stance_holds_every_bone_and_both_feet_at_its_moment(self) -> None:
        moving = played(
            loop=True,
            contacts=[contact("leftFoot", 0, 0, 2, 2)],
            poses=[
                {"at": 0, "hips": {"up": 1}, "turns": {"head": {"x": 10}}},
                {"at": 1, "hips": {"up": 0}, "turns": {"head": {"x": 0}}},
            ],
        )
        player = Player(RIG, moving)
        stance = player.stance(4)
        self.assertEqual(set(stance.turns), set(BONES))
        self.assertEqual(stance.turns["head"], (10, 0, 0, 0))
        self.assert_close(stance.hips, RIG.hips + lengths(0, 1, 0))
        self.assertEqual(set(stance.feet), {"left", "right"})
        self.assert_close(stance.feet["left"].place, REST)
        self.assert_close(stance.feet["right"].place, player.swung("right", 0).place)


class MixedTest(CloseTest):
    def test_a_part_of_every_turn_the_hips_and_the_feet_comes_from_the_second(self) -> None:
        first = Stance(
            np.array([0.0, 1, 2]),
            {"head": (0, 10, 20, 30)},
            {"left": Foot(np.array([0.0, 0, 4]), rotation(0, 0, 0))},
        )
        second = Stance(
            np.array([4.0, 1, 0]),
            {"head": (8, 6, 20, -10)},
            {"left": Foot(np.array([0.0, 8, 0]), rotation(40, 0, 0))},
        )
        found = mixed(first, second, 0.25)
        self.assert_close(found.hips, (1, 1, 1.5))
        self.assertEqual(found.turns, {"head": (2, 9, 20, 20)})
        self.assert_close(found.feet["left"].place, (0, 2, 3))
        self.assert_close(found.feet["left"].turned, rotation(10, 0, 0))


class PerformTest(CloseTest):
    standing: Motion = played(
        contacts=[contact("leftFoot", 0, 0, 2, 2), contact("rightFoot", 0, 0, 2, 2)]
    )

    def crouching(self, up: float) -> Motion:
        contacts = [contact("leftFoot", 0, 0, 2, 2), contact("rightFoot", 0, 0, 2, 2)]
        poses = [{"at": 0, "hips": {"up": up}, "turns": {"head": {"x": 8}}}]
        return played(contacts=contacts, poses=poses)

    def test_a_character_that_stands_keeps_its_feet_where_they_are_at_rest(self) -> None:
        found = perform(RIG, [Cue(0, self.standing)], 1, 0)
        self.assertAlmostEqual(found.shift[0], 0)
        self.assertAlmostEqual(found.shift[2], 0)
        self.assertLess(abs(found.shift[1]), 0.002)
        for side in ("left", "right"):
            np.testing.assert_allclose(
                MADE.foot(side, found), MADE.surface[f"{side}Foot"], atol=1e-9
            )
        self.assertEqual(found.turns["leftUpperArm"], (0, 0, -25, 0))
        self.assertEqual(set(found.turns), set(BONES))

    def test_the_hips_sink_as_far_as_the_leg_that_lacks_most(self) -> None:
        stance = Player(RIG, self.crouching(0.5)).stance(0)
        self.assert_close(stance.hips, RIG.hips + lengths(0, 0.5, 0))
        stance.feet["left"] = Foot(REST + lengths(0, 0, 0.3), np.eye(3))
        found = posed(RIG, stance)
        needed = [
            RIG.drop(side, stance.hips, foot, stance.turns["hips"])
            for side, foot in stance.feet.items()
        ]
        self.assertGreater(needed[0], needed[1])
        self.assertAlmostEqual(found.shift[1], LENGTH / 2 - needed[0])
        np.testing.assert_allclose(
            MADE.foot("left", found), MADE.surface["leftFoot"] + lengths(0, 0, 0.3), atol=1e-9
        )

    def test_a_foot_below_the_ground_is_put_on_it(self) -> None:
        stance = Player(RIG, self.crouching(-0.2)).stance(0)
        stance.feet["right"] = Foot(stance.feet["right"].place - [0, 0.05, 0], np.eye(3))
        found = posed(RIG, stance)
        np.testing.assert_allclose(MADE.foot("right", found), MADE.surface["rightFoot"], atol=1e-9)

    def test_one_action_goes_over_into_the_next_during_the_blend(self) -> None:
        cues = [Cue(1, self.crouching(-0.1)), Cue(3, self.crouching(-0.5))]
        for time, up in ((0, -0.1), (3, -0.1), (3.5, -0.1625), (4, -0.3), (5, -0.5), (9, -0.5)):
            with self.subTest(time=time):
                self.assertAlmostEqual(perform(RIG, cues, 2, time).shift[1], up * LENGTH)

    def test_every_action_starts_with_its_own_cue(self) -> None:
        nod = played(
            poses=[{"at": 0, "turns": {"head": {"x": 0}}}, {"at": 2, "turns": {"head": {"x": 20}}}]
        )
        self.assertEqual(perform(RIG, [Cue(1, nod)], 1, 0.5).turns["head"][0], 0)
        self.assertEqual(perform(RIG, [Cue(1, nod)], 1, 2).turns["head"][0], 10)
        self.assertEqual(perform(RIG, [Cue(0, nod), Cue(4, nod)], 0.5, 5).turns["head"][0], 10)

    def test_a_frame_is_the_same_in_any_seek_order(self) -> None:
        cues = [
            Cue(start, motion(load_action(name), HANDS))
            for start, name in ((0, "idle"), (0.5, "walk"), (1.5, "wave"))
        ]
        times = [frame / 30 for frame in range(75)]
        expected = {time: perform(RIG, cues, 0.4, time) for time in times}
        random.Random(1).shuffle(times)  # noqa: S311
        for time in times:
            with self.subTest(time=time):
                self.assertEqual(perform(build().rig, cues, 0.4, time), expected[time])
