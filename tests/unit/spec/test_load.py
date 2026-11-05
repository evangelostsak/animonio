import tempfile
import unittest
from pathlib import Path

import yaml

from animonio.spec.load import ProjectError, UniqueKeyLoader, load, parse, yaml_problem
from animonio.spec.models import Project
from animonio.spec.problems import Problem

VALID = """\
format: {width: 1920, height: 1080, fps: 30}
voices:
  narrator: {engine: speech, model: kokoro, voice: af_heart}
assets:
  paper: assets/paper.svg
scenes:
  - id: intro
    background: paper
    lines:
      - {id: l01, voice: narrator, text: "Hi."}
"""


def messages(error: ProjectError) -> list[str]:
    return [str(problem) for problem in error.problems]


class ProjectErrorTest(unittest.TestCase):
    def test_the_error_carries_and_prints_every_problem(self) -> None:
        problems = [Problem("format", "is required"), Problem("", "must be a mapping")]
        error = ProjectError(problems)
        self.assertEqual(error.problems, problems)
        self.assertEqual(str(error), "format: is required\nmust be a mapping")


class UniqueKeyLoaderTest(unittest.TestCase):
    def test_a_duplicate_key_is_rejected_where_it_repeats(self) -> None:
        with self.assertRaises(yaml.constructor.ConstructorError) as raised:
            yaml.load("voices:\n  a: 1\n  a: 2\n", Loader=UniqueKeyLoader)  # noqa: S506
        self.assertEqual(
            yaml_problem(raised.exception), Problem("line 3, column 3", "found duplicate key 'a'")
        )

    def test_distinct_keys_and_merged_keys_are_kept(self) -> None:
        text = "base: &base {x: 1, y: 2}\nmoved:\n  <<: *base\n  x: 3\n"
        self.assertEqual(
            yaml.load(text, Loader=UniqueKeyLoader),  # noqa: S506
            {"base": {"x": 1, "y": 2}, "moved": {"x": 3, "y": 2}},
        )

    def test_unhashable_keys_are_left_to_the_safe_loader(self) -> None:
        with self.assertRaises(yaml.constructor.ConstructorError) as raised:
            yaml.load("? [a]\n: 1\n", Loader=UniqueKeyLoader)  # noqa: S506
        self.assertEqual(raised.exception.problem, "found unhashable key")


class YamlProblemTest(unittest.TestCase):
    def test_a_marked_error_is_located_by_line_and_column(self) -> None:
        with self.assertRaises(yaml.YAMLError) as raised:
            yaml.safe_load("a: b: c\n")
        self.assertEqual(
            yaml_problem(raised.exception),
            Problem("line 1, column 5", "mapping values are not allowed here"),
        )

    def test_an_unmarked_error_keeps_its_text(self) -> None:
        self.assertEqual(yaml_problem(yaml.YAMLError("broken")), Problem("", "broken"))


class ParseTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)

    def file(self, content: bytes) -> Path:
        path = self.directory / "project.yml"
        path.write_bytes(content)
        return path

    def test_a_yaml_document_is_parsed(self) -> None:
        self.assertEqual(parse(self.file(b"seed: 1\n")), {"seed": 1})

    def test_a_missing_file_cannot_be_read(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            parse(self.directory / "missing.yml")
        self.assertEqual(
            raised.exception.problems, [Problem("", "cannot be read: No such file or directory")]
        )

    def test_a_file_that_is_not_utf_8_is_rejected(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            parse(self.file(b"text: \xff\n"))
        self.assertEqual(raised.exception.problems, [Problem("", "is not UTF-8 text")])

    def test_a_syntax_error_is_located(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            parse(self.file(b"seed: 1\nvoices: [\n"))
        self.assertEqual(len(raised.exception.problems), 1)
        self.assertTrue(raised.exception.problems[0].location.startswith("line 3, column "))

    def test_a_duplicate_key_is_located(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            parse(self.file(b"seed: 1\nseed: 2\n"))
        self.assertEqual(
            messages(raised.exception), ["line 2, column 1: found duplicate key 'seed'"]
        )

    def test_unreadable_characters_are_reported(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            parse(self.file(b"text: \x07\n"))
        (problem,) = raised.exception.problems
        self.assertEqual(problem.location, "")
        self.assertIn("special characters are not allowed", problem.message)


class LoadTest(unittest.TestCase):
    directory: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        (self.directory / "assets").mkdir()
        (self.directory / "assets" / "paper.svg").write_text("<svg/>", encoding="utf-8")

    def file(self, text: str) -> Path:
        path = self.directory / "project.yml"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_valid_project_is_returned(self) -> None:
        project = load(self.file(VALID))
        self.assertIsInstance(project, Project)
        self.assertEqual(project.scenes[0].lines[0].text, "Hi.")

    def test_assets_resolve_against_the_project_file_directory(self) -> None:
        (self.directory / "assets" / "paper.svg").unlink()
        with self.assertRaises(ProjectError) as raised:
            load(self.file(VALID))
        self.assertEqual(
            messages(raised.exception), ["assets.paper: 'assets/paper.svg' is not a file"]
        )

    def test_structural_problems_are_reported_with_their_paths(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            load(
                self.file(VALID.replace("fps: 30", "fps: 0").replace("voice: narrator", "voic: x"))
            )
        self.assertEqual(
            messages(raised.exception),
            [
                "format.fps: Input should be greater than or equal to 1",
                "scenes[0].lines[0].voic: is not a known field",
            ],
        )

    def test_reference_problems_are_reported_once_the_structure_is_valid(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            load(self.file(VALID.replace("voice: narrator", "voice: host")))
        self.assertEqual(
            messages(raised.exception),
            ["scenes[0].lines[0].voice: unknown voice 'host', expected one of: narrator"],
        )

    def test_an_empty_file_is_not_a_project(self) -> None:
        with self.assertRaises(ProjectError) as raised:
            load(self.file(""))
        self.assertEqual(messages(raised.exception), ["must be a mapping"])
