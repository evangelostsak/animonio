import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from animonio.character.frozen import verify
from tests.unit.character.drawings import EVERY_LAYER, definition, write_character
from tests.unit.character.kit import write_style

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"


class CharacterCommandsTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name) / "characters"

    def character(self, action: str, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(CONSOLE_SCRIPT), "character", action, "--characters", str(self.store), *arguments],
            capture_output=True,
            check=False,
            text=True,
        )

    def test_a_character_is_validated_reviewed_and_frozen(self) -> None:
        directory = write_character(self.store, "max", definition(layer_format="svg"), EVERY_LAYER)
        validated = self.character("validate", "max")
        self.assertEqual((validated.returncode, validated.stdout), (0, f"{directory}: valid\n"))
        sheet = self.store.parent / "max.svg"
        reviewed = self.character("sheet", "--output", str(sheet), "max")
        self.assertEqual(reviewed.returncode, 0, reviewed.stderr)
        cells = ET.parse(sheet).getroot().findall("{http://www.w3.org/2000/svg}g")  # noqa: S314
        self.assertEqual(len(cells), 13)
        frozen = self.character("freeze", "max")
        self.assertEqual(frozen.stdout, f"{directory / 'v1'}: frozen as max@v1\n")
        self.assertEqual(verify(self.store, "max@v1"), [])

    def test_an_invalid_character_exits_non_zero_and_names_every_file(self) -> None:
        directory = write_character(self.store, "ann", definition(layer_format="png"), EVERY_LAYER)
        (directory / "layers" / "eyes-closed.png").unlink()
        (directory / "layers" / "head.png").write_bytes(b"not a png")
        result = self.character("freeze", "ann")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertEqual(
            result.stderr.splitlines(),
            [
                f"{directory / 'layers' / 'eyes-closed.png'}: is missing",
                f"{directory / 'layers' / 'head.png'}: is not a PNG image",
            ],
        )
        self.assertFalse((directory / "v1").exists())

    def test_a_random_recipe_builds_a_character_that_validates_and_freezes(self) -> None:
        parts = self.store.parent / "parts"
        write_style(parts, "flat")
        library = ["--parts", str(parts)]
        drawn = self.character(
            "random", *library, "--seed", "11", "--voice", "speech/kokoro/af_heart", "red-fox"
        )
        self.assertEqual(drawn.returncode, 0, drawn.stderr)
        built = self.character("build", *library, "red-fox")
        directory = self.store / "red-fox"
        self.assertEqual(
            (built.returncode, built.stdout), (0, f"{directory}: built from recipe.yml\n")
        )
        self.assertEqual(self.character("validate", "red-fox").stdout, f"{directory}: valid\n")
        self.assertEqual(self.character("freeze", "red-fox").returncode, 0)
        self.assertEqual(verify(self.store, "red-fox@v1"), [])
