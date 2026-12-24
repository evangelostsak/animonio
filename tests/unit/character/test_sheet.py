import base64
import tempfile
import unittest
from collections.abc import Iterable
from pathlib import Path
from xml.etree import ElementTree as ET

from animonio.character.layers import REQUIRED
from animonio.character.load import Character, load
from animonio.character.sheet import cells, group, layer_id, render
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character

SVG = "{http://www.w3.org/2000/svg}"
MOUTHS = [f"mouth {shape}" for shape in "ABCDEFGHX"]


def root(text: str) -> ET.Element:
    return ET.fromstring(text)  # noqa: S314


class SheetTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)

    def character(self, names: Iterable[str], **fields: object) -> Character:
        write_character(self.store, "max", definition(**fields), names)
        return load(self.store, "max")


class CellsTest(SheetTest):
    def test_layer_ids_are_valid_xml_ids(self) -> None:
        self.assertEqual(layer_id("mouth/a"), "layer-mouth-a")
        self.assertEqual(layer_id("eyes-open"), "layer-eyes-open")

    def test_a_group_lists_its_layers_in_order(self) -> None:
        character = self.character(EVERY_LAYER)
        self.assertEqual(group(character, "mouth/"), [f"mouth/{shape}" for shape in "abcdefghx"])
        self.assertEqual(group(character, "poses/"), ["poses/wave"])

    def test_every_mouth_eye_state_pose_and_brow_gets_a_cell(self) -> None:
        face = ["head", "eyes-open"]
        self.assertEqual(
            cells(self.character(EVERY_LAYER)),
            [
                *((label, ["body", *face, f"mouth/{label[-1].lower()}"]) for label in MOUTHS),
                ("eyes open", ["body", *face, "mouth/x"]),
                ("eyes closed", ["body", "head", "eyes-closed", "mouth/x"]),
                ("pose wave", ["poses/wave", *face, "mouth/x"]),
                ("brows raised", ["body", *face, "brows/raised", "mouth/x"]),
            ],
        )

    def test_without_the_x_shape_the_closed_a_shape_rests_the_mouth(self) -> None:
        self.assertEqual(
            cells(self.character(REQUIRED))[-2:],
            [
                ("eyes open", ["body", "head", "eyes-open", "mouth/a"]),
                ("eyes closed", ["body", "head", "eyes-closed", "mouth/a"]),
            ],
        )


class RenderTest(SheetTest):
    def test_every_layer_is_embedded_once_as_a_data_uri(self) -> None:
        for layer_format, media in (
            ("svg", "image/svg+xml"),
            ("png", "image/png"),
            ("webp", "image/webp"),
        ):
            with self.subTest(layer_format=layer_format):
                character = self.character(EVERY_LAYER, layer_format=layer_format)
                images = root(render(character)).findall(f"{SVG}defs/{SVG}image")
                self.assertEqual(
                    [image.get("id") for image in images],
                    [layer_id(name) for name in character.layers],
                )
                for image, path in zip(images, character.layers.values(), strict=True):
                    prefix, _, data = image.get("href", "").partition(",")
                    self.assertEqual(prefix, f"data:{media};base64")
                    self.assertEqual(base64.b64decode(data), path.read_bytes())
                    self.assertEqual((image.get("width"), image.get("height")), ("64", "96"))
                (self.store / "max").rename(self.store / f"max-{layer_format}")

    def test_cells_are_laid_out_six_per_row_with_their_labels(self) -> None:
        sheet = root(render(self.character(EVERY_LAYER)))
        self.assertEqual(sheet.get("viewBox"), "0 0 412 331")
        groups = sheet.findall(f"{SVG}g")
        self.assertEqual(
            [group.get("transform") for group in groups],
            [
                f"translate({4 + column * 68} {4 + row * 109})"
                for row in range(3)
                for column in range(6)
            ][:13],
        )
        self.assertEqual(
            [group.findtext(f"{SVG}text") for group in groups],
            [*MOUTHS, "eyes open", "eyes closed", "pose wave", "brows raised"],
        )
        self.assertEqual(
            [use.get("href") for use in groups[-1].findall(f"{SVG}use")],
            [
                "#layer-body",
                "#layer-head",
                "#layer-eyes-open",
                "#layer-brows-raised",
                "#layer-mouth-x",
            ],
        )
        label = groups[0].find(f"{SVG}text")
        self.assertIsNotNone(label)
        if label is not None:
            self.assertEqual(
                (label.get("x"), label.get("y"), label.get("font-size")), ("32", "102", "4")
            )

    def test_rows_grow_with_the_number_of_cells(self) -> None:
        for names, rows in (
            (REQUIRED, 2),
            ((*REQUIRED, "mouth/g", "mouth/h", "mouth/x", "poses/wave"), 2),
            (EVERY_LAYER, 3),
        ):
            with self.subTest(cells=len(names)):
                sheet = root(render(self.character(names)))
                self.assertEqual(sheet.get("viewBox"), f"0 0 412 {rows * 109 + 4}")
                (self.store / "max").rename(self.store / f"max-{len(names)}")

    def test_the_sheet_is_titled_with_the_escaped_name_on_a_white_background(self) -> None:
        sheet = root(render(self.character(REQUIRED, name="Max & <Co>")))
        self.assertEqual(sheet.findtext(f"{SVG}title"), "Max & <Co>")
        background = sheet.find(f"{SVG}rect")
        self.assertIsNotNone(background)
        if background is not None:
            self.assertEqual(
                background.attrib, {"width": "412", "height": "222", "fill": "#ffffff"}
            )

    def test_the_sheet_holds_no_text_outside_its_title_and_labels(self) -> None:
        sheet = root(render(self.character(EVERY_LAYER)))
        stray = [
            element.tag
            for element in sheet.iter()
            if (element.tail or "").strip()
            or (element.tag not in {f"{SVG}title", f"{SVG}text"} and (element.text or "").strip())
        ]
        self.assertEqual(stray, [])

    def test_the_same_layers_always_give_the_same_bytes(self) -> None:
        character = self.character(EVERY_LAYER)
        text = render(character)
        self.assertEqual(text, render(character))
        self.assertTrue(text.endswith("</svg>\n"))
