import tempfile
import unittest
import zipfile
from pathlib import Path

from animonio.character.errors import file_problem
from animonio.generation.puppet.files import (
    NOT_A_PUPPET,
    UNKNOWN,
    find,
    live2d_problems,
    problems,
)
from tests.unit.generation.puppet.puppets import puppet


class FilesTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)

    def write(self, name: str, data: bytes) -> Path:
        path = self.root / "puppet" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def live2d(self, *names: str) -> Path:
        path = self.root / "puppet" / "live2d.zip"
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as archive:
            for name in names:
                archive.writestr(name, "{}")
        return path

    def test_a_puppet_holds_its_model_and_optionally_its_live2d_model(self) -> None:
        model = self.write("model.inp", puppet())
        live2d = self.live2d("model.model3.json", "textures/0.png")
        found, issues = find(self.root, "puppet")
        self.assertEqual((found, issues), ({"model.inp": model, "live2d.zip": live2d}, []))
        self.assertEqual(problems(found), [])

    def test_a_puppet_without_its_model_or_with_other_files_is_reported(self) -> None:
        notes = self.write("notes.txt", b"todo")
        nested = self.write("old/model.inp", puppet())
        found, issues = find(self.root, "puppet")
        self.assertEqual(found, {})
        self.assertEqual(
            issues,
            [
                file_problem(
                    self.root / "puppet" / "model.inp",
                    "is missing; run animonio character rig again",
                ),
                file_problem(notes, UNKNOWN),
                file_problem(nested, UNKNOWN),
            ],
        )

    def test_other_kinds_hold_no_puppet_files(self) -> None:
        model = self.write("model.inp", puppet())
        for kind in ("recipe", "generated", "portrait"):
            with self.subTest(kind=kind):
                self.assertEqual(find(self.root, kind), ({}, [file_problem(model, NOT_A_PUPPET)]))

    def test_a_character_without_a_puppet_folder_holds_no_puppet_files(self) -> None:
        self.assertEqual(find(self.root, "recipe"), ({}, []))
        self.assertEqual(problems({}), [])

    def test_a_puppet_without_a_live2d_model_is_checked_alone(self) -> None:
        self.assertEqual(problems({"model.inp": self.write("model.inp", puppet())}), [])

    def test_a_broken_model_and_live2d_archive_are_reported_with_their_paths(self) -> None:
        model = self.write("model.inp", b"PK")
        live2d = self.write("live2d.zip", b"not a zip")
        self.assertEqual(
            problems({"model.inp": model, "live2d.zip": live2d}),
            [
                file_problem(model, "is not a nijilive puppet: it does not start with TRNSRTS"),
                file_problem(live2d, "is not a zip archive of a Live2D model"),
            ],
        )

    def test_a_live2d_archive_holds_its_model3_json_at_its_top(self) -> None:
        for names in (["textures/model.model3.json"], ["model.physics3.json"], []):
            with self.subTest(names=names):
                self.assertEqual(
                    live2d_problems(self.live2d(*names)),
                    ["holds no .model3.json at its top, so it is no Live2D model"],
                )
        self.assertEqual(live2d_problems(self.live2d("hero.model3.json")), [])

    def test_a_missing_live2d_archive_is_no_zip(self) -> None:
        self.assertEqual(
            live2d_problems(self.root / "missing.zip"), ["is not a zip archive of a Live2D model"]
        )
