import unittest
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from animonio.character.figure.action.definition import Action
from animonio.character.figure.action.motion import (
    Motion,
    Touch,
    flat,
    mirrored,
    motion,
    slope,
    track,
    varied,
)
from animonio.character.figure.contract import FOUR_LEGGED, SKELETONS
from tests.unit.character.figure.action.bodies import HANDS

LEFT = {"bone": "leftFoot", "starts": 0, "flat": 0.25, "rises": 0.75, "ends": 1.0}


def action(**fields: object) -> Action:
    document: dict[str, Any] = {
        "loop": False,
        "seconds": 2,
        "contacts": [],
        "poses": [{"at": 0}],
    }
    return Action.model_validate(document | fields)


def played(**fields: object) -> Motion:
    return motion(action(**fields), HANDS)


def contact(bone: str, *times: float, **place: float) -> dict[str, Any]:
    names = ("starts", "flat", "rises", "ends")
    return {"bone": bone, **dict(zip(names, times, strict=True)), **place}


class TrackTest(unittest.TestCase):
    def test_a_slope_lies_between_those_of_its_neighbours_and_is_level_at_a_turn(self) -> None:
        for name, keys, expected in (
            ("steady", ((0, 0), (1, 2), (2, 4)), 2),
            ("slow", ((0, 0), (1, 0.5), (2, 1)), 0.5),
            ("slower", ((0, 0), (1, 3), (3, 5)), 1.5),
            ("falling", ((0, 0), (1, -3), (3, -5)), -1.5),
            ("peak", ((0, 0), (1, 3), (2, 0)), 0),
            ("stop", ((0, 0), (1, 3), (2, 3)), 0),
            ("late", ((2, 1), (4, 5), (5, 11)), 3),
        ):
            with self.subTest(name):
                self.assertEqual(slope(*keys), expected)

    def test_every_value_is_reached_at_its_time_and_eased_in_between(self) -> None:
        found = track([(1, 0), (2, 3), (4, 5)], 4, loop=False)
        self.assertEqual(found.slopes, (0, 0, 1.5, 0, 0))
        for time, expected in (
            (0, 0),
            (1, 0),
            (1.5, 1.3125),
            (2, 3),
            (3, 4.375),
            (4, 5),
            (7, 5),
        ):
            with self.subTest(time=time):
                self.assertEqual(found.at(time), expected)

    def test_a_value_never_leaves_the_range_between_its_neighbours(self) -> None:
        found = track([(0, 0), (0.5, 40), (0.6, 45), (2, 44), (2.1, -10)], 3, loop=False)
        for first, second in zip(found.keys, found.keys[1:], strict=False):
            low, high = sorted((first[1], second[1]))
            for part in range(21):
                time = first[0] + part / 20 * (second[0] - first[0])
                self.assertGreaterEqual(found.at(time), low - 1e-9)
                self.assertLessEqual(found.at(time), high + 1e-9)

    def test_a_loop_goes_from_its_last_key_on_to_its_first(self) -> None:
        found = track([(0.5, 2), (1.5, 6)], 2, loop=True)
        self.assertEqual(found.keys, ((-1.5, 2), (-0.5, 6), (0.5, 2), (1.5, 6), (2.5, 2), (3.5, 6)))
        self.assertEqual([found.at(time) for time in (0, 0.5, 1, 1.5, 2)], [4, 2, 4, 6, 4])

    def test_a_single_key_holds_its_value(self) -> None:
        for loop in (False, True):
            with self.subTest(loop=loop):
                found = track([(0.5, 7)], 2, loop=loop)
                self.assertEqual([found.at(time) for time in (0, 0.5, 2)], [7, 7, 7])


class MotionTest(unittest.TestCase):
    def test_a_loop_starts_again_and_another_action_holds_its_end(self) -> None:
        once, loop = played(), played(loop=True)
        self.assertEqual([once.phase(time) for time in (0, 1.5, 2, 9)], [0, 1.5, 2, 2])
        self.assertEqual([loop.phase(time) for time in (0, 1.5, 2, 9)], [0, 1.5, 0, 1])
        self.assertEqual((once.length, once.loop, once.speed), (2, False, 0))
        self.assertEqual((loop.loop, played(speed=1.5).speed), (True, 1.5))

    def test_a_loop_turns_from_its_last_pose_on_to_its_first(self) -> None:
        poses = [
            {"at": 0, "hips": {"up": 0}, "turns": {"head": {"x": 0}}},
            {"at": 1, "hips": {"up": 1}, "turns": {"head": {"x": 20}}},
        ]
        once, loop = played(poses=poses), played(poses=poses, loop=True)
        self.assertEqual((once.turn("head", 1.5)[0], once.shift(1.5)[1]), (20, 1))
        self.assertEqual((loop.turn("head", 1.5)[0], loop.shift(1.5)[1]), (10, 0.5))

    def test_what_no_pose_names_stays_as_the_character_stands(self) -> None:
        still = played()
        self.assertEqual(still.turn("leftUpperArm", 1), (0, 0, -25, 0))
        self.assertEqual(still.turn("rightIndex1", 1), (0, 0, 10, 0))
        self.assertEqual(still.turn("head", 1), (0, 0, 0, 0))
        self.assertEqual(still.shift(1), (0, 0, 0))

    def test_an_axis_that_a_pose_leaves_out_follows_the_poses_around_it(self) -> None:
        moved = played(
            poses=[
                {"at": 0, "turns": {"leftUpperArm": {"x": 0, "twist": 4}}},
                {"at": 1, "turns": {"leftUpperArm": {"y": 8}}},
                {"at": 2, "turns": {"leftUpperArm": {"x": 20, "twist": 4}}},
            ]
        )
        self.assertEqual(moved.turn("leftUpperArm", 1), (10, 8, -25, 4))
        self.assertEqual(moved.turn("leftUpperArm", 5), (20, 8, -25, 4))

    def test_the_hips_move_in_every_way_that_a_pose_names(self) -> None:
        moved = played(
            poses=[
                {"at": 0, "hips": {"left": 1, "up": 2, "ahead": 3}},
                {"at": 1, "hips": {"up": 6}},
                {"at": 2, "hips": {"left": 3, "ahead": 5}},
            ]
        )
        self.assertEqual(moved.shift(0), (1, 2, 3))
        self.assertEqual(moved.shift(1), (2, 6, 4))
        self.assertEqual(moved.shift(3), (3, 6, 5))

    def test_a_hand_shape_bends_the_fingers_and_a_named_finger_wins(self) -> None:
        moved = played(
            poses=[
                {
                    "at": 0,
                    "hands": {"left": "pointing", "right": "gripping"},
                    "turns": {"leftMiddle2": {"z": -10}},
                }
            ]
        )
        self.assertEqual(moved.turn("leftThumb", 0), (0, -30, 0, 0))
        self.assertEqual(moved.turn("leftMiddle1", 0), (0, 0, -80, 0))
        self.assertEqual(moved.turn("leftMiddle2", 0), (0, 0, -10, 0))
        self.assertEqual(moved.turn("rightLittle2", 0), (0, 0, 80, 0))

    def test_a_mirrored_action_repeats_its_poses_with_the_sides_swapped(self) -> None:
        moved = played(
            loop=True,
            mirrored=True,
            poses=[
                {
                    "at": 0.5,
                    "hips": {"left": 1, "up": 2, "ahead": 3},
                    "hands": {"left": "open"},
                    "turns": {
                        "head": {"x": 1, "y": 2, "z": 3, "twist": 4},
                        "leftUpperLeg": {"x": 5, "y": 6, "z": 7, "twist": 8},
                        "rightUpperLeg": {"x": 9},
                    },
                }
            ],
        )
        self.assertEqual(moved.length, 4)
        self.assertEqual(moved.turn("head", 0.5), (1, 2, 3, 4))
        self.assertEqual(moved.turn("head", 2.5), (1, -2, -3, -4))
        self.assertEqual(moved.turn("leftUpperLeg", 0.5), (5, 6, 7, 8))
        self.assertEqual(moved.turn("rightUpperLeg", 0.5), (9, -6, -7, -8))
        self.assertEqual(moved.turn("leftUpperLeg", 2.5)[0], 9)
        self.assertEqual(moved.turn("rightUpperLeg", 2.5), (5, -6, -7, -8))
        self.assertEqual(moved.turn("rightIndex1", 2.5), (0, 0, 1, 0))
        self.assertEqual(moved.shift(0.5), (1, 2, 3))
        self.assertEqual(moved.shift(2.5), (-1, 2, 3))

    def test_the_other_side_of_a_bone_is_its_mirror_image(self) -> None:
        for bone, other in (("leftFoot", "rightFoot"), ("rightHand", "leftHand"), ("hips", "hips")):
            with self.subTest(bone):
                self.assertEqual(mirrored(bone), other)


class StandingTest(unittest.TestCase):
    def test_a_loop_and_an_action_that_stays_last(self) -> None:
        for fields, stays, lasting in (
            ({}, False, False),
            ({"stays": True}, True, True),
            ({"loop": True}, False, True),
        ):
            with self.subTest(fields=fields):
                shown = played(**fields)
                self.assertEqual((shown.stays, shown.lasting), (stays, lasting))

    def test_a_character_stands_while_both_feet_rest_all_the_time(self) -> None:
        left, right = contact("leftFoot", 0, 0, 2, 2), contact("rightFoot", 0, 0, 2, 2)
        for name, contacts, stands in (
            ("both feet", [left, right], True),
            ("no foot", [], False),
            ("one foot", [left], False),
            ("sitting", [left, right, contact("hips", 0, 0, 2, 2)], False),
            ("comes down later", [left, contact("rightFoot", 0, 0.5, 2, 2)], False),
            ("leaves sooner", [left, contact("rightFoot", 0, 0, 1.9, 2)], False),
            (
                "a hop",
                [left, *(contact("rightFoot", *at) for at in ((0, 0, 1, 1), (1.5, 1.5, 2, 2)))],
                False,
            ),
            (
                "again at once",
                [left, *(contact("rightFoot", *at) for at in ((0, 0, 1, 1), (1, 1, 2, 2)))],
                True,
            ),
        ):
            with self.subTest(name):
                self.assertEqual(played(contacts=contacts).stands, stands)

    def test_a_loop_stands_on_a_foot_that_rests_on_into_the_next_round(self) -> None:
        left, right = contact("leftFoot", 0, 0, 2, 2), contact("rightFoot", 1, 1, 3, 3)
        self.assertTrue(played(loop=True, contacts=[left, right]).stands)

    def test_both_feet_settle_when_the_later_one_rests(self) -> None:
        contacts = [
            contact("leftFoot", 0, 0.25, 0.75, 1),
            contact("leftFoot", 1.25, 1.5, 2, 2),
            contact("rightFoot", 0.25, 0.5, 1.5, 1.75),
        ]
        once = played(contacts=contacts)
        for time, settled in ((0, 0.5), (0.5, 0.5), (0.625, 0.625), (0.75, 0.75), (0.875, 1.5)):
            with self.subTest(time=time):
                self.assertEqual(once.settles(time), settled)
        loop = played(loop=True, contacts=contacts)
        for time, settled in ((4, 4.5), (4.875, 5.5), (5.625, 6.5)):
            with self.subTest(time=time):
                self.assertEqual(loop.settles(time), settled)

    def test_an_action_that_has_ended_stays_settled(self) -> None:
        contacts = [contact("leftFoot", 0, 0, 2, 2), contact("rightFoot", 0, 0, 2, 2)]
        self.assertEqual(played(contacts=contacts).settles(7), 7)


class TouchTest(unittest.TestCase):
    def test_halfway_lies_in_the_middle_of_the_time_on_the_ground(self) -> None:
        self.assertEqual(Touch(0, 1, 4, 9, 0, 0).halfway, 2.5)

    def test_a_later_touch_keeps_its_place(self) -> None:
        self.assertEqual(Touch(0, 1, 4, 9, 2, 3).later(0.5), Touch(0.5, 1.5, 4.5, 9.5, 2, 3))

    def test_a_foot_is_flat_from_the_moment_it_rests_until_it_rises(self) -> None:
        touches = [Touch(0, 1, 2, 3, 0, 0), Touch(4, 5, 6, 7, 0, 0)]
        self.assertEqual(
            [flat(touches, time) for time in (0.5, 1, 2, 2.5, 5, 6.5)],
            [False, True, True, False, True, False],
        )

    def test_an_action_that_plays_once_has_the_touches_between_two_times(self) -> None:
        first, second = contact("leftFoot", 0, 0, 0.5, 0.5), contact("leftFoot", 1, 1, 2, 2)
        once = played(contacts=[first, second])
        early, late = once.touches["leftFoot"]
        for since, until, expected in (
            (0, 2, [early, late]),
            (0.25, 0.75, [early]),
            (0.5, 1, [late]),
            (2, 3, []),
        ):
            with self.subTest(since=since, until=until):
                self.assertEqual(once.unrolled("leftFoot", since, until), expected)
        self.assertEqual(once.unrolled("rightFoot", 0, 2), [])

    def test_a_loop_has_the_touches_of_every_round_between_two_times(self) -> None:
        contacts = [
            contact("leftFoot", *times) for times in ((1.25, 1.5, 2, 2.25), (0.5, 0.5, 1, 1))
        ]
        loop = played(loop=True, contacts=contacts)
        for since, until, starts in (
            (0, 2, [-0.75, 0.5, 1.25]),
            (0.25, 2.5, [0.5, 1.25, 2.5]),
            (4.5, 7.25, [4.5, 5.25, 6.5, 7.25]),
            (5, 6.25, [5.25]),
        ):
            with self.subTest(since=since, until=until):
                found = loop.unrolled("leftFoot", since, until)
                self.assertEqual([touch.starts for touch in found], starts)
        self.assertEqual(loop.unrolled("rightFoot", 0, 2), [])
        first, *_ = loop.unrolled("leftFoot", 5, 7)
        self.assertEqual(first, Touch(5.25, 5.5, 6, 6.25, 0, 0))

    def test_a_touch_that_starts_with_the_next_round_is_counted_once(self) -> None:
        for times in ((0, 0, 1, 1), (2, 2, 3, 3)):
            with self.subTest(times=times):
                loop = played(loop=True, contacts=[contact("leftFoot", *times)])
                found = loop.unrolled("leftFoot", 0, 4)
                self.assertEqual([touch.starts for touch in found], [0, 2, 4])

    def test_an_action_that_plays_once_touches_the_ground_as_it_says(self) -> None:
        later = LEFT | {"starts": 1.5, "flat": 1.5, "rises": 2, "ends": 2, "left": 1, "ahead": 2}
        self.assertEqual(
            played(contacts=[later, LEFT, LEFT | {"bone": "hips"}]).touches,
            {
                "leftFoot": (Touch(0, 0.25, 0.75, 1, 0, 0), Touch(1.5, 1.5, 2, 2, 1, 2)),
                "hips": (Touch(0, 0.25, 0.75, 1, 0, 0),),
            },
        )

    def test_a_loop_knows_the_rounds_before_and_after(self) -> None:
        self.assertEqual(
            played(loop=True, contacts=[LEFT]).touches,
            {
                "leftFoot": (
                    Touch(-2, -1.75, -1.25, -1, 0, 0),
                    Touch(0, 0.25, 0.75, 1, 0, 0),
                    Touch(2, 2.25, 2.75, 3, 0, 0),
                )
            },
        )

    def test_the_mirrored_half_puts_down_the_other_foot(self) -> None:
        placed = LEFT | {"left": 0.5, "ahead": 0.25}
        found = played(loop=True, mirrored=True, contacts=[placed]).touches
        self.assertEqual(
            {
                bone: [(touch.starts, touch.left, touch.ahead) for touch in listed]
                for bone, listed in found.items()
            },
            {
                "leftFoot": [(-4, 0.5, 0.25), (0, 0.5, 0.25), (4, 0.5, 0.25)],
                "rightFoot": [(-2, -0.5, 0.25), (2, -0.5, 0.25), (6, -0.5, 0.25)],
            },
        )
        self.assertEqual(found["rightFoot"][1], Touch(2, 2.25, 2.75, 3, -0.5, 0.25))


class AnimalTest(unittest.TestCase):
    ANIMAL = SKELETONS[FOUR_LEGGED]

    def test_an_animal_stands_on_four_paws_and_leaves_tail_and_ears_loose(self) -> None:
        still = played(skeleton="four-legged")
        self.assertEqual((still.feet, still.loose), (self.ANIMAL.feet, self.ANIMAL.free))
        self.assertEqual(still.still, {})
        self.assertEqual(still.turn("leftFrontUpper", 1), (0, 0, 0, 0))
        rests = [contact(paw, 0, 0, 2, 2) for paw in self.ANIMAL.feet]
        self.assertTrue(played(skeleton="four-legged", contacts=rests).stands)
        self.assertFalse(played(skeleton="four-legged", contacts=rests[:3]).stands)
        two = played()
        self.assertEqual((two.feet, two.loose), (("leftFoot", "rightFoot"), frozenset()))

    def test_only_an_action_that_says_so_plays_on_top_of_others(self) -> None:
        self.assertEqual([played(over=over).over for over in (False, True)], [False, True])

    def test_the_face_follows_the_poses_that_name_it(self) -> None:
        poses = [
            {"at": 0, "face": {"eyes/closed": 0}},
            {"at": 1, "face": {"eyes/closed": 1, "mouth/pant": 0.5}},
        ]
        once = played(poses=poses)
        self.assertEqual(once.shapes(0), {"eyes/closed": 0, "mouth/pant": 0.5})
        self.assertEqual(once.shapes(0.5), {"eyes/closed": 0.5, "mouth/pant": 0.5})
        self.assertEqual(once.shapes(9), {"eyes/closed": 1, "mouth/pant": 0.5})
        self.assertEqual(played().shapes(0), {})
        again = played(poses=poses, seconds=2, loop=True, mirrored=True)
        self.assertEqual([again.shapes(time)["eyes/closed"] for time in (1, 2, 3, 5)], [1, 0, 1, 1])

    def test_a_varied_face_keeps_its_strength(self) -> None:
        poses = [
            {"at": 0, "face": {"look/left": 0.25}},
            {"at": 1, "face": {"look/left": 0.75}},
        ]
        found = varied(played(poses=poses), 2, 0.5, swapped=True)
        self.assertEqual(
            [found.shapes(time) for time in (0, 0.25, 0.5)],
            [{"look/left": weight} for weight in (0.25, 0.5, 0.75)],
        )


class VariedTest(unittest.TestCase):
    def setUp(self) -> None:
        first = {"leftUpperArm": {"x": 2, "y": 4, "z": 6, "twist": 8}}
        second = {"leftUpperArm": {"x": 10, "y": 20, "z": 0, "twist": -8}}
        between = {"leftUpperArm": {"x": 5, "y": 10, "z": 4, "twist": 3}}
        made = played(
            loop=True,
            speed=1.5,
            contacts=[LEFT | {"left": 0.25, "ahead": 0.5}],
            poses=[
                {"at": 0.5, "hips": {"left": 0.25, "up": 0.5, "ahead": 1}, "turns": first},
                {"at": 0.9, "turns": between},
                {"at": 1.25, "hips": {"left": 0.75, "up": 1, "ahead": 0}, "turns": second},
            ],
        )
        self.motion = replace(made, loose=frozenset({"leftHand", "head"}))

    def assert_close(self, found: Sequence[float], expected: Sequence[float]) -> None:
        for one, wanted in zip(found, expected, strict=True):
            self.assertAlmostEqual(one, wanted)

    def test_a_faster_and_smaller_action_starts_where_the_other_does(self) -> None:
        def half(start: Sequence[float], value: Sequence[float]) -> list[float]:
            return [(one + other) / 2 for one, other in zip(start, value, strict=True)]

        found, old = varied(self.motion, 2, 0.5, swapped=False), self.motion
        self.assertEqual((found.length, found.speed, found.loop), (1, 3, True))
        self.assertEqual((found.loose, found.still), (old.loose, old.still))
        turned, shifted = old.turn("leftUpperArm", 0), old.shift(0)
        self.assertNotIn(turned[0], (2, 10))
        for time in (0, 0.1, 0.25, 0.4, 0.625, 0.9):
            with self.subTest(time=time):
                turn, shift = old.turn("leftUpperArm", 2 * time), old.shift(2 * time)
                self.assert_close(found.turn("leftUpperArm", time), half(turned, turn))
                self.assert_close(found.shift(time), half(shifted, shift))
        touch = found.touches["leftFoot"][1]
        self.assertEqual(touch, Touch(0, 0.125, 0.375, 0.5, 0.25, 0.5))

    def test_a_swapped_action_is_its_mirror_image(self) -> None:
        found, old = varied(self.motion, 1, 1, swapped=True), self.motion
        for time in (0, 0.5, 0.8, 1.25, 1.7):
            with self.subTest(time=time):
                x, y, z, twist = old.turn("leftUpperArm", time)
                self.assert_close(found.turn("rightUpperArm", time), (x, -y, -z, -twist))
                left, up, ahead = old.shift(time)
                self.assert_close(found.shift(time), (-left, up, ahead))
        self.assertEqual(found.turn("leftUpperArm", 0.5), (0, 0, -25, 0))
        self.assertEqual(list(found.touches), ["rightFoot"])
        self.assertEqual(found.touches["rightFoot"][1], Touch(0, 0.25, 0.75, 1, -0.25, 0.5))
        self.assertEqual(found.loose, {"rightHand", "head"})
