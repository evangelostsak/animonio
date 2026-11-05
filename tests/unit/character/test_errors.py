import unittest
from pathlib import Path

from animonio.character.errors import CharacterError, FileProblem, file_problem, located
from animonio.spec.problems import Problem

DEFINITION = Path("characters/max/character.yml")
HEAD = Path("characters/max/layers/head.svg")


class FileProblemTest(unittest.TestCase):
    def test_a_file_problem_prints_its_path_before_its_problem(self) -> None:
        self.assertEqual(
            str(FileProblem(DEFINITION, Problem("anchors.mouth", "is required"))),
            "characters/max/character.yml: anchors.mouth: is required",
        )

    def test_a_problem_with_the_whole_file_has_no_location(self) -> None:
        self.assertEqual(
            file_problem(HEAD, "is missing"), FileProblem(HEAD, Problem("", "is missing"))
        )
        self.assertEqual(str(file_problem(HEAD, "is missing")), f"{HEAD}: is missing")

    def test_located_attaches_one_file_to_every_problem(self) -> None:
        problems = [Problem("name", "is required"), Problem("kind", "is required")]
        self.assertEqual(
            located(DEFINITION, problems),
            [FileProblem(DEFINITION, problem) for problem in problems],
        )


class CharacterErrorTest(unittest.TestCase):
    def test_the_error_carries_and_prints_every_problem(self) -> None:
        problems = [file_problem(HEAD, "is missing"), file_problem(DEFINITION, "is not UTF-8 text")]
        error = CharacterError(problems)
        self.assertEqual(error.problems, problems)
        self.assertEqual(str(error), f"{HEAD}: is missing\n{DEFINITION}: is not UTF-8 text")
