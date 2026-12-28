import base64
import io
import math
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from itertools import combinations
from pathlib import Path
from typing import ClassVar

import numpy as np
from PIL import Image, ImageChops

from animonio.character.figure import sheet
from animonio.character.figure.action import sheet as action_sheet
from animonio.character.figure.action.files import load_action
from animonio.character.figure.action.motion import motion
from animonio.character.figure.contract import SIDES, TWO_LEGGED
from animonio.character.figure.files import Figure, load_figure, read_model, read_surface
from animonio.character.figure.sheet import Body, Camera, Page
from animonio.stages.compose.tracks import Video
from tests.image.containers import checked
from tests.repository import ROOT
from tests.unit.character.figure.action.bodies import SHELF, Array, Build

SVG = "{http://www.w3.org/2000/svg}"
CANVAS = re.compile(r'<canvas [^>]*style="left: ([\d.]+)px; top: ([\d.]+)px;')
EMPTY = "#eef3f5"
WOODEN = 15
SOLE = 6


def changed(first: Image.Image, second: Image.Image) -> int:
    return sum(ImageChops.difference(first, second).convert("L").histogram()[9:])


def cut(body: Body, page: Page, number: int, part: ET.Element) -> list[Image.Image]:
    """Args:
    body: the character on the sheet.
    page: what the page shows.
    number: the place of the page on the sheet.
    part: the element of the sheet that holds the page.

    Returns every picture on the page.
    """
    picture = part.find(f"{SVG}image")
    data = "" if picture is None else picture.attrib["href"].partition(",")[2]
    with Image.open(io.BytesIO(base64.b64decode(data))) as image:
        whole = image.convert("RGB")
    markup, nodes = sheet.drawn(body, number, page, Video(1, *whole.size))
    middles = [[float(value) for value in found] for found in CANVAS.findall(markup)]
    sizes = [node["stage"]["size"] for node in nodes if isinstance(node, dict) and "stage" in node]
    return [
        whole.crop(
            (
                round(x - width / 2),
                round(y - height / 2),
                round(x + width / 2),
                round(y + height / 2),
            )
        )
        for (x, y), (width, height) in zip(middles, sizes, strict=True)
    ]


def on_picture(camera: Camera, size: tuple[int, int], points: Array) -> Array:
    """Args:
    camera: where the picture is taken from.
    size: the width and height of the picture in pixels.
    points: places in metres, one row each.

    Returns the column and the row of the pixel that shows each of them.
    """
    seen = sheet.view(camera)
    position, target = np.array(seen["position"]), np.array(seen["target"])
    ahead = (target - position) / np.linalg.norm(target - position)
    across = np.array([-ahead[2], 0, ahead[0]]) / math.hypot(ahead[0], ahead[2])
    away = points - position
    width, height = size
    scale = height / 2 / math.tan(math.radians(sheet.FOV / 2)) / (away @ ahead)
    columns = width / 2 + scale * (away @ across)
    return np.column_stack([columns, height / 2 - scale * (away @ np.cross(across, ahead))])


def columns_below(line: float, points: Array) -> Array:
    """Args:
    line: the row below which a foot is looked at.
    points: the column and the row of every point of the foot.

    Returns the columns of its points down there, and those where its edges cross the line, because
    the surface between two points is drawn as well.
    """
    under, over = points[points[:, 1] > line], points[points[:, 1] <= line, None]
    part = (line - over[..., 1]) / (under[:, 1] - over[..., 1])
    crossed = over[..., 0] + part * (under[:, 0] - over[..., 0])
    return np.concatenate([under[:, 0], crossed.ravel()])


class SheetTest(unittest.TestCase):
    character: ClassVar[str] = "dummy"
    workspace: ClassVar[tempfile.TemporaryDirectory[str]]
    root: ClassVar[Path]
    figure: ClassVar[Figure]
    body: ClassVar[Body]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.workspace.cleanup)
        cls.root = Path(cls.workspace.name)
        directory = cls.root / "characters" / cls.character
        shutil.copytree(ROOT / "characters" / cls.character, directory)
        cls.figure = load_figure(directory, cls.character)
        cls.body = Body(cls.figure, read_model(cls.figure.model))

    @classmethod
    def draw(cls, name: str, command: str, *arguments: str) -> bytes:
        output = cls.root / name
        paths = ["--characters", str(cls.root / "characters"), "--output", str(output)]
        checked(cls.root, "animonio", command, "sheet", *paths, *arguments)
        return output.read_bytes()


class ActionSheetTest(SheetTest):
    def test_the_browser_puts_the_feet_where_the_action_puts_them(self) -> None:
        surface = read_surface(self.figure, self.body.outfit)
        made = Build(self.body.model.bones, surface)
        for name in ("walk", "run"):
            drawn = self.draw(f"{name}.svg", "action", "--character", "dummy", name)
            played = motion(load_action(name, TWO_LEGGED, SHELF), self.figure.definition.hands)
            page = action_sheet.page(self.body, made.rig, name, played)
            (part,) = ET.fromstring(drawn).findall(f"{SVG}svg")  # noqa: S314
            pictures = cut(self.body, page, 0, part)
            self.assertEqual(len(pictures), 16)
            for cell, picture in zip(page.cells, pictures, strict=True):
                with self.subTest(action=name, label=cell.label):
                    ((camera),) = cell.cameras
                    feet = [
                        on_picture(
                            camera,
                            picture.size,
                            made.points(f"{side}Foot", cell.shift, cell.turns),
                        )
                        for side in SIDES
                    ]
                    red, _, blue = np.moveaxis(np.asarray(picture, dtype=np.int16), 2, 0)
                    rows, columns = np.nonzero(red - blue > WOODEN)
                    lowest = max(foot[:, 1].max() for foot in feet)
                    self.assertAlmostEqual(rows.max(), lowest, delta=2)
                    line = lowest - SOLE
                    near = np.concatenate([columns_below(line, foot) for foot in feet])
                    found = columns[rows > line]
                    self.assertAlmostEqual(found.min(), near.min(), delta=4)
                    self.assertAlmostEqual(found.max(), near.max(), delta=4)

    def test_the_same_action_gives_the_same_sheet(self) -> None:
        first, second = (
            self.draw(f"wave-{number}.svg", "action", "--character", "dummy", "wave")
            for number in (1, 2)
        )
        self.assertEqual(first, second)


class FigureSheetTest(SheetTest):
    pages: ClassVar[list[Page]]
    sheet: ClassVar[bytes]
    pictures: ClassVar[list[list[Image.Image]]]

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.pages = sheet.pages(cls.body)
        cls.sheet = cls.draw("first.svg", "character", cls.character)
        parts = ET.fromstring(cls.sheet).findall(f"{SVG}svg")  # noqa: S314
        cls.pictures = [
            cut(cls.body, page, number, part)
            for number, (page, part) in enumerate(zip(cls.pages, parts, strict=True))
        ]

    def test_every_picture_of_every_page_shows_the_character(self) -> None:
        self.assertEqual(len(self.pictures), len(self.pages))
        for page, pictures in zip(self.pages, self.pictures, strict=True):
            self.assertEqual(len(pictures), sum(len(cell.cameras) for cell in page.cells))
            for number, picture in enumerate(pictures):
                with self.subTest(page=page.title, picture=number):
                    empty = Image.new("RGB", picture.size, EMPTY)
                    self.assertGreater(changed(picture, empty), picture.width * picture.height / 20)

    def test_no_expression_mouth_or_look_is_like_another(self) -> None:
        for page, pictures in zip(self.pages[1:4], self.pictures[1:4], strict=True):
            views = len(page.cells[0].cameras)
            for first, second in combinations(range(len(page.cells)), 2):
                labels = page.cells[first].label, page.cells[second].label
                with self.subTest(page=page.title, labels=labels):
                    differ = [
                        changed(pictures[first * views + view], pictures[second * views + view])
                        for view in range(views)
                    ]
                    self.assertGreater(max(differ), 20)

    def test_every_joint_moves_between_its_limits(self) -> None:
        for page, pictures in zip(self.pages, self.pictures, strict=True):
            if not page.title.startswith("Limits"):
                continue
            views = len(page.cells[0].cameras)
            for number in range(0, len(page.cells), 2):
                low, high = number * views, (number + 1) * views
                for view in range(views):
                    with self.subTest(page=page.title, label=page.cells[number].label, view=view):
                        moved = changed(pictures[low + view], pictures[high + view])
                        self.assertGreater(moved, 200)

    def test_the_same_character_gives_the_same_sheet(self) -> None:
        self.assertEqual(self.draw("second.svg", "character", self.character), self.sheet)


class CompanionSheetTest(FigureSheetTest):
    character = "companions/dummy"

    def test_panting_stands_next_to_the_mouth_shapes(self) -> None:
        labels = [cell.label for cell in self.pages[2].cells]
        self.assertEqual(labels, ["A", "B", "C", "D", "E", "F", "G", "H", "X", "pant"])
