import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

import yaml

from animonio.character.errors import CharacterError
from animonio.character.figure.action.definition import Angles, Shift
from animonio.character.figure.action.files import shelved
from animonio.character.figure.action.motion import flat, motion, varied
from animonio.character.figure.contract import (
    FOUR_LEGGED,
    SKELETONS,
    TWO_LEGGED,
    Kind,
)
from animonio.stages.compose.acting.lively.definition import Following, Situation
from animonio.stages.compose.acting.lively.files import (
    CALM,
    Library,
    check_situation,
    movement,
    owned,
    read,
    situation,
    together,
)
from animonio.stages.compose.acting.lively.moves import ANSWER, SIZES, STARTLE
from tests.repository import ROOT
from tests.unit.character.figure.action.bodies import HANDS
from tests.unit.stages.compose.acting.lively.roles import LIBRARY

LOUDEST = 2
HELD = {"calm", "joyful", "cold", "dark", "steep", "tired", "unwell"}
STEPS = {"prance", "stretch"}
REACTIONS: dict[Kind, set[str]] = {TWO_LEGGED: {STARTLE}, FOUR_LEGGED: {STARTLE, ANSWER}}


def made(**fields: Any) -> Situation:
    given = {
        "glances": {"every": 5, "around": 1},
        "movements": {"every": 6, "kinds": {"bounce": 1}},
    }
    return Situation.model_validate(given | fields)


class LibraryTest(unittest.TestCase):
    def test_the_library_holds_the_same_situations_for_both_kinds(self) -> None:
        for kind in SKELETONS:
            files = LIBRARY.situations.files[kind]
            self.assertEqual(files.keys(), HELD)
            for name, path in files.items():
                with self.subTest(kind=kind, name=name):
                    self.assertEqual(situation(LIBRARY, kind, name), read(path, kind, LIBRARY))

    def test_a_calm_character_does_what_its_actions_say(self) -> None:
        for kind in SKELETONS:
            with self.subTest(kind=kind):
                calm = situation(LIBRARY, kind, CALM)
                self.assertEqual((calm.stand, calm.walk), (made().stand, made().walk))
                self.assertEqual((calm.sway, calm.tremble, calm.face, calm.startle), (0, 0, {}, 1))
                self.assertEqual(calm.following, Following(distance=1, glances=1))
                self.assertEqual(calm.wag > 0, kind == FOUR_LEGGED)

    def test_every_situation_stands_and_walks_in_its_own_way(self) -> None:
        for kind in SKELETONS:
            held = [situation(LIBRARY, kind, name) for name in sorted(HELD)]
            for number, one in enumerate(held):
                for other in held[:number]:
                    self.assertNotEqual(one.stand, other.stand)
                    self.assertNotEqual(one.walk, other.walk)

    def test_whoever_is_unwell_is_slow_and_unsteady_and_has_tired_eyes(self) -> None:
        for kind in SKELETONS:
            with self.subTest(kind=kind):
                unwell = situation(LIBRARY, kind, "unwell")
                rest = [situation(LIBRARY, kind, name) for name in HELD - {"unwell"}]
                self.assertLess(
                    unwell.walk.pace * unwell.walk.stride,
                    min(one.walk.pace * one.walk.stride for one in rest),
                )
                self.assertGreater(unwell.sway, max(one.sway for one in rest))
                self.assertGreater(unwell.face["eyes/half"], 0.5)

    def test_a_companion_stays_nearest_with_somebody_who_is_unwell(self) -> None:
        near = {name: situation(LIBRARY, FOUR_LEGGED, name).following for name in HELD}
        unwell = near.pop("unwell")
        self.assertLess(unwell.distance, min(one.distance for one in near.values()))
        self.assertGreater(unwell.glances, max(one.glances for one in near.values()))

    def test_every_small_movement_plays_once_and_comes_back_to_where_it_stood(self) -> None:
        for kind, skeleton in SKELETONS.items():
            used = {one for name in HELD for one in situation(LIBRARY, kind, name).movements.kinds}
            files = LIBRARY.movements.files[kind]
            self.assertEqual(used | REACTIONS[kind], files.keys())
            for name in files:
                with self.subTest(kind=kind, name=name):
                    played = motion(movement(name, kind, LIBRARY), HANDS)
                    self.assertEqual(played.stands, name not in STEPS)
                    for foot in skeleton.feet:
                        touches = played.touches[foot]
                        self.assertTrue(flat(touches, 0) and flat(touches, played.length))
                    self.assertFalse(played.loop or played.stays or played.speed or played.over)
                    for bone in skeleton.bones:
                        self.assertEqual(played.turn(bone, 0), played.turn(bone, played.length))
                    self.assertEqual(played.shift(0), played.shift(played.length))
                    self.assertEqual(played.shapes(0), played.shapes(played.length))

    def test_no_small_movement_leaves_the_limits_at_its_largest(self) -> None:
        for kind, skeleton in SKELETONS.items():
            for name in LIBRARY.movements.files[kind]:
                size = LOUDEST if name == STARTLE else SIZES[1]
                played = varied(motion(movement(name, kind, LIBRARY), HANDS), 1, size)
                for (bone, axis), track in played.turns.items():
                    low, high = getattr(skeleton.bones[bone], axis)
                    for time, value in track.keys:
                        with self.subTest(kind=kind, name=name, bone=bone, axis=axis, time=time):
                            self.assertTrue(low <= value <= high, value)


class ReadTest(unittest.TestCase):
    def assert_problems(self, kind: Kind, document: dict[str, Any], *starts: str) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "odd.yml"
            path.write_text(yaml.safe_dump(document), encoding="utf-8")
            with self.assertRaises(CharacterError) as caught:
                read(path, kind, LIBRARY)
        problems = [str(problem) for problem in caught.exception.problems]
        self.assertEqual(len(problems), len(starts))
        for problem, start in zip(problems, starts, strict=True):
            self.assertTrue(problem.startswith(f"{path}: {start}"), problem)

    def test_every_unknown_name_and_turn_beyond_its_limit_is_reported(self) -> None:
        document = {
            "stand": {"turns": {"tail1": {"x": 1}}},
            "walk": {"turns": {"head": {"x": 90}}},
            "face": {"mouth/happy": 1, "mouth/pant": 1},
            "glances": {"every": 5, "around": 1},
            "movements": {"every": 6, "kinds": {"bounce": 1, "head-tilt": 1}},
        }
        self.assert_problems(
            TWO_LEGGED,
            document,
            "stand.turns.tail1: ",
            "walk.turns.head.x: ",
            "face.mouth/pant: unknown shape key 'mouth/pant', expected one of: ",
            (
                "movements.kinds.head-tilt: unknown small movement 'head-tilt', "
                "expected one of: bounce, "
            ),
        )
        self.assert_problems(
            FOUR_LEGGED,
            document,
            "walk.turns.head.x: ",
            (
                "movements.kinds.bounce: unknown small movement 'bounce', "
                "expected one of: ear-flick, "
            ),
        )


class OwnFilesTest(unittest.TestCase):
    CALM_FILE: ClassVar[dict[str, Any]] = {
        "glances": {"every": 5, "around": 1},
        "movements": {"every": 6, "kinds": {"nod": 1, "shift-weight": 1}},
    }

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.library = Library(self.directory)

    def write(self, name: str, document: dict[str, Any]) -> Path:
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
        return path

    def nod(self, kind: Kind = TWO_LEGGED, **changes: Any) -> dict[str, Any]:
        """Returns a small movement on which every foot rests from the start to the end."""
        rests = {"starts": 0, "flat": 0, "rises": 1, "ends": 1}
        return {
            "skeleton": kind,
            "loop": False,
            "seconds": 1,
            "contacts": [{"bone": foot, **rests} for foot in SKELETONS[kind].feet],
            "poses": [
                {"at": 0, "turns": {"head": {"x": 0}}},
                {"at": 0.5, "turns": {"head": {"x": 9}}},
                {"at": 1, "turns": {"head": {"x": 0}}},
            ],
        } | changes

    def failure(self, call: Callable[[], object]) -> list[str]:
        with self.assertRaises(CharacterError) as caught:
            call()
        return [str(problem) for problem in caught.exception.problems]

    def moved(self, **changes: Any) -> list[str]:
        """Returns what is wrong with a small movement, without the path of its file."""
        path = self.write("movements/two-legged/nod.yml", self.nod(**changes))
        library = Library(self.directory)
        found = self.failure(lambda: movement("nod", TWO_LEGGED, library))
        self.assertTrue(all(problem.startswith(f"{path}: ") for problem in found))
        return [problem.removeprefix(f"{path}: ") for problem in found]

    def test_the_files_of_a_workspace_are_named_like_those_of_the_library(self) -> None:
        for kind in SKELETONS:
            self.write(f"movements/{kind}/nod.yml", self.nod(kind))
            self.write(f"situations/{kind}/shy.yml", self.CALM_FILE | {"sway": 2})
        for kind in SKELETONS:
            with self.subTest(kind=kind):
                self.assertEqual(situation(self.library, kind, "shy").sway, 2)
                self.assertEqual(movement("nod", kind, self.library).seconds, 1)
                both = situation(self.library, kind, "shy", "cold")
                self.assertEqual(
                    both.tremble, situation(LIBRARY, kind, "cold").tremble or both.tremble
                )
        check_situation("shy", self.library)
        check_situation("cold", self.library)

    def test_the_examples_are_whole(self) -> None:
        library = Library(ROOT / "examples")
        check_situation("proud", library)
        self.assertEqual(library.situations.owned[TWO_LEGGED].keys(), {"proud"})
        self.assertIn("nod", situation(library, TWO_LEGGED, "proud").movements.kinds)
        self.assertGreater(shelved(library.actions, "shrug", TWO_LEGGED).seconds, 0)

    def test_an_unknown_situation_is_reported_with_those_that_exist(self) -> None:
        self.write("movements/two-legged/nod.yml", self.nod())
        self.write("situations/two-legged/shy.yml", self.CALM_FILE)
        listed = ", ".join(sorted({*HELD, "shy"}))
        self.assertEqual(
            self.failure(lambda: check_situation("bored", self.library)),
            [f"bored: is no situation, expected one of: {listed}"],
        )

    def test_a_check_reads_the_small_movements_of_a_situation(self) -> None:
        self.write("situations/two-legged/shy.yml", self.CALM_FILE)
        path = self.write("movements/two-legged/nod.yml", self.nod(stays=True))
        self.assertEqual(
            self.failure(lambda: check_situation("shy", self.library)),
            [f"{path}: stays: must be false, as a small movement plays once and on the spot"],
        )

    def test_a_small_movement_plays_once_and_on_the_spot(self) -> None:
        message = "as a small movement plays once and on the spot"
        poses = self.nod()["poses"][:2]
        for field, value, off in (
            ("loop", True, "false"),
            ("stays", True, "false"),
            ("mirrored", True, "false"),
            ("speed", 1, "0"),
        ):
            with self.subTest(field=field):
                changes = {field: value} | ({"poses": poses} if field == "loop" else {})
                self.assertIn(f"{field}: must be {off}, {message}", self.moved(**changes))
        over = {"over": True, "contacts": [], "poses": [{"at": 0}]}
        self.assertEqual(self.moved(**over)[0], f"over: must be false, {message}")

    def test_every_foot_rests_at_the_start_and_at_the_end_of_a_small_movement(self) -> None:
        left, right = self.nod()["contacts"]
        message = "must rest on the ground at the start and at the end"
        late = left | {"starts": 0.1, "flat": 0.2}
        early = right | {"rises": 0.8, "ends": 0.9}
        for contacts, feet in (
            ([left], ["rightFoot"]),
            ([late, right], ["leftFoot"]),
            ([left, early], ["rightFoot"]),
            ([late, early], ["leftFoot", "rightFoot"]),
        ):
            with self.subTest(feet=feet):
                self.assertEqual(
                    self.moved(contacts=contacts), [f"contacts: {foot} {message}" for foot in feet]
                )

    def test_a_small_movement_ends_as_it_began(self) -> None:
        poses = [
            {
                "at": 0,
                "hips": {"up": 0},
                "hands": {"left": "open"},
                "turns": {"head": {"x": 1, "y": 2}},
                "face": {"eyes/half": 0},
            },
            {
                "at": 1,
                "hips": {"up": -0.5, "left": 0.25},
                "hands": {"left": "relaxed"},
                "turns": {"head": {"x": 1, "y": 3}},
                "face": {"eyes/half": 1},
            },
        ]
        end = "which must be equal"
        self.assertEqual(
            sorted(self.moved(poses=poses)),
            [
                f"poses: face.eyes/half begins at 0.0 and ends at 1.0, {end}",
                f"poses: hands.left begins at open and ends at relaxed, {end}",
                f"poses: hips.up begins at 0.0 and ends at -0.5, {end}",
                f"poses: turns.head.y begins at 2.0 and ends at 3.0, {end}",
            ],
        )

    def test_only_what_is_named_is_read_and_returned(self) -> None:
        nod = self.write("movements/two-legged/nod.yml", self.nod())
        shy = self.write("situations/two-legged/shy.yml", self.CALM_FILE)
        skip = self.write("actions/two-legged/skip.yml", self.nod())
        self.write("actions/two-legged/broken.yml", {"loop": 3})
        self.assertEqual(
            owned(
                self.library,
                {("skip", TWO_LEGGED), ("walk", TWO_LEGGED), ("dance", FOUR_LEGGED)},
                set(),
                {("shy", TWO_LEGGED), ("cold", FOUR_LEGGED), ("bored", TWO_LEGGED)},
            ),
            [skip, shy, nod],
        )
        self.assertEqual(owned(self.library, set(), {("nod", TWO_LEGGED)}, set()), [nod])
        self.assertEqual(owned(LIBRARY, {("walk", TWO_LEGGED)}, set(), {("cold", TWO_LEGGED)}), [])

    def test_every_problem_of_every_file_is_reported_at_once(self) -> None:
        skip = self.write("actions/two-legged/skip.yml", self.nod(seconds=0))
        hop = self.write("actions/two-legged/hop.yml", {"loop": False})
        walk = self.write("movements/two-legged/startle.yml", self.nod())
        shy = self.write("situations/two-legged/shy.yml", self.CALM_FILE | {"sway": 11})
        found = self.failure(
            lambda: owned(
                self.library,
                {("skip", TWO_LEGGED), ("hop", TWO_LEGGED)},
                set(),
                {("shy", TWO_LEGGED)},
            )
        )
        files = [path for path in (hop, skip, shy, walk) if any(str(path) in one for one in found)]
        self.assertEqual(files, [hop, skip, shy, walk])
        self.assertEqual(len([one for one in found if one.startswith(f"{hop}: ")]), 3)
        self.assertEqual(len(found), len(set(found)))
        self.assertTrue(found[0].startswith(f"{hop}: "))
        self.assertTrue(found[-1].startswith(f"{walk}: has the name of "), found[-1])

    def test_a_shared_name_is_reported_once_for_all_that_need_it(self) -> None:
        startle = self.write("movements/two-legged/startle.yml", self.nod())
        self.write("situations/two-legged/shy.yml", self.CALM_FILE)
        found = self.failure(lambda: owned(self.library, set(), set(), {("shy", TWO_LEGGED)}))
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith(f"{startle}: has the name of "))


class TogetherTest(unittest.TestCase):
    def test_postures_and_shares_add_up_and_the_strongest_of_the_rest_wins(self) -> None:
        first = made(
            stand={"hips": {"up": -0.25}, "turns": {"spine": {"x": 4}, "head": {"y": 1}}},
            walk={"pace": 0.5, "stride": 1.2, "hips": {"up": 0.5}, "turns": {"neck": {"z": 2}}},
            sway=1,
            tremble=3,
            wag=12,
            face={"eyes/half": 0.5, "brows/sad": 0.2},
            startle=0.5,
            glances={"every": 5, "viewer": 1, "others": 2, "around": 3, "ground": 4},
            movements={"every": 6, "kinds": {"bounce": 1, "rub-eyes": 2}},
            following={"distance": 0.5, "glances": 2},
        )
        second = made(
            stand={"hips": {"up": -0.5, "left": 1}, "turns": {"spine": {"x": 6, "z": 3}}},
            walk={"pace": 0.75, "stride": 0.8, "hips": {"up": 0.25}, "turns": {"neck": {"z": 3}}},
            sway=2,
            tremble=1,
            wag=9,
            face={"brows/sad": 0.4, "mouth/sad": 0.1},
            startle=1.5,
            glances={"every": 3, "viewer": 0.5, "others": 0.25, "around": 0.5, "ground": 0.5},
            movements={"every": 9, "kinds": {"bounce": 0.5}},
            following={"distance": 0.75, "glances": 3},
        )
        both = together([first, second])
        self.assertEqual(both.stand.hips, Shift(left=1, up=-0.75))
        self.assertEqual(both.stand.turns, {"spine": Angles(x=10, z=3), "head": Angles(y=1)})
        self.assertEqual((both.walk.pace, both.walk.stride), (0.5, 0.8))
        self.assertEqual(both.walk.hips, Shift(up=0.75))
        self.assertEqual(both.walk.turns, {"neck": Angles(z=5)})
        self.assertEqual((both.sway, both.tremble, both.startle, both.wag), (2, 3, 1.5, 9))
        self.assertEqual(both.face, {"eyes/half": 0.5, "brows/sad": 0.4, "mouth/sad": 0.1})
        self.assertEqual(
            both.glances.model_dump(),
            {"every": 3, "viewer": 1.5, "others": 2.25, "around": 3.5, "ground": 4.5},
        )
        self.assertEqual(both.movements.every, 6)
        self.assertEqual(both.movements.kinds, {"bounce": 1.5, "rub-eyes": 2})
        self.assertEqual(both.following, Following(distance=0.5, glances=3))

    def test_situations_of_the_library_hold_together_by_their_names(self) -> None:
        for kind in SKELETONS:
            with self.subTest(kind=kind):
                self.assertEqual(
                    situation(LIBRARY, kind, "cold", "dark"),
                    together([situation(LIBRARY, kind, "cold"), situation(LIBRARY, kind, "dark")]),
                )
