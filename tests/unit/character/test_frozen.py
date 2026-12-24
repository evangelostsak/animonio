import shutil
import tempfile
import unittest
from pathlib import Path

from animonio.character.errors import CharacterError, FileProblem, file_problem
from animonio.character.figure.files import Figure, load_figure
from animonio.character.freeze import MANIFEST, freeze
from animonio.character.frozen import load_version, read_manifest, verify
from animonio.character.load import Character, load
from animonio.spec.problems import Problem
from tests.unit.character.figure.glbs import write_figure
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.generation.puppet.puppets import write_puppet


class FrozenTest(unittest.TestCase):
    store: Path
    version: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)
        write_character(self.store, "max", definition(), EVERY_LAYER)
        self.version = freeze(load(self.store, "max"))

    def writable(self, relative: str) -> Path:
        path = self.version / relative
        path.chmod(0o644)
        return path


class ReadManifestTest(FrozenTest):
    def test_a_valid_manifest_is_returned_without_problems(self) -> None:
        manifest, problems = read_manifest(self.version / MANIFEST)
        self.assertEqual((manifest is not None, problems), (True, []))
        if manifest is not None:
            self.assertEqual((manifest.character, manifest.version), ("max", 1))

    def test_an_unreadable_manifest_is_reported(self) -> None:
        path = self.store / "missing.yml"
        self.assertEqual(
            read_manifest(path),
            (None, [file_problem(path, "cannot be read: No such file or directory")]),
        )

    def test_an_invalid_manifest_is_reported_field_by_field(self) -> None:
        path = self.writable(MANIFEST)
        path.write_text("character: max\n", encoding="utf-8")
        manifest, problems = read_manifest(path)
        self.assertIsNone(manifest)
        self.assertEqual(
            problems[:2],
            [
                FileProblem(path, Problem("version", "is required")),
                FileProblem(path, Problem("animonio", "is required")),
            ],
        )
        self.assertEqual(len(problems), 5)


class VerifyTest(FrozenTest):
    def test_an_untouched_version_verifies(self) -> None:
        self.assertEqual(verify(self.store, "max@v1"), [])

    def test_a_reference_that_is_no_frozen_version_is_refused(self) -> None:
        for ref in ("max", "max@v0", "../max@v1", "max@v1\n"):
            with self.subTest(ref=ref):
                self.assertEqual(
                    verify(self.store, ref),
                    [file_problem(self.store, f"{ref!r} is not a frozen version such as max@v2")],
                )

    def test_a_missing_version_is_reported(self) -> None:
        self.assertEqual(
            verify(self.store, "max@v2"),
            [file_problem(self.store / "max" / "v2", "is missing, so max@v2 is not frozen")],
        )

    def test_a_missing_manifest_stops_the_check(self) -> None:
        self.writable(MANIFEST).unlink()
        path = self.version / MANIFEST
        self.assertEqual(
            verify(self.store, "max@v1"),
            [file_problem(path, "cannot be read: No such file or directory")],
        )

    def test_a_manifest_of_another_version_is_reported(self) -> None:
        shutil.copytree(self.version, self.store / "max" / "v2")
        shutil.copytree(self.version, self.store / "ann" / "v1")
        for ref, frozen in (("max@v2", "max@v2"), ("ann@v1", "ann@v1")):
            with self.subTest(ref=ref):
                character, _, number = ref.partition("@v")
                self.assertEqual(
                    verify(self.store, ref),
                    [
                        file_problem(
                            self.store / character / f"v{number}" / MANIFEST,
                            f"describes max@v1, not {frozen}",
                        )
                    ],
                )

    def test_missing_changed_and_unlisted_files_are_each_reported(self) -> None:
        self.writable("layers/mouth/c.svg").unlink()
        self.writable("layers/head.svg").write_bytes(b"<svg/>")
        (self.version / "layers" / "poses" / "jump.svg").write_bytes(b"<svg/>")
        (self.version / "notes.txt").write_text("", encoding="utf-8")
        self.assertEqual(
            verify(self.store, "max@v1"),
            [
                file_problem(
                    self.version / "layers/head.svg", "no longer matches its hash in manifest.yml"
                ),
                file_problem(self.version / "layers/mouth/c.svg", "is missing"),
                file_problem(
                    self.version / "layers/poses/jump.svg", "is not listed in manifest.yml"
                ),
                file_problem(self.version / "notes.txt", "is not listed in manifest.yml"),
            ],
        )

    def test_directories_are_not_unlisted_files(self) -> None:
        (self.version / "layers" / "empty").mkdir()
        self.assertEqual(verify(self.store, "max@v1"), [])


class LoadVersionTest(FrozenTest):
    def layered(self, ref: str) -> Character:
        character = load_version(self.store, ref)
        if isinstance(character, Figure):
            self.fail(f"{ref} is a 3D character")
        return character

    def test_a_verified_version_is_loaded_from_its_own_files(self) -> None:
        frozen = load(self.store, "max").definition
        (self.store / "max" / "character.yml").write_text("kind: changed\n", encoding="utf-8")
        character = self.layered("max@v1")
        self.assertEqual((character.id, character.directory), ("max", self.version))
        self.assertEqual(character.definition, frozen)
        self.assertEqual(
            character.layers,
            {name: self.version / "layers" / f"{name}.svg" for name in EVERY_LAYER},
        )

    def test_a_frozen_puppet_is_loaded_with_its_own_model(self) -> None:
        directory = write_puppet(self.store, "mia")
        freeze(load(self.store, "mia"))
        (directory / "puppet" / "model.inp").write_bytes(b"changed")
        character = self.layered("mia@v1")
        self.assertEqual(character.puppet, {"model.inp": directory / "v1" / "puppet" / "model.inp"})
        self.assertEqual(verify(self.store, "mia@v1"), [])

    def test_a_frozen_3d_character_is_loaded_from_its_own_files(self) -> None:
        directory = write_figure(self.store, "doll")
        drawn = load_figure(directory, "doll")
        freeze(drawn)
        (directory / "model" / "outfits.json").write_text("{}", encoding="utf-8")
        self.assertEqual(
            load_version(self.store, "doll@v1"),
            Figure("doll", directory / "v1", drawn.definition, drawn.wardrobe),
        )
        self.assertEqual(verify(self.store, "doll@v1"), [])

    def test_a_version_that_fails_verification_is_not_loaded(self) -> None:
        self.writable("layers/head.svg").write_bytes(b"<svg/>")
        with self.assertRaises(CharacterError) as raised:
            load_version(self.store, "max@v1")
        self.assertEqual(
            raised.exception.problems,
            [
                file_problem(
                    self.version / "layers/head.svg", "no longer matches its hash in manifest.yml"
                )
            ],
        )
