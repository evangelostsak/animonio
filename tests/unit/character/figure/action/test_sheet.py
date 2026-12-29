import json
import re
import unittest
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from animonio.character.figure.action import sheet
from animonio.character.figure.action.motion import motion
from animonio.character.figure.action.plan import alone
from animonio.character.figure.action.play import Performer
from animonio.character.figure.action.rig import rig
from animonio.character.figure.files import load_figure, read_model, read_surface
from animonio.character.figure.glb import Box
from animonio.character.figure.sheet import Camera, Grid
from animonio.stages.compose import glyphs
from tests.repository import ROOT
from tests.unit.character.figure.action.bodies import build
from tests.unit.character.figure.action.bodies import dog as animal
from tests.unit.character.figure.action.test_motion import action, played
from tests.unit.character.figure.test_sheet import body, dog

SVG = "{http://www.w3.org/2000/svg}"
DUMMY = ROOT / "characters" / "dummy"
MADE = build()


class PageTest(unittest.TestCase):
    def test_a_loop_is_shown_without_the_start_of_its_next_round(self) -> None:
        self.assertEqual(
            sheet.moments(played(loop=True, seconds=4)), [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5]
        )
        self.assertEqual(sheet.moments(played(seconds=3.5)), [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5])

    def test_a_picture_has_room_for_a_raised_arm(self) -> None:
        arm = {
            "leftUpperArm": (1.0, 3.0, 0.0),
            "leftLowerArm": (1.0, 2.0, 0.0),
            "leftHand": (1.0, 1.0, 0.0),
            "leftMiddle1": (1.0, 1.0, 0.5),
            "leftMiddle2": (1.0, 1.0, 0.75),
        }
        self.assertEqual(sheet.highest(body(arm, {})), 5.75)
        tall = {"body": Box((0, 0, 0), (1, 6, 1))}
        self.assertEqual(sheet.highest(body(arm, tall)), 6)

    def test_the_middle_lies_between_the_least_and_the_most(self) -> None:
        self.assertEqual(sheet.middle(iter([5, 1, 2])), 3)

    def test_a_row_from_the_front_and_one_from_the_side_share_a_steady_camera(self) -> None:
        self.assertEqual(sheet.GRID, Grid(8, 270))
        shown = body({"hips": (0.5, 1, 0.25)}, {"body": Box((0, 0, 0), (1, 6, 1))})
        poses = [
            {"at": 0, "hips": {"left": 0, "up": 0, "ahead": 0}},
            {"at": 1, "hips": {"left": 0.5, "up": 1, "ahead": -1}},
            {"at": 2, "hips": {"up": 0}},
        ]
        moving = played(poses=poses)
        page = sheet.page(shown, MADE.rig, "hop", moving)
        self.assertEqual((page.title, page.grid), ("hop", sheet.GRID))
        length = MADE.rig.leg_length
        times = [2 * index / 7 for index in range(8)]
        performer = Performer(MADE.rig, alone(MADE.rig, moving))
        expected = [performer.at(time).posed for time in times]
        highest = 6 + max(posed.shift[1] for posed in expected)
        for row, (view, azimuth) in enumerate((("front", 0), ("side", 90))):
            for column, (time, posed) in enumerate(zip(times, expected, strict=True)):
                with self.subTest(view=view, time=time):
                    cell = page.cells[8 * row + column]
                    self.assertEqual(cell.label, f"{view}, {time:.2f} s")
                    self.assertEqual(cell.groups, shown.groups)
                    self.assertEqual((cell.turns, cell.shift), (posed.turns, posed.shift))
                    ((camera),) = cell.cameras
                    self.assertEqual(camera.azimuth, azimuth)
                    self.assertAlmostEqual(camera.height, 1.2 * highest)
                    np.testing.assert_allclose(
                        camera.target,
                        (0.5 + length / 4, highest / 2, 0.25 - length / 2),
                        atol=1e-9,
                    )
        self.assertEqual(len(page.cells), 16)
        self.assertEqual(glyphs.missing("".join(cell.label for cell in page.cells)), [])

    def test_the_picture_holds_an_animal_from_nose_to_tail(self) -> None:
        self.assertEqual(sheet.highest(dog()), 8)
        self.assertEqual(sheet.highest(dog(boxes={"body": Box((0, 0, 0), (1, 9, 8))})), 9)
        self.assertEqual(sheet.ANIMAL_GRID, Grid(8, 200))
        made = animal().rig
        page = sheet.page(dog(), made, "nap", played(skeleton="four-legged", loop=True))
        self.assertEqual(page.grid, sheet.ANIMAL_GRID)
        self.assertEqual(page.cells[0].cameras, (Camera((0, 4, 1), 9.6, 0),))

    def test_a_character_that_only_sinks_has_as_much_room_as_when_it_stands(self) -> None:
        shown = body({}, {"body": Box((0, 0, 0), (1, 6, 1))})
        page = sheet.page(shown, MADE.rig, "low", played(poses=[{"at": 0, "hips": {"up": -0.5}}]))
        self.assertEqual(page.cells[0].cameras, (Camera((0, 3, 0), 7.199999999999999, 0),))


class RenderTest(unittest.TestCase):
    page: str

    def capture(self, composition: Path, times: Sequence[float], output: Path) -> list[Path]:
        self.page = (composition / "index.html").read_text(encoding="utf-8")
        self.assertEqual(list(times), [0])
        output.mkdir()
        shot = output / "0.png"
        shot.write_bytes(b"picture")
        return [shot]

    def test_the_sheet_shows_the_character_in_the_poses_of_the_action(self) -> None:
        figure = load_figure(DUMMY, "dummy")
        waving = action(poses=[{"at": 0, "hands": {"left": "open"}, "turns": {"head": {"x": 9}}}])
        text = sheet.render(figure, "nod & wave", waving, self.capture)
        root = ET.fromstring(text)  # noqa: S314
        name = figure.definition.name
        self.assertEqual(root.findtext(f"{SVG}title"), f"nod & wave, played by {name}")
        self.assertIn(">nod &amp; wave</h1>", self.page)
        found = re.search(r'type="application/json">(.*)</script>\n', self.page)
        nodes = json.loads(found[1] if found else "")["nodes"]
        figures = [node["stage"]["cast"][0] for node in nodes if "stage" in node]
        self.assertEqual(len(figures), 16)
        worn = figure.wardrobe.worn(next(iter(figure.wardrobe.outfits)), None)
        bones = read_model(figure.model).bones
        made = rig(figure.skeleton, bones, read_surface(figure, worn))
        played = motion(waving, figure.definition.hands)
        posed = Performer(made, alone(made, played)).at(0).posed
        self.assertEqual(figures[0]["groups"], sorted(worn))
        self.assertEqual(figures[0]["shift"], [[0, list(posed.shift)]])
        self.assertEqual(
            figures[0]["turns"], {bone: [[0, list(turn)]] for bone, turn in posed.turns.items()}
        )
        thumb = figure.definition.hands["open"].thumb
        self.assertEqual(figures[0]["turns"]["leftThumb"], [[0, [0, -thumb, 0, 0]]])
