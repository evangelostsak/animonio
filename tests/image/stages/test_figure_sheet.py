import base64
import io
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from itertools import combinations
from pathlib import Path
from typing import ClassVar

from PIL import Image, ImageChops

from animonio.character.figure import sheet
from animonio.character.figure.files import Figure, load_figure, read_model
from animonio.character.figure.sheet import Body, Page
from animonio.stages.compose.tracks import Video
from tests.image.containers import checked
from tests.repository import ROOT

SVG = "{http://www.w3.org/2000/svg}"
CANVAS = re.compile(
    r'<canvas [^>]*width="(\d+)" height="(\d+)" style="left: ([\d.]+)px; top: ([\d.]+)px;'
)
EMPTY = "#eef3f5"


def changed(first: Image.Image, second: Image.Image) -> int:
    return sum(ImageChops.difference(first, second).convert("L").histogram()[9:])


class FigureSheetTest(unittest.TestCase):
    workspace: ClassVar[tempfile.TemporaryDirectory[str]]
    root: ClassVar[Path]
    figure: ClassVar[Figure]
    pages: ClassVar[list[Page]]
    sheet: ClassVar[bytes]
    pictures: ClassVar[list[list[Image.Image]]]

    @classmethod
    def draw(cls, name: str) -> bytes:
        output = cls.root / name
        arguments = ["--characters", str(cls.root / "characters"), "--output", str(output), "dummy"]
        checked(cls.root, "animonio", "character", "sheet", *arguments)
        return output.read_bytes()

    @classmethod
    def cut(cls, number: int, part: ET.Element) -> list[Image.Image]:
        """Args:
        number: the place of the page on the sheet.
        part: the element of the sheet that holds the page.

        Returns every picture on the page.
        """
        picture = part.find(f"{SVG}image")
        data = "" if picture is None else picture.attrib["href"].partition(",")[2]
        with Image.open(io.BytesIO(base64.b64decode(data))) as image:
            page = image.convert("RGB")
        body = Body(cls.figure, read_model(cls.figure.model))
        markup, _ = sheet.drawn(body, number, cls.pages[number], Video(1, *page.size))
        places = [[float(value) for value in found] for found in CANVAS.findall(markup)]
        return [
            page.crop(
                (
                    round(x - width / 2),
                    round(y - height / 2),
                    round(x + width / 2),
                    round(y + height / 2),
                )
            )
            for width, height, x, y in places
        ]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        cls.root = Path(cls.workspace.name)
        directory = cls.root / "characters" / "dummy"
        shutil.copytree(ROOT / "characters" / "dummy", directory)
        cls.figure = load_figure(directory, "dummy")
        cls.pages = sheet.pages(Body(cls.figure, read_model(cls.figure.model)))
        cls.sheet = cls.draw("first.svg")
        parts = ET.fromstring(cls.sheet).findall(f"{SVG}svg")  # noqa: S314
        cls.pictures = [cls.cut(number, part) for number, part in enumerate(parts)]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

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
            for (first, one), (second, other) in combinations(enumerate(pictures), 2):
                labels = page.cells[first].label, page.cells[second].label
                with self.subTest(page=page.title, labels=labels):
                    self.assertGreater(changed(one, other), 20)

    def test_every_joint_moves_between_its_limits(self) -> None:
        for page, pictures in zip(self.pages[6:], self.pictures[6:], strict=True):
            views = len(page.cells[0].cameras)
            for number in range(0, len(page.cells), 2):
                low, high = number * views, (number + 1) * views
                for view in range(views):
                    with self.subTest(page=page.title, label=page.cells[number].label, view=view):
                        moved = changed(pictures[low + view], pictures[high + view])
                        self.assertGreater(moved, 200)

    def test_the_same_character_gives_the_same_sheet(self) -> None:
        self.assertEqual(self.draw("second.svg"), self.sheet)
