import json
import re
import unittest
from pathlib import Path

from animonio.character.figure.files import Figure, open_figure
from animonio.stages.compose.build import STATIC
from animonio.stages.compose.figure import THREE, import_map, published
from tests.repository import ROOT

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


class PublishedTest(unittest.TestCase):
    def test_a_model_is_published_under_its_id_and_version(self) -> None:
        dummy = open_figure(ROOT / "characters" / "dummy" / "v2", "dummy")
        self.assertEqual(published(dummy, dummy.model), "characters/dummy/v2/model/character.glb")
        other = Figure("ada", Path("store/v7"), dummy.definition, dummy.wardrobe)
        self.assertEqual(
            published(other, other.props["flag"]), "characters/ada/v7/model/props/flag.glb"
        )
