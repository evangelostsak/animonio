import math
from dataclasses import replace
from typing import Any

import numpy as np

from animonio.character.figure.action.play import Posed, Shown, smooth
from animonio.environment.definition import Edges, Spot, Thing
from animonio.stages.compose.acting.camera import (
    STATURE,
    Filmed,
    Take,
    arrived,
    beyond,
    box,
    check,
    fitted,
    goal,
    path,
    shown,
    smoothed,
    standing,
    subjects,
    takes,
)
from animonio.stages.compose.acting.gaze import Head
from animonio.stages.compose.acting.space import POSITION, Space
from animonio.stages.compose.acting.stage import Played
from animonio.stages.compose.inputs import ComposeError
from tests.unit.character.figure.action.test_rig import CloseTest
from tests.unit.stages.compose.acting.lively.roles import (
    FPS,
    MEADOW,
    SPACE,
    TIMED,
    character,
    filmed,
    scenery,
)
from tests.unit.stages.compose.acting.test_space import seen

type Point = tuple[float, float, float]

SIGN = {"type": "text", "text": "Hi", "id": "sign", "x": 0.9, "y": 0.2}


def pictured(place: Any, points: Any, aspect: float = SPACE.aspect) -> Any:
    """Returns where a camera that stands at a place shows each point, across and down."""
    moved = np.array(place) - np.array(POSITION)
    return np.array([seen(aspect, tuple(np.array(point) - moved))[:2] for point in points])


def first(scene: Filmed) -> Take:
    return takes(scene.scenery.scene, scene.timed, scene.fps)[0]


class TakeTest(CloseTest):
    def takes(self, *camera: dict[str, Any]) -> list[Take]:
        made = scenery(character(), around=MEADOW, camera=camera)
        return takes(made.scene, TIMED, FPS)

    def test_takes_start_with_the_scene_a_line_or_seconds_after_them(self) -> None:
        found = self.takes(
            {"line": "l02", "after": 0.5}, {"after": 1}, {}, {"line": "l01", "after": 0.25}
        )
        self.assert_close([one.starts for one in found], (10, 11, 11.25, 13.5))
        self.assert_close([one.ends for one in found], (11, 11.25, 13.5, 16))
        self.assertEqual([one.shot.line for one in found], [None, None, "l01", "l02"])

    def test_a_take_keeps_the_frame_and_the_subjects_of_the_one_before(self) -> None:
        found = self.takes(
            {"after": 4, "show": ["gate"]},
            {},
            {"after": 1, "frame": "close"},
            {"after": 2, "show": ["max", "well"]},
            {"after": 3, "frame": "medium"},
        )
        self.assertEqual(
            [(one.frame, one.show) for one in found],
            [
                ("wide", ()),
                ("close", ()),
                ("close", ("max", "well")),
                ("medium", ("max", "well")),
                ("medium", ("gate",)),
            ],
        )

    def test_a_take_after_the_end_of_the_scene_is_reported(self) -> None:
        self.assertEqual(len(self.takes({"after": 5.9})), 1)
        for after, late in ((6, "0.00"), (7.25, "1.25")):
            with self.subTest(after=after), self.assertRaises(ComposeError) as caught:
                self.takes({}, {"after": after})
            self.assertEqual(
                str(caught.exception),
                f"scene walk: camera[1].after: starts {late} s after the scene has ended",
            )


class CornerTest(CloseTest):
    def test_a_box_hangs_from_its_upper_edge(self) -> None:
        self.assertEqual(
            box((1, 2, 3), 1.5, 0.5, 0.25),
            [(0.75, 2, 3), (0.75, 0.5, 3.5), (1.25, 2, 3), (1.25, 0.5, 3.5)],
        )

    def test_a_thing_is_seen_from_its_top_and_a_place_as_a_character(self) -> None:
        thing = Thing.model_validate(
            {"model": "a", "across": 1, "depth": 2, "height": 2, "lift": 0.5}
        )
        spot = Spot(across=1, depth=2)
        for one, frame, high, low, half in (
            (thing, "wide", 2.5, 0.5, 0.6),
            (thing, "medium", 2.5, 2.5 - 2 * 0.64, 0.6),
            (thing, "close", 2.5, 2.5 - 2 * 0.46, 0.6),
            (spot, "wide", STATURE, 0, 0.36),
            (spot, "close", STATURE, STATURE * 0.54, 0.36),
        ):
            with self.subTest(one=type(one).__name__, frame=frame):
                self.assert_close(
                    np.ravel(standing(one, frame)),
                    np.ravel(
                        [
                            (1 - half, high, -2),
                            (1 - half, low, -2),
                            (1 + half, high, -2),
                            (1 + half, low, -2),
                        ]
                    ),
                )

    def played(self) -> Played:
        """Returns a character in the frames 105 to 107 whose head goes ahead of its feet."""
        role = scenery(character(), windows={0: (105, 108)}).roles[0]
        still = Posed((0, 0, 0), {})
        places = tuple(Shown((number, -number), 0, still) for number in range(3))
        heads = tuple(
            Head(role.figure.skeleton, (number + 0.1, 0.8, 0.2 - number), np.eye(3))
            for number in range(3)
        )
        return Played(role, (), places, heads, 1.2, 0.4)

    def test_a_wide_shot_shows_an_animal_from_nose_to_tail(self) -> None:
        body = replace(self.played(), ends=(-0.5, 0.75))
        for up, heading, ends in (
            (0, 0, ((0, -0.5), (0, 0.75))),
            (0.3, 90, ((-0.5, 0), (0.75, 0))),
        ):
            with self.subTest(heading=heading):
                posed = Posed((0, up, 0), {})
                stands = replace(body, shown=(Shown((1, -2), heading, posed),))
                top = 1.2 + up
                self.assert_close(
                    np.ravel(shown(stands, "wide", 105)),
                    np.ravel(
                        [
                            (1 + across + side * 0.36, high, -2 + near)
                            for across, near in ends
                            for side in (-1, 1)
                            for high in (top, 0)
                        ]
                    ),
                )
        raised = replace(body, hair=0.9)
        tops = {round(corner[1], 9) for corner in shown(raised, "wide", 105)}
        self.assertEqual(tops, {0, 1.7})

    def test_a_wide_shot_shows_a_character_from_the_hair_to_the_feet(self) -> None:
        for index, number in ((0, 0), (104, 0), (105, 0), (106, 1), (107, 2), (108, 2), (150, 2)):
            with self.subTest(index=index):
                left, right = number + 0.1 - 0.46, number + 0.1 + 0.46
                self.assert_close(
                    np.ravel(shown(self.played(), "wide", index)),
                    np.ravel(
                        [
                            (left, 1.2, 0.2 - number),
                            (left, 0, -number),
                            (right, 1.2, 0.2 - number),
                            (right, 0, -number),
                        ]
                    ),
                )

    def test_a_nearer_shot_hangs_from_the_hair(self) -> None:
        for frame, low in (("medium", 1.2 * 0.36), ("close", 1.2 * 0.54)):
            with self.subTest(frame=frame):
                self.assert_close(
                    np.ravel(shown(self.played(), frame, 106)),
                    np.ravel(
                        [
                            (1.1 - 0.36, 1.2, -0.8),
                            (1.1 - 0.36, low, -0.8),
                            (1.1 + 0.36, 1.2, -0.8),
                            (1.1 + 0.36, low, -0.8),
                        ]
                    ),
                )

    def test_a_nearer_shot_reaches_below_the_low_head_of_an_animal(self) -> None:
        animal = replace(self.played(), ends=(-0.5, 0.75))
        for frame, low in (("medium", 1.2 * 0.1), ("close", 1.2 * 0.3)):
            with self.subTest(frame=frame):
                found = shown(animal, frame, 106)
                self.assert_close([up for _, up, _ in found], (1.2, low, 1.2, low))


class SubjectTest(CloseTest):
    def test_a_take_shows_every_character_or_those_it_names(self) -> None:
        scene = filmed(SIGN, character(x=0.3), character(id="ann", x=0.7))
        shot = scenery(around=MEADOW, camera=({},)).scene.camera[0]
        figures = {name: scene.cast[number] for name, number in (("max", 1), ("ann", 2))}
        for show, names in (
            ((), ("max", "ann")),
            (("ann",), ("ann",)),
            (("ann", "max"), ("ann", "max")),
        ):
            with self.subTest(show=show):
                found = subjects(scene, Take(10, 16, shot, "medium", show))
                self.assertEqual(found.shape, (60, 4 * len(names), 3))
                for index in (0, 59):
                    expected = [
                        corner
                        for name in names
                        for corner in shown(figures[name], "medium", 100 + index)
                    ]
                    self.assert_close(np.ravel(found[index]), np.ravel(expected))

    def test_places_and_things_stand_still_beside_the_characters(self) -> None:
        scene = filmed(character(x=0.3))
        shot = scenery(around=MEADOW, camera=({},)).scene.camera[0]
        found = subjects(scene, Take(10, 16, shot, "wide", ("oak", "max", "gate")))
        self.assertEqual(found.shape, (60, 12, 3))
        expected = [
            *shown(scene.cast[0], "wide", 130),
            *standing(MEADOW.things["oak"], "wide"),
            *standing(MEADOW.places["gate"], "wide"),
        ]
        self.assert_close(np.ravel(found[30]), np.ravel(expected))


class FitTest(CloseTest):
    def fit(self, points: Any, frame: str, *, captions: bool = False, aspect: float = 2) -> Any:
        """Returns where the points are in the picture: the lowest and highest value across, then
        down."""
        place = fitted(np.array([points]), Space(aspect), frame, captions=captions)[0]
        found = pictured(place, points, aspect)
        return (
            *found[:, 0].take([found[:, 0].argmin(), found[:, 0].argmax()]),
            *found[:, 1].take([found[:, 1].argmin(), found[:, 1].argmax()]),
        )

    def test_a_tall_subject_fills_the_picture_from_top_to_bottom(self) -> None:
        points = [(0.9, 1.2, -1.1), (0.9, 0, -1), (1.1, 1.2, -1.1), (1.1, 0, -1)]
        for frame, captions, top, bottom in (
            ("wide", False, 0.12, 0.88),
            ("wide", True, 0.12, 0.8),
            ("medium", False, 0.1, 1),
            ("medium", True, 0.1, 1),
            ("close", True, 0.1, 1),
        ):
            with self.subTest(frame=frame, captions=captions):
                left, right, high, low = self.fit(points, frame, captions=captions)
                self.assert_close((high, low), (top, bottom))
                self.assertAlmostEqual(left + right, 1, places=3)
                self.assertGreater(left, 0.05)

    def test_a_broad_subject_fills_the_picture_from_side_to_side(self) -> None:
        points = [(-3, 0.6, 1), (-3, 0.2, 1), (2, 0.6, -2), (2, 0.2, -2)]
        for frame, captions, bottom in (
            ("wide", False, 0.88),
            ("wide", True, 0.8),
            ("medium", False, None),
            ("close", True, None),
        ):
            with self.subTest(frame=frame, captions=captions):
                left, right, high, low = self.fit(points, frame, captions=captions)
                self.assert_close((left, right), (0.05, 0.95))
                if bottom is None:
                    self.assertAlmostEqual(high, 0.1)
                    self.assertLess(low, 1)
                else:
                    self.assertAlmostEqual(low, bottom)
                    self.assertGreater(high, 0.12)

    def test_a_narrow_video_moves_the_camera_back(self) -> None:
        points = np.array([[(-0.4, 1.2, 0), (-0.4, 0, 0), (0.4, 1.2, 0), (0.4, 0, 0)]])
        broad, narrow = (
            fitted(points, Space(aspect), "wide", captions=False)[0] for aspect in (2, 0.5)
        )
        self.assertGreater(narrow[2], broad[2] + 0.5)

    def test_every_picture_is_framed_on_its_own(self) -> None:
        near = [(-0.2, 1.2, 0), (0.2, 0, 0)]
        far = [(2.8, 1.2, -4), (3.2, 0, -4)]
        both = fitted(np.array([near, far]), SPACE, "wide", captions=False)
        for place, points in zip(both, (near, far), strict=True):
            alone = fitted(np.array([points]), SPACE, "wide", captions=False)[0]
            self.assert_close(place, alone)
        self.assert_close(both[1] - both[0], (3, 0, -4))


class SmoothTest(CloseTest):
    def test_a_path_that_stands_still_or_runs_straight_stays_as_it_is(self) -> None:
        still = np.tile((1.0, 2.0, 3.0), (30, 1))
        self.assert_close(np.ravel(smoothed(still, 10)), np.ravel(still))
        ramp = np.arange(60.0)[:, None] * (1, 2, -1)
        self.assert_close(np.ravel(smoothed(ramp, 10)[12:48]), np.ravel(ramp[12:48]))

    def test_a_jolt_spreads_over_four_tenths_of_a_second_to_each_side(self) -> None:
        for fps, step in ((10, 4), (30, 12), (1, 0.4)):
            reach = round(3 * step)
            jolt = np.zeros((101, 3))
            jolt[50, 1] = 1
            found = smoothed(jolt, fps)
            weights = {way: math.exp(-((way / step) ** 2) / 2) for way in range(-reach, reach + 1)}
            total = sum(weights.values())
            for index in range(101):
                with self.subTest(fps=fps, index=index):
                    expected = weights.get(index - 50, 0) / total
                    self.assert_close(found[index], (0, expected, 0))


class ArriveTest(CloseTest):
    def test_a_camera_moves_off_and_stops_softly(self) -> None:
        for since in (-1, 0, 0.5, 1, 1.5, 2, 3):
            with self.subTest(since=since):
                self.assertEqual(arrived(since, 2), smooth(since / 2))
        self.assertEqual((arrived(-1, 2), arrived(1, 2), arrived(2, 2)), (0, 0.5, 1))

    def test_a_cut_is_there_at_once(self) -> None:
        self.assertEqual([arrived(since, 0) for since in (-0.1, 0, 0.1)], [0, 1, 1])


class GoalTest(CloseTest):
    WALK = character({"after": 1, "go": {"across": 2}}, across=0)

    def test_a_wide_shot_holds_the_whole_walk_until_the_next_one(self) -> None:
        scene = filmed(self.WALK, camera=({"after": 0.5},))
        take = first(scene)
        for ends in (12, 16):
            with self.subTest(ends=ends):
                found = goal(scene, replace(take, ends=ends))
                self.assertEqual(found.shape, (60, 3))
                self.assertEqual(np.ptp(found, axis=0).max(), 0)
                last = min(59, ends * 10 - 100)
                points = subjects(scene, take)[5 : last + 1].reshape(1, -1, 3)
                self.assert_close(found[0], fitted(points, SPACE, "wide", captions=False)[0])
        early = goal(scene, replace(take, ends=12))
        self.assertGreater(goal(scene, take)[0, 0], early[0, 0] + 0.1)

    def test_a_nearer_shot_frames_its_subject_where_the_camera_arrives(self) -> None:
        for seconds, ends, index in ((2, 16, 25), (2, 11.5, 15), (0, 16, 5), (9, 16, 59)):
            with self.subTest(seconds=seconds, ends=ends):
                shot = {"after": 0.5, "frame": "close", "seconds": seconds}
                scene = filmed(self.WALK, camera=(shot,))
                take = replace(first(scene), ends=ends)
                points = subjects(scene, take)[index : index + 1]
                expected = fitted(points, SPACE, "close", captions=False)[0]
                found = goal(scene, take)
                self.assert_close(np.ravel(found), np.ravel(np.tile(expected, (60, 1))))

    def test_a_camera_that_follows_moves_along(self) -> None:
        scene = filmed(self.WALK, camera=({"frame": "medium", "follow": True},))
        take = first(scene)
        found = goal(scene, take)
        expected = smoothed(fitted(subjects(scene, take), SPACE, "medium", captions=False), FPS)
        self.assert_close(np.ravel(found), np.ravel(expected))
        self.assertGreater(found[-1, 0] - found[0, 0], 1.5)

    def test_captions_keep_the_feet_above_them(self) -> None:
        for follow in (False, True):
            with self.subTest(follow=follow):
                scene = filmed(character(), camera=({"follow": follow},), captions=True)
                place = goal(scene, first(scene))[30]
                down = pictured(place, subjects(scene, first(scene))[30])[:, 1]
                self.assertAlmostEqual(down.max(), 0.8, places=2)


class PathTest(CloseTest):
    def test_a_camera_without_a_shot_stands_still(self) -> None:
        found = path(filmed(character()))
        self.assertEqual((found.shape, np.abs(found).max()), ((60, 3), 0))

    def test_the_first_shot_of_a_scene_is_there_from_the_start(self) -> None:
        scene = filmed(character(), camera=({"frame": "close"},))
        there = goal(scene, first(scene))[0] - POSITION
        self.assert_close(np.ravel(path(scene)), np.ravel(np.tile(there, (60, 1))))

    def test_a_later_shot_moves_there_from_where_the_camera_was(self) -> None:
        camera = (
            {"after": 1, "frame": "close", "seconds": 2},
            {"after": 4, "show": ["gate"], "seconds": 0},
        )
        scene = filmed(character(), camera=camera)
        near, away = takes(scene.scenery.scene, TIMED, FPS)
        close = goal(scene, near)[0] - POSITION
        cut = goal(scene, away)[0] - POSITION
        found = path(scene)
        for index, expected in (
            (0, np.zeros(3)),
            (10, np.zeros(3)),
            (15, close * smooth(0.25)),
            (20, close / 2),
            (30, close),
            (39, close),
            (40, cut),
            (59, cut),
        ):
            with self.subTest(index=index):
                self.assert_close(found[index], expected)

    def test_a_shot_soon_after_the_start_and_a_second_one_at_the_start_move(self) -> None:
        still = {"frame": "wide", "seconds": 1}
        near = {"frame": "close", "seconds": 1}
        soon = path(filmed(character(), camera=(near | {"after": 0.1},)))
        self.assert_close(soon[1], (0, 0, 0))
        self.assertLess(soon[6, 2], -0.1)
        self.assertGreater(soon[6, 2], soon[20, 2] + 0.1)
        both = path(filmed(character(), camera=(still, near)))
        self.assertGreater(both[0, 2], both[10, 2] + 0.5)


class EdgeTest(CloseTest):
    ROOMY = Edges(left=30, right=30, back=6, front=20, top=30)

    def reaches(self, moved: Point, edges: Edges) -> dict[str, float]:
        """Returns how far the picture reaches to each side, found by looking through it."""
        camera = np.array(POSITION) + moved
        found = []
        for down in np.linspace(0, 1, 2001):
            x, y, z = SPACE.ray(1, float(down))
            along = (-edges.back - camera[2]) / z
            if y < 0:
                along = min(along, -camera[1] / y)
            found.append((camera[0] + x * along, camera[1] + y * along, camera[2] + z * along))
        across, up, near = np.max(found, axis=0)
        return {
            "left": across - 2 * camera[0] - edges.left,
            "right": across - edges.right,
            "front": near - edges.front,
            "top": up - edges.top,
        }

    def test_a_picture_inside_the_edges_is_fine(self) -> None:
        self.assertIsNone(beyond(np.zeros((5, 3)), SPACE, self.ROOMY))

    def test_the_picture_is_held_against_every_edge(self) -> None:
        for name, value in (("left", 1), ("right", 1), ("front", -3), ("top", 0.5)):
            for moved in ((0, 0, 0), (0.7, 0.4, 0.5), (-0.7, 0.8, -1), (0, -0.7, -2)):
                with self.subTest(name=name, moved=moved):
                    edges = self.ROOMY.model_copy(update={name: value})
                    found = beyond(np.array([moved]), SPACE, edges)
                    most = self.reaches(moved, edges)[name]
                    self.assertGreater(most, 0)
                    if found is None:
                        self.fail("nothing is beyond the edge")
                    self.assertEqual(found[:2], (0, name))
                    self.assertAlmostEqual(found[2], most, delta=0.005)

    def test_the_wall_is_widest_at_the_lower_edge_when_the_ground_is_below_it(self) -> None:
        edges = self.ROOMY.model_copy(update={"right": 0.5})
        moved = (0.0, 1.5, -5.0)
        found = beyond(np.array([moved]), SPACE, edges)
        if found is None:
            self.fail("nothing is beyond the edge")
        self.assertAlmostEqual(found[2], self.reaches(moved, edges)["right"], delta=0.005)

    def test_the_frame_that_reaches_farthest_is_named(self) -> None:
        edges = self.ROOMY.model_copy(update={"right": 4, "left": 4})
        moved = np.array([(0, 0, 0), (1, 0, 0), (-3, 0, 0), (2, 0, 0)], np.float64)
        found = beyond(moved, SPACE, edges)
        if found is None:
            self.fail("nothing is beyond the edge")
        self.assertEqual(found[:2], (2, "left"))

    def test_touching_an_edge_is_not_beyond_it(self) -> None:
        edges = self.ROOMY.model_copy(update={"top": 0.0})
        found = beyond(np.zeros((1, 3)), SPACE, edges)
        if found is None:
            self.fail("nothing is beyond the edge")
        reached = found[2]
        self.assertIsNone(
            beyond(np.zeros((1, 3)), SPACE, edges.model_copy(update={"top": reached}))
        )
        self.assertIsNotNone(
            beyond(np.zeros((1, 3)), SPACE, edges.model_copy(update={"top": reached - 1e-3}))
        )

    def test_a_scene_names_when_its_camera_shows_too_much(self) -> None:
        scene = filmed(character())
        moved = np.zeros((60, 3))
        self.assertIsNone(check(scene, moved))
        moved[25, 0] = 6
        found = beyond(moved, SPACE, MEADOW.edges)
        if found is None:
            self.fail("nothing is beyond the edge")
        self.assertEqual(
            check(scene, moved),
            f"scene walk: 2.50 s after its start the camera shows {found[2]:.2f} m beyond the "
            "right edge of meadow@v1",
        )
