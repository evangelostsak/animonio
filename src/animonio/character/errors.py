from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.spec.problems import Problem

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class FileProblem:
    path: Path
    problem: Problem

    def __str__(self) -> str:
        return f"{self.path}: {self.problem}"


def file_problem(path: Path, message: str) -> FileProblem:
    return FileProblem(path, Problem("", message))


def located(path: Path, problems: list[Problem]) -> list[FileProblem]:
    return [FileProblem(path, problem) for problem in problems]


class CharacterError(Exception):
    def __init__(self, problems: list[FileProblem]) -> None:
        super().__init__("\n".join(str(problem) for problem in problems))
        self.problems = problems
