import hashlib
import stat
import tempfile
import unittest
from pathlib import Path

import yaml

from animonio import __version__
from animonio.character.figure.files import load_figure
from animonio.character.freeze import MANIFEST, READ_ONLY, copy, digest, freeze, versions
from animonio.character.load import load
from animonio.spec.character import Manifest, ModelSource, Provenance
from tests.unit.character.figure.glbs import BLENDER, SCRIPT, write_figure
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.generation.puppet.puppets import write_puppet

PROVENANCE = {"models": [{"name": "flux2-klein", "version": "4b"}], "seeds": [7], "workflows": {}}


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


class FreezeTest(unittest.TestCase):
    store: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)


class HelperTest(FreezeTest):
    def test_a_digest_is_the_sha_256_hex_of_the_bytes(self) -> None:
        self.assertEqual(digest(b"max"), hashlib.sha256(b"max").hexdigest())

    def test_versions_are_the_numbered_version_directories_in_order(self) -> None:
        for name in ("v3", "v1", "v10", "v0", "v01", "va", "layers"):
            (self.store / name).mkdir()
        (self.store / "v2").write_text("", encoding="utf-8")
        self.assertEqual(versions(self.store), [1, 3, 10])

    def test_copy_writes_a_read_only_copy_and_returns_its_digest(self) -> None:
        source = self.store / "head.svg"
        source.write_bytes(b"<svg/>")
        destination = self.store / "v1" / "layers" / "head.svg"
        self.assertEqual(copy(source, destination), digest(b"<svg/>"))
        self.assertEqual(destination.read_bytes(), b"<svg/>")
        self.assertEqual(mode(destination), READ_ONLY)
        self.assertEqual(READ_ONLY, 0o444)


class FreezeVersionTest(FreezeTest):
    def test_the_first_version_holds_the_definition_every_layer_and_a_manifest(self) -> None:
        directory = write_character(
            self.store, "max", definition(provenance=PROVENANCE), EVERY_LAYER
        )
        (directory / "notes.md").write_text("draft", encoding="utf-8")
        character = load(self.store, "max")
        target = freeze(character)
        self.assertEqual(target, directory / "v1")
        frozen = sorted(path.relative_to(target).as_posix() for path in target.rglob("*.*"))
        expected = sorted(
            ["character.yml", MANIFEST]
            + [path.relative_to(directory).as_posix() for path in character.layers.values()]
        )
        self.assertEqual(frozen, expected)
        for relative in expected:
            with self.subTest(file=relative):
                self.assertEqual(mode(target / relative), READ_ONLY)
                if relative != MANIFEST:
                    self.assertEqual(
                        (target / relative).read_bytes(), (directory / relative).read_bytes()
                    )

    def test_the_manifest_records_the_version_provenance_and_every_hash(self) -> None:
        directory = write_character(
            self.store, "max", definition(provenance=PROVENANCE), ["body", *EVERY_LAYER[1:]]
        )
        character = load(self.store, "max")
        target = freeze(character)
        text = (target / MANIFEST).read_text(encoding="utf-8")
        self.assertTrue(text.startswith(f"character: max\nversion: 1\nanimonio: {__version__}\n"))
        self.assertEqual(
            Manifest.model_validate(yaml.safe_load(text)),
            Manifest(
                character="max",
                version=1,
                animonio=__version__,
                input=character.definition.input,
                provenance=character.definition.provenance,
                model=None,
                files={
                    relative: digest((directory / relative).read_bytes())
                    for relative in [
                        "character.yml",
                        *(
                            path.relative_to(directory).as_posix()
                            for path in character.layers.values()
                        ),
                    ]
                },
            ),
        )

    def test_a_puppet_is_frozen_with_its_model(self) -> None:
        directory = write_puppet(self.store, "mia")
        target = freeze(load(self.store, "mia"))
        model = target / "puppet" / "model.inp"
        self.assertEqual(model.read_bytes(), (directory / "puppet" / "model.inp").read_bytes())
        self.assertEqual(mode(model), READ_ONLY)
        manifest = Manifest.model_validate(yaml.safe_load((target / MANIFEST).read_text()))
        self.assertEqual(manifest.files["puppet/model.inp"], digest(model.read_bytes()))

    def test_a_3d_character_is_frozen_with_its_release_and_the_digest_of_its_script(
        self,
    ) -> None:
        directory = write_figure(self.store, "doll")
        (directory / "sheet.svg").write_text("<svg/>", encoding="utf-8")
        figure = load_figure(directory, "doll")
        target = freeze(figure)
        names = ["character.yml", "model/character.glb", "model/outfits.json"]
        frozen = {
            path.relative_to(target).as_posix(): path
            for path in target.rglob("*")
            if path.is_file()
        }
        self.assertEqual(sorted(frozen), sorted([*names, MANIFEST]))
        for name, path in frozen.items():
            with self.subTest(file=name):
                self.assertEqual(mode(path), READ_ONLY)
        self.assertEqual(
            Manifest.model_validate(yaml.safe_load(frozen[MANIFEST].read_text())),
            Manifest(
                character="doll",
                version=1,
                animonio=__version__,
                input=figure.definition.input,
                provenance=Provenance(),
                model=ModelSource(blender=BLENDER, scripts={"build.py": digest(SCRIPT)}),
                files={name: digest((directory / name).read_bytes()) for name in names},
            ),
        )

    def test_each_freeze_stores_the_next_version_without_earlier_ones(self) -> None:
        directory = write_character(self.store, "max", definition(), EVERY_LAYER)
        character = load(self.store, "max")
        self.assertEqual(freeze(character), directory / "v1")
        second = freeze(character)
        self.assertEqual(second, directory / "v2")
        self.assertFalse((second / "v1").exists())
        (directory / "v7").mkdir()
        self.assertEqual(freeze(character), directory / "v8")
