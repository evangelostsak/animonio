import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

from animonio.character.errors import CharacterError, FileProblem, file_problem
from animonio.character.parts import HAIR, OUTFIT, SKIN, Library, library, read_part, styles
from animonio.spec.problems import Problem
from tests.unit.character.samples.kit import part, write_style


class PartsTest(unittest.TestCase):
    parts: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.parts = Path(workspace.name) / "parts"
        self.directory = write_style(self.parts, "flat")

    def library(self) -> Library:
        return library(self.parts, "flat")


class StylesTest(PartsTest):
    def test_a_style_is_a_folder_with_a_style_file(self) -> None:
        write_style(self.parts, "anime")
        (self.parts / "sketches").mkdir()
        (self.parts / "notes.txt").write_text("", encoding="utf-8")
        self.assertEqual(styles(self.parts), ["anime", "flat"])
        self.assertEqual(styles(self.parts / "missing"), [])

    def test_a_broken_style_file_names_its_path(self) -> None:
        path = self.directory / "style.yml"
        path.write_text("canvas: [", encoding="utf-8")
        with self.assertRaises(CharacterError) as raised:
            self.library()
        self.assertEqual(len(raised.exception.problems), 1)
        self.assertEqual(raised.exception.problems[0].path, path)
        path.write_text("canvas: {width: 64, height: 96}\n", encoding="utf-8")
        with self.assertRaises(CharacterError) as raised:
            self.library()
        self.assertEqual(
            raised.exception.problems,
            [
                FileProblem(path, Problem("anchors", "is required")),
                FileProblem(path, Problem("colours", "is required")),
                FileProblem(path, Problem("outfit", "is required")),
            ],
        )


class OptionsTest(PartsTest):
    def test_files_and_folders_list_the_options_of_a_category(self) -> None:
        found = self.library()
        (self.directory / "face" / "notes.txt").write_text("", encoding="utf-8")
        (self.directory / "face" / "drafts.svg").mkdir()
        self.assertEqual(found.files("face"), ["round", "square"])
        self.assertEqual(found.folders("hair"), ["bun", "short"])
        self.assertEqual(found.files("missing"), [])
        self.assertEqual(found.folders("missing"), [])
        self.assertEqual(found.folders("brows"), [])

    def test_accessories_name_the_layer_they_are_drawn_on(self) -> None:
        (self.directory / "accessories" / "hands").mkdir()
        (self.directory / "accessories" / "hands" / "ring.svg").write_text("", encoding="utf-8")
        self.assertEqual(
            self.library().accessories(), {"scarf": "body", "cap": "head", "glasses": "eyes"}
        )


class ReadPartTest(PartsTest):
    COLOURS: ClassVar[dict[str, str]] = {SKIN: "#d9a066", HAIR: "#b5462f", OUTFIT: "#2e8b57"}

    def read(self, text: str | bytes) -> str | FileProblem:
        path = self.directory / "face" / "round.svg"
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8")
        return read_part(path, self.library(), self.COLOURS)

    def test_a_part_is_its_svg_element_with_every_placeholder_colour_replaced(self) -> None:
        self.assertEqual(
            self.read(part("face")),
            '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="96">'
            '<rect width="8" height="8" fill="#d9a066" stroke="#b5462f"/>'
            '<circle cx="32" cy="48" r="4" fill="#2e8b57"/><desc>face</desc></svg>',
        )

    def test_the_xml_declaration_and_doctype_are_dropped(self) -> None:
        bare = self.read(part("face"))
        prolog = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "svg11.dtd">\n'
        )
        self.assertEqual(self.read(prolog + part("face")), bare)
        self.assertEqual(
            self.read(f"<!-- drawn by hand -->\n{part('face')}"), f"<!-- drawn by hand -->\n{bare}"
        )

    def test_a_missing_broken_or_misfit_part_names_its_problem(self) -> None:
        path = self.directory / "face" / "round.svg"
        self.assertEqual(self.read("<html/>"), file_problem(path, "is not an SVG document"))
        self.assertEqual(
            self.read(part("face", 64, 64)),
            file_problem(path, "is 64x64 pixels, but the canvas of the style is 64x96"),
        )
        self.assertEqual(
            self.read(part("face", 32, 96)),
            file_problem(path, "is 32x96 pixels, but the canvas of the style is 64x96"),
        )
        latin = '<?xml version="1.0" encoding="latin-1"?>' + part("caf\xe9")
        self.assertEqual(
            self.read(latin.encode("latin-1")), file_problem(path, "is not UTF-8 text")
        )
        missing = self.directory / "face" / "oval.svg"
        self.assertEqual(
            read_part(missing, self.library(), self.COLOURS), file_problem(missing, "is missing")
        )
