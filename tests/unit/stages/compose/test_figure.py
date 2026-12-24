import json
import re
import tempfile
import unittest
from pathlib import Path

from animonio.character.figure.contract import BONES
from animonio.character.figure.definition import Hand
from animonio.stages.compose.build import STATIC
from animonio.stages.compose.figure import (
    THREE,
    VIEW,
    bent,
    breathing,
    import_map,
    outfit,
    shapes,
    turns,
)
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.compose.schedule import Schedule
from animonio.stages.compose.tracks import Spoken
from tests.unit.stages.compose.studio import write_dummy

HAND = Hand(thumb=5, index=10, middle=20, little=30)
STILL = Schedule((), 4.0, 0.0)
IMPORT = re.compile(
    r"""^(?:import|export)\b.*?\bfrom\s*['"]([^'"]+)['"]""", re.MULTILINE | re.DOTALL
)


class LibraryTest(unittest.TestCase):
    def test_every_import_of_the_published_modules_leads_to_a_published_file(self) -> None:
        document = import_map().removeprefix('<script type="importmap">').removesuffix("</script>")
        imports = json.loads(document)["imports"]
        for name in (name for name in THREE if name.endswith(".js")):
            for found in IMPORT.findall((STATIC / name).read_text(encoding="utf-8")):
                bare = found.replace("../utils/", "./utils/")
                target = imports.get(bare, f"./{(Path(name).parent / found).as_posix()}")
                with self.subTest(module=name, found=found):
                    self.assertIn(target.removeprefix("./"), THREE)

    def test_the_license_travels_with_the_library(self) -> None:
        self.assertIn("three/mit.txt", THREE)
        self.assertIn("MIT License", (STATIC / "three/mit.txt").read_text(encoding="utf-8"))

    def test_the_view_shows_1_4_metres_from_slightly_above(self) -> None:
        self.assertEqual(VIEW, {"position": [0, 1.0, 3.03], "target": [0, 0.6, 0], "fov": 26})


class OutfitTest(unittest.TestCase):
    def test_the_first_outfit_is_worn_unless_one_is_named(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dummy = write_dummy(Path(directory))
        self.assertEqual(outfit("here", "dummy@v1", dummy, None), "plain")
        self.assertEqual(outfit("here", "dummy@v1", dummy, "winter"), "winter")
        with self.assertRaises(ComposeError) as caught:
            outfit("here", "dummy@v1", dummy, "gala")
        self.assertEqual(
            str(caught.exception),
            "here: dummy@v1 has no outfit 'gala', expected one of: plain, winter",
        )


class TurnsTest(unittest.TestCase):
    def test_fingers_bend_towards_the_palm_of_their_own_side(self) -> None:
        self.assertEqual(
            bent(HAND),
            {
                "leftThumb": (0, -5, 0, 0),
                "leftIndex1": (0, 0, -10, 0),
                "leftIndex2": (0, 0, -10, 0),
                "leftMiddle1": (0, 0, -20, 0),
                "leftMiddle2": (0, 0, -20, 0),
                "leftLittle1": (0, 0, -30, 0),
                "leftLittle2": (0, 0, -30, 0),
                "rightThumb": (0, 5, 0, 0),
                "rightIndex1": (0, 0, 10, 0),
                "rightIndex2": (0, 0, 10, 0),
                "rightMiddle1": (0, 0, 20, 0),
                "rightMiddle2": (0, 0, 20, 0),
                "rightLittle1": (0, 0, 30, 0),
                "rightLittle2": (0, 0, 30, 0),
            },
        )

    def test_the_chest_rises_and_the_neck_keeps_the_head_level(self) -> None:
        self.assertEqual(
            breathing(STILL, 1, 5, 1),
            {
                "chest": [
                    (0, (0, 0, 0, 0)),
                    (1, (-1.2, 0, 0, 0)),
                    (2, (0.0, 0, 0, 0)),
                    (3, (1.2, 0, 0, 0)),
                    (4, (0.0, 0, 0, 0)),
                ],
                "neck": [
                    (0, (0, 0, 0, 0)),
                    (1, (0.8, 0, 0, 0)),
                    (2, (0.0, 0, 0, 0)),
                    (3, (-0.8, 0, 0, 0)),
                    (4, (0.0, 0, 0, 0)),
                ],
            },
        )
        self.assertEqual(breathing(STILL, 0, 25, 25)["chest"][1], (1, (-0.075, 0, 0, 0)))

    def test_the_chest_is_still_until_the_character_appears(self) -> None:
        self.assertEqual(
            breathing(STILL, 3, 5, 1)["chest"],
            [(0, (0, 0, 0, 0)), (3, (1.2, 0, 0, 0)), (4, (0.0, 0, 0, 0))],
        )

    def test_no_turn_is_printed_as_minus_zero(self) -> None:
        self.assertNotIn("-0.0,", json.dumps(breathing(STILL, 0, 8, 1)))

    def test_the_arms_hang_and_every_turned_bone_belongs_to_the_contract(self) -> None:
        turned = turns(HAND, STILL, (2, 4), 1)
        self.assertEqual(turned["leftUpperArm"], [(0, (0, 0, -25, 0))])
        self.assertEqual(turned["rightUpperArm"], [(0, (0, 0, 25, 0))])
        self.assertEqual(turned["leftIndex1"], [(0, (0, 0, -10, 0))])
        self.assertEqual(turned["chest"], breathing(STILL, 2, 4, 1)["chest"])
        self.assertEqual(len(turned), 18)
        self.assertLessEqual(set(turned), set(BONES))


class ShapesTest(unittest.TestCase):
    def test_every_spoken_mouth_has_its_own_track_and_silence_has_none(self) -> None:
        lines = [
            Spoken(10, 30, ((0.0, "X"), (0.5, "B"), (1.0, "G"))),
            Spoken(40, 50, ((0.0, "B"),)),
        ]
        self.assertEqual(
            shapes(lines, STILL, 10),
            {
                "mouth/b": [(0, 0), (15, 1), (20, 0), (40, 1), (50, 0)],
                "mouth/g": [(0, 0), (20, 1), (30, 0)],
            },
        )

    def test_the_eyes_close_for_every_blink(self) -> None:
        timing = Schedule(((3, 5), (9, 11)), 4.0, 0.0)
        self.assertEqual(
            shapes([], timing, 10), {"eyes/closed": [(0, 0), (3, 1), (5, 0), (9, 1), (11, 0)]}
        )

    def test_a_silent_character_that_never_blinks_needs_no_shape(self) -> None:
        self.assertEqual(shapes([], STILL, 10), {})
