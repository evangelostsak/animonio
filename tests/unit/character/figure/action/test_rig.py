import itertools
import math
import unittest
from dataclasses import replace
from typing import ClassVar

import numpy as np

from animonio.character.figure.action.rig import (
    Foot,
    Leg,
    Sole,
    about,
    angles,
    apart,
    axis,
    brought,
    hull,
    rig,
    rotation,
    sole,
)
from animonio.character.figure.contract import Turn
from tests.unit.character.figure.action.bodies import SOLE, STILL, Array, build, turning

TURNS = [(10, 20, 30), (-75, 140, -35), (89, -170, 5), (0, 0, 0), (-20, 15, 90)]
DOWN = Sole(np.array([0.0]), np.array([0.0]), np.array([0.0]))


def leg(thigh: tuple[float, float, float], shin: tuple[float, float, float]) -> Leg:
    return Leg(np.zeros(3), np.array(thigh), np.array(shin), np.zeros((1, 3)), DOWN)


class CloseTest(unittest.TestCase):
    def assert_close(self, found: object, expected: object, message: object = None) -> None:
        np.testing.assert_allclose(
            np.array(found, dtype=float),
            np.array(expected, dtype=float),
            atol=1e-9,
            err_msg=str(message),
        )


class RotationTest(CloseTest):
    def test_a_turn_is_about_z_first_then_x_then_y(self) -> None:
        for x, y, z in TURNS:
            with self.subTest(x=x, y=y, z=z):
                self.assert_close(rotation(x, y, z), turning((x, y, z, 0)))

    def test_the_angles_of_a_rotation_are_found_again(self) -> None:
        for turned in TURNS:
            with self.subTest(turned=turned):
                self.assert_close(angles(rotation(*turned)), turned)

    def test_a_rotation_a_hair_beyond_a_right_angle_has_angles(self) -> None:
        for sine, x in ((1 + 1e-12, 90), (-1 - 1e-12, -90)):
            with self.subTest(x=x):
                turned = np.array([[1.0, 0, 0], [0, 0, -sine], [0, sine, 0]])
                self.assert_close(angles(turned)[0], x)

    def test_a_rotation_is_as_long_as_its_axis(self) -> None:
        quarter = math.pi / 2
        for name, vector, turned in (
            ("none", (0, 0, 0), STILL),
            ("x", (quarter, 0, 0), (90, 0, 0, 0)),
            ("y", (0, -quarter, 0), (0, -90, 0, 0)),
            ("z", (0, 0, quarter / 3), (0, 0, 30, 0)),
        ):
            with self.subTest(name):
                self.assert_close(about(np.array(vector, dtype=float)), turning(turned))
                self.assert_close(axis(turning(turned)), vector)

    def test_the_axis_of_any_rotation_leads_back_to_it(self) -> None:
        for turned in TURNS:
            with self.subTest(turned=turned):
                self.assert_close(about(axis(rotation(*turned))), rotation(*turned))


class SoleTest(CloseTest):
    def test_only_the_corners_of_the_lower_edge_remain(self) -> None:
        self.assertEqual(
            hull([(2, 0), (0, 0), (1, 0), (3, 1), (1, 5), (-1, 1), (0, 0), (2.5, 2)]),
            [(-1, 1), (0, 0), (2, 0), (3, 1)],
        )
        self.assertEqual(hull([(1, 1)]), [(1, 1)])
        self.assertEqual(hull([(0, 0), (1, -1), (2, -3), (3, 0)]), [(0, 0), (2, -3), (3, 0)])

    def test_a_flat_foot_stands_on_its_sole_without_moving(self) -> None:
        found = sole([(ahead, up - 0.06) for ahead, up in SOLE])
        self.assert_close(found.ahead, [-0.05, -0.04, 0.07, 0.1, 0.11])
        self.assert_close(found.touch(0), (0.06, 0))

    def test_a_foot_that_rolls_touches_the_ground_with_one_corner_after_the_other(self) -> None:
        corners = [(-3.0, 1.0), (0.0, -3.0), (4.0, -3.0), (7.0, 1.0)]
        found = sole(corners)
        self.assert_close(found.along, [-5, 0, 4, 9])
        for pitch, corner in ((-80, 0), (-30, 1), (30, 2), (80, 3)):
            with self.subTest(pitch=pitch):
                height, rolled = found.touch(pitch)
                ahead, up = corners[corner]
                _, below, before = rotation(pitch, 0, 0) @ [0, up, ahead]
                self.assert_close(height, -below)
                self.assert_close(rolled + before, found.along[corner])


class LegTest(CloseTest):
    def test_a_leg_is_as_long_as_its_parts(self) -> None:
        found = replace(leg((0, -3, 4), (0, -12, -5)), hip=np.array([1.0, 2, 3]))
        self.assertEqual(found.length, 18)
        self.assert_close(found.ankle, (1, -13, 2))

    def test_a_knee_that_is_bent_at_rest_straightens_only_as_far_as_it_turns(self) -> None:
        for name, thigh, shin, straight in (
            ("bent to the front", (0, -4, -3), (0, -4, 3), 2 * math.degrees(math.atan2(3, 4))),
            ("straight", (0, -4, 0), (0, -4, 0), 0),
            ("bent to the back", (0, -4, 3), (0, -4, -3), 0),
        ):
            with self.subTest(name):
                found = leg(thigh, shin)
                self.assertAlmostEqual(found.straight, straight)
                length = found.length if straight or not thigh[2] else 8
                self.assertAlmostEqual(found.longest, 0.998 * length)

    def test_both_turns_bring_the_ankle_to_its_target(self) -> None:
        for name, found in (
            ("straight", leg((0, -0.2, 0), (0, -0.2, 0))),
            ("crooked", leg((0.01, -0.22, 0.005), (-0.004, -0.18, -0.01))),
        ):
            for target in itertools.product((-0.05, 0, 0.04), (-0.32, -0.2), (-0.2, 0.1)):
                for yaw in (-20, 0, 35):
                    with self.subTest(name, target=target, yaw=yaw):
                        upper, lower = found.solve(np.array(target), yaw)
                        end = turning(upper) @ (found.thigh + turning(lower) @ found.shin)
                        self.assert_close(end, target)
                        self.assertEqual((upper[1], upper[3], lower[1:]), (yaw, 0, (0, 0, 0)))
                        self.assertTrue(0 < lower[0] < 180)
                        self.assertTrue(-180 <= upper[0] < 180)

    def test_a_leg_points_to_a_target_that_is_too_far_or_too_near(self) -> None:
        found = leg((0, -0.2, 0), (0, -0.2, 0))
        upper, lower = found.solve(np.array([0, 0, 0.9]), 0)
        self.assert_close((upper, lower), ((-90, 0, 0, 0), STILL))
        found = leg((0, -0.3, 0), (0, -0.1, 0))
        upper, lower = found.solve(np.array([0, -0.05, 0]), 0)
        self.assert_close(lower, (180, 0, 0, 0))
        self.assert_close(upper, STILL)

    def test_a_leg_leans_as_far_aside_as_it_can(self) -> None:
        found = leg((0, -0.2, 0), (0, -0.2, 0))
        for across, z in ((0.9, 90), (-0.9, -90)):
            with self.subTest(across=across):
                upper, _ = found.solve(np.array([across, 0, 0]), 0)
                self.assert_close(upper[2], z)

    def test_the_knee_does_not_bend_backwards(self) -> None:
        found = leg((0, -4, 3), (0, -4, -3))
        _, lower = found.solve(np.array([0, -9.9, 0]), 0)
        self.assertEqual(lower, STILL)


class FootTest(CloseTest):
    def test_a_foot_is_tipped_beyond_a_right_angle(self) -> None:
        for pitch in (-100, -20, 0, 45, 120):
            with self.subTest(pitch=pitch):
                self.assertAlmostEqual(Foot(np.zeros(3), rotation(pitch, 20, 0)).pitch, pitch)

    def test_the_way_from_one_foot_to_another_can_be_gone_in_part(self) -> None:
        one = Foot(np.array([1.0, 2, 3]), rotation(10, 20, 0))
        other = Foot(np.array([3.0, 2, -1]), rotation(10, 80, 0))
        way = apart(one, other)
        self.assert_close(way, (2, 0, -4, 0, math.radians(60), 0))
        there, half = brought(one, way), brought(one, way / 2)
        self.assert_close(there.place, other.place)
        self.assert_close(there.turned, other.turned)
        self.assert_close(half.place, (2, 2, 1))
        self.assert_close(half.turned, rotation(10, 50, 0))


class RigTest(CloseTest):
    turns: ClassVar[dict[str, Turn]] = {
        "hips": (12, -20, 8, 0),
        "leftUpperLeg": (-50, 10, 5, 0),
        "leftLowerLeg": (70, 0, 0, 0),
        "leftFoot": (-15, 5, 3, 0),
        "rightUpperLeg": (20, -8, -4, 0),
        "rightLowerLeg": (30, 0, 0, 0),
        "rightFoot": (10, 0, 0, 0),
    }

    def points(self, side: str, foot: Foot, scale: float) -> Array:
        made = build(scale)
        return np.asarray(
            (made.surface[f"{side}Foot"] - np.array(made.bones[f"{side}Foot"])) @ foot.turned.T
            + foot.place
        )

    def test_a_rig_measures_the_legs_and_the_surface_from_the_bones(self) -> None:
        made = build(2, thigh=1.5)
        found = made.rig
        left, right = found.legs["left"], found.legs["right"]
        self.assert_close(found.hips, (0, 1.14, 0))
        self.assert_close(left.hip, (0.12, -0.02, 0))
        self.assert_close(right.hip, (-0.12, -0.02, 0))
        self.assert_close(left.thigh, (0.008, -0.6, 0.008))
        self.assert_close(left.shin, (0.004, -0.4, -0.016))
        self.assert_close(found.hips + right.ankle, made.bones["rightFoot"])
        self.assert_close(left.sole.touch(0), (0.12, 0))
        self.assertAlmostEqual(found.leg_length, left.length)
        self.assert_close(
            self.points("left", Foot(found.hips + left.ankle, np.eye(3)), 2)[:, 1].min(), 0
        )

    def test_the_leg_length_is_the_mean_of_both_legs(self) -> None:
        found = build().rig
        longer = replace(found.legs["left"], thigh=2 * found.legs["left"].thigh)
        mean = (longer.length + found.legs["right"].length) / 2
        other = replace(found, legs=found.legs | {"left": longer})
        self.assertAlmostEqual(other.leg_length, mean)

    def test_a_character_without_a_surface_stands_below_its_ankles(self) -> None:
        found = rig(build().bones, {})
        self.assert_close(found.legs["left"].sole.touch(0), (0.06, 0))
        self.assert_close(found.legs["right"].foot, [(0, -0.06, 0)])
        self.assert_close(found.seat["hips"], [(0, 0, 0)])
        self.assertEqual(list(found.seat), ["hips", "leftUpperLeg", "rightUpperLeg"])

    def test_a_foot_follows_the_hips_and_every_bone_of_its_leg(self) -> None:
        made = build()
        hips = np.array([0.1, 0.4, -0.2])
        shift = tuple(hips - np.array(made.bones["hips"]))
        for side in ("left", "right"):
            with self.subTest(side):
                foot = made.rig.foot(side, hips, self.turns)
                self.assert_close(
                    self.points(side, foot, 1), made.points(f"{side}Foot", shift, self.turns)
                )

    def test_the_turns_of_a_leg_put_the_foot_where_it_has_to_be(self) -> None:
        found = build().rig
        hips = np.array([0.02, 0.4, -0.05])
        for side in ("left", "right"):
            with self.subTest(side):
                place = np.array([0.07 if side == "left" else -0.05, 0.08, 0.1])
                wanted = Foot(place, rotation(25, 12, 4))
                turns = found.leg_turns(side, hips, wanted, self.turns)
                self.assertEqual(set(turns), {f"{side}UpperLeg", f"{side}LowerLeg", f"{side}Foot"})
                self.assertEqual(turns[f"{side}UpperLeg"][1], self.turns[f"{side}UpperLeg"][1])
                self.assertEqual(turns[f"{side}Foot"][3], 0)
                reached = found.foot(side, hips, self.turns | turns)
                self.assert_close(reached.place, wanted.place)
                self.assert_close(reached.turned, wanted.turned)

    def test_the_hips_sink_only_as_far_as_the_longer_way_needs(self) -> None:
        found = build().rig
        leg = found.legs["left"]
        start = found.hips + rotation(0, 0, 10) @ leg.hip
        waist: Turn = (0, 0, 10, 0)
        near = Foot(start - [0, 0.9 * leg.longest, 0], np.eye(3))
        self.assertEqual(found.drop("left", found.hips, near, waist), 0)
        side = 0.6 * leg.longest
        for aside in ([side, 0, 0], [0, 0, -side]):
            with self.subTest(aside=aside):
                far = Foot(start - [0, leg.longest, 0] + aside, np.eye(3))
                sinks = found.drop("left", found.hips, far, waist)
                self.assertAlmostEqual(sinks, 0.2 * leg.longest)
        lost = Foot(start - [0.3, 0.1, 0.4], np.eye(3))
        self.assertAlmostEqual(found.drop("left", found.hips, lost, waist), 0.1)

    def test_a_foot_is_lifted_out_of_the_ground_and_not_out_of_the_air(self) -> None:
        found = build().rig
        tilted = rotation(10, 0, 25)
        deep = found.landed("left", Foot(np.array([0.1, 0.0, 0.2]), tilted))
        self.assert_close((deep.place[0], deep.place[2]), (0.1, 0.2))
        self.assert_close(deep.turned, tilted)
        self.assert_close(self.points("left", deep, 1)[:, 1].min(), 0)
        high = found.landed("left", Foot(np.array([0.1, 0.5, 0.2]), tilted))
        self.assert_close(high.place, (0.1, 0.5, 0.2))

    def test_the_seat_is_as_high_as_its_lowest_point(self) -> None:
        made = build()
        found = made.rig
        upright = dict.fromkeys(self.turns, STILL)
        self.assertAlmostEqual(found.seat_height(upright), 0.06)
        for name, turned in (
            ("hips", (-40, 0, 10, 0)),
            ("leftUpperLeg", (-100, 0, 30, 0)),
            ("rightUpperLeg", (60, 0, 0, 0)),
        ):
            with self.subTest(name):
                turns: dict[str, Turn] = upright | {name: turned}
                height = found.seat_height(turns)
                shift = (0, height - made.bones["hips"][1], 0)
                lowest = min(
                    made.points(bone, shift, turns)[:, 1].min()
                    for bone in ("hips", "leftUpperLeg", "rightUpperLeg")
                )
                self.assertAlmostEqual(lowest, 0)
