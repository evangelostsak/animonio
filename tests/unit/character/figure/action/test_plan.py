import itertools
import math
from collections.abc import Sequence
from dataclasses import replace
from typing import Any
from unittest import mock

import numpy as np

from animonio.character.figure.action import plan
from animonio.character.figure.action.files import load_action
from animonio.character.figure.action.motion import Motion, Touch, motion, track
from animonio.character.figure.action.plan import (
    Order,
    Planner,
    alone,
    aside,
    direction,
    foothold,
)
from animonio.character.figure.action.play import Cue, Move, Performer, Plan, Ride, Step
from animonio.character.figure.action.travel import Route, Trip, trip
from animonio.character.figure.contract import BONES, FOUR_LEGGED, SIDES, SKELETONS, TWO_LEGGED
from tests.unit.character.figure.action.bodies import (
    HANDS,
    SHELF,
    Array,
    Build,
    build,
    dog,
    given,
    turning,
)
from tests.unit.character.figure.action.test_motion import contact, played
from tests.unit.character.figure.action.test_rig import CloseTest

RIG = build().rig
LENGTH = RIG.leg_length
ANKLES = {side: RIG.places[f"{side}Foot"] for side in SIDES}
NEVER, ALWAYS = -math.inf, math.inf
PAWS = SKELETONS[FOUR_LEGGED].feet


def legs(at: float, left: float, right: float, **hips: float) -> dict[str, Any]:
    turns = {"leftUpperLeg": {"y": left}, "rightUpperLeg": {"y": right}}
    return {"at": at, "turns": turns, "hips": hips or None}


def both(*times: float) -> list[dict[str, Any]]:
    return [contact(f"{side}Foot", *times) for side in SIDES]


MOTIONS = {
    "idle": played(
        loop=True, contacts=both(0, 0, 2, 2), poses=[legs(0, 4, -6, up=0), legs(1, 14, -16, up=0.1)]
    ),
    "wave": played(seconds=1, contacts=both(0, 0, 1, 1), poses=[legs(0, 2, 2)]),
    "sway": played(loop=True, seconds=1, contacts=both(0, 0, 1, 1), poses=[legs(0, 3, 3)]),
    "hop": played(
        contacts=[
            contact("leftFoot", 0, 0, 0.25, 0.5),
            contact("leftFoot", 1, 1.25, 2, 2, left=0.5, ahead=0.25),
            contact("rightFoot", 0, 0, 0.5, 0.75),
            contact("rightFoot", 1, 1.5, 2, 2),
        ],
        poses=[legs(0, 0, 0), legs(1, 1, 5), legs(2, 9, 5)],
    ),
    "dance": played(
        loop=True,
        contacts=[contact("leftFoot", 0, 0, 1.5, 1.75), contact("rightFoot", 1, 1.25, 2.5, 2.75)],
    ),
    "sit": played(
        stays=True,
        seconds=1,
        contacts=[*both(0, 0, 1, 1), contact("hips", 0.5, 1, 1, 1)],
        poses=[legs(0, 0, 0, up=0), legs(1, 0, 0, up=-0.4)],
    ),
    "walk": played(
        loop=True,
        mirrored=True,
        seconds=0.5,
        speed=1,
        contacts=[contact("leftFoot", 0, 0.125, 0.5, 0.625)],
        poses=[legs(0, 2, 0), legs(0.25, 6, 0)],
    ),
    "stroll": played(
        loop=True,
        mirrored=True,
        seconds=1,
        speed=0.5,
        contacts=[contact("leftFoot", 0, 0.25, 1, 1.25)],
    ),
    "kneel": played(
        stays=True,
        contacts=[
            contact("leftFoot", 0, 0, 0.5, 0.75),
            contact("leftFoot", 1, 1.5, 2, 2),
            contact("rightFoot", 0, 0, 2, 2),
        ],
    ),
}
LIBRARY = {
    name: motion(load_action(name, TWO_LEGGED, SHELF), HANDS)
    for name in ("idle", "walk", "run", "wave", "sit", "jump", "celebrate")
}


def ahead(_: object) -> float:
    return 0


def order(
    starts: float,
    name: str | None = None,
    goal: tuple[float, float] | None = None,
    face: float | None = None,
    *,
    motions: dict[str, Motion] = MOTIONS,
) -> Order:
    aim = None if face is None else lambda _: face
    return Order(starts, None if name is None else motions[name], goal, aim)


def planner(**fields: Any) -> Planner:
    given: dict[str, Any] = {
        "rig": RIG,
        "idle": MOTIONS["idle"],
        "since": 0.5,
        "place": (0, 0),
        "face": ahead,
        **fields,
    }
    return Planner(**given)


def planned(*orders: Order, until: float = 20, **fields: Any) -> Plan:
    return planner(**fields).plan(orders, until)


def begun(name: str = "idle", **fields: Any) -> Planner:
    """Returns a planner whose character already does something at the start."""
    made = planner(**fields)
    made.begin([order(0, name)])
    return made


def straight(moves: Sequence[Move | Ride]) -> list[Move]:
    return [move for move in moves if isinstance(move, Move)]


class PlanTest(CloseTest):
    def assert_cues(self, found: Sequence[Cue], *expected: tuple[str, float, float, float]) -> None:
        names = [
            next(name for name, shown in MOTIONS.items() if shown is cue.motion) for cue in found
        ]
        self.assertEqual(names, [name for name, *_ in expected])
        times = [(cue.starts, cue.since, cue.blend) for cue in found]
        self.assert_close(times, [rest for _, *rest in expected])

    def assert_times(self, steps: Sequence[Step], *expected: tuple[float, ...]) -> None:
        self.assert_close(
            [(step.starts, step.flat, step.rises, step.ends) for step in steps], expected
        )

    def assert_stands(self, step: Step, side: str, place: tuple[float, float, float]) -> None:
        """Args:
        step: where a foot rests.
        side: the side of the foot.
        place: where the character is in the way of idle, in metres, and its heading.
        """
        x, z, heading = place
        across, _, front = turning((0, heading, 0, 0)) @ ANKLES[side]
        yaw = heading + {"left": 4, "right": -6}[side]
        self.assert_close((step.x, step.z, step.yaw), (x + across, z + front, yaw))


class PlaceTest(PlanTest):
    def test_a_direction_is_measured_from_the_viewer_to_the_right(self) -> None:
        for end, degrees in (
            ((1, 4), 0),
            ((3, 2), 90),
            ((1, 0), 180),
            ((-1, 2), -90),
            ((3, 4), 45),
        ):
            with self.subTest(end=end):
                self.assertAlmostEqual(direction((1, 2), end), degrees)

    def test_a_foot_points_as_far_aside_as_its_leg(self) -> None:
        self.assertEqual(aside(RIG, MOTIONS["idle"], "left", 1), 14)
        self.assertEqual(aside(RIG, MOTIONS["idle"], "right", 0), -6)

    def test_a_foot_stands_where_the_character_and_the_action_put_it(self) -> None:
        x, _, z = ANKLES["left"]
        touch = Touch(1, 2, 3, 4, 0.5, -0.25)
        across, front = x + LENGTH / 2, z - LENGTH / 4
        for heading, place in ((0, (across, front)), (90, (front, -across))):
            with self.subTest(heading=heading):
                step = foothold(RIG, "left", touch, 10, (3, -2, heading))
                self.assertEqual((step.starts, step.flat, step.rises, step.ends), (1, 2, 3, 4))
                self.assertEqual((step.yaw, step.arc), (heading + 10, 0))
                self.assert_close((step.x, step.z), (3 + place[0], place[1] - 2))

    def test_an_action_alone_moves_on_at_its_speed(self) -> None:
        plan = alone(RIG, MOTIONS["walk"])
        self.assert_cues(plan.cues, ("walk", -1, 0, 0))
        self.assert_cues(alone(RIG, MOTIONS["hop"]).cues, ("hop", 0, 0, 0))
        self.assertEqual((plan.headings.at(1), plan.aims), ((0,), ()))
        for time in (-1, 0, 0.5, 1, 2):
            with self.subTest(time=time):
                self.assert_close(plan.places.at(time), (0, LENGTH * time))
        x, _, z = ANKLES["left"]
        self.assertEqual(len(plan.steps["left"]), 3)
        _, step, _ = plan.steps["left"]
        self.assert_times([step], (0, 0.125, 0.5, 0.625))
        yaw = MOTIONS["walk"].turn("leftUpperLeg", 0.3125)[1]
        self.assertNotEqual(yaw, 0)
        self.assert_close((step.x, step.z, step.yaw), (x, z + 0.3125 * LENGTH, yaw))

    def test_a_slow_gait_alone_covers_less_ground(self) -> None:
        plan = alone(RIG, MOTIONS["stroll"])
        self.assertEqual(plan.places.begins, (0, 0))
        for time in (-2, 0, 1, 4):
            with self.subTest(time=time):
                self.assert_close(plan.places.at(time), (0, 0.5 * LENGTH * time))

    def test_an_action_without_a_foot_on_the_ground_has_no_steps(self) -> None:
        self.assertEqual(alone(RIG, played()).steps, {"left": (), "right": ()})


class TowardsTest(PlanTest):
    def towards(self, now: float, wanted: float) -> float:
        return planner(face=lambda _: now).towards(wanted)

    def test_a_character_turns_the_shorter_way_or_past_the_viewer(self) -> None:
        for now, wanted, expected in (
            (0, 90, 90),
            (0, -100, -100),
            (90, -90, -90),
            (-90, 90, 90),
            (170, -170, 190),
            (-160, 30, 30),
            (-105, 105, 105),
            (-106, 105, -255),
            (105, -105, -105),
            (350, 0, 360),
            (30, 30, 30),
            (12, 162, 162),
        ):
            with self.subTest(now=now, wanted=wanted):
                self.assertAlmostEqual(self.towards(now, wanted), expected)


class StartTest(PlanTest):
    def test_a_character_stands_in_idle_from_the_first_frame(self) -> None:
        asked: list[object] = []

        def face(place: object) -> float:
            asked.append(place)
            return 30

        plan = planned(place=(1, -2), face=face)
        self.assertEqual(set(asked), {(1, -2)})
        self.assert_cues(plan.cues, ("idle", 0, 0.5, 0))
        self.assertEqual((plan.places.at(5), plan.headings.at(5)), ((1, -2), (30,)))
        self.assertEqual((plan.places.moves, plan.headings.moves, plan.aims), ((), (), ()))
        for side, steps in plan.steps.items():
            self.assert_times(steps, (NEVER, NEVER, ALWAYS, ALWAYS))
            self.assert_stands(steps[0], side, (1, -2, 30))
            self.assertEqual(steps[0].arc, 0)

    def test_what_is_asked_at_the_start_is_already_done(self) -> None:
        for name, starts, since in (("wave", 0, 0), ("sit", -1, 0), ("idle", 0, 0.5)):
            with self.subTest(name):
                plan = planned(order(0, face=-40), order(0, name), until=0.9)
                self.assert_cues(plan.cues, (name, starts, since, 0))
                self.assertEqual((plan.headings.at(0), plan.headings.moves), ((-40,), ()))

    def test_a_character_that_walks_first_already_faces_its_way(self) -> None:
        plan = planned(order(0, face=-40), order(0, "walk", (1, 0)), until=0.2)
        self.assert_cues(plan.cues[:2], ("idle", 0, 0.5, 0), ("walk", 0, 1, 0.35))
        self.assertEqual(plan.headings.at(0), (90,))
        self.assertEqual([aim for _, aim in plan.aims], [-40])

    def test_the_first_order_starts_when_it_is_asked(self) -> None:
        self.assertEqual([cue.starts for cue in planned(order(0.5, "wave")).cues], [0, 0.5, 1.5])

    def test_nothing_starts_at_the_end_of_the_scene_or_later(self) -> None:
        orders = [order(1, "sway"), order(2, "wave"), order(2.5, "sit")]
        self.assertEqual(len(planned(*orders, until=2).cues), 2)
        self.assertEqual(len(planned(*orders, until=2.5).cues), 3)


class ChangeTest(PlanTest):
    def test_a_change_takes_longer_the_further_the_hips_go(self) -> None:
        made = begun("sit")
        self.assertAlmostEqual(made.start(MOTIONS["wave"], 3), 0.35 + 0.9 * 0.4)
        self.assertAlmostEqual(made.start(MOTIONS["idle"], 4), 0.35 + 0.9 * 0.05)
        self.assert_cues(made.cues[1:], ("wave", 3, 0, 0.71), ("idle", 4, 0.5, 0.395))

    def test_an_action_that_plays_once_goes_over_to_idle_and_one_that_lasts_does_not(self) -> None:
        self.assert_cues(
            planned(order(1, "wave")).cues,
            ("idle", 0, 0.5, 0),
            ("wave", 1, 0, 0.35 + 0.9 * 0.05),
            ("idle", 2, 0.5, 0.35 + 0.9 * 0.05),
        )
        self.assertEqual(len(planned(order(1, "wave"), until=2.1).cues), 3)
        self.assertEqual(len(planned(order(1, "wave"), until=2).cues), 2)
        for name in ("sit", "sway"):
            with self.subTest(name):
                self.assertEqual(len(planned(order(1, name)).cues), 2)

    def test_an_order_waits_for_the_end_of_an_action_only_if_it_ends_before(self) -> None:
        cues = planned(order(1, "wave"), order(2.5, "sway")).cues
        self.assertEqual([cue.starts for cue in cues], [0, 1, 2, 2.5])
        cues = planned(order(1, "wave"), order(2, "sway")).cues
        self.assertEqual([cue.starts for cue in cues], [0, 1, 2])
        cues = planned(order(1, "wave"), order(1.5, "sway")).cues
        self.assertEqual([cue.starts for cue in cues], [0, 1, 1.5])


class RestTest(PlanTest):
    def test_a_character_that_stands_can_do_something_else_at_once(self) -> None:
        made = begun()
        self.assertEqual(made.rest(3.3), 3.3)
        self.assertEqual([len(steps) for steps in made.steps.values()], [1, 1])

    def test_an_action_that_is_already_done_leaves_the_feet_at_rest(self) -> None:
        self.assertEqual(begun("kneel").rest(3), 3)

    def test_a_jump_is_over_when_both_feet_rest(self) -> None:
        made = begun(place=(1, 2), face=lambda _: 90)
        made.start(MOTIONS["hop"], 3)
        self.assertAlmostEqual(made.rest(3.9), 4.5)
        left, right = made.steps["left"], made.steps["right"]
        self.assert_times(left, (NEVER, NEVER, 3.25, 3.5), (4, 4.25, ALWAYS, ALWAYS))
        self.assert_times(right, (NEVER, NEVER, 3.5, 3.75), (4, 4.5, ALWAYS, ALWAYS))
        self.assert_stands(left[0], "left", (1, 2, 90))
        x, _, z = ANKLES["left"]
        yaw = 90 + MOTIONS["hop"].turn("leftUpperLeg", 1.625)[1]
        self.assert_close(
            (left[1].x, left[1].z, left[1].yaw),
            (1 + z + LENGTH / 4, 2 - x - LENGTH / 2, yaw),
        )
        self.assertAlmostEqual(right[1].yaw, 95)

    def test_a_dance_goes_on_until_it_is_interrupted(self) -> None:
        made = begun("dance")
        self.assertAlmostEqual(made.rest(5.6), 6)
        self.assert_times(
            made.steps["left"],
            (NEVER, NEVER, 1.5, 1.75),
            (2, 2, 3.5, 3.75),
            (4, 4, 5.5, 5.75),
            (6, 6, ALWAYS, ALWAYS),
        )
        self.assert_times(
            made.steps["right"],
            (NEVER, NEVER, 0.5, 0.75),
            (1, 1.25, 2.5, 2.75),
            (3, 3.25, 4.5, 4.75),
            (5, 5.25, ALWAYS, ALWAYS),
        )

    def test_a_dance_in_a_scene_takes_its_steps_until_the_end(self) -> None:
        plan = planned(order(1, "dance"), until=3)
        self.assert_times(plan.steps["left"], (NEVER, NEVER, 2.5, 2.75), (3, 3, ALWAYS, ALWAYS))

    def test_a_character_gets_up_before_it_moves_its_feet(self) -> None:
        made = begun("sit")
        self.assertAlmostEqual(made.upright(3), 3 + 0.9 * 0.45)
        self.assert_cues(made.cues, ("sit", -1, 0, 0), ("idle", 3, 0.5, 0.35 + 0.9 * 0.45))
        self.assertEqual(made.upright(4), 4)


class TurnTest(PlanTest):
    def test_the_feet_step_in_turn_and_start_on_the_side_it_turns_to(self) -> None:
        made = begun(place=(1, 2))
        self.assertAlmostEqual(made.turn(3, 90), 3.68)
        self.assertEqual((made.heading, made.place), (90, (1, 2)))
        (move,) = straight(made.headings)
        self.assertEqual((move.starts, move.ramp, move.begins, move.ends), (3, 0.2, (0,), (90,)))
        self.assertAlmostEqual(move.lasts, 0.68)
        left, right = made.steps["left"], made.steps["right"]
        self.assert_times(
            left, (NEVER, NEVER, 3, 3), (3.2, 3.2, 3.48, 3.48), (3.68, 3.68, ALWAYS, ALWAYS)
        )
        self.assert_times(right, (NEVER, NEVER, 3.24, 3.24), (3.44, 3.44, ALWAYS, ALWAYS))
        (halfway,) = move.at(3.34)
        self.assert_stands(left[1], "left", (1, 2, halfway))
        self.assert_stands(left[2], "left", (1, 2, 90))
        self.assert_stands(right[1], "right", (1, 2, 90))
        self.assert_close(
            [step.arc for step in (*left, *right)], [0, *[0.1 * LENGTH] * 2, 0, 0.1 * LENGTH]
        )

    def test_a_small_turn_to_the_other_side_takes_two_steps(self) -> None:
        made = begun()
        self.assertAlmostEqual(made.turn(1, -48), 1.44)
        self.assert_times(made.steps["right"], (NEVER, NEVER, 1, 1), (1.2, 1.2, ALWAYS, ALWAYS))
        self.assert_times(
            made.steps["left"], (NEVER, NEVER, 1.24, 1.24), (1.44, 1.44, ALWAYS, ALWAYS)
        )
        self.assert_stands(made.steps["right"][1], "right", (0, 0, -48))

    def test_a_turn_to_no_side_is_one_step_with_the_right_foot(self) -> None:
        made = begun()
        self.assertAlmostEqual(made.turn(1, 0), 1.2)
        self.assertEqual([len(made.steps[side]) for side in ("left", "right")], [1, 2])


class WalkTest(PlanTest):
    def test_the_last_steps_stand_side_by_side_at_the_goal(self) -> None:
        made = begun(place=(1, 2))
        way = 2.0625 * LENGTH
        self.assertAlmostEqual(made.walk(3, (1, 2 + way), 0, MOTIONS["walk"]), 5.625)
        self.assertEqual((made.place, made.heading), ((1, 2 + way), 0))
        self.assert_cues(
            made.cues,
            ("idle", 0, 0.5, 0),
            ("walk", 3, 1, 0.35),
            ("idle", 5.5, 0.5, made.cues[2].blend),
        )
        (move,) = straight(made.places)
        self.assertEqual((move.starts, move.ramp), (3, 0.5))
        self.assertAlmostEqual(move.lasts, 2.5625)
        self.assertEqual((move.begins, move.ends), ((1, 2), (1, 2 + way)))
        (turn,) = straight(made.headings)
        self.assertEqual((turn.starts, turn.ramp), (3, 0.5))
        self.assertAlmostEqual(turn.lasts, 1.0625)
        left, right = made.steps["left"], made.steps["right"]
        self.assert_times(
            right,
            (NEVER, NEVER, 3, 3.125),
            (3.5, 3.625, 4, 4.125),
            (4.5, 4.625, 5, 5.125),
            (5.5, 5.625, ALWAYS, ALWAYS),
        )
        self.assert_times(
            left,
            (NEVER, NEVER, 3.5, 3.625),
            (4, 4.125, 4.5, 4.625),
            (5, 5.125, ALWAYS, ALWAYS),
        )
        for side, step in (("left", left[2]), ("right", right[3])):
            self.assert_stands(step, side, (1, 2 + way, 0))
        x, _, z = ANKLES["left"]
        _, reached = move.at(4.3125)
        yaw = MOTIONS["walk"].turn("leftUpperLeg", 0.3125)[1]
        self.assertGreater(yaw, 5)
        self.assert_close((left[1].x, left[1].z, left[1].yaw), (1 + x, reached + z, yaw))

    def test_a_way_that_ends_exactly_with_a_step_takes_no_other(self) -> None:
        made = begun()
        self.assertAlmostEqual(made.walk(3, (0, 2.0625 * LENGTH), 0, MOTIONS["walk"]), 5.625)

    def test_a_way_that_is_a_little_longer_takes_another_step(self) -> None:
        made = begun()
        self.assertAlmostEqual(made.walk(3, (0, 2.07 * LENGTH), 0, MOTIONS["walk"]), 6.125)
        self.assertEqual([len(steps) for steps in made.steps.values()], [4, 4])

    def test_the_foot_on_the_side_it_turns_to_leads(self) -> None:
        made = begun()
        made.walk(3, (1, 0), 10, MOTIONS["walk"])
        self.assertEqual(made.cues[1].since, 0.5)
        self.assertEqual((made.steps["left"][0].rises, made.steps["right"][0].rises), (3, 3.5))
        (turn,) = straight(made.headings)
        self.assertEqual((turn.begins, turn.ends), ((0,), (10,)))
        (first,) = turn.at(3.8125)
        self.assertLess(first, 10)
        step = made.steps["left"][1]
        self.assertAlmostEqual(step.yaw, first + aside(RIG, MOTIONS["walk"], "left", 0.3125))

    def go(self, now: float) -> tuple[Planner, Move]:
        """Returns a walk to the right by a character that faces another way before."""
        made = begun(face=lambda _: now)
        made.go(1, (1, 0), MOTIONS["walk"])
        return made, straight(made.places)[0]

    def test_a_character_looks_where_it_goes_and_turns_there_first(self) -> None:
        for now, aims, starts, turns in (
            (90, [], 1, 1),
            (88, [], 1, 1),
            (87.9, [(1, 90)], 1.15, 1),
            (75, [(1, 90)], 1.15, 1),
            (74.9, [(1, 90)], 1.59, 2),
            (106, [(1, 90)], 1.59, 2),
        ):
            with self.subTest(now=now):
                made, way = self.go(now)
                self.assertEqual(made.aims, aims)
                self.assertAlmostEqual(way.starts, starts)
                self.assertEqual(len(made.headings), turns)
                self.assertEqual((made.heading, made.place), (90, (1, 0)))
                self.assertEqual(made.arrived, made.turned)
                last = max(steps[-1].flat for steps in made.steps.values())
                self.assertEqual(made.arrived, last)

    def test_a_character_gets_up_before_it_walks(self) -> None:
        made = begun("sit", face=lambda _: 90)
        made.go(1, (1, 0), MOTIONS["walk"])
        self.assert_cues(made.cues[1:3], ("idle", 1, 0.5, 0.755), ("walk", 1.405, 1, 0.35))

    def test_a_character_ends_its_jump_before_it_walks(self) -> None:
        plan = planned(order(1, "hop"), order(1.5, "walk", (0, 1)))
        self.assertEqual([cue.starts for cue in plan.cues[:3]], [0, 1, 2.5])


class OrderTest(PlanTest):
    def test_a_turn_begins_with_the_eyes_and_keeps_the_action_that_goes_on(self) -> None:
        plan = planned(order(1, "sway"), order(2, face=40))
        self.assert_cues(plan.cues, ("idle", 0, 0.5, 0), ("sway", 1, 0, plan.cues[1].blend))
        self.assertEqual(plan.aims, ((2, 40),))
        (move,) = plan.headings.moves
        self.assertAlmostEqual(move.starts, 2.15)

    def test_a_turn_during_a_wave_does_not_end_it(self) -> None:
        plan = planned(order(1, "wave"), order(1.5, face=40))
        self.assertEqual([cue.starts for cue in plan.cues], [0, 1, 2])

    def test_a_direction_that_is_already_taken_changes_nothing(self) -> None:
        for degrees, turns in ((2, 0), (2.1, 1)):
            with self.subTest(degrees=degrees):
                plan = planned(order(1, "hop"), order(1.5, face=degrees), until=1.6)
                self.assertEqual(len(plan.headings.moves), turns)
                self.assertEqual(len(plan.aims), turns)

    def test_a_gesture_starts_with_the_turn(self) -> None:
        plan = planned(order(1, "wave", face=40))
        self.assertEqual([cue.starts for cue in plan.cues], [0, 1, 2])
        (move,) = plan.headings.moves
        self.assertAlmostEqual(move.starts, 1.15)
        after = planned(order(1, "wave", face=40), order(1.2, "hop"))
        self.assertAlmostEqual(after.cues[2].starts, 1.59)

    def test_an_action_that_moves_the_feet_follows_the_turn(self) -> None:
        plan = planned(order(1, "hop", face=40))
        self.assertAlmostEqual(plan.headings.moves[0].starts, 1.15)
        self.assertAlmostEqual(plan.cues[1].starts, 1.59)
        self.assertEqual(plan.aims, ((1, 40),))

    def test_a_character_that_sits_gets_up_to_turn_and_sits_down_again(self) -> None:
        plan = planned(order(0, "sit"), order(1, face=40))
        self.assert_cues(
            plan.cues,
            ("sit", -1, 0, 0),
            ("idle", 1, 0.5, 0.755),
            ("sit", 1.405 + 0.15 + 0.44, 0, plan.cues[2].blend),
        )
        self.assertAlmostEqual(plan.headings.moves[0].starts, 1.555)

    def test_a_jump_is_not_repeated_after_a_turn(self) -> None:
        plan = planned(order(1, "hop"), order(1.5, face=40))
        self.assert_cues(
            plan.cues,
            ("idle", 0, 0.5, 0),
            ("hop", 1, 0, plan.cues[1].blend),
            ("idle", 2.5, 0.5, plan.cues[2].blend),
        )
        self.assertEqual(plan.aims, ((2.5, 40),))

    def test_an_order_waits_for_the_turn_before_it_unless_the_feet_can_stay(self) -> None:
        for later, starts in (
            (order(1.2, face=-40), 1.59),
            (order(1.2, "hop"), 1.59),
            (order(1.2, "wave"), 1.2),
            (order(1.2, "wave", face=-40), 1.59),
        ):
            with self.subTest(later=later):
                plan = planned(order(1, face=40), later)
                found = plan.aims[1][0] if later.face else plan.cues[1].starts
                self.assertAlmostEqual(found, starts)

    def test_nothing_starts_before_what_was_asked_earlier(self) -> None:
        plan = planned(order(1, "hop"), order(1.5, "sway"), order(1.7, "wave"))
        self.assertEqual([cue.starts for cue in plan.cues], [0, 1, 2.5, 2.5, 3.5])

    def test_a_direction_that_is_asked_on_arrival_is_taken_at_once(self) -> None:
        walk = order(1, "walk", (1, 0))
        arrived = planned(walk).aims[1][0]
        self.assertEqual(
            [aim for _, aim in planned(walk, order(arrived, face=120)).aims], [90, 120]
        )

    def test_a_character_faces_its_way_and_then_where_it_faced_before(self) -> None:
        plan = planned(order(1, "walk", (1, 0)))
        self.assertEqual([aim for _, aim in plan.aims], [90, 0])
        arrived = plan.aims[1][0]
        self.assert_close(plan.places.at(arrived), (1, 0))
        self.assertEqual((plan.headings.at(arrived), plan.headings.at(20)), ((90,), (0,)))
        first, second, back = plan.headings.moves
        self.assertAlmostEqual(first.starts, 1.15)
        self.assertAlmostEqual(back.starts, arrived + 0.15)
        self.assertGreater(second.starts, first.starts)

    def test_a_character_faces_where_it_is_told_once_it_is_there(self) -> None:
        plan = planned(order(1, "walk", (1, 0), face=180))
        self.assertEqual([aim for _, aim in plan.aims], [90, 180])

    def test_a_direction_depends_on_where_the_character_is_then(self) -> None:
        def to_the_middle(place: tuple[float, float]) -> float:
            return direction(place, (0, 3))

        plan = planned(order(1, "walk", (3, 0)), face=to_the_middle)
        self.assertEqual([round(aim) for _, aim in plan.aims], [90, -45])

    def test_a_character_that_goes_on_does_not_turn_in_between(self) -> None:
        for later in (order(2, "walk", (2, -1)), order(2, face=120)):
            with self.subTest(later=later):
                plan = planned(order(1, "walk", (1, 0)), later)
                self.assertNotEqual(plan.aims[1][1], 0)
        waving = planned(order(1, "walk", (1, 0)), order(2, "wave"))
        self.assertEqual(waving.aims[1][1], 0)
        late = planned(order(1, "walk", (1, 0)), order(15, face=120))
        self.assertEqual([aim for _, aim in late.aims], [90, 0, 120])
        before = planned(order(0.5, face=30), order(1, "walk", (1, 0)))
        self.assertEqual([aim for _, aim in before.aims], [30, 90, 30])

    def test_a_character_waits_for_its_walk_before_it_goes_on(self) -> None:
        plan = planned(order(1, "walk", (0, 1)), order(1.5, "walk", (0, 2)))
        first, second = straight(plan.places.moves)
        self.assertGreaterEqual(second.starts, first.starts + first.lasts)
        self.assertEqual((first.ends, second.begins, second.ends), ((0, 1), (0, 1), (0, 2)))

    def test_a_goal_that_is_already_reached_needs_no_step(self) -> None:
        for goal, walks in (((0, 0.02), 0), ((0, 0.021), 1)):
            with self.subTest(goal=goal):
                plan = planned(order(1, "walk", goal, face=60))
                self.assertEqual(len(plan.places.moves), walks)
                self.assertEqual(plan.aims[-1][1], 60)
        self.assertEqual(planned(order(1, "walk", (0, 0), face=60)).aims, ((1, 60),))

    def test_a_goal_without_a_gait_is_not_gone_to(self) -> None:
        self.assertEqual(planned(order(1, None, (0, 1))).places.moves, ())

    def test_a_wave_starts_as_soon_as_the_walk_is_over(self) -> None:
        plan = planned(order(1, "walk", (1, 0)), order(2, "wave"))
        arrived = plan.aims[1][0]
        self.assertAlmostEqual(plan.cues[3].starts, arrived)
        self.assertIs(plan.cues[3].motion, MOTIONS["wave"])


def paws(*times: float, bones: Sequence[str] = PAWS, **place: float) -> list[dict[str, Any]]:
    return [contact(bone, *times, **place) for bone in bones]


ANIMAL = dog().rig
LEG = ANIMAL.leg_length
STAND = played(skeleton="four-legged", loop=True, contacts=paws(0, 0, 2, 2))
AMBLE = played(
    skeleton="four-legged",
    loop=True,
    mirrored=True,
    seconds=0.5,
    speed=1,
    contacts=[
        contact("leftFrontPaw", 0, 0.125, 0.5, 0.625),
        contact("rightHindPaw", 0, 0.125, 0.5, 0.625, ahead=0.1),
    ],
)
DASH = played(
    skeleton="four-legged",
    loop=True,
    mirrored=True,
    seconds=0.25,
    speed=4,
    contacts=paws(0, 0.05, 0.125, 0.2, bones=("leftFrontPaw", "rightHindPaw")),
)
LIE = played(
    skeleton="four-legged",
    stays=True,
    seconds=1,
    contacts=[
        *paws(0, 0, 1, 1, bones=PAWS[:2]),
        *paws(0, 0, 0.2, 0.4, bones=PAWS[2:]),
        *paws(0.6, 0.8, 1, 1, bones=PAWS[2:], ahead=0.5),
    ],
)
BEG = played(
    skeleton="four-legged",
    stays=True,
    seconds=1,
    contacts=[*paws(0, 0, 0.5, 0.6, bones=PAWS[:1]), *paws(0, 0, 1, 1, bones=PAWS[2:])],
)


class AnimalTest(PlanTest):
    def animal(self, motion: Motion = STAND, heading: float = 0) -> Planner:
        made = Planner(ANIMAL, STAND, 0, (0, 0), lambda _: heading)
        made.begin([Order(0, motion, None, None)])
        return made

    def assert_actions(self, made: Planner, *expected: tuple[Motion, float, float]) -> None:
        self.assertEqual([id(cue.motion) for cue in made.cues], [id(one) for one, *_ in expected])
        self.assert_close(
            [(cue.starts, cue.since) for cue in made.cues], [times for _, *times in expected]
        )

    def assert_paw(self, step: Step, side: str, ahead: float) -> None:
        """Args:
        step: where a paw rests after its character went straight towards the viewer.
        side: the name of its leg.
        ahead: how far it is before its place at rest, in leg lengths.
        """
        x, _, z = ANIMAL.places[f"{side}Paw"]
        self.assert_close((step.x, step.z / LEG, step.yaw), (x, z / LEG + ahead, 0))

    def test_an_animal_turns_with_two_paws_at_a_time(self) -> None:
        made = self.animal()
        self.assertAlmostEqual(made.turn(3, 90), 3.92)
        first = ((NEVER, NEVER, 3, 3), (3.2, 3.2, 3.48, 3.48), (3.68, 3.68, ALWAYS, ALWAYS))
        second = (
            (NEVER, NEVER, 3.24, 3.24),
            (3.44, 3.44, 3.72, 3.72),
            (3.92, 3.92, ALWAYS, ALWAYS),
        )
        for side, times in (
            ("leftFront", first),
            ("rightHind", first),
            ("rightFront", second),
            ("leftHind", second),
        ):
            with self.subTest(side):
                self.assert_times(made.steps[side], *times)
        other = self.animal()
        other.turn(3, -90)
        self.assertEqual([other.steps[side][0].ends for side in other.steps], [3.24, 3, 3, 3.24])

    def test_paws_that_rest_elsewhere_come_back_under_the_body(self) -> None:
        made = self.animal()
        made.start(LIE, 2)
        self.assertEqual(made.rest(5), 5)
        self.assert_paw(made.steps["leftHind"][-1], "leftHind", 0.5)
        blend = made.start(STAND, 5)
        self.assertEqual((blend, made.turned), (0.35, 5.15 + 0.24 + 0.2))
        for side, count in (("leftFront", 1), ("rightFront", 1), ("leftHind", 3), ("rightHind", 3)):
            self.assertEqual(len(made.steps[side]), count)
        right, left = made.steps["rightHind"], made.steps["leftHind"]
        self.assert_times(right[1:], (2.6, 2.8, 5.15, 5.15), (5.35, 5.35, ALWAYS, ALWAYS))
        self.assert_times(left[1:], (2.6, 2.8, 5.39, 5.39), (5.59, 5.59, ALWAYS, ALWAYS))
        self.assert_paw(right[2], "rightHind", 0)
        self.assertAlmostEqual(right[2].arc, 0.1 * LEG)

    def test_paws_that_hardly_moved_stay_where_they_are(self) -> None:
        for ahead, steps in ((0.049, 2), (0.051, 3)):
            with self.subTest(ahead=ahead):
                near = {
                    bone: tuple(replace(touch, ahead=touch.ahead and ahead) for touch in touches)
                    for bone, touches in LIE.touches.items()
                }
                made = self.animal()
                made.start(replace(LIE, touches=near), 2)
                made.rest(5)
                made.start(STAND, 5)
                self.assertEqual(len(made.steps["leftHind"]), steps)
                self.assertEqual(made.turned > 0, steps == 3)

    def test_the_paws_wait_until_a_deep_rest_has_risen(self) -> None:
        deep = replace(LIE, shifts={"up": track([(0, -1)], 1, loop=False)})
        made = self.animal()
        made.start(deep, 2)
        made.rest(5)
        self.assertAlmostEqual(made.start(STAND, 5), 1.25)
        self.assertAlmostEqual(made.steps["rightHind"][1].rises, 5.5)
        self.assertAlmostEqual(self.gets_up(deep), 5 + 0.5 + 0.24 + 0.2)

    def gets_up(self, motion: Motion) -> float:
        made = self.animal()
        made.start(motion, 2)
        made.rest(5)
        return made.upright(5)

    def test_an_animal_can_move_its_paws_once_they_are_all_back(self) -> None:
        self.assertAlmostEqual(self.gets_up(LIE), 5.59)

    def test_a_raised_paw_comes_down_and_one_that_never_touched_as_well(self) -> None:
        made = self.animal()
        made.start(BEG, 2)
        self.assertEqual(made.rest(5), 5.5)
        self.assert_times(
            made.steps["leftFront"], (NEVER, NEVER, 2.5, 2.6), (5.5, 5.5, ALWAYS, ALWAYS)
        )
        self.assert_times(
            made.steps["rightFront"], (NEVER, NEVER, 2, 2), (5.5, 5.5, ALWAYS, ALWAYS)
        )
        self.assert_times(made.steps["leftHind"], (NEVER, NEVER, ALWAYS, ALWAYS))

    def test_a_walk_starts_with_the_paws_that_have_the_shortest_way(self) -> None:
        made = self.animal()
        made.go(1, (0, 3 * LEG), AMBLE)
        self.assert_actions(made, (STAND, 0, 0), (AMBLE, 1, 0.375), (STAND, 4.625, 0))
        left = (
            (NEVER, NEVER, 1.125, 1.25),
            (1.625, 1.75, 2.125, 2.25),
            (2.625, 2.75, 3.125, 3.25),
            (3.625, 3.75, 4.125, 4.25),
            (4.625, 4.75, ALWAYS, ALWAYS),
        )
        right = (
            (NEVER, NEVER, 1, 1),
            (1.125, 1.25, 1.625, 1.75),
            (2.125, 2.25, 2.625, 2.75),
            (3.125, 3.25, 3.625, 3.75),
            (4.125, 4.25, ALWAYS, ALWAYS),
        )
        (ride,) = made.places
        for side, times in (
            ("leftFront", left),
            ("rightHind", left),
            ("rightFront", right),
            ("leftHind", right),
        ):
            with self.subTest(side):
                steps = made.steps[side]
                self.assert_times(steps, *times)
                for step in steps[1:-1]:
                    _, z = ride.at((step.flat + step.rises) / 2)
                    self.assert_paw(step, side, z / LEG + (0.1 if "Hind" in side else 0))
                self.assert_paw(steps[-1], side, 3)
        self.assert_close((*made.place, made.heading, made.arrived), (0, 3 * LEG, 0, 4.75))

    def test_the_paws_go_over_from_one_gait_into_the_next(self) -> None:
        made = self.animal()
        made.go(1, (0, 8 * LEG), DASH, Route(((0, 8 * LEG),), (AMBLE, DASH)))
        self.assertEqual(
            [id(cue.motion) for cue in made.cues],
            [id(one) for one in (STAND, AMBLE, DASH, AMBLE, STAND)],
        )
        for side, steps in made.steps.items():
            with self.subTest(side):
                self.assert_paw(steps[-1], side, 8)
                times = [
                    time
                    for step in steps
                    for time in (step.starts, step.flat, step.rises, step.ends)
                ]
                self.assertEqual(times, sorted(times))
                for before, after in itertools.pairwise(steps):
                    self.assertGreaterEqual(after.starts - before.ends, 0.12 - 1e-9)

    def test_a_paw_that_has_just_left_comes_down_later_or_not_at_all(self) -> None:
        way = given(trip(Route(((0, 8 * LEG),), (AMBLE,)), (0, 0), 1, 0, LEG))
        for name, times, until, expected in (
            ("a tap", (0.3, 0.3, 0.41, 0.42), 1.9, ((1.7, 1.7, 1.95, 1.95),)),
            (
                "a short rest",
                (0.3, 0.3, 0.6, 0.6),
                1.9,
                ((1.37, 1.41, 1.6, 1.6), (1.7, 1.7, 1.95, 1.95)),
            ),
            ("a later start", (0.3, 0.4, 0.55, 0.55), 1.6, ((1.37, 1.4, 1.55, 1.55),)),
            ("no time left", (0.3, 0.3, 0.6, 0.6), 1.37, ()),
        ):
            with self.subTest(name):
                gait = played(
                    skeleton="four-legged",
                    loop=True,
                    seconds=1,
                    speed=1,
                    contacts=[
                        *paws(0, 0, 0.25, 0.25),
                        *paws(*times),
                        *paws(0.7, 0.7, 0.95, 0.95),
                    ],
                )
                made = self.animal()
                with mock.patch.object(plan, "entry", return_value=0):
                    made.tread(gait, 1, until, way)
                for steps in made.steps.values():
                    self.assert_times(steps, (NEVER, NEVER, 1.25, 1.25), *expected)

    def tread(
        self, *touches: tuple[float, ...], at: float = 1, since: float = 0, **fields: Any
    ) -> Planner:
        """Args:
        touches: when all paws are on the ground in a gait of a second.
        at: when an animal that stands goes over into it, in seconds.
        since: how far into the gait it starts, in seconds.
        fields: anything else of the gait.
        """
        contacts = [one for times in touches for one in paws(*times)]
        gait = played(
            skeleton="four-legged", loop=True, seconds=1, speed=1, contacts=contacts, **fields
        )
        made = self.animal()
        way = given(trip(Route(((0, 8 * LEG),), (AMBLE,)), (0, 0), at, 0, LEG))
        with mock.patch.object(plan, "entry", return_value=since):
            made.tread(gait, at, at + 0.9, way)
        return made

    def test_a_paw_that_comes_down_just_in_time_does_so_as_the_gait_has_it(self) -> None:
        with mock.patch.multiple(plan, AIRBORNE=0.125, LANDS=0.0625):
            for name, touches, left, later in (
                (
                    "in the air",
                    ((0.125, 0.125, 0.5, 0.5),),
                    (1, 1),
                    ((1.125, 1.125, 1.5, 1.5),),
                ),
                (
                    "down at once",
                    ((0, 0, 0.25, 0.25), (0.3, 0.375, 0.5, 0.5)),
                    (1.25, 1.25),
                    ((1.375, 1.375, 1.5, 1.5),),
                ),
                (
                    "too short",
                    ((0, 0, 0.25, 0.25), (0.3125, 0.3125, 0.4375, 0.4375)),
                    (1.25, 1.25),
                    (),
                ),
            ):
                with self.subTest(name):
                    steps = self.tread(*touches).steps["leftFront"]
                    self.assert_times(steps, (NEVER, NEVER, *left), *later)

    def test_a_paw_points_where_the_gait_has_it_halfway(self) -> None:
        poses = [
            {"at": at, "turns": {"leftFrontUpper": {"y": y}}}
            for at, y in ((0, 0), (0.25, 10), (0.5, 0), (0.75, -10))
        ]
        made = self.tread((0, 0, 0.5, 0.5), at=1.25, since=0.625, poses=poses)
        (_, step) = made.steps["leftFront"]
        self.assert_close((step.flat, step.yaw), (1.625, 10))

    def test_a_gait_starts_from_the_paws_that_are_on_the_ground(self) -> None:
        made = self.animal()
        for side, ends in (("leftFront", 1), ("rightFront", 0.95), ("leftHind", 1.05)):
            made.lift(side, 0.9, ends)
        way = given(trip(Route(((0, 8 * LEG),), (AMBLE,)), (0, 0), 1, 0, LEG))
        with mock.patch.object(plan, "entry", return_value=0) as asked:
            made.tread(AMBLE, 1, 2, way)
        ((_, feet, _), _) = asked.call_args
        self.assertEqual([feet[paw] for paw in PAWS[:2]], [None, None])
        self.assert_close([feet[paw] for paw in PAWS[2:]], (0, 0))
        self.assert_times(made.steps["leftFront"][:1], (NEVER, NEVER, 0.9, 1))

    def test_a_paw_is_ahead_of_its_place_along_the_way(self) -> None:
        for size in (0.5, 1.5):
            with self.subTest(size=size):
                small = dog(size).rig
                made = Planner(small, STAND, 0, (0, 0), lambda _: 30)
                made.begin([])
                place = Ride(np.zeros(1), np.array([[0.3, 0.2]]))
                turned = Ride(np.zeros(1), np.array([[30.0]]))
                found = Trip(place, turned, np.zeros(1), ((0, AMBLE),), 0)
                gone = 0.3 * math.sin(math.radians(30)) + 0.2 * math.cos(math.radians(30))
                for side in made.steps:
                    self.assertAlmostEqual(made.ahead(side, 0, found), -gone / small.leg_length)

    def test_a_paw_leaves_before_it_trails_too_far(self) -> None:
        made, way = self.animal(), mock.Mock()
        for ahead, leaves in ((-0.45, 1.2), (-0.449, 2)):
            with self.subTest(ahead=ahead):

                def far(_: object, time: float, __: object, ahead: float = ahead) -> float:
                    return ahead if time > 1.19 else 0

                with mock.patch.object(made, "ahead", far):
                    self.assertAlmostEqual(made.trails("leftFront", 1, 2, way), leaves)

    def test_the_first_paws_that_come_down_near_the_goal_stay(self) -> None:
        near = self.animal()
        near.go(1, (0, 0.04), AMBLE)
        self.assertEqual([len(steps) for steps in near.steps.values()], [2] * 4)
        self.assert_close((*near.place, near.arrived), (0, 0.04, 1.75))
        way = given(trip(Route(((0, 3 * LEG),), (AMBLE,)), (0, 0), 1, 0, LEG))
        made = self.animal()
        with mock.patch.object(plan, "trip", return_value=replace(way, closes=1.9375)):
            made.go(1, (0, 3 * LEG), AMBLE)
        self.assert_times(made.steps["leftFront"][-1:], (1.625, 1.75, ALWAYS, ALWAYS))
        self.assertEqual(made.arrived, 2.25)

    def test_paws_in_their_places_are_not_brought_back(self) -> None:
        made = self.animal()
        with mock.patch.object(plan, "STRAYS", 0):
            made.gather(5)
        self.assertEqual([len(steps) for steps in made.steps.values()], [1] * 4)

    def test_the_paws_of_one_rest_stay_for_the_next(self) -> None:
        made = self.animal()
        made.start(LIE, 2)
        made.rest(5)
        before = {side: [*steps] for side, steps in made.steps.items()}
        made.start(BEG, 5)
        self.assertEqual((made.steps, made.turned), (before, 0))

    def test_an_action_that_starts_in_its_middle_comes_to_rest_sooner(self) -> None:
        hops = played(
            skeleton="four-legged", loop=True, seconds=1, contacts=paws(0, 0.125, 0.5, 0.625)
        )
        made = Planner(ANIMAL, hops, 0.25, (0, 0), ahead)
        made.begin([])
        self.assertEqual(made.rest(1.5), 1.875)
        self.assert_times(
            made.steps["leftFront"],
            (NEVER, NEVER, 0.25, 0.375),
            (0.75, 0.875, 1.25, 1.375),
            (1.75, 1.875, ALWAYS, ALWAYS),
        )

    def test_an_animal_stops_in_time_for_what_it_does_next(self) -> None:
        for until, arrives in ((5, 4.75), (1.2, 1)):
            with self.subTest(until=until):
                made = self.animal()
                made.go(1, (0, 8 * LEG), AMBLE, Route(((0, 8 * LEG),), (AMBLE,), until=until))
                self.assertAlmostEqual(made.arrived, arrives)
                self.assertEqual(made.turned, made.arrived)
                self.assertLess(made.place[1], 8 * LEG)
                self.assertEqual(made.place[1] > 0, until == 5)

    def test_an_animal_turns_to_the_first_part_of_its_way(self) -> None:
        made = self.animal()
        way = ((1.0, 0.0), (1.0, 1.0))
        made.go(1, way[-1], AMBLE, Route(way, (AMBLE,)))
        self.assertEqual(made.aims, [(1, 90)])
        self.assert_close((*made.place, made.heading), (1, 1, 0))
        self.assert_close(made.steps["leftFront"][-1].yaw, 0)

    def test_an_animal_follows_until_nothing_is_left_to_do(self) -> None:
        asked: list[tuple[float, float]] = []
        orders = [
            Order(2, AMBLE, (0, 3 * LEG), None),
            Order(9, None, None, lambda _: 90),
            Order(9.1, None, None, None),
        ]

        def chase(_: Planner, at: float, until: float) -> Order | None:
            asked.append((at, until))
            return orders[len(asked) - 1] if len(asked) <= len(orders) else None

        made = self.animal()
        made.follow(1, chase, 20)
        self.assertEqual(made.chased, orders)
        self.assertEqual({until for _, until in asked}, {20})
        self.assert_close([at for at, _ in asked], (1, 5.75, 9 + 0.15 + 0.92, 10.07))
        self.assertEqual(made.heading, 90)
        self.assertEqual(made.aims, [(9, 90)])

    def test_an_animal_follows_until_the_next_order(self) -> None:
        asked: list[tuple[float, float]] = []

        def chase(_: Planner, at: float, until: float) -> None:
            asked.append((at, until))

        for later, until in (
            ((), 20),
            ((Order(6, LIE, None, None), Order(8, STAND, None, None)), 6),
        ):
            for starts in (0, 1):
                asked.clear()
                follows = Order(starts, None, None, None, chase=chase)
                made = Planner(ANIMAL, STAND, 0, (0, 0), ahead)
                plan = made.plan([follows, *later], 20)
                self.assertEqual(asked, [(starts, until)])
                self.assertEqual(len(plan.cues), 1 + len(later))

    def test_a_try_leaves_no_trace(self) -> None:
        made = self.animal()
        other = made.tried()
        other.go(1, (1, 0), AMBLE)
        other.chased.append(Order(1, None, None, None))
        self.assertEqual((made.place, made.heading, made.arrived), ((0, 0), 0, 0))
        self.assertEqual((len(made.cues), made.places, made.headings), (1, [], []))
        self.assertEqual((made.aims, made.chased), ([], []))
        self.assertEqual([len(steps) for steps in made.steps.values()], [1] * 4)
        self.assertEqual((other.cues[0], other.place), (made.cues[0], (1, 0)))


BODIES = {
    "child": build(),
    "adult": build(2, wide=0.8, long=0.9),
    "long legs": build(thigh=1.6, shin=1.5),
}
SCENES: dict[str, list[tuple[Any, ...]]] = {
    "there and back": [(0.3, "walk", (0.3, -1)), (0.5, "run", (0, 0.4)), (0.6, "wave")],
    "around": [(0.2, None, None, 90), (0.9, "jump", None, -90), (3, "walk", (-0.2, 0))],
    "up": [(0, "sit"), (0.5, "celebrate", None, -40), (3, "sit"), (3.2, None, None, 40)],
}
DOGS = {"dog": dog(), "wolf": dog(1.8, tall=1.05), "puppy": dog(0.6, long=0.95)}
ANIMALS = {
    name: motion(load_action(name, FOUR_LEGGED, SHELF), {})
    for name in ("idle", "walk", "trot", "run", "sit", "give-paw", "jump")
}
ANIMAL_SCENES: dict[str, list[tuple[float, str, tuple[float, float] | None]]] = {
    "there and back": [(0.3, "walk", (0.5, 4)), (0.5, "walk", (0, 0.4))],
    "up": [(0, "sit", None), (1, "walk", (-1, -0.5)), (3, "give-paw", None)],
    "over": [(0.2, "jump", None), (2, "walk", (0.2, 0.3)), (4, "sit", None)],
}
FPS = 30
LASTS = 7
SLACK = 4
FASTEST = 60


class SceneTest(CloseTest):
    def feet(self, made: Build, plan: Plan, time: float) -> dict[str, Array]:
        shown = Performer(made.rig, plan).at(time)
        x, z = shown.place
        turned = turning((0, shown.heading, 0, 0))
        return {
            side: made.foot(side, shown.posed) @ turned.T + [x, 0, z] for side in made.skeleton.legs
        }

    def assert_feet_stay(self, made: Build, plan: Plan, name: tuple[str, str]) -> None:
        before: dict[str, Array] = {}
        for frame in range(LASTS * FPS):
            time = frame / FPS
            for side, points in self.feet(made, plan, time).items():
                place = (*name, side, time)
                lowest = points[:, 1].min()
                self.assertGreater(lowest, -1e-9, place)
                steps = plan.steps[side]
                if not any(step.starts <= time <= step.ends for step in steps):
                    before.pop(side, None)
                    continue
                self.assertLess(lowest, 1e-9, place)
                if side in before:
                    kept = (points[:, 1] < 0.0005) & (before[side][:, 1] < 0.0005)
                    slid = np.linalg.norm((points - before[side])[kept], axis=1)
                    self.assertLess(slid.max(initial=0), 0.001, place)
                before[side] = points

    def test_a_foot_on_the_ground_stays_there_whatever_the_character_does(self) -> None:
        for (body, made), (scene, asked) in itertools.product(BODIES.items(), SCENES.items()):
            orders = [order(*fields, motions=LIBRARY) for fields in asked]
            plan = planned(*orders, until=LASTS, rig=made.rig, idle=LIBRARY["idle"])
            self.assert_feet_stay(made, plan, (body, scene))

    def test_a_paw_on_the_ground_stays_there_whatever_the_animal_does(self) -> None:
        gaits = tuple(ANIMALS[name] for name in ("walk", "trot", "run"))
        for (body, made), (scene, asked) in itertools.product(DOGS.items(), ANIMAL_SCENES.items()):
            orders = [
                Order(starts, ANIMALS[name], goal, None, goal and Route((goal,), gaits))
                for starts, name, goal in asked
            ]
            plan = planned(*orders, until=LASTS, rig=made.rig, idle=ANIMALS["idle"])
            self.assert_feet_stay(made, plan, (body, scene))

    def test_no_bone_flips_or_turns_far_beyond_its_limits(self) -> None:
        for (body, made), (scene, asked) in itertools.product(BODIES.items(), SCENES.items()):
            orders = [order(*fields, motions=LIBRARY) for fields in asked]
            plan = planned(*orders, until=LASTS, rig=made.rig, idle=LIBRARY["idle"])
            performer = Performer(made.rig, plan)
            shown = [performer.at(frame / FPS).posed for frame in range(LASTS * FPS)]
            for bone, limits in BONES.items():
                with self.subTest(body=body, scene=scene, bone=bone):
                    turns = np.array([pose.turns[bone] for pose in shown])
                    low, high = np.array(
                        [getattr(limits, axis) for axis in ("x", "y", "z", "twist")]
                    ).T
                    self.assertGreater((turns - low).min(), -SLACK)
                    self.assertLess((turns - high).max(), SLACK)
                    self.assertLess(np.abs(np.diff(turns, axis=0)).max(), FASTEST)
