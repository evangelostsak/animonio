import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from animonio import __version__
from animonio.character.errors import CharacterError, file_problem
from animonio.character.freeze import MANIFEST, digest
from animonio.environment.definition import Manifest
from animonio.environment.frozen import freeze, load_version, verify
from animonio.environment.load import load_world
from tests.unit.character.figure.glbs import BLENDER, SCRIPT
from tests.unit.environment.worlds import DRAWN, GENERATED, write_world


class FrozenTest(unittest.TestCase):
    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.store = Path(workspace.name)
        self.directory = write_world(self.store, "meadow")
        (self.directory / "models" / "shapes.py").write_bytes(b"SHAPES = 1\n")
        self.version = freeze(load_world(self.store, "meadow"))

    def manifest(self) -> Manifest:
        text = (self.version / MANIFEST).read_text(encoding="utf-8")
        return Manifest.model_validate(yaml.safe_load(text))


class FreezeTest(FrozenTest):
    def test_versions_count_up_from_one(self) -> None:
        self.assertEqual(self.version, self.directory / "v1")
        second = freeze(load_world(self.store, "meadow"))
        self.assertEqual(second, self.directory / "v2")
        (self.directory / "v2").rename(self.directory / "v7")
        self.assertEqual(freeze(load_world(self.store, "meadow")), self.directory / "v8")

    def test_the_manifest_names_the_version_and_every_file(self) -> None:
        manifest = self.manifest()
        self.assertEqual(
            (manifest.environment, manifest.version, manifest.animonio),
            ("meadow", 1, __version__),
        )
        world = load_world(self.store, "meadow")
        self.assertEqual(
            manifest.files,
            {
                path.relative_to(self.directory).as_posix(): digest(path.read_bytes())
                for path in world.files
            },
        )

    def test_the_manifest_names_what_made_every_model_picture_and_clip(self) -> None:
        manifest = self.manifest()
        scripts = {"build.py": digest(SCRIPT), "shapes.py": digest(b"SHAPES = 1\n")}
        self.assertEqual(
            {name: source.model_dump() for name, source in manifest.models.items()},
            {"tree": {"blender": BLENDER, "scripts": scripts}},
        )
        self.assertEqual(
            {name: making.model_dump(exclude_none=True) for name, making in manifest.made.items()},
            {
                "pictures/grass.yml": DRAWN,
                "pictures/sky.yml": DRAWN,
                "pictures/sign.yml": DRAWN,
                "clips/brook.yml": DRAWN,
                "clips/mill/made.yml": GENERATED,
            },
        )

    def test_frozen_files_are_read_only_copies(self) -> None:
        for name in ("environment.yml", "clips/mill/mill-2.png", MANIFEST):
            with self.subTest(name=name):
                self.assertEqual((self.version / name).stat().st_mode & 0o777, 0o444)
        self.assertEqual((self.version / "clips/mill/mill-2.png").read_bytes(), b"two")


class VerifyTest(FrozenTest):
    def test_an_untouched_version_verifies(self) -> None:
        self.assertEqual(verify(self.store, "meadow@v1"), [])

    def test_a_reference_that_is_no_frozen_version_is_refused(self) -> None:
        for ref in ("meadow", "meadow@v0", "../meadow@v1", "meadow@v1\n"):
            with self.subTest(ref=ref):
                message = f"{ref!r} is not a frozen version such as forest@v2"
                self.assertEqual(verify(self.store, ref), [file_problem(self.store, message)])

    def test_a_missing_version_is_reported(self) -> None:
        self.assertEqual(
            verify(self.store, "meadow@v2"),
            [file_problem(self.directory / "v2", "is missing, so meadow@v2 is not frozen")],
        )

    def test_a_missing_manifest_stops_the_check(self) -> None:
        (self.version / MANIFEST).unlink()
        self.assertEqual(
            verify(self.store, "meadow@v1"),
            [file_problem(self.version / MANIFEST, "cannot be read: No such file or directory")],
        )

    def test_a_manifest_of_another_version_is_reported_with_changed_files(self) -> None:
        shutil.copytree(self.version, self.directory / "v2")
        changed = self.directory / "v2" / "models" / "tree.glb"
        changed.chmod(0o644)
        changed.write_bytes(b"changed")
        self.assertEqual(
            verify(self.store, "meadow@v2"),
            [
                file_problem(
                    self.directory / "v2" / MANIFEST, "describes meadow@v1, not meadow@v2"
                ),
                file_problem(changed, "no longer matches its hash in manifest.yml"),
            ],
        )


class LoadVersionTest(FrozenTest):
    def test_a_verified_version_is_loaded_from_its_own_files(self) -> None:
        drawn = load_world(self.store, "meadow").definition
        (self.directory / "environment.yml").write_text("name: changed\n", encoding="utf-8")
        world = load_version(self.store, "meadow@v1")
        self.assertEqual((world.id, world.directory), ("meadow", self.version))
        self.assertEqual(world.definition, drawn)
        self.assertEqual(world.models, {"tree": self.version / "models" / "tree.glb"})
        self.assertEqual(world.clips["mill"].source, self.version / "clips/mill/mill-%d.png")

    def test_a_version_that_fails_verification_is_not_loaded(self) -> None:
        path = self.version / "pictures" / "sky.svg"
        path.chmod(0o644)
        path.write_bytes(b"<svg/>")
        with self.assertRaises(CharacterError) as raised:
            load_version(self.store, "meadow@v1")
        self.assertEqual(
            raised.exception.problems,
            [file_problem(path, "no longer matches its hash in manifest.yml")],
        )
