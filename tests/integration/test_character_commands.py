import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import yaml
from image2live2d.samples import make_sample_fullbody
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

from animonio.character.frozen import verify
from animonio.generation.puppet.model import read
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.character.samples.kit import write_style
from tests.unit.generation.puppet.rigging import write_brief

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"
NAMES = {
    "hair_back": "back hair",
    "face_base": "face",
    "eye_white_l": "left eye white",
    "eye_white_r": "right eye white",
    "eye_l": "left eye",
    "eye_r": "right eye",
    "pupil_l": "left iris",
    "pupil_r": "right iris",
    "eyebrow_l": "left eyebrow",
    "eyebrow_r": "right eyebrow",
    "hair_front": "front hair",
    "torso": "body",
}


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

    def test_a_puppet_is_rigged_from_a_layered_psd_and_frozen_with_its_live2d_model(self) -> None:
        directory = write_brief(self.store, "mia")
        with tempfile.TemporaryDirectory() as scratch:
            psd = PSDImage.new("RGBA", (128, 128))
            for path in sorted(make_sample_fullbody(Path(scratch), size=128).glob("*.png")):
                role = path.stem.split("_", 1)[1]
                with Image.open(path) as image:
                    psd.append(
                        PixelLayer.frompil(image.convert("RGBA"), psd, NAMES.get(role, role))
                    )
            psd.save(directory / "mia.psd")
        engines = self.store.parent / "engines.yml"
        speech = {"speech": {"url": "http://speech:8000", "timeout": 5, "models": {"k": "kokoro"}}}
        engines.write_text(yaml.safe_dump({"engines": speech, "cubism": True}), encoding="utf-8")
        rigged = self.character("rig", "--engines", str(engines), "mia")
        self.assertEqual(rigged.returncode, 0, rigged.stderr)
        self.assertEqual(rigged.stdout, f"{directory}: rigged as a puppet on a 128x128 canvas\n")
        self.assertEqual(self.character("validate", "mia").stdout, f"{directory}: valid\n")
        sheet = self.store.parent / "mia.svg"
        self.assertEqual(self.character("sheet", "--output", str(sheet), "mia").returncode, 0)
        self.assertEqual(self.character("freeze", "mia").returncode, 0)
        self.assertEqual(verify(self.store, "mia@v1"), [])
        model = read(directory / "v1" / "puppet" / "model.inp")
        names = {parameter.name for parameter in model.parameters}
        driven = {"ParamMouthOpenY", "ParamMouthForm", "ParamEyeLOpen", "ParamEyeROpen"}
        driven |= {"ParamAngleX", "ParamAngleZ", "ParamBodyAngleX", "ParamBreath"}
        self.assertLessEqual(driven, names)
        with zipfile.ZipFile(directory / "v1" / "puppet" / "live2d.zip") as bundle:
            self.assertIn("model.model3.json", bundle.namelist())
