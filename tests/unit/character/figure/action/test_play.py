import math
import random
import unittest
from dataclasses import replace
from typing import Any

import numpy as np

from animonio.character.figure.action.files import load_action
from animonio.character.figure.action.motion import Motion, Touch, motion
from animonio.character.figure.action.plan import Order, Planner, alone
from animonio.character.figure.action.play import (
    Course,
    Cue,
    Move,
    Performer,
    Plan,
    Posed,
    Ride,
    Stance,
    Step,
    current,
    further,
    lifted,
    mixed,
    posed,
    smooth,
)
from animonio.character.figure.action.rig import Foot, rotation
from animonio.character.figure.contract import BONES, TWO_LEGGED, Turn
from tests.unit.character.figure.action.bodies import HANDS, SHELF, STILL, Array, build, turning
from tests.unit.character.figure.action.test_motion import contact, played
from tests.unit.character.figure.action.test_rig import CloseTest

MADE = build()
RIG = MADE.rig
LENGTH = RIG.leg_length
REST = RIG.places["leftFoot"]
SOLE = RIG.legs["left"].sole
FEET = [contact("leftFoot", 0, 0, 2, 2), contact("rightFoot", 0, 0, 2, 2)]
STANDING = played(contacts=FEET)


def lengths(left: float, up: float, ahead: float) -> Array:
    return LENGTH * np.array([left, up, ahead])


def performer(shown: Motion) -> Performer:
    return Performer(RIG, alone(RIG, shown))


def nodding(degrees: float, **fields: object) -> Motion:
    return played(poses=[{"at": 0, "turns": {"head": {"x": degrees}}}], **fields)


def plan(*cues: Cue, **fields: Any) -> Performer:
    given: dict[str, Any] = {
        "places": Course((0, 0), ()),
        "headings": Course((0,), ()),
        "steps": {},
        "aims": (),
        **fields,
    }
    return Performer(RIG, Plan(cues=cues or (Cue(0, STANDING, 0, 0),), **given))


def step(*times: float, x: float = 0, z: float = 0, yaw: float = 0, arc: float = 0) -> Step:
    starts, flat, rises, ends = times
    return Step(starts, flat, rises, ends, x, z, yaw, arc)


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
        self.assertEqual(lifted(step(1, 1, 5, 5), 1), 0)
        self.assertEqual(lifted(step(1, 1, 5, 5), 5), 0)

    def test_the_current_touch_includes_its_first_and_last_moment(self) -> None:
        first, second = Touch(1, 1, 2, 2, 0, 0), Touch(3, 3, 4, 4, 0, 0)
        for time, expected in ((0.9, None), (1, first), (2, first), (2.5, None), (4, second)):
            with self.subTest(time=time):
                self.assertEqual(current((first, second), time), expected)

    def test_an_action_starts_with_its_cue_and_as_far_into_it_as_the_cue_says(self) -> None:
        cue = Cue(3, played(seconds=2, loop=True), 0.5, 0)
        self.assertEqual([cue.moment(time) for time in (0, 3, 4, 5)], [0.5, 0.5, 1.5, 0.5])


class CourseTest(CloseTest):
    def test_a_movement_gathers_speed_and_loses_it_again(self) -> None:
        move = Move(1, 4, 1, (0, 10), (6, 4))
        for time, part in (
            (0, 0),
            (1, 0),
            (1.5, 1 / 24),
            (2, 1 / 6),
            (3, 0.5),
            (4, 5 / 6),
            (4.5, 23 / 24),
            (5, 1),
            (9, 1),
        ):
            with self.subTest(time=time):
                self.assertAlmostEqual(move.part(time), part)
                self.assert_close(move.at(time), (6 * part, 10 - 6 * part))

    def test_a_short_ramp_takes_a_small_part_of_the_way(self) -> None:
        move = Move(0, 2.5, 0.5, (0,), (16,))
        for time, gone in ((0.25, 0.5), (0.5, 2), (1.25, 8), (2, 14), (2.25, 15.5)):
            with self.subTest(time=time):
                self.assert_close(move.at(time), (gone,))

    def test_a_movement_without_a_ramp_keeps_its_speed(self) -> None:
        move = Move(1, 4, 0, (0,), (8,))
        self.assertEqual([move.at(time) for time in (1, 2, 5)], [(0,), (2,), (8,)])

    def test_a_movement_ends_after_as_long_as_it_lasts(self) -> None:
        self.assertEqual(Move(1, 4, 1, (0,), (6,)).until, 5)

    def test_a_ride_comes_by_each_of_its_values_in_time(self) -> None:
        ride = Ride(np.array([1.0, 2, 4]), np.array([[0.0, 10], [4, 10], [4, 0]]))
        self.assertEqual((ride.starts, ride.until), (1, 4))
        self.assertEqual(
            [ride.at(time) for time in (0, 1, 1.5, 2, 3, 9)],
            [(0, 10), (0, 10), (2, 10), (4, 10), (4, 5), (4, 0)],
        )
        self.assertEqual(Course((7, 7), (ride,)).at(1.5), (2, 10))

    def test_the_last_movement_that_has_begun_counts(self) -> None:
        course = Course((5,), (Move(1, 1, 0, (0,), (2,)), Move(3, 1, 0, (10,), (12,))))
        self.assertEqual(
            [course.at(time) for time in (0, 0.9, 1, 1.5, 2.5, 3, 3.5, 9)],
            [(5,), (5,), (0,), (1,), (2,), (10,), (11,), (12,)],
        )


class StanceTest(CloseTest):
    def test_the_hips_move_by_leg_lengths(self) -> None:
        moved = played(poses=[{"at": 0, "hips": {"left": 1, "up": 2, "ahead": -1}}])
        self.assert_close(performer(moved).stance(0).hips, RIG.hips + lengths(1, 2, -1))

    def test_a_seat_comes_down_to_the_ground_and_rests_on_it(self) -> None:
        sitting = performer(
            played(
                contacts=[contact("hips", 0.5, 1, 1.5, 2)],
                poses=[{"at": 0, "hips": {"left": 0.5, "up": 1}}],
            )
        )
        high, seat = RIG.hips[1] + LENGTH, RIG.seat_height(dict.fromkeys(BONES, STILL))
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
                self.assert_close(sitting.stance(time).hips, (LENGTH / 2, height, 0))

    def test_a_stance_holds_every_bone_at_its_moment(self) -> None:
        moving = played(
            loop=True,
            poses=[
                {"at": 0, "hips": {"up": 1}, "turns": {"head": {"x": 10}}},
                {"at": 1, "hips": {"up": 0}, "turns": {"head": {"x": 0}}},
            ],
        )
        stance = performer(moving).stance(4)
        self.assertEqual(set(stance.turns), set(BONES))
        self.assertEqual(stance.turns["head"], (10, 0, 0, 0))
        self.assertEqual(stance.turns["leftUpperArm"], (0, 0, -25, 0))
        self.assert_close(stance.hips, RIG.hips + lengths(0, 1, 0))

    def head(self, shown: Performer, time: float) -> float:
        return shown.stance(time).turns["head"][0]

    def test_one_action_goes_over_into_the_next_during_its_blend(self) -> None:
        shown = plan(Cue(1, nodding(4), 0, 1), Cue(3, nodding(20), 0, 2), Cue(4, nodding(0), 0, 4))
        for time, degrees in (
            (0, 4),
            (1.5, 4),
            (3, 4),
            (3.5, 6.5),
            (4, 12),
            (4.5, 17.5 - 17.5 * smooth(0.125)),
            (5, 20 - 20 * smooth(0.25)),
            (6, 10),
            (8, 0),
            (9, 0),
        ):
            with self.subTest(time=time):
                self.assertAlmostEqual(self.head(shown, time), degrees)

    def test_an_action_without_a_blend_is_there_at_once(self) -> None:
        shown = plan(Cue(0, nodding(4), 0, 0), Cue(1, nodding(8), 0, 0), Cue(2, nodding(12), 0, 0))
        self.assert_close([self.head(shown, time) for time in (0, 0.9, 1, 2)], (4, 4, 8, 12))

    def test_a_part_of_every_turn_and_of_the_hips_comes_from_the_second(self) -> None:
        first = Stance(np.array([0.0, 1, 2]), {"head": (0, 10, 20, 30)})
        second = Stance(np.array([4.0, 1, 0]), {"head": (8, 6, 20, -10)})
        found = mixed(first, second, 0.25)
        self.assert_close(found.hips, (1, 1, 1.5))
        self.assertEqual(found.turns, {"head": (2, 9, 20, 20)})


class MannerTest(CloseTest):
    MORE = Stance(np.array([0.1, -0.2, 0.3]), {"head": (5, 6, 7, 8), "leftUpperArm": (9, 9, 9, 9)})

    def stance(self, shown: Motion, time: float) -> tuple[Stance, list[tuple[float, bool]]]:
        """Returns the stance with a manner, and what the manner was asked for."""
        asked = []

        def manner(time: float, *, walks: bool) -> Stance:
            asked.append((time, walks))
            return self.MORE

        return replace(performer(shown), manner=manner).stance(time), asked

    def test_a_manner_moves_the_hips_and_turns_the_loose_bones(self) -> None:
        shown = replace(nodding(4), loose=frozenset({"head", "hips"}))
        found, asked = self.stance(shown, 3.5)
        self.assertEqual(asked, [(3.5, False)])
        self.assertEqual(found.turns["head"], (9, 6, 7, 0))
        self.assertEqual(found.turns["leftUpperArm"], (0, 0, -25, 0))
        self.assert_close(found.hips, RIG.hips + lengths(0.1, -0.2, 0.3))
        _, walked = self.stance(replace(shown, speed=0.5), 1)
        self.assertEqual(walked, [(1, True)])

    def test_the_hips_stay_where_the_action_has_them_unless_they_are_loose(self) -> None:
        found, _ = self.stance(replace(nodding(4), loose=frozenset({"head"})), 1)
        self.assertEqual(found.turns["head"], (9, 6, 7, 0))
        self.assert_close(found.hips, RIG.hips)

    def test_an_action_without_loose_bones_is_played_as_it_is(self) -> None:
        found, asked = self.stance(nodding(4), 1)
        self.assertEqual((found.turns["head"], asked), ((4, 0, 0, 0), []))
        self.assert_close(found.hips, RIG.hips)
        loose = replace(nodding(4), loose=frozenset({"head"}))
        self.assertEqual(performer(loose).stance(1).turns["head"], (4, 0, 0, 0))

    def test_no_bone_goes_beyond_its_limits(self) -> None:
        limits = BONES["leftUpperArm"]
        self.assertEqual(further(limits, (1, 2, 3, 4), (4, 3, 2, 1)), (5, 5, 5, 5))
        for place, far in ((0, -500), (1, 500)):
            with self.subTest(far=far):
                self.assertEqual(
                    further(limits, (1, 2, 3, 4), (far, far, far, far)),
                    (limits.x[place], limits.y[place], limits.z[place], limits.twist[place]),
                )


class FaceTest(unittest.TestCase):
    def smiling(self, **shapes: float) -> Motion:
        return played(poses=[{"at": 0, "face": {"mouth/happy": 0}}, {"at": 2, "face": shapes}])

    def test_the_face_of_an_action_changes_with_its_poses(self) -> None:
        shown = performer(self.smiling(**{"mouth/happy": 0.8}))
        self.assertEqual(shown.face(0), {"mouth/happy": 0})
        self.assertEqual(shown.face(5), {"mouth/happy": 0.8})
        self.assertEqual(performer(STANDING).face(1), {})

    def test_one_face_goes_over_into_the_next_during_its_blend(self) -> None:
        shown = plan(
            Cue(0, self.smiling(**{"mouth/happy": 0.8}), 2, 0),
            Cue(3, played(poses=[{"at": 0, "face": {"eyes/half": 0.4}}]), 0, 1),
        )
        for time, happy, half in ((3.25, 0.84375 * 0.8, 0.15625 * 0.4), (3.5, 0.4, 0.2)):
            with self.subTest(time=time):
                found = shown.face(time)
                self.assertEqual(set(found), {"mouth/happy", "eyes/half"})
                self.assertAlmostEqual(found["mouth/happy"], happy)
                self.assertAlmostEqual(found["eyes/half"], half)
        self.assertEqual(shown.face(4), {"eyes/half": 0.4})


class FootTest(CloseTest):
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
        swing = played(poses=[{"at": 0, "hips": {"up": 0.1}, "turns": named}])
        shown = plan(Cue(0, swing, 0, 0), places=Course((3, -2), ()), headings=Course((90,), ()))
        expected = RIG.foot("right", RIG.hips + lengths(0, 0.1, 0), turns)
        x, y, z = expected.place
        found = shown.swung("right", 0)
        self.assert_close(found.place, (3 + z, y, -2 - x))
        self.assert_close(found.turned, turning((0, 90, 0, 0)) @ expected.turned)
        free = shown.foot("right", 0)
        self.assert_close(free.place, found.place)
        self.assert_close(free.turned, found.turned)

    def test_a_foot_on_the_ground_stays_there_while_the_character_moves_on(self) -> None:
        shown = plan(
            places=Course((0, 0), (Move(0, 2, 0, (0, 0), (1, 5)),)),
            headings=Course((0,), (Move(0, 2, 0, (0,), (90,)),)),
            steps={"left": (step(0, 0, 2, 2, x=0.5, z=2, yaw=30),)},
        )
        for time in (0, 1, 2):
            with self.subTest(time=time):
                foot = shown.foot("left", time)
                self.assert_close(foot.place, (0.5, SOLE.touch(0)[0], 2))
                self.assert_close(foot.turned, rotation(0, 30, 0))

    def test_a_foot_rolls_over_its_sole_in_the_direction_it_points(self) -> None:
        tipped = played(poses=[{"at": 0, "turns": {"leftFoot": {"x": 40}}}])
        shown = plan(Cue(0, tipped, 0, 0), steps={"left": (step(0, 0.5, 1, 2, x=1, z=3, yaw=30),)})
        for time, pitch in ((0, 40), (0.25, 20), (0.75, 0), (1.5, 20), (2, 40)):
            with self.subTest(time=time):
                height, rolled = SOLE.touch(pitch)
                foot = shown.foot("left", time)
                across, ahead = rolled * math.sin(math.pi / 6), rolled * math.cos(math.pi / 6)
                self.assert_close(foot.place, (1 + across, height, 3 + ahead))
                self.assert_close(foot.turned, rotation(pitch, 30, 0))

    def test_a_foot_in_the_air_leaves_and_lands_where_it_touches_the_ground(self) -> None:
        raised = played(poses=[{"at": 0, "turns": {"leftUpperLeg": {"x": -20}}}])
        steps = (step(0.5, 0.5, 0.75, 0.75, x=1), step(1.25, 1.25, 1.5, 1.5, z=2, arc=0.5))
        shown = plan(Cue(0, raised, 0, 0), steps={"left": steps})
        flat = SOLE.touch(0)[0]
        for name, time, expected in (
            ("before the first", 0.1, (1, flat, 0)),
            ("on the first", 0.6, (1, flat, 0)),
            ("just left", 0.75 + 1e-9, (1, flat, 0)),
            ("halfway", 1, (0.5, flat + 0.5, 1)),
            ("a quarter", 0.875, (0.84375, flat + 2 * 0.15625 * 0.84375, 0.3125)),
            ("just before landing", 1.25 - 1e-9, (0, flat, 2)),
            ("after the last", 1.9, (0, flat, 2)),
        ):
            with self.subTest(name):
                foot = shown.foot("left", time)
                np.testing.assert_allclose(foot.place, expected, atol=1e-7)
                np.testing.assert_allclose(foot.turned, np.eye(3), atol=1e-7)

    def test_a_foot_that_is_long_in_the_air_comes_down_during_the_last_half_second(self) -> None:
        steps = (step(0, 0, 1, 1, x=1), step(5, 5, 6, 6, z=2, arc=0.5))
        shown = plan(steps={"left": steps})
        flat = SOLE.touch(0)[0]
        for time, expected in (
            (1.5, (1, flat, 0)),
            (4.5, (1, flat, 0)),
            (4.75, (0.5, flat + 0.5, 1)),
        ):
            with self.subTest(time=time):
                self.assert_close(shown.foot("left", time).place, expected)


class PosedTest(CloseTest):
    def crouching(self, up: float) -> Stance:
        crouch = played(contacts=FEET, poses=[{"at": 0, "hips": {"up": up}}])
        return performer(crouch).stance(0)

    def feet(self, **moved: Array) -> dict[str, Foot]:
        return {
            side: Foot(RIG.places[f"{side}Foot"] + moved.get(side, 0), np.eye(3))
            for side in ("left", "right")
        }

    def test_the_hips_sink_as_far_as_the_leg_that_lacks_most(self) -> None:
        stance = self.crouching(0.5)
        self.assert_close(stance.hips, RIG.hips + lengths(0, 0.5, 0))
        feet = self.feet(left=lengths(0, 0, 0.3))
        found = posed(RIG, stance, feet)
        needed = [RIG.drop(side, stance.hips, foot, stance.turns) for side, foot in feet.items()]
        self.assertGreater(needed[0], needed[1])
        self.assertAlmostEqual(found.shift[1], LENGTH / 2 - needed[0])
        np.testing.assert_allclose(
            MADE.foot("left", found), MADE.surface["leftFoot"] + lengths(0, 0, 0.3), atol=1e-9
        )

    def test_a_foot_below_the_ground_is_put_on_it(self) -> None:
        found = posed(RIG, self.crouching(-0.2), self.feet(right=np.array([0, -0.05, 0])))
        np.testing.assert_allclose(MADE.foot("right", found), MADE.surface["rightFoot"], atol=1e-9)


class ShownTest(CloseTest):
    def test_a_character_that_stands_keeps_its_feet_where_they_are_at_rest(self) -> None:
        found = performer(STANDING).at(0)
        self.assertEqual((found.place, found.heading), ((0, 0), 0))
        self.assertAlmostEqual(found.posed.shift[0], 0)
        self.assertAlmostEqual(found.posed.shift[2], 0)
        self.assertLess(abs(found.posed.shift[1]), 0.002)
        for side in ("left", "right"):
            np.testing.assert_allclose(
                MADE.foot(side, found.posed), MADE.surface[f"{side}Foot"], atol=1e-9
            )
        self.assertEqual(found.posed.turns["leftUpperArm"], (0, 0, -25, 0))
        self.assertEqual(set(found.posed.turns), set(BONES))

    def in_scene(self, side: str, place: tuple[float, float], heading: float, pose: Posed) -> Array:
        x, z = place
        moved: Array = MADE.foot(side, pose) @ turning((0, heading, 0, 0)).T + [x, 0, z]
        return moved

    def test_a_foot_stands_where_its_step_says_wherever_the_character_is(self) -> None:
        steps = {
            "left": (step(0, 0, 9, 9, x=3.05, z=-2, yaw=80),),
            "right": (step(0, 0, 9, 9, x=2.95, z=-1.9, yaw=100),),
        }
        found = plan(places=Course((3, -2), ()), headings=Course((90,), ()), steps=steps).at(1)
        self.assertEqual((found.place, found.heading), ((3, -2), 90))
        for side, (one,) in steps.items():
            ankle = RIG.places[f"{side}Foot"]
            own = MADE.surface[f"{side}Foot"] - [ankle[0], 0, ankle[2]]
            expected = own @ turning((0, one.yaw, 0, 0)).T + [one.x, 0, one.z]
            np.testing.assert_allclose(
                self.in_scene(side, found.place, found.heading, found.posed), expected, atol=1e-9
            )

    def knee(self, yaw: float, turned: float) -> float:
        legs = played(poses=[{"at": 0, "turns": {"leftUpperLeg": {"y": turned}}}])
        steps = {"left": (step(0, 0, 9, 9, x=REST[0], z=REST[2], yaw=yaw),)}
        return plan(Cue(0, legs, 0, 0), steps=steps).at(0).posed.turns["leftUpperLeg"][1]

    def test_a_knee_follows_a_foot_that_points_further_aside_than_the_ankle_turns(self) -> None:
        for yaw, turned, expected in (
            (0, 0, 0),
            (10, 0, 0),
            (-10, 0, 0),
            (20, 0, 8),
            (-20, 0, -8),
            (20, 15, 15),
            (40, 10, 28),
            (60, 0, 40),
            (-60, 0, -30),
        ):
            with self.subTest(yaw=yaw, turned=turned):
                self.assertAlmostEqual(self.knee(yaw, turned), expected)

    def test_a_frame_is_the_same_in_any_seek_order(self) -> None:
        motions = {
            name: motion(load_action(name, TWO_LEGGED, SHELF), HANDS)
            for name in ("idle", "walk", "wave", "jump")
        }
        orders = [
            Order(0.5, motions["walk"], (0.4, -0.3), None),
            Order(1, motions["wave"], None, lambda _: 60),
            Order(3, motions["jump"], None, None),
        ]

        def made() -> Performer:
            rig = build().rig
            planner = Planner(rig, motions["idle"], 0, (0, 0), lambda _: 0)
            return Performer(rig, planner.plan(orders, 5))

        times = [frame / 25 for frame in range(125)]
        expected = {time: made().at(time) for time in times}
        random.Random(1).shuffle(times)  # noqa: S311
        again = made()
        for time in times:
            with self.subTest(time=time):
                self.assertEqual(again.at(time), expected[time])
