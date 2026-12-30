import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from animonio.character.errors import CharacterError
from animonio.character.freeze import freeze
from animonio.character.load import load
from animonio.maintenance.workspace import DUMMIES, FOLDERS, OWN, check, create
from tests.repository import ROOT
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character
from tests.unit.environment.worlds import frozen_world

PROJECT = """\
format: {width: 64, height: 48, fps: 10}
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart}
characters:
  max: {ref: max@v1, voice: narrator}
scenes:
  - id: intro
    environment: meadow@v1
    lines:
      - {id: l01, voice: narrator, text: "Hi."}
"""
UNDATED = "cannot be read: No such file or directory"


def contents(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


class WorkspaceTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.space = self.root / "mine"

    def problems(self) -> list[str]:
        with self.assertRaises(CharacterError) as caught:
            check(self.space)
        return [str(problem) for problem in caught.exception.problems]


class CreateTest(WorkspaceTest):
    def source(self) -> Path:
        source = self.root / "animonio"
        own = (f"examples/{name}" for name in OWN)
        for name in (*DUMMIES, *own, "examples/tour", "examples/drafts", "characters/secret"):
            (source / name / "__pycache__").mkdir(parents=True)
            (source / name / "__pycache__" / "build.pyc").write_bytes(b"cache")
            (source / name / "notes.txt").write_text(name, encoding="utf-8")
        (source / "examples" / "README.md").write_text("# Examples\n", encoding="utf-8")
        (source / "examples" / "tour" / "project.yml").write_text(PROJECT, encoding="utf-8")
        return source

    def refused(self, source: Path, directory: Path) -> list[str]:
        with self.assertRaises(CharacterError) as caught:
            create(source, directory)
        return [str(problem) for problem in caught.exception.problems]

    def test_only_the_dummies_the_forest_and_the_examples_are_copied(self) -> None:
        self.assertEqual(create(self.source(), self.space), 1)
        self.assertEqual(
            contents(self.space),
            {
                "workspace.yml": b"format: 1\n",
                "characters/dummy/notes.txt": b"characters/dummy",
                "characters/companions/dummy/notes.txt": b"characters/companions/dummy",
                "environments/forest/notes.txt": b"environments/forest",
                "actions/notes.txt": b"examples/actions",
                "movements/notes.txt": b"examples/movements",
                "situations/notes.txt": b"examples/situations",
                "projects/tour/notes.txt": b"examples/tour",
                "projects/tour/project.yml": PROJECT.encode(),
            },
        )
        self.assertEqual(
            sorted(path.name for path in self.space.iterdir()),
            sorted([*FOLDERS, *OWN, "workspace.yml"]),
        )
        self.assertEqual(list(self.space.rglob("__pycache__")), [])

    def test_the_checkout_gives_a_whole_workspace(self) -> None:
        self.space.mkdir()
        examples = create(ROOT, self.space)
        self.assertEqual(examples, len(list((ROOT / "examples").glob("*/project.yml"))))
        self.assertGreater(examples, 0)
        versions = [path for folder in DUMMIES for path in (ROOT / folder).glob("v*")]
        self.assertEqual(check(self.space), (len(versions), len(OWN), examples))

    def test_a_folder_that_holds_something_is_left_alone(self) -> None:
        source, photo = self.source(), self.space / "photo.jpg"
        self.space.mkdir()
        photo.write_bytes(b"mine")
        for directory in (self.space, photo):
            with self.subTest(directory=directory):
                self.assertEqual(
                    self.refused(source, directory),
                    [f"{directory}: holds something already: name a new or an empty folder"],
                )
        self.assertEqual(contents(self.space), {"photo.jpg": b"mine"})

    def test_a_workspace_inside_of_animonio_is_refused(self) -> None:
        source = self.source()
        for directory in (source / "mine", self.root / "other" / ".." / "animonio" / "mine"):
            with self.subTest(directory=directory):
                self.assertEqual(
                    self.refused(source, directory),
                    [
                        (
                            f"{directory}: lies in the folder of Animonio, where git could commit "
                            "it: name one outside"
                        )
                    ],
                )
        self.assertFalse((source / "mine").exists())

    def test_every_folder_that_the_source_misses_is_named(self) -> None:
        source = self.root / "elsewhere"
        self.assertEqual(
            self.refused(source, self.space),
            [
                f"{source / name}: is missing, so this is not the folder of Animonio"
                for name in (
                    "characters/dummy",
                    "characters/companions/dummy",
                    "environments/forest",
                    "examples/actions",
                    "examples/movements",
                    "examples/situations",
                )
            ],
        )
        self.assertFalse(self.space.exists())


class CheckTest(WorkspaceTest):
    def setUp(self) -> None:
        super().setUp()
        self.characters = self.space / "characters"
        for name in ("max", "companions/rex"):
            write_character(self.characters, name, definition(), EVERY_LAYER)
            freeze(load(self.characters, name))
        frozen_world(self.space / "environments", "meadow")
        self.project = self.space / "projects" / "tour" / "project.yml"
        self.project.parent.mkdir(parents=True)
        self.project.write_text(PROJECT, encoding="utf-8")
        self.layout = self.space / "workspace.yml"
        self.layout.write_text("format: 1\n", encoding="utf-8")

    def test_a_whole_workspace_is_counted(self) -> None:
        freeze(load(self.characters, "max"))
        (self.characters / "notes.txt").write_text("mine", encoding="utf-8")
        (self.space / "projects" / "ideas").mkdir()
        for name in OWN:
            shutil.copytree(ROOT / "examples" / name, self.space / name)
        self.assertEqual(check(self.space), (4, 3, 1))

    def test_every_own_file_is_checked_whether_a_project_names_it_or_not(self) -> None:
        for name in OWN:
            shutil.copytree(ROOT / "examples" / name, self.space / name)
        nod = self.space / "movements" / "two-legged" / "nod.yml"
        shrug = self.space / "actions" / "two-legged" / "shrug.yml"
        for path in (nod, shrug):
            path.write_text(f"{path.read_text('utf-8')}bounce: 1\n", encoding="utf-8")
        self.project.write_text(f"{PROJECT}title: Tour\n", encoding="utf-8")
        self.assertEqual(
            self.problems(),
            [
                f"{shrug}: bounce: is not a known field",
                f"{nod}: bounce: is not a known field",
                f"{self.project}: title: is not a known field",
            ],
        )

    def test_an_own_file_with_the_name_of_one_of_animonio_is_named_once(self) -> None:
        walk = self.space / "actions" / "two-legged" / "walk.yml"
        walk.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / "examples" / "actions" / "two-legged" / "shrug.yml", walk)
        (problem,) = self.problems()
        self.assertTrue(problem.startswith(f"{walk}: has the name of "), problem)
        self.assertIn("two_legged/walk.yml, which comes with Animonio: rename it", problem)

    def test_a_workspace_without_a_folder_for_anything_is_whole(self) -> None:
        empty = self.root / "empty"
        empty.mkdir()
        (empty / "workspace.yml").write_text("format: 1\n", encoding="utf-8")
        self.assertEqual(check(empty), (0, 0, 0))

    def test_every_damaged_and_missing_file_is_named_once(self) -> None:
        head = self.characters / "companions" / "rex" / "v1" / "character.yml"
        head.chmod(0o644)
        head.write_text("name: Rex\n", encoding="utf-8")
        gone = self.characters / "max" / "v1" / "character.yml"
        gone.unlink()
        sky = self.space / "environments" / "meadow" / "v1" / "pictures" / "sky.svg"
        sky.unlink()
        self.assertEqual(
            self.problems(),
            [
                f"{gone}: is missing",
                f"{head}: no longer matches its hash in manifest.yml",
                f"{sky}: is missing",
            ],
        )

    def test_a_version_that_only_a_project_still_names_is_missing(self) -> None:
        value = yaml.safe_load(PROJECT)
        value["characters"]["max"]["ref"] = "max@v2"
        value["scenes"][0]["environment"] = "moor@v1"
        self.project.write_text(yaml.safe_dump(value), encoding="utf-8")
        self.assertEqual(
            self.problems(),
            [
                f"{self.characters / 'max' / 'v2'}: is missing, so max@v2 is not frozen",
                (
                    f"{self.space / 'environments' / 'moor' / 'v1'}: is missing, so moor@v1 is not "
                    "frozen"
                ),
            ],
        )

    def test_a_project_of_an_older_version_names_its_file_and_the_field_to_change(self) -> None:
        self.project.write_text(f"{PROJECT}title: Tour\n", encoding="utf-8")
        self.assertEqual(self.problems(), [f"{self.project}: title: is not a known field"])

    def test_a_workspace_of_another_format_names_its_file_and_what_to_do(self) -> None:
        for text, problem in (
            (
                "format: 2\n",
                (
                    "format: is 2, but this version of Animonio reads 1: use the version that made "
                    "this workspace or a newer one"
                ),
            ),
            ("format: one\n", "format: Input should be a valid integer"),
            ("layout: 1\n", "format: is required"),
        ):
            with self.subTest(text=text):
                self.layout.write_text(text, encoding="utf-8")
                self.assertEqual(self.problems()[0], f"{self.layout}: {problem}")

    def test_a_folder_that_is_no_workspace_names_the_missing_file(self) -> None:
        self.layout.unlink()
        self.assertEqual(self.problems(), [f"{self.layout}: {UNDATED}"])
