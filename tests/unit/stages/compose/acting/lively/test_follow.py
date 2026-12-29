import math
from collections.abc import Sequence
from typing import Any
from unittest import mock

import numpy as np

from animonio.character.figure.action.plan import Order, Planner
from animonio.character.figure.files import read_model
from animonio.stages.compose.acting.direct import Scenery
from animonio.stages.compose.acting.lively import follow as follow_module
from animonio.stages.compose.acting.lively.follow import Chase, Print, Trial, footprint
from animonio.stages.timeline.layout import LineTime, SceneTime
from tests.unit.character.figure.action.bodies import given
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import (
    DOG,
    DUMMY,
    MEADOW,
    character,
    dog,
    scenery,
)

SAID = (LineTime("l01", 0, 10),)
LONG = SceneTime("walk", 0, 200, SAID)
WINDOWS = {0: (20, 200), 1: (10, 200)}


def follow(who: str = "max", distance: float = 1, **fields: Any) -> dict[str, Any]:
    return {"follow": {"who": who, "distance": distance}} | fields


def chase(*elements: dict[str, Any], distance: float = 1, **fields: Any) -> Chase:
    """Returns how the first element follows the second one."""
    made = scenery(*elements, **{"timed": LONG} | fields)
    plans = {number: made.performer(number).plan for number in made.roles if number != 0}
    return Chase(made, 0, 1, distance, plans)


def planner(found: Chase, place: tuple[float, float] = (0, 0), heading: float = 0) -> Planner:
    """Returns the plan of a companion that stands at a place."""
    idle = found.scenery.motions[found.number]["idle"]
    made = Planner(found.role.body, idle, 0, place, lambda _: heading)
    made.begin([])
    return made


def still(*places: tuple[float, float], count: int = 1) -> np.ndarray[Any, Any]:
    """Returns circles that stay where they are at a number of times."""
    return np.repeat(np.array(places, dtype=float)[None], count, axis=0)


class PrintTest(CloseTest):
    def test_the_circles_turn_with_the_character(self) -> None:
        found = Print(np.array([-0.5, 0, 1]), 0.2)
        places, headings = np.array([(1, 2), (3, 4)]), np.array([0, 90])
        self.assert_close(
            found.at(places, headings),
            (((1, 1.5), (1, 2), (1, 3)), ((2.5, 4), (3, 4), (4, 4))),
        )

    def test_a_person_covers_one_circle_as_wide_as_it_is_high(self) -> None:
        found = footprint(scenery(character()).roles[0])
        boxes = read_model(DUMMY.model).boxes
        high = max(boxes[group].high[1] for group in DUMMY.wardrobe.worn("plain", None))
        self.assert_close(found.middles, (0,))
        self.assertAlmostEqual(found.half, 0.16 * high)

    def test_an_animal_covers_four_from_nose_to_tail(self) -> None:
        found = footprint(scenery(dog()).roles[0])
        boxes = read_model(DOG.model).boxes
        worn = [boxes[group] for group in DOG.wardrobe.worn("light", None)]
        half = boxes["body"].high[0]
        self.assertEqual(found.half, half)
        self.assertEqual(len(found.middles), 4)
        self.assert_close(np.diff(found.middles, 2), (0, 0))
        self.assertAlmostEqual(found.middles[0] - half, min(box.low[2] for box in worn))
        self.assertAlmostEqual(found.middles[-1] + half, max(box.high[2] for box in worn))


class LeadTest(CloseTest):
    def test_a_companion_knows_where_somebody_is_in_its_own_time(self) -> None:
        found = chase(
            dog(x=0.2),
            character({"after": 3, "go": {"x": 0.9}}, x=0.5),
            windows=WINDOWS,
        )
        self.assertEqual((len(found.times), found.times[-1]), (18 * 12 + 1, 18))
        self.assertAlmostEqual(found.times[1], 1 / 12)
        places = found.plans[1].places
        for time in (0, 1, 1.5, 9):
            with self.subTest(time=time):
                self.assert_close(found.lead(time), places.at(time + 1))
        self.assert_close(found.track[18], places.at(2.5))
        moving = [found.times[index] for index in np.flatnonzero(found.moving)]
        (walk,) = places.moves
        self.assertAlmostEqual(moving[0], walk.starts - 1, delta=1 / 12)
        self.assertAlmostEqual(moving[-1], walk.until - 1, delta=1 / 12)
        self.assert_close(np.diff(moving), [1 / 12] * (len(moving) - 1))
        self.assertFalse(found.moving[-1])
        first, last = np.flatnonzero(found.moving)[[0, -1]]
        self.assertEqual([found.rest(index) for index in (0, first)], [0, last + 1])

    def test_it_comes_closer_when_the_situation_of_that_one_says_so(self) -> None:
        settings = [
            {"after": 4, "holds": ["unwell"], "who": ["max"]},
            {"after": 5, "holds": ["cold"], "who": ["rex"]},
        ]
        found = chase(
            dog(id="rex"), character(), distance=1.5, windows=WINDOWS, situations=settings
        )
        self.assert_close(found.keeps[[0, 23, 24, 40, -1]], (1.5, 1.5, 0.75, 0.75, 0.75))

    def test_everybody_and_every_thing_on_the_ground_is_in_the_way(self) -> None:
        found = chase(
            dog(across=-2),
            character(across=0),
            character({"after": 3, "face": "right"}, id="ann", across=2),
            dog(id="sky", character="sky", across=3, depth=1),
            windows=WINDOWS | {2: (40, 60)},
            around=MEADOW,
        )
        others = found.others
        self.assertEqual(len(others), 3 + 3)
        (leader, wide), (ann, _), (sky, half), (oak, trunk), (brook, _), (mill, _) = others
        self.assert_close(leader[0], ((0, 0),))
        self.assertAlmostEqual(wide, footprint(found.scenery.roles[1]).half)
        shown = np.isfinite(ann[:, 0, 0])
        self.assertEqual(np.flatnonzero(shown)[[0, -1]].tolist(), [24, 47])
        self.assertEqual(shown.sum(), 24)
        self.assert_close(ann[30], ((2, 0),))
        self.assertEqual(half, footprint(found.role).half)
        self.assertEqual(sky.shape, (len(found.times), 4, 2))
        self.assert_close(sky[0, :, 0], (3, 3, 3, 3))
        self.assert_close(sky[0, :, 1], footprint(found.role).middles - 1)
        self.assertEqual(oak.shape, (len(found.times), 1, 2))
        self.assert_close((oak[5, 0], brook[5, 0], mill[5, 0]), ((-1, -3), (0, 1), (3, -4)))
        self.assertAlmostEqual(trunk, 0.12 * 2.5)

    def test_a_high_thing_is_no_wider_than_a_trunk(self) -> None:
        tree = MEADOW.things["oak"].model_copy(update={"height": 9})
        around = MEADOW.model_copy(update={"things": {"oak": tree}})
        found = chase(dog(across=-2), character(across=0), around=around)
        self.assertEqual([half for _, half in found.others[1:]], [0.4])


class PlaceTest(CloseTest):
    found: Chase

    def setUp(self) -> None:
        self.found = chase(dog(across=-3), character(across=0, depth=0), around=MEADOW)
        self.half = self.found.shape.half
        self.nose = float(self.found.shape.middles[-1])

    def crowd(self, *others: tuple[np.ndarray[Any, Any], float]) -> None:
        vars(self.found)["others"] = list(others)

    def test_a_gap_is_the_least_way_between_two_circles(self) -> None:
        moves = np.array([[(float(number), 3.0)] for number in range(5)])
        self.crowd((moves, 0.25), (still((9, 0), (0, -2), count=5), 0.5))
        found = self.found.gaps(np.array([[(1.0, 0.0), (1.0, 1.0)], [(4.0, 0.0), (4.0, 2.0)]]), 1)
        self.assert_close(
            found,
            (
                min(2 - 0.25, math.hypot(1, 2) - 0.5) - self.half,
                math.hypot(2, 1) - 0.25 - self.half,
            ),
        )
        self.crowd()
        self.assertEqual(self.found.gaps(still((0, 0), count=2), 0).tolist(), [math.inf] * 2)

    def test_a_time_belongs_to_the_next_look_around(self) -> None:
        last = len(self.found.times) - 1
        for time, index in (
            (-3, 0),
            (0, 0),
            (0.01, 1),
            (1, 12),
            (1.01, 13),
            (20, last),
            (99, last),
        ):
            with self.subTest(time=time):
                self.assertEqual(self.found.index(time), index)

    def test_a_place_lies_a_step_within_the_edges(self) -> None:
        for spot, inside in (
            ((-8.7, 0), True),
            ((-8.71, 0), False),
            ((7.7, 0), True),
            ((7.71, 0), False),
            ((0, -6.7), True),
            ((0, -6.71), False),
            ((0, 2.7), True),
            ((0, 2.71), False),
        ):
            with self.subTest(spot=spot):
                self.assertEqual(self.found.inside(spot), inside)
        self.assertTrue(chase(dog(), character()).inside((99, 99)))

    def test_it_takes_the_nearest_place_beside_or_behind_somebody(self) -> None:
        self.crowd()
        self.assertAlmostEqual(self.nose, 0.4, delta=0.2)
        for x, side in ((-3, -1), (0, -1), (0.5, 1), (3, 1)):
            with self.subTest(x=x):
                spots = list(self.found.spots(planner(self.found, (x, 0)), 0, 1))
                self.assertEqual(len(spots), 3 * 2 * 6)
                angles = [math.degrees(math.atan2(*spot)) for spot in spots[:12]]
                wanted = (100, 130, 70, 155, 180, 45)
                expected = [side * angle for angle in wanted] + [-side * angle for angle in wanted]
                away = np.radians(np.subtract(angles, expected))
                self.assert_close(np.cos(away), [1] * 12)
                far = [math.hypot(*spot) for spot in spots]
                self.assert_close(far, [1] * 12 + [1.25] * 12 + [1.5] * 12)

    def test_the_sides_are_those_of_somebody_who_is_turned(self) -> None:
        found = chase(
            dog(across=-3), character({"face": "right"}, across=1, depth=2), around=MEADOW
        )
        vars(found)["others"] = []
        for place, side in (((1, -4), 1), ((1, 0), -1)):
            with self.subTest(place=place):
                x, z = next(found.spots(planner(found, place), 0, 1))
                self.assert_close(
                    (x - 1, z + 2),
                    (
                        math.sin(math.radians(90 + side * 100)),
                        math.cos(math.radians(90 + side * 100)),
                    ),
                )

    def test_the_sides_are_those_of_somebody_as_they_stand_then(self) -> None:
        found = chase(dog(), character(), windows=WINDOWS)
        leader = mock.Mock()
        leader.headings.at = lambda time: (30 * time,)
        found.plans = {1: leader}
        vars(found).update(others=[], track=np.tile((1.0, -2.0), (len(found.times), 1)))
        x, z = next(found.spots(planner(found, (2, -1)), 12, 1))
        way = math.radians(60 - 100)
        self.assert_close((x - 1, z + 2), (math.sin(way), math.cos(way)))

    def test_a_place_that_is_just_clear_is_good_enough(self) -> None:
        with mock.patch.object(Chase, "gaps", return_value=np.array([0.05])):
            spots = list(self.found.spots(planner(self.found, (3, 0)), 0, 1))
        self.assertEqual(len(spots), 3 * 2 * 6)

    def test_it_keeps_its_nose_out_of_somebody(self) -> None:
        self.crowd()
        spots = list(self.found.spots(planner(self.found, (3, 0)), 0, 0.1))
        angles = (100, 130, 70, 155, 180, 45)
        expected = [max(0.1, self.nose * abs(math.cos(math.radians(one)))) for one in angles]
        self.assert_close([math.hypot(*spot) for spot in spots[:6]], expected)

    def test_a_place_that_is_taken_or_outside_is_left_out(self) -> None:
        free = list(self.found.spots(planner(self.found, (3, 0)), 7, 1))
        self.crowd((still((0.98, -0.17), count=len(self.found.times)), 0.3))
        left = list(self.found.spots(planner(self.found, (3, 0)), 7, 1))
        self.assertLess(len(left), len(free))
        self.assertGreater(min(math.dist(spot, (0.98, -0.17)) for spot in left), 0.3 + self.half)
        with mock.patch.object(Chase, "inside", return_value=False):
            self.assertEqual(list(self.found.spots(planner(self.found), 0, 1)), [])

    def test_a_place_touches_nobody_by_a_hand_at_the_time_of_arrival(self) -> None:
        count = len(self.found.times)
        x, z = next(self.found.spots(planner(self.found, (3, 0)), 7, 1))
        for gap, kept in ((0.051, True), (0.049, False)):
            with self.subTest(gap=gap):
                others = np.full((count, 1, 2), math.inf)
                others[7] = (x + self.half + 0.2 + gap, z + self.nose)
                self.crowd((others, 0.2))
                spot = next(self.found.spots(planner(self.found, (3, 0)), 7, 1))
                self.assertEqual(math.dist(spot, (x, z)) < 1e-9, kept)


class DueTest(CloseTest):
    def setUp(self) -> None:
        self.found = chase(dog(across=-3), character(across=0), around=MEADOW)
        self.count = len(self.found.times)

    def due(
        self,
        track: Sequence[tuple[float, float]],
        others: Sequence[float] = (),
        at: float = 0,
        until: float = 9,
    ) -> list[tuple[int, bool]]:
        """Args:
        track: where the character that it follows is, the last place until the end.
        others: how far away somebody else is, in metres, the last one until the end.
        at, until: the time that it has, in seconds.
        """

        def filled(values: Sequence[Any]) -> np.ndarray[Any, Any]:
            return np.array([*values, *[values[-1]] * (self.count - len(values))], dtype=float)

        def gaps(_: object, circles: np.ndarray[Any, Any], first: int) -> np.ndarray[Any, Any]:
            return filled(others or [9])[first : first + len(circles)]

        vars(self.found)["track"] = filled(track)
        with mock.patch.object(Chase, "gaps", gaps):
            return list(self.found.due(planner(self.found), at, until))

    def test_it_goes_when_somebody_is_too_far_away(self) -> None:
        near, far = (0.0, 1.4), (0.0, 1.41)
        self.assertEqual(self.due([near]), [])
        found = self.due([near, near, far, near, far])
        self.assertEqual(found[:3], [(2, False), (4, False), (5, False)])
        self.assertEqual(found[-1], (8 * 12 - 1, False))

    def test_who_stays_further_away_goes_later(self) -> None:
        vars(self.found)["keeps"] = np.full(self.count, 2.0)
        self.assertEqual(self.due([(0, 2.64)]), [])
        self.assertTrue(self.due([(0, 2.66)]))

    def test_it_has_a_second_left_for_the_way(self) -> None:
        self.assertEqual(self.due([(9, 9)], at=2, until=3), [])
        found = self.due([(9, 9)], at=2, until=3.25)
        self.assertEqual(found, [(number, False) for number in (24, 25, 26)])
        self.assertEqual(len(self.due([(9, 9)], until=99)), self.count - 1)

    def test_it_makes_way_before_somebody_reaches_it(self) -> None:
        comes = [1.0] * 50 + [0.04] + [1.0]
        found = self.due([(0, 1)], others=comes)
        self.assertEqual(found, [(number, True) for number in range(15, 50)])
        later = self.due([(0, 1)], others=comes, at=2)
        self.assertEqual(later, [(number, True) for number in range(24, 50)])

    def test_somebody_who_was_already_near_or_stays_away_does_not_drive_it_off(self) -> None:
        for others in (
            [1.0] * 5 + [0.05] + [1.0],
            [0.06, 0.04],
            [0.05, 0.0],
            [0.02],
            [0.09, 0.0399],
        ):
            with self.subTest(others=others):
                expected = others == [0.09, 0.0399]
                self.assertEqual(bool(self.due([(0, 1)], others=others)), expected)


class WayTest(CloseTest):
    def setUp(self) -> None:
        self.found = chase(dog(across=-3), character(across=0, depth=1), around=MEADOW)
        vars(self.found)["others"] = []

    def test_it_goes_straight_waits_or_goes_around(self) -> None:
        found = list(self.found.ways(planner(self.found, (-2, -1)), (2, -1), 0))
        self.assertEqual(found[:3], [(wait, ((2, -1),)) for wait in (0, 0.8, 1.6)])
        self.assertEqual([wait for wait, _ in found[3:]], [0] * 4)
        self.assertEqual([points[1] for _, points in found[3:]], [(2, -1)] * 4)
        self.assert_close(
            [points[0] for _, points in found[3:]], ((0, -1.7), (0, -0.3), (0, -2.1), (0, 0.1))
        )

    def test_the_way_around_leads_across_its_own(self) -> None:
        found = list(self.found.ways(planner(self.found, (0, -3)), (3, 1), 0))
        across = 0.7 * 4 / 5, -0.7 * 3 / 5
        self.assert_close(found[3][1][0], (across[0], -1 + across[1]))

    def test_a_way_around_stays_within_the_edges(self) -> None:
        with mock.patch.object(Chase, "inside", side_effect=[True, False, False, True]):
            found = list(self.found.ways(planner(self.found, (-2, -1)), (2, -1), 0))
        self.assert_close([points[0] for _, points in found[3:]], ((0, -1.7), (0, 0.1)))

    def test_somebody_who_is_there_already_goes_around_nobody(self) -> None:
        self.assertEqual(len(list(self.found.ways(planner(self.found, (2, -1)), (2, -1), 0))), 3)
        with mock.patch.object(follow_module, "STILL", 1):
            self.assertEqual(len(list(self.found.ways(planner(self.found), (0, 1), 0))), 3)


class TryTest(CloseTest):
    def setUp(self) -> None:
        self.found = chase(dog(across=-3), character(across=0, depth=1), around=MEADOW)
        self.count = len(self.found.times)
        self.half, self.nose = self.found.shape.half, float(self.found.shape.middles[-1])
        self.made = planner(self.found, (-3, 1), 90)
        self.crowd()

    def crowd(self, *others: tuple[np.ndarray[Any, Any], float]) -> None:
        vars(self.found)["others"] = list(others)

    def comes(self, place: tuple[float, float], index: int) -> None:
        """Puts somebody on a place at one time only."""
        circles = np.full((self.count, 1, 2), math.inf)
        circles[index] = place
        self.crowd((circles, 0.1))

    def tried(
        self, goal: tuple[float, float] = (2, 1), wait: float = 0, made: Planner | None = None
    ) -> Trial:
        return given(self.found.tried(made or self.made, 1, (wait, (goal,)), 1, math.inf))

    def carried(self, trial: Trial) -> Planner:
        """Returns the plan of the companion after a try."""
        other = self.made.tried()
        other.carry(trial.order, trial.order.starts)
        other.act(max(trial.order.starts, other.arrived), None)
        return other

    def test_a_try_is_an_order_and_leaves_the_plan_as_it_is(self) -> None:
        trial = self.tried(wait=0.8)
        self.assertEqual((trial.gap, trial.order.starts, trial.order.goal), (math.inf, 1.8, (2, 1)))
        self.assertEqual((self.made.places, self.made.headings, self.made.heading), ([], [], 90))
        self.assertIs(trial.order.motion, self.found.gaits[0])
        route = given(trial.order.route)
        self.assertEqual((route.points, route.gaits), (((2, 1),), self.found.gaits))
        self.assertEqual((route.lead, route.keeps, route.until), (self.found.lead, 1, math.inf))

    def test_it_says_how_near_it_comes_to_anybody_on_its_way(self) -> None:
        beside = 0.25 + self.half
        for gap in (0.2, -0.1):
            with self.subTest(gap=gap):
                self.crowd((still((0, 1 + beside + gap), count=self.count), 0.25))
                self.assertAlmostEqual(self.tried().gap, gap + 0.01, delta=0.011)

    def test_the_time_before_it_goes_counts(self) -> None:
        for index, met in ((11, False), (12, True), (20, True)):
            with self.subTest(index=index):
                self.comes((-3, 1), index)
                self.assertEqual(self.tried(wait=0.8).gap < 0, met)

    def test_the_time_after_it_has_turned_counts_for_a_while(self) -> None:
        self.made = planner(self.found, (2, -2))
        last = self.found.index(self.carried(self.tried()).turned + 3)
        for index, met in ((last, True), (last + 1, False)):
            with self.subTest(index=index):
                self.comes((2, 1), index)
                self.assertEqual(self.tried().gap < 0, met)

    def test_a_companion_that_arrives_against_somebody_turns_beside_them(self) -> None:
        for angle, faces in ((39, 39), (41, 0), (-39, -39), (-41, 0), (180, 0)):
            with self.subTest(angle=angle):
                way = math.radians(angle)
                goal = 3 * math.sin(way), 3 * math.cos(way)
                trial = self.tried(goal, made=planner(self.found, (0, 0), angle))
                self.assertAlmostEqual(given(trial.order.face)(goal), faces, delta=0.01)

    def test_forty_degrees_are_not_yet_against_somebody(self) -> None:
        for theirs, facings in ((50, 1), (49, 2), (90 - 320.5, 1), (90 - 319.5, 2)):
            with self.subTest(theirs=theirs):
                leader = mock.Mock()
                leader.headings.at.return_value = (theirs,)
                leader.places.at.return_value = (0, -1)
                self.found.plans = {1: leader}
                trial = Trial(Order(0, None, None, None), 1)
                with mock.patch.object(Chase, "arrival", return_value=trial) as asked:
                    self.tried()
                self.assertEqual(asked.call_count, facings)

    def test_it_waits_where_it_is_until_it_goes(self) -> None:
        stands = self.found.shape.at(np.array([(-3.0, 1.0)]), np.array([90.0]))[0]
        for goal in ((2, 1), (-3, -2)):
            with (
                self.subTest(goal=goal),
                mock.patch.object(Chase, "gaps", return_value=np.ones(1)) as asked,
            ):
                self.found.tried(self.made, 0.1, (0.4, (goal,)), 1, math.inf)
                circles, first = asked.call_args.args
                self.assertEqual(first, 2)
                self.assert_close(circles[:5], [stands] * 5)

    def test_nearly_all_the_way_round_is_not_against_somebody(self) -> None:
        goal = 3 * math.sin(math.radians(-20)), 3 * math.cos(math.radians(-20))
        trial = self.tried(goal, made=planner(self.found, (0, 0), 340))
        self.assertAlmostEqual(given(trial.order.face)(goal), 340, delta=0.01)

    def test_it_turns_as_somebody_stands_when_it_arrives(self) -> None:
        self.found = chase(
            dog(across=-3), character({"after": 6, "face": "right"}, across=0), windows=WINDOWS
        )
        self.crowd()
        headings = self.found.plans[1].headings
        (turning,) = headings.moves
        lasts = self.carried(self.tried((-3, -2))).arrived - 1
        at = (turning.starts + turning.until) / 2 - 1 - lasts
        trial = given(self.found.tried(self.made, at, (0, ((-3, -2),)), 1, math.inf))
        faces = given(trial.order.face)((-3, -2))
        self.assertTrue(10 < faces < 80, faces)
        other = self.made.tried()
        other.carry(trial.order, at)
        self.assert_close(headings.at(other.arrived + 1), (faces,))

    def test_a_companion_without_room_stays_as_it_arrives(self) -> None:
        ahead = 1 + self.nose + self.half
        for gap, faces in ((0.04, 90), (0.06, 0)):
            with self.subTest(gap=gap):
                self.crowd((still((2, ahead + 0.2 + gap), count=self.count), 0.2))
                trial = self.tried()
                self.assertAlmostEqual(given(trial.order.face)((2, 1)), faces)
                self.assertGreaterEqual(trial.gap, 0.05)

    def test_a_companion_without_any_room_turns_where_there_is_more(self) -> None:
        for before, beside, faces in ((-0.1, 0.02, 90), (0.02, -0.1, 0)):
            with self.subTest(before=before, beside=beside):
                far = self.nose + self.half + 0.2
                self.crowd(
                    (still((2, 1 + far + before), count=self.count), 0.2),
                    (still((2 + far + beside, 1), count=self.count), 0.2),
                )
                trial = self.tried()
                self.assertAlmostEqual(given(trial.order.face)((2, 1)), faces)

    def test_a_way_without_time_is_none(self) -> None:
        self.assertIsNone(self.found.tried(self.made, 1, (0, ((2, 1),)), 1, 1.2))


class ChaseTest(CloseTest):
    def setUp(self) -> None:
        self.found = chase(dog(across=-3), character(across=0), around=MEADOW)

    def called(
        self,
        due: Sequence[tuple[int, bool]],
        gaps: Sequence[float | None],
        at: float = 0,
        until: float = 9,
    ) -> tuple[Order | None, list[Any]]:
        """Args:
        due: when it has to go, and whether it is in the way.
        gaps: how near each try comes to anybody; None for one that cannot go. The last one stands
            for all that follow.
        at, until: the time that it has, in seconds.

        Returns what it does, whose start says which try it was, and all tries.
        """
        tries: list[Any] = []

        def tried(*arguments: Any) -> Trial | None:
            _, _, at, (wait, points), keep, ends = arguments
            tries.append((at + wait, points, keep, ends))
            gap = gaps[min(len(tries), len(gaps)) - 1]
            return None if gap is None else Trial(Order(len(tries), None, None, None), gap)

        with (
            mock.patch.object(Chase, "due", return_value=iter(due)) as asked,
            mock.patch.object(Chase, "tried", tried),
        ):
            order = self.found(planner(self.found, (-3, 0)), at, until)
        asked.assert_called_once_with(mock.ANY, at, until)
        return order, tries

    def test_nothing_is_due_and_it_stays(self) -> None:
        self.assertEqual(self.called([], [1]), (None, []))

    def test_the_first_way_that_is_clear_is_the_one(self) -> None:
        order, tries = self.called([(24, True)], [0.049, None, 0.05, 1])
        self.assertEqual((given(order).starts, len(tries)), (3, 3))
        self.assertEqual([starts for starts, *_ in tries], [2, 2.8, 3.6])
        self.assertEqual({(keep, ends) for *_, keep, ends in tries}, {(1, 9)})
        _, tries = self.called([(0, True)], [1])
        self.assertEqual([starts for starts, *_ in tries], [0])

    def test_the_least_crowded_way_is_taken_when_none_is_clear(self) -> None:
        order, tries = self.called([(24, True)], [-1, -0.5, 0.01, 0.01, None, -2])
        self.assertEqual((given(order).starts, len(tries)), (3, 18 * 7))

    def test_it_reacts_a_little_later_unless_it_is_in_the_way(self) -> None:
        chance = self.found.scenery.life.chance(0, "follows 1")
        delay = 0.15 + 0.3 * chance.random()
        _, ((starts, *_),) = self.called([(24, False)], [1])
        self.assertAlmostEqual(starts, 2 + delay)
        _, ((starts, *_),) = self.called([(24, True)], [1], at=2.5)
        self.assertEqual(starts, 2.5)

    def test_it_has_time_without_end_when_nothing_follows(self) -> None:
        for until, ends in ((19.9, 19.9), (20, math.inf), (30, math.inf)):
            with self.subTest(until=until):
                _, ((*_, found),) = self.called([(24, True)], [1], until=until)
                self.assertEqual(found, ends)
        self.found = chase(dog(across=-3), character(across=0), windows=WINDOWS)
        _, ((*_, found),) = self.called([(24, True)], [1], until=18)
        self.assertEqual(found, math.inf)

    def test_it_does_not_wait_until_the_time_is_over(self) -> None:
        for until, last in ((3.6, 2.8), (3.61, 3.6)):
            with self.subTest(until=until):
                _, tries = self.called([(24, True)], [None], until=until)
                self.assertEqual(max(starts for starts, *_ in tries), last)
                self.assertIn(2, {len(points) for _, points, *_ in tries})

    def test_when_no_way_leads_there_it_tries_again_a_second_later(self) -> None:
        due = [(number, True) for number in range(24, 60)]
        order, tries = self.called(due, [None])
        self.assertIsNone(order)
        times = sorted({starts for starts, points, *_ in tries if len(points) == 2})
        self.assert_close(times, (2, 3, 4))

    def test_the_way_leads_to_where_somebody_will_stand(self) -> None:
        found = chase(
            dog(x=0.2),
            character({"after": 2, "go": {"x": 0.9}}, x=0.4),
            situations=[{"after": 2.7, "holds": ["unwell"]}],
        )
        self.found = found
        with mock.patch.object(Chase, "spots", return_value=iter([(1, 1)])) as asked:
            _, ((_, points, keep, _),) = self.called([(40, True)], [1])
        self.assertEqual((points, keep), (((1, 1),), 0.5))
        stands = found.rest(40)
        self.assertGreater(stands, 40)
        asked.assert_called_once_with(mock.ANY, stands, 0.5)


class SceneTest(CloseTest):
    """Whole scenes, in which nobody touches anybody and companions stay with whom they follow."""

    WALKS = (
        {"after": 1, "go": {"across": 2, "depth": 1.5}},
        {"after": 6, "go": {"across": -1, "depth": 0.5}},
    )

    def scene(self) -> Scenery:
        return scenery(
            dog(follow(distance=1), id="rex", across=-1),
            character(*self.WALKS, across=0),
            dog(follow(distance=1.2), id="sky", character="sky", across=1, depth=0.5),
            timed=LONG,
            around=MEADOW,
        )

    def test_nobody_touches_anybody_and_nobody_is_left_behind(self) -> None:
        made = self.scene()
        prints = {number: footprint(role) for number, role in made.roles.items()}
        times = [number / 10 for number in range(201)]
        circles = {
            number: prints[number].at(
                np.array([plan.places.at(time) for time in times]),
                np.array([plan.headings.at(time)[0] for time in times]),
            )
            for number, plan in ((one, made.performer(one).plan) for one in made.roles)
        }
        for one, other in ((0, 1), (0, 2), (1, 2)):
            with self.subTest(one=one, other=other):
                apart = circles[one][:, :, None] - circles[other][:, None]
                gaps = np.linalg.norm(apart, axis=-1).min(axis=(1, 2))
                self.assertGreater(gaps.min(), prints[one].half + prints[other].half)
        for number in (0, 2):
            with self.subTest(number=number):
                last = made.performer(number).plan.places.at(20)
                leader = made.performer(1).plan.places.at(20)
                self.assertLess(math.dist(last, leader), 1.7)
                self.assertGreaterEqual(len(made.performances[number][2]), 2)

    def test_the_same_scene_gives_the_same_ways(self) -> None:
        first, second = (self.scene().performer(0).plan.places for _ in range(2))
        for time in range(0, 20, 2):
            self.assertEqual(first.at(time), second.at(time))
