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
    Shelf,
    action_problems,
    check_action,
    load_action,
)
from animonio.character.figure.action.motion import Motion, flat, motion
from animonio.character.figure.action.plan import Order, Planner, alone
from animonio.character.figure.action.play import Performer, Posed
from animonio.character.figure.contract import (
    FOLDERS,
    FOUR_LEGGED,
    SIDES,
    SKELETONS,
    TWO_LEGGED,
    Kind,
)
from tests.unit.character.figure.action.bodies import HANDS, SHELF, Array, Build, build, dog
from tests.unit.character.figure.action.test_motion import action, contact

NAMES = "celebrate, idle, jump, point, run, sit, walk, wave"
ANIMAL_NAMES = (
    "bark, curious, dig, give-paw, howl, idle, jump, lie, play-bow, run, sad, shake, sit, sleep, "
    "sniff, stand, tail-still, trot, wag, walk"
)
RAISED = {("curious", "leftFrontPaw"), ("give-paw", "leftFrontPaw")}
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
DOG = dog()
DOGS = {"dog": DOG, "wolf": dog(1.8, wide=0.9), "puppy": dog(0.5, long=0.95, wide=1.1)}
MOTIONS = {
    name: motion(load_action(name, TWO_LEGGED, SHELF), HANDS)
    for name in sorted(SHELF.files[TWO_LEGGED])
}
ANIMALS = {
    name: motion(load_action(name, FOUR_LEGGED, SHELF), {})
    for name in sorted(SHELF.files[FOUR_LEGGED])
}
NOD = {"loop": False, "seconds": 1, "contacts": [], "poses": [{"at": 0}]}
DEEDS = {name: played for name, played in ANIMALS.items() if not played.over}
PLAYED: list[tuple[str, Build, str, Motion]] = [
    (body, made, name, played)
    for bodies, motions in ((BODIES, MOTIONS), (DOGS, DEEDS))
    for body, made in bodies.items()
    for name, played in motions.items()
]


def problems(**fields: object) -> list[str]:
    return [str(problem) for problem in action_problems(action(**fields))]


def performer(made: Build, played: Motion) -> Performer:
    return Performer(made.rig, alone(made.rig, played))


def frames(played: Motion) -> Iterator[float]:
    return (frame / FPS for frame in range(round(played.length * FPS) + 2))


def down(played: Motion, foot: str, time: float) -> bool:
    moment = played.phase(time)
    return any(touch.starts <= moment <= touch.ends for touch in played.touches.get(foot, ()))


def aloft(played: Motion) -> list[int]:
    """Returns how many feet are on the ground in each frame of a round."""
    return [
        sum(down(played, foot, time) for foot in played.feet) for time in list(frames(played))[:-2]
    ]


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

    def failure(self, name: str, kind: Kind = TWO_LEGGED) -> list[str]:
        with self.assertRaises(CharacterError) as raised:
            load_action(name, kind, SHELF)
        return [str(problem) for problem in raised.exception.problems]

    def test_every_action_of_the_library_is_valid(self) -> None:
        for kind, names in ((TWO_LEGGED, NAMES), (FOUR_LEGGED, ANIMAL_NAMES)):
            self.assertEqual(", ".join(sorted(SHELF.files[kind])), names)
            for name, path in SHELF.files[kind].items():
                with self.subTest(kind=kind, name=name):
                    self.assertEqual(path.relative_to(LIBRARY).parts[0], FOLDERS[kind])
                    self.assertEqual(
                        load_action(name, kind, SHELF), load_action(str(path), kind, SHELF)
                    )

    def test_an_unknown_action_is_reported_with_those_that_exist(self) -> None:
        for kind, names in ((TWO_LEGGED, NAMES), (FOUR_LEGGED, ANIMAL_NAMES)):
            for name in ("dance", "../library/walk"):
                with self.subTest(kind=kind, name=name):
                    message = f"is no {kind} action, expected one of: {names}"
                    self.assertEqual(self.failure(name, kind), [f"{name}: {message}"])

    def test_an_action_of_ones_own_is_loaded_by_its_path(self) -> None:
        path = self.directory / "nod.yml"
        path.write_text(yaml.safe_dump(NOD), encoding="utf-8")
        self.assertEqual(load_action(str(path), TWO_LEGGED, SHELF), action(seconds=1))
        message = "skeleton: is made for a two-legged character, and this one is four-legged"
        self.assertEqual(self.failure(str(path), FOUR_LEGGED), [f"{path}: {message}"])

    def test_an_action_is_checked_for_every_skeleton_that_has_it(self) -> None:
        path = self.directory / "nod.yml"
        for skeleton in SKELETONS:
            path.write_text(yaml.safe_dump(NOD | {"skeleton": skeleton}), encoding="utf-8")
            check_action(str(path), SHELF)
        for name in ("walk", "wave", "wag"):
            check_action(name, SHELF)
        listed = ", ".join(sorted({*NAMES.split(", "), *ANIMAL_NAMES.split(", ")}))
        path.write_text(yaml.safe_dump(NOD | {"poses": [{"at": 2}]}), encoding="utf-8")
        for name, message in (
            ("dance", f"is no action, expected one of: {listed}"),
            (str(path), "poses[0].at: lies after the end of the action"),
        ):
            with self.subTest(name), self.assertRaises(CharacterError) as raised:
                check_action(name, SHELF)
            self.assertEqual(
                [str(one) for one in raised.exception.problems], [f"{name}: {message}"]
            )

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


class ShelfTest(unittest.TestCase):
    directory: Path
    shelf: Shelf

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name) / "actions"
        self.shelf = Shelf(LIBRARY, self.directory)

    def write(self, name: str, **fields: object) -> Path:
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(NOD | fields), encoding="utf-8")
        return path

    def failure(self) -> list[str]:
        with self.assertRaises(CharacterError) as raised:
            _ = self.shelf.files
        return [str(problem) for problem in raised.exception.problems]

    def test_a_shelf_without_files_of_a_workspace_holds_those_of_animonio(self) -> None:
        self.assertEqual(self.shelf.owned, {TWO_LEGGED: {}, FOUR_LEGGED: {}})
        self.assertEqual(self.shelf.files, SHELF.files)

    def test_the_files_of_a_workspace_have_a_name_for_the_skeleton_of_their_folder(self) -> None:
        two = self.write("two-legged/nod.yml")
        four = self.write("four-legged/nod.yml", skeleton=FOUR_LEGGED, seconds=2)
        only = self.write("four-legged/wave.yml", skeleton=FOUR_LEGGED)
        (self.directory / "notes.txt").write_text("mine", encoding="utf-8")
        self.assertEqual(
            self.shelf.owned, {TWO_LEGGED: {"nod": two}, FOUR_LEGGED: {"nod": four, "wave": only}}
        )
        self.assertEqual(self.shelf.files[TWO_LEGGED].keys(), {*NAMES.split(", "), "nod"})
        self.assertEqual(load_action("nod", TWO_LEGGED, self.shelf).seconds, 1)
        self.assertEqual(load_action("nod", FOUR_LEGGED, self.shelf).seconds, 2)
        self.assertEqual(self.shelf.kinds("nod", "action"), [TWO_LEGGED, FOUR_LEGGED])
        self.assertEqual(self.shelf.kinds("walk", "action"), [TWO_LEGGED, FOUR_LEGGED])
        self.assertEqual(self.shelf.kinds("point", "action"), [TWO_LEGGED])

    def test_a_check_reads_the_file_of_every_skeleton(self) -> None:
        self.write("two-legged/nod.yml")
        path = self.write("four-legged/nod.yml")
        with self.assertRaises(CharacterError) as raised:
            check_action("nod", self.shelf)
        message = "skeleton: is made for a two-legged character, and this one is four-legged"
        self.assertEqual([str(one) for one in raised.exception.problems], [f"{path}: {message}"])

    def test_every_file_with_a_name_of_animonio_or_without_a_skeleton_is_named(self) -> None:
        walk = self.write("two-legged/walk.yml")
        self.write("two-legged/nod.yml")
        trot = self.write("four-legged/trot.yml", skeleton=FOUR_LEGGED)
        loose, deep = self.write("skip.yml"), self.write("two-legged/old/hop.yml")
        shipped = SHELF.files[TWO_LEGGED]["walk"], SHELF.files[FOUR_LEGGED]["trot"]
        two, four = self.directory / "two-legged", self.directory / "four-legged"
        stray = f"lies in no folder of a skeleton: move it into {two} or {four}"
        taken = "has the name of {}, which comes with Animonio: rename it"
        self.assertEqual(
            self.failure(),
            [
                f"{trot}: {taken.format(shipped[1])}",
                f"{loose}: {stray}",
                f"{deep}: {stray}",
                f"{walk}: {taken.format(shipped[0])}",
            ],
        )


class PoseProblemsTest(unittest.TestCase):
    def test_every_unknown_bone_and_hand_shape_is_named(self) -> None:
        shapes = "gripping, open, pointing, relaxed"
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

    def test_the_bones_and_the_face_are_those_of_the_skeleton(self) -> None:
        poses = [
            {"at": 0, "turns": {"tail1": {"x": -91}, "leftFoot": {}}, "face": {"mouth/pant": 1}}
        ]
        beyond = "poses[0].turns.tail1.x: -91 is beyond the limits -90 to 60"
        self.assertEqual(
            problems(skeleton="four-legged", poses=poses),
            [beyond, "poses[0].turns.leftFoot: unknown bone"],
        )
        found = problems(poses=[{"at": 0, "face": {"mouth/happy": 1, "mouth/pant": 1}}])
        self.assertEqual(len(found), 1)
        self.assertTrue(
            found[0].startswith(
                "poses[0].face.mouth/pant: unknown shape key 'mouth/pant', expected"
            )
        )
        hands = problems(skeleton="four-legged", poses=[{"at": 0, "hands": {"left": "open"}}])
        self.assertEqual(len(hands), 1)
        self.assertTrue(hands[0].startswith("poses[0].hands.left: unknown hand shape 'open'"))


class OverProblemsTest(unittest.TestCase):
    def test_only_tail_and_ears_move_on_top_of_other_actions(self) -> None:
        poses = [{"at": 0, "turns": {"tail1": {"x": 5}, "leftEar": {"z": 5}}}, {"at": 1}]
        self.assertEqual(problems(skeleton="four-legged", over=True, poses=poses), [])
        poses[1] = {"at": 1, "hips": {"up": 0}, "turns": {"head": {"x": 5}, "rightEar": {}}}
        contacts = [contact("leftHindPaw", 0, 0, 1, 1)]
        moving = {"skeleton": "four-legged", "poses": poses, "contacts": contacts, "speed": 1}
        self.assertEqual(problems(**moving), [])
        self.assertEqual(
            problems(over=True, **moving),
            [
                "contacts: must be empty with over",
                "speed: must be 0 with over",
                "poses[1].hips: must be left out with over",
                "poses[1].turns.head: does not move on top of other actions",
            ],
        )

    def test_nothing_of_a_two_legged_character_moves_on_top(self) -> None:
        self.assertEqual(
            problems(over=True, poses=[{"at": 0, "turns": {"head": {"x": 5}}}]),
            ["poses[0].turns.head: does not move on top of other actions"],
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

    def test_a_contact_names_a_foot_of_the_skeleton(self) -> None:
        feet = "hips, leftFrontPaw, leftHindPaw, rightFrontPaw, rightHindPaw"
        contacts = [contact("hips", 0, 0, 1, 1), contact("leftFoot", 0, 0, 1, 1)]
        self.assertEqual(problems(contacts=contacts), [])
        self.assertEqual(
            problems(skeleton="four-legged", contacts=contacts),
            [f"contacts[1].bone: unknown foot 'leftFoot', expected one of: {feet}"],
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
        loops = {name for name, played in MOTIONS.items() if played.loop}
        self.assertEqual(loops, {"celebrate", "idle", "run", "walk"})
        moving = {name for name, played in MOTIONS.items() if played.speed > 0}
        self.assertEqual(moving, {"run", "walk"})
        staying = {name for name, played in MOTIONS.items() if played.stays}
        self.assertEqual(staying, {"point", "sit"})

    def test_the_library_holds_the_twenty_actions_of_an_animal(self) -> None:
        loops = {name for name, played in ANIMALS.items() if played.loop}
        still = {"dig", "idle", "stand", "tail-still", "wag"}
        self.assertEqual(loops, {*still, "walk", "trot", "run"})
        moving = {name for name, played in ANIMALS.items() if played.speed > 0}
        self.assertEqual(moving, {"walk", "trot", "run"})
        staying = {name for name, played in ANIMALS.items() if played.stays}
        self.assertEqual(staying, {"curious", "give-paw", "lie", "sad", "sit", "sleep"})
        self.assertEqual(ANIMALS.keys() - DEEDS.keys(), {"tail-still", "wag"})
        speeds = [ANIMALS[name].speed for name in ("walk", "trot", "run")]
        self.assertEqual(speeds, sorted(speeds))

    def test_an_animal_walks_on_two_paws_at_least_and_trots_on_two_at_once(self) -> None:
        self.assertGreaterEqual(min(aloft(ANIMALS["walk"])), 2)
        self.assertGreaterEqual(max(aloft(ANIMALS["walk"])), 3)
        self.assertEqual(set(aloft(ANIMALS["trot"])), {0, 2})
        self.assertIn(0, aloft(ANIMALS["run"]))
        touches = ANIMALS["trot"].touches
        for one, other in (("leftFrontPaw", "rightHindPaw"), ("rightFrontPaw", "leftHindPaw")):
            self.assertEqual(
                [touch.starts for touch in touches[one]],
                [touch.starts for touch in touches[other]],
            )

    def test_an_action_that_plays_once_begins_and_ends_on_all_feet(self) -> None:
        for name, played in (*MOTIONS.items(), *DEEDS.items()):
            for foot in played.feet:
                with self.subTest(action=name, foot=foot):
                    for time in () if played.loop else (0, played.length):
                        raised = time > 0 and (name, foot) in RAISED
                        self.assertEqual(flat(played.touches[foot], time), not raised)

    def test_a_foot_on_the_ground_stays_there_on_every_body(self) -> None:
        for body, made, name, played in PLAYED:
            shown = performer(made, played)
            before: dict[str, Array] = {}
            for time in frames(played):
                found = shown.at(time)
                for side, limb in made.skeleton.legs.items():
                    points = made.foot(side, found.posed) + np.array([0, 0, found.place[1]])
                    lowest = points[:, 1].min()
                    self.assertGreater(lowest, -1e-9, (body, name, side, time))
                    if not down(played, limb.foot, time):
                        before.pop(side, None)
                        continue
                    self.assertLess(lowest, 1e-9, (body, name, side, time))
                    if side in before:
                        kept = (points[:, 1] < TOUCHING) & (before[side][:, 1] < TOUCHING)
                        slid = np.linalg.norm((points - before[side])[kept], axis=1)
                        self.assertLess(slid.max(initial=0), MILLIMETRE, (body, name, side, time))
                    before[side] = points

    def test_every_turn_stays_within_the_limits_of_its_bone(self) -> None:
        for body, made, name, played in PLAYED:
            shown = performer(made, played)
            for time in frames(played):
                for bone, turn in shown.at(time).posed.turns.items():
                    for axis, degrees in zip(AXES, turn, strict=True):
                        low, high = getattr(made.skeleton.bones[bone], axis)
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

    def test_every_action_of_an_animal_moves_more_than_its_legs(self) -> None:
        for name, played in ANIMALS.items():
            with self.subTest(action=name):
                trunk = SKELETONS[FOUR_LEGGED].trunk
                moved = [
                    max(np.ptp([played.turn(bone, time) for time in frames(played)], axis=0))
                    for bone in trunk
                ]
                self.assertEqual(max(moved) > 1.5, name != "tail-still")

    def test_a_loop_goes_on_without_a_jump(self) -> None:
        for made, name, played in (
            *((CHILD, *item) for item in MOTIONS.items()),
            *((DOG, *item) for item in DEEDS.items()),
        ):
            if played.loop:
                with self.subTest(action=name, skeleton=made.skeleton.kind):
                    shown = performer(made, played)
                    last, first = (
                        shown.at(time).posed for time in (played.length - 1e-6, played.length)
                    )
                    self.assertLess(fastest(last, first), 0.01)
                    self.assertLess(max(np.abs(np.subtract(last.shift, first.shift))), 1e-5)

    def change(self, one: str, other: str) -> list[Posed]:
        """Returns the poses from one action until the next one is reached."""
        asked = [
            Order(starts, MOTIONS[name], (0, far) if MOTIONS[name].speed else None, None)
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
