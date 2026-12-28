import math
from typing import Any
from unittest import mock

import numpy as np

from animonio.character.figure.action import travel
from animonio.character.figure.action.motion import Motion, Touch
from animonio.character.figure.action.play import Ride
from animonio.character.figure.action.travel import (
    TICK,
    Route,
    Trip,
    closing,
    cost,
    entry,
    pace,
    ridden,
    rounded,
    shown,
    trip,
)
from tests.unit.character.figure.action.bodies import given
from tests.unit.character.figure.action.test_motion import contact, played
from tests.unit.character.figure.action.test_rig import CloseTest


def gait(speed: float, seconds: float = 1, **fields: Any) -> Motion:
    return played(skeleton="four-legged", loop=True, seconds=seconds, speed=speed, **fields)


SLOW, MIDDLE, FAST = gait(1), gait(3), gait(8, 0.5)
GAITS = (SLOW, MIDDLE, FAST)
STRAIGHT = ((0.0, 8.0),)


def ride(route: Route, heading: float = 0, leg: float = 0.5) -> Trip:
    return ridden(route, rounded(((0.0, 0.0), *route.points)), 1, heading, leg)


class RouteTest(CloseTest):
    def test_a_straight_way_is_cut_into_grains(self) -> None:
        way = rounded([(1, 2), (1, 2.09)])
        self.assert_close(way, [(1, 2 + 0.018 * part) for part in range(6)])

    def test_a_corner_is_cut_off_where_there_is_room(self) -> None:
        for far, cut in ((4, 0.6), (0.8, 0.4)):
            with self.subTest(far=far):
                way = rounded([(0, 0), (0, 2), (far, 2)])
                self.assert_close((way[0], way[-1]), ((0, 0), (far, 2)))
                on_bow = way[(way[:, 0] > 1e-9) & (way[:, 1] < 2 - 1e-9)]
                self.assertGreater(on_bow[:, 0].max(), cut - 0.05)
                self.assertLess(on_bow[:, 0].max(), cut)
                self.assertLess(on_bow[:, 1].min(), 2 - cut + 0.05)
                self.assertGreater(on_bow[:, 1].min(), 2 - cut)
                apart = np.linalg.norm(way - np.array([0, 2]), axis=1).min()
                self.assertAlmostEqual(apart, cut * math.sqrt(2) / 4, 3)

    def test_a_corner_is_round_wherever_it_is_and_has_as_many_places_as_it_needs(self) -> None:
        way = rounded([(0, 0), (0, 1.99), (3.99, 1.99)])
        self.assertEqual(len(way), 1 + 70 + 60 + 170)
        moved = rounded([(1, 2), (1, 3.99), (4.99, 3.99)])
        self.assert_close(moved, way + np.array([1, 2]))

    def test_no_two_places_are_further_apart_than_a_grain(self) -> None:
        way = rounded([(0, 0), (0, 2), (3, 2), (3, 0)])
        steps = np.linalg.norm(np.diff(way, axis=0), axis=1)
        self.assertLess(steps.max(), 0.02 + 1e-9)
        self.assertGreater(steps.min(), 0)


class PaceTest(CloseTest):
    def test_a_follower_goes_faster_when_it_falls_back_and_slower_when_it_catches_up(self) -> None:
        route = Route(STRAIGHT, GAITS, keeps=2)
        for level, gap, expected in (
            (0, 3.15, 0),
            (0, 3.2, 1),
            (1, 3.2, 2),
            (2, 3.2, 2),
            (2, 2.2, 2),
            (2, 2.1, 1),
            (1, 2.1, 0),
            (0, 2.1, 0),
        ):
            with self.subTest(level=level, gap=gap):
                self.assertEqual(pace(route, level, gap), expected)

    def test_the_gait_suits_the_speed_and_does_not_flicker(self) -> None:
        speeds = (1, 3, 8)
        for level, speed, expected in (
            (0, 2, 0),
            (0, 2.1, 1),
            (0, 6, 2),
            (1, 5.5, 1),
            (1, 1.75, 1),
            (1, 2 * (1 - 0.15), 1),
            (1, 1.65, 0),
            (2, 4.7, 2),
            (2, 4.6, 1),
            (2, 1, 0),
        ):
            with self.subTest(level=level, speed=speed):
                self.assertEqual(shown(speeds, level, speed), expected)


class RiddenTest(CloseTest):
    def test_an_animal_gathers_speed_and_brakes_before_its_goal(self) -> None:
        found = ride(Route(STRAIGHT, GAITS))
        self.assertEqual((found.places.starts, found.headings.starts), (1, 1))
        self.assert_close(found.places.at(math.inf), STRAIGHT[0])
        self.assert_close((found.speed(1), found.speed(1 + 10 * TICK)), (0, 6 * 0.5 * 10 * TICK))
        self.assertAlmostEqual(found.speeds.max(), 4)
        changes = np.diff(found.speeds) / TICK
        self.assertLess(changes.max(), 3 + 1e-9)
        self.assertGreater(changes[:-1].min(), -4.2)
        self.assertLess(found.speeds[-2], 0.6)
        gone = np.linalg.norm(np.diff(found.places.values, axis=0), axis=1)
        self.assert_close(gone[:-1], found.speeds[1:-1] * TICK)
        self.assert_close(np.diff(found.places.times), np.full(len(gone), TICK))

    def test_the_gait_changes_with_the_speed(self) -> None:
        found = ride(Route(STRAIGHT, GAITS))
        self.assertEqual(
            [id(one) for _, one in found.gaits],
            [id(one) for one in (SLOW, MIDDLE, FAST, MIDDLE, SLOW)],
        )
        times = [time for time, _ in found.gaits]
        self.assertEqual(times[0], 1)
        self.assertGreater(min(np.diff(times)), 0.4 - 1e-9)
        self.assertAlmostEqual(times[1], 1.4)
        self.assertGreater(found.speed(times[2]), 2.75)
        self.assertLess(found.speed(times[3]), 2.75 * 0.85)

    def test_a_foot_that_comes_down_near_the_goal_can_stay(self) -> None:
        found = ride(Route(STRAIGHT, GAITS))
        before, after = (found.places.at(found.closes + late)[1] for late in (-TICK, 0))
        self.assertLess(before, 8 - 0.06)
        self.assertGreaterEqual(after, 8 - 0.06)
        near = ridden(Route(((0, 0.06),), GAITS), np.array([[0, 0], [0, 0.06]]), 1, 0, 0.5)
        self.assertEqual(near.closes, 1)

    def test_a_goal_within_a_hair_is_reached_at_once(self) -> None:
        near = ridden(Route(((0, 0.01),), GAITS), np.array([[0, 0], [0, 0.01]]), 1, 0, 0.5)
        self.assert_close(near.places.times, (1, 1 + TICK))
        self.assert_close(near.places.at(math.inf), (0, 0.01))

    def test_a_ride_never_lasts_for_ever(self) -> None:
        with mock.patch.object(travel, "LONGEST", 31):
            found = ride(Route(STRAIGHT, GAITS))
        self.assertEqual(len(found.places.times), 1 + 30 + 1)

    def test_a_way_may_bend_at_a_single_place(self) -> None:
        way = np.array([[0, 0], [0, 2], [2, 2]])
        found = ridden(Route(((2, 2),), GAITS), way, 1, 0, 0.5)
        self.assert_close(found.places.at(math.inf), (2, 2))
        self.assert_close((found.headings.at(1), found.headings.at(math.inf)), ((0,), (90,)))

    def test_an_animal_turns_into_its_way_while_it_sets_off(self) -> None:
        for heading, points, ends in (
            (0, ((0.0, 8.0),), 0),
            (30, ((0.0, 8.0),), 0),
            (350, ((0.0, 8.0),), 360),
            (100, ((8.0, 0.0),), 90),
            (-280, ((8.0, 0.0),), -270),
        ):
            with self.subTest(heading=heading, points=points):
                found = ride(Route(points, GAITS), heading)
                self.assert_close(found.headings.at(1), (heading,))
                self.assertAlmostEqual(found.headings.at(1.25)[0], (heading + ends) / 2, 6)
                self.assert_close(found.headings.at(1.5), (ends,))
                self.assert_close(found.headings.at(math.inf), (ends,))

    def test_an_animal_slows_down_in_a_bend_and_before_it(self) -> None:
        corner = ((0.0, 4.0), (4.0, 4.0))
        found = ride(Route(corner, GAITS))
        headings = found.headings.values[:, 0]
        self.assertAlmostEqual(headings[-1], 90)
        turned = np.abs(np.diff(np.radians(headings))) / TICK
        self.assertAlmostEqual(turned.max(), 1.8, 6)
        middle = found.speeds[(headings > 40) & (headings < 50)]
        self.assertLess(middle.max(), 1.2)
        self.assertLess(found.speeds[: int(np.argmax(headings > 1))].max(), 4)
        self.assertGreater(np.diff(found.speeds)[:-1].min() / TICK, -6)
        self.assertGreater(ride(Route(((0.0, 4.0), (0.4, 8.0)), GAITS)).speeds.max(), 3.9)

    def test_an_animal_that_turns_back_never_spins(self) -> None:
        for back in (0.05, 0.4):
            with self.subTest(back=back):
                found = ride(Route(((0.0, 2.0), (back, 0.0)), GAITS))
                headings = found.headings.values[:, 0]
                self.assertGreater(headings[-1], 165)
                turned = np.abs(np.diff(np.radians(headings))) / TICK
                self.assertAlmostEqual(turned.max(), 1.8, 6)
                self.assertGreater(np.diff(found.places.times).min(), TICK - 1e-9)

    def test_a_follower_keeps_its_distance_from_somebody_who_walks(self) -> None:
        def lead(time: float) -> tuple[float, float]:
            return 0, 1 + 0.75 * time

        found = ride(Route(((0.0, 8.0),), GAITS, lead, keeps=1))
        times = np.arange(5, 8, 0.25)
        gaps = [lead(time)[1] - found.places.at(time)[1] for time in times]
        self.assertGreater(min(gaps), 0.5)
        self.assertLess(max(gaps), 1.7)

    def test_a_follower_sets_off_slowly_and_keeps_each_gait_for_a_while(self) -> None:
        found = ride(Route(STRAIGHT, GAITS, lambda _: (0, 99), keeps=1))
        for tick, speed in ((23, 0.5), (24, 0.5), (25, 0.55), (49, 1.5), (50, 1.55)):
            with self.subTest(tick=tick):
                self.assertAlmostEqual(found.speed(1 + tick * TICK), speed)

    def test_a_follower_dawdles_behind_somebody_who_is_near(self) -> None:
        slow = ride(Route(((0.0, 1.0),), (SLOW,), lambda _: (0, 0.5), keeps=2))
        self.assertAlmostEqual(slow.speeds.max(), 0.4 * 0.5)
        near = ride(Route(((0.0, 1.0),), (SLOW,), lambda _: (1.6, 0), keeps=2))
        self.assertAlmostEqual(near.speed(1.2), 0.8 * 0.5, 2)
        far = ride(Route(((0.0, 1.0),), (SLOW,), lambda _: (9, 0), keeps=2))
        self.assertAlmostEqual(far.speeds.max(), 0.5)


class TripTest(CloseTest):
    def test_a_trip_goes_to_the_end_of_its_route_when_there_is_time(self) -> None:
        found = given(trip(Route(STRAIGHT, (SLOW,)), (0, 0), 1, 0, 0.5))
        self.assert_close(found.places.at(math.inf), STRAIGHT[0])
        self.assertEqual(closing(found), found.closes + 1)
        exact = given(trip(Route(STRAIGHT, (SLOW,), until=closing(found)), (0, 0), 1, 0, 0.5))
        self.assert_close(exact.places.at(math.inf), STRAIGHT[0])

    def test_a_trip_ends_where_the_animal_can_still_stand_in_time(self) -> None:
        found = given(trip(Route(STRAIGHT, (SLOW,), until=8), (0, 0), 1, 0, 0.5))
        self.assertLessEqual(closing(found), 8)
        self.assertGreater(closing(found), 8 - 0.06)
        _, reached = found.places.at(math.inf)
        self.assertTrue(2.5 < reached < 3.5)

    def test_a_trip_that_ends_just_in_time_is_not_cut_short(self) -> None:
        way = rounded(((0.0, 0.0), *STRAIGHT))
        for places in (4, 50, len(way) - 1, len(way)):
            with self.subTest(places=places):
                part = ridden(Route(STRAIGHT, (SLOW,)), way[:places], 1, 0, 0.5)
                route = Route(STRAIGHT, (SLOW,), until=closing(part))
                found = given(trip(route, (0, 0), 1, 0, 0.5))
                self.assert_close(found.places.at(math.inf), way[places - 1])

    def test_an_animal_without_time_stays_where_it_is(self) -> None:
        self.assertIsNone(trip(Route(STRAIGHT, (SLOW,), until=1.9), (0, 0), 1, 0, 0.5))
        self.assertIsNone(trip(Route(((0.0, 0.01),), (SLOW,), until=0), (0, 0), 1, 0, 0.5))

    def test_a_trip_ends_with_a_round_of_its_last_gait(self) -> None:
        still = Ride(np.array([0.0]), np.zeros((1, 2)))
        found = Trip(still, still, np.zeros(1), ((0, SLOW), (2, FAST)), 3)
        self.assertEqual(closing(found), 3.5)


class EntryTest(CloseTest):
    trot = gait(
        1,
        contacts=[
            contact("leftFrontPaw", 0, 0, 0.5, 0.5),
            contact("rightFrontPaw", 0.5, 0.5, 1, 1),
        ],
    )

    def test_a_foot_fits_as_well_as_its_way_is_short(self) -> None:
        touches = [Touch(1, 1, 3, 3, 0, 0.5)]
        for ahead, moment, expected in (
            (None, 0.5, 0),
            (None, 1, 0.4**2),
            (None, 3, 0.4**2),
            (None, 3.5, 0),
            (0.3, 0.5, 0.15**2 + 0.3**2),
            (-0.3, 0.5, 0.15**2),
            (0.3, 1, (0.5 + 2 - 0.3) ** 2),
            (0.3, 2.5, (0.5 - 1 - 0.3) ** 2),
        ):
            with self.subTest(ahead=ahead, moment=moment):
                self.assertAlmostEqual(cost(touches, ahead, moment, 2), expected)

    def test_a_gait_starts_where_the_feet_have_the_shortest_way(self) -> None:
        for left, right, speed, expected in (
            (None, 0.0, 1, 0.75),
            (0.0, None, 1, 0.25),
            (0.25, None, 1, 0.03125),
            (0.1, None, 1, 0.15625),
            (None, -0.2, 1, 0.9375),
            (0.0, 0.3, 1, 0.53125),
            (0.3, 0.0, 1, 0.03125),
        ):
            with self.subTest(left=left, right=right):
                feet = {"leftFrontPaw": left, "rightFrontPaw": right}
                self.assertAlmostEqual(entry(self.trot, feet, speed), expected, 1)

    def test_a_foot_that_stands_ahead_in_the_gait_starts_with_it(self) -> None:
        far = gait(1, contacts=[contact("leftFrontPaw", 0, 0, 0.5, 0.5, ahead=0.2)])
        self.assertAlmostEqual(entry(far, {"leftFrontPaw": 0.2}, 1), 0.25)
        self.assertAlmostEqual(entry(far, {"leftFrontPaw": 0.1}, 0.5), 0.4375, 1)
