import itertools
import tempfile
import unittest
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import yaml

from animonio.character.errors import CharacterError
from animonio.character.figure.action.files import (
    LIBRARY,
    action_problems,
    gaits,
    library,
    load_action,
)
from animonio.character.figure.action.motion import FEET, Motion, flat, motion
from animonio.character.figure.action.plan import Order, Planner, alone
from animonio.character.figure.action.play import Performer, Posed
from animonio.character.figure.contract import BONES, SIDES
from tests.unit.character.figure.action.bodies import HANDS, Array, Build, build
from tests.unit.character.figure.action.test_motion import action, contact

NAMES = "celebrate, idle, jump, point, run, sit, walk, wave"
FPS = 30
MILLIMETRE = 0.001
TOUCHING = 0.0005
AXES = ("x", "y", "z", "twist")
CHILD = build()
BODIES = {
    "child": CHILD,
    "tiny": build(0.4),
    "adult": build(2, wide=0.8, long=0.9),
    "long legs": build(thigh=1.6, shin=1.5),
    "short legs": build(thigh=0.8, shin=0.75, wide=1.2),
}
MOTIONS = {name: motion(load_action(name), HANDS) for name in library()}


def problems(**fields: object) -> list[str]:
    return [str(problem) for problem in action_problems(action(**fields))]


def performer(made: Build, played: Motion) -> Performer:
    return Performer(made.rig, alone(made.rig, played))


def frames(played: Motion) -> Iterator[float]:
    return (frame / FPS for frame in range(round(played.length * FPS) + 2))


def down(played: Motion, side: str, time: float) -> bool:
    moment = played.phase(time)
    return any(touch.starts <= moment <= touch.ends for touch in played.touches[f"{side}Foot"])


def fastest(before: Posed, after: Posed) -> float:
    """Returns how far the bone that turns most turns between two frames, in degrees."""
    return max(
        abs((end - start + 180) % 360 - 180)
        for bone, turn in before.turns.items()
        for start, end in zip(turn, after.turns[bone], strict=True)
    )


class LoadActionTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)

    def failure(self, name: str) -> list[str]:
        with self.assertRaises(CharacterError) as raised:
            load_action(name)
        return [str(problem) for problem in raised.exception.problems]

    def test_every_action_of_the_library_is_valid(self) -> None:
        self.assertEqual(", ".join(library()), NAMES)
        for name in library():
            with self.subTest(name):
                self.assertEqual(load_action(name), load_action(str(LIBRARY / f"{name}.yml")))

    def test_an_unknown_action_is_reported_with_those_that_exist(self) -> None:
        for name in ("dance", "../library/walk"):
            with self.subTest(name):
                self.assertEqual(
                    self.failure(name),
                    [f"{name}: is no action of the library, expected one of: {NAMES}"],
                )

    def test_an_action_of_ones_own_is_loaded_by_its_path(self) -> None:
        path = self.directory / "nod.yml"
        document = {"loop": False, "seconds": 1, "contacts": [], "poses": [{"at": 0}]}
        path.write_text(yaml.safe_dump(document), encoding="utf-8")
        self.assertEqual(load_action(str(path)), action(seconds=1))

    def test_mistakes_are_reported_with_the_path_of_the_file(self) -> None:
        path = self.directory / "nod.yml"
        self.assertEqual(
            self.failure(str(path)), [f"{path}: cannot be read: No such file or directory"]
        )
        path.write_text("loop: false\nseconds: 1\ncontacts: []\n", encoding="utf-8")
        self.assertEqual(self.failure(str(path)), [f"{path}: poses: is required"])
        document = {
            "loop": False,
            "seconds": 1,
            "contacts": [],
            "poses": [{"at": 0, "turns": {"tail": {}, "head": {"x": 26}}}],
        }
        path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
        self.assertEqual(
            self.failure(str(path)),
            [
                f"{path}: poses[0].turns.tail: unknown bone",
                f"{path}: poses[0].turns.head.x: 26 is beyond the limits -25 to 25",
            ],
        )


class PoseProblemsTest(unittest.TestCase):
    def test_every_unknown_bone_and_hand_shape_is_named(self) -> None:
        shapes = "relaxed, open, pointing, gripping"
        self.assertEqual(
            problems(
                poses=[
                    {"at": 0, "turns": {"leftEar": {"x": 5}, "head": {}}},
                    {"at": 1, "hands": {"left": "open", "right": "fist"}, "turns": {"tail": {}}},
                ]
            ),
            [
                "poses[0].turns.leftEar: unknown bone",
                f"poses[1].hands.right: unknown hand shape 'fist', expected one of: {shapes}",
                "poses[1].turns.tail: unknown bone",
            ],
        )

    def test_every_turn_beyond_the_limits_of_its_bone_is_named(self) -> None:
        limits = {
            "leftUpperArm": {"x": -160, "y": 60, "z": 110, "twist": -60},
            "rightUpperArm": {"x": 50, "y": -60, "z": -110, "twist": 60},
        }
        self.assertEqual(problems(poses=[{"at": 0, "turns": limits}]), [])
        beyond = {
            "leftUpperArm": {"x": -160.5, "y": 60, "z": -31, "twist": 61},
            "rightUpperArm": {"z": 31},
            "leftLowerLeg": {"y": 1},
        }
        self.assertEqual(
            problems(poses=[{"at": 0, "turns": beyond}]),
            [
                "poses[0].turns.leftUpperArm.x: -160.5 is beyond the limits -160 to 50",
                "poses[0].turns.leftUpperArm.z: -31 is beyond the limits -30 to 110",
                "poses[0].turns.leftUpperArm.twist: 61 is beyond the limits -60 to 60",
                "poses[0].turns.rightUpperArm.z: 31 is beyond the limits -110 to 30",
                "poses[0].turns.leftLowerLeg.y: 1 is beyond the limits 0 to 0",
            ],
        )


class TimeProblemsTest(unittest.TestCase):
    def test_poses_follow_each_other(self) -> None:
        self.assertEqual(
            problems(poses=[{"at": 1}, {"at": 1}, {"at": 1.5}, {"at": 0.5}]),
            [
                "poses[1].at: must be later than the pose before",
                "poses[3].at: must be later than the pose before",
            ],
        )

    def test_poses_lie_within_the_action(self) -> None:
        poses = [{"at": 0}, {"at": 2}]
        self.assertEqual(problems(poses=poses), [])
        self.assertEqual(
            problems(poses=[*poses, {"at": 2.5}]), ["poses[2].at: lies after the end of the action"]
        )
        message = "must lie before the end, where the loop starts again"
        self.assertEqual(problems(poses=poses, loop=True), [f"poses[1].at: {message}"])
        self.assertEqual(problems(poses=[{"at": 2.5}], loop=True), [f"poses[0].at: {message}"])


class ContactProblemsTest(unittest.TestCase):
    def test_a_contact_goes_on_in_time_and_ends_with_the_action(self) -> None:
        valid = contact("leftFoot", 0, 0, 2, 2)
        self.assertEqual(problems(contacts=[valid]), [])
        back = "must not go back in time from starts over flat and rises to ends"
        self.assertEqual(
            problems(
                contacts=[
                    contact("leftFoot", 1, 0.5, 1, 1),
                    contact("rightFoot", 0, 1, 0.5, 1),
                    contact("rightFoot", 0, 1, 2, 1.5),
                    contact("hips", 0, 0, 2, 2.5),
                ]
            ),
            [
                f"contacts[0]: {back}",
                f"contacts[1]: {back}",
                f"contacts[2]: {back}",
                "contacts[3].ends: lies after the end of the action",
            ],
        )

    def test_a_contact_of_a_loop_may_end_in_the_next_round(self) -> None:
        self.assertEqual(problems(loop=True, contacts=[contact("leftFoot", 1, 1, 2, 3)]), [])

    def test_a_foot_leaves_the_ground_before_it_touches_it_again(self) -> None:
        message = "touches the ground again before it has left it"
        self.assertEqual(
            problems(contacts=[contact("leftFoot", 1, 1, 2, 2), contact("leftFoot", 0, 0, 1, 1.5)]),
            [f"contacts: leftFoot {message}"],
        )
        self.assertEqual(
            problems(contacts=[contact("leftFoot", 0, 0, 1, 1), contact("leftFoot", 1, 1, 2, 2)]),
            [],
        )
        self.assertEqual(
            problems(loop=True, contacts=[contact("hips", 1, 1, 2, 3.5)]),
            [f"contacts: hips {message}"],
        )

    def test_only_a_foot_stands_somewhere(self) -> None:
        self.assertEqual(problems(contacts=[contact("leftFoot", 0, 0, 1, 1, left=1, ahead=1)]), [])
        for place in ({"left": 0.5}, {"ahead": 0.5}):
            with self.subTest(place=place):
                self.assertEqual(
                    problems(contacts=[contact("hips", 0, 0, 1, 1, **place)]),
                    ["contacts[0]: the poses move the hips, so left and ahead are only for a foot"],
                )


class LibraryTest(unittest.TestCase):
    def test_the_library_holds_the_eight_actions(self) -> None:
        self.assertEqual(", ".join(library()), NAMES)
        loops = {name for name, played in MOTIONS.items() if played.loop}
        self.assertEqual(loops, {"celebrate", "idle", "run", "walk"})
        moving = {name for name, played in MOTIONS.items() if played.speed > 0}
        self.assertEqual(moving, {"run", "walk"})

        self.assertEqual(gaits(), moving)
        staying = {name for name, played in MOTIONS.items() if played.stays}
        self.assertEqual(staying, {"point", "sit"})

    def test_an_action_that_plays_once_begins_and_ends_on_both_feet(self) -> None:
        for (name, played), foot in itertools.product(MOTIONS.items(), FEET):
            with self.subTest(action=name, foot=foot):
                for time in () if played.loop else (0, played.length):
                    self.assertTrue(flat(played.touches[foot], time))

    def test_a_foot_on_the_ground_stays_there_on_every_body(self) -> None:
        for (body, made), (name, played) in itertools.product(BODIES.items(), MOTIONS.items()):
            shown = performer(made, played)
            before: dict[str, Array] = {}
            for time in frames(played):
                found = shown.at(time)
                for side in SIDES:
                    points = made.foot(side, found.posed) + np.array([0, 0, found.place[1]])
                    lowest = points[:, 1].min()
                    self.assertGreater(lowest, -1e-9, (body, name, side, time))
                    if not down(played, side, time):
                        before.pop(side, None)
                        continue
                    self.assertLess(lowest, 1e-9, (body, name, side, time))
                    if side in before:
                        kept = (points[:, 1] < TOUCHING) & (before[side][:, 1] < TOUCHING)
                        slid = np.linalg.norm((points - before[side])[kept], axis=1)
                        self.assertLess(slid.max(initial=0), MILLIMETRE, (body, name, side, time))
                    before[side] = points

    def test_every_turn_stays_within_the_limits_of_its_bone(self) -> None:
        for (body, made), (name, played) in itertools.product(BODIES.items(), MOTIONS.items()):
            shown = performer(made, played)
            for time in frames(played):
                for bone, turn in shown.at(time).posed.turns.items():
                    for axis, degrees in zip(AXES, turn, strict=True):
                        low, high = getattr(BONES[bone], axis)
                        place = (body, name, bone, axis, time)
                        self.assertGreater(degrees, low - 1e-6, place)
                        self.assertLess(degrees, high + 1e-6, place)

    def test_a_wave_moves_the_shoulders_the_chest_and_the_head_with_the_arm(self) -> None:
        played = MOTIONS["wave"]
        for bone in ("hips", "spine", "chest", "neck", "head", "leftShoulder", "rightShoulder"):
            with self.subTest(bone=bone):
                turns = [played.turn(bone, time) for time in frames(played)]
                self.assertGreater(max(np.ptp(turns, axis=0)), 1.5)

    def test_every_action_moves_the_trunk_and_the_head(self) -> None:
        for name, played in MOTIONS.items():
            for bone in ("spine", "chest", "head"):
                with self.subTest(action=name, bone=bone):
                    turns = [played.turn(bone, time) for time in frames(played)]
                    self.assertGreater(max(np.ptp(turns, axis=0)), 1.5)

    def test_a_loop_goes_on_without_a_jump(self) -> None:
        for name, played in MOTIONS.items():
            if played.loop:
                with self.subTest(action=name):
                    shown = performer(CHILD, played)
                    last, first = (
                        shown.at(time).posed for time in (played.length - 1e-6, played.length)
                    )
                    self.assertLess(fastest(last, first), 0.01)
                    self.assertLess(max(np.abs(np.subtract(last.shift, first.shift))), 1e-5)

    def change(self, one: str, other: str) -> list[Posed]:
        """Returns the poses from one action until the next one is reached."""
        asked = [
            Order(starts, MOTIONS[name], (0, far) if name in gaits() else None, None)
            for starts, name, far in ((0, one, 0.5), (1, other, 1))
        ]
        planner = Planner(CHILD.rig, MOTIONS["idle"], 0, (0, 0), lambda _: 0)
        shown = Performer(CHILD.rig, planner.plan(asked, 9))
        after = next(cue for cue in shown.plan.cues[1:] if cue.motion is MOTIONS[other])
        ends = after.starts + after.blend + 1 / FPS
        return [shown.at(1 + frame / FPS).posed for frame in range(-1, round((ends - 1) * FPS))]

    def test_every_action_goes_over_into_every_other_without_a_jump(self) -> None:
        turned = {
            name: max(
                fastest(*pair)
                for pair in itertools.pairwise(
                    performer(CHILD, played).at(time).posed for time in frames(played)
                )
            )
            for name, played in MOTIONS.items()
        }
        for one, other in itertools.permutations(MOTIONS, 2):
            with self.subTest(before=one, after=other):
                shown = self.change(one, other)
                changed = max(fastest(*pair) for pair in itertools.pairwise(shown))
                self.assertLess(changed, max(35, turned[one], turned[other]) + 1)
                lowest = min(
                    CHILD.foot(side, posed)[:, 1].min() for posed in shown for side in SIDES
                )
                self.assertGreater(lowest, -1e-9)

    def test_a_foot_that_stands_in_both_actions_stands_during_the_change(self) -> None:
        for one, other in itertools.permutations(("idle", "wave", "point"), 2):
            shown = self.change(one, other)
            for side in SIDES:
                with self.subTest(before=one, after=other, side=side):
                    places = [CHILD.foot(side, posed) for posed in shown]
                    self.assertLess(np.ptp(places, axis=0).max(), 1e-9)
