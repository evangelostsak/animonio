from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.character.frozen import verify
from animonio.spec.load import load, load_engines
from animonio.spec.problems import SpecError
from animonio.stages.captions.build import transcriber
from animonio.stages.speech.speak import engine_problems

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from animonio.spec.engines import Engines
    from animonio.spec.models import Project
    from animonio.spec.problems import Problem


class InvalidError(Exception):
    def __init__(self, problems: Sequence[str]) -> None:
        """Args:
        problems: every problem found, each as one line that starts with its file.
        """
        super().__init__("\n".join(problems))
        self.problems = list(problems)


@dataclass(frozen=True)
class Validated:
    project: Project
    engines: Engines
    ffmpeg_version: str


def located(path: Path, problems: Sequence[Problem]) -> InvalidError:
    return InvalidError([f"{path}: {problem}" for problem in problems])


def validate(
    project_file: Path, engines_file: Path, characters: Path, ffmpeg_version: Callable[[], str]
) -> Validated:
    """Args:
    project_file: the project file to load and check.
    engines_file: the engines file whose engines speak and transcribe the lines.
    characters: the directory that holds the frozen character versions the project names.
    ffmpeg_version: asks the installed FFmpeg for its version.

    Returns the project and the engines once every check passed, with the FFmpeg version.
    """
    try:
        project = load(project_file)
    except SpecError as error:
        raise located(project_file, error.problems) from None
    try:
        engines = load_engines(engines_file)
    except SpecError as error:
        raise located(engines_file, error.problems) from None
    problems = engine_problems(project, engines)
    if problems:
        raise located(project_file, problems)
    try:
        transcriber(engines)
    except SpecError as error:
        raise located(engines_file, error.problems) from None
    frozen = [
        str(problem)
        for character in project.characters.values()
        for problem in verify(characters, character.ref)
    ]
    if frozen:
        raise InvalidError(frozen)
    return Validated(project, engines, ffmpeg_version())
