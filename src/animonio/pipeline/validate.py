from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError
from animonio.pipeline.cache import digest
from animonio.spec.load import load, load_engines
from animonio.spec.problems import SpecError
from animonio.stages.audio import sounds
from animonio.stages.captions.build import transcriber
from animonio.stages.compose import clips
from animonio.stages.compose.acting import rehearse
from animonio.stages.speech.speak import engine_problems

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from animonio.spec.engines import Engines
    from animonio.spec.models import Project
    from animonio.spec.problems import Problem
    from animonio.stages.compose.inputs import Stores
    from animonio.stages.qa.probe import FFprobe


class InvalidError(Exception):
    def __init__(self, problems: Sequence[str]) -> None:
        """Args:
        problems: every problem found, each as one line that starts with its file.
        """
        super().__init__("\n".join(problems))
        self.problems = list(problems)


@dataclass(frozen=True)
class Validated:
    """Args:
    project, engines: the files, loaded and checked.
    own_files: the SHA-256 digest of every file of the workspace that shapes the video, by its
        path in the workspace.
    ffmpeg_version: the version of the installed FFmpeg.
    """

    project: Project
    engines: Engines
    own_files: dict[str, str | None]
    ffmpeg_version: str


def located(path: Path, problems: Sequence[Problem]) -> InvalidError:
    return InvalidError([f"{path}: {problem}" for problem in problems])


def validate(
    project_file: Path,
    engines_file: Path,
    stores: Stores,
    ffprobe: FFprobe,
    ffmpeg_version: Callable[[], str],
) -> Validated:
    """Args:
    project_file: the project file to load and check.
    engines_file: the engines file whose engines speak and transcribe the lines.
    stores: the directories that hold the frozen characters and environments the project names, and
        the actions, small movements, and situations that have a name.
    ffprobe: runs ffprobe on every clip the project shows and every sound it plays.
    ffmpeg_version: asks the installed FFmpeg for its version.

    Returns the project and the engines once every check passed, with the FFmpeg version.
    """
    try:
        project = load(project_file)
    except SpecError as error:
        raise located(project_file, error.problems) from None
    unreadable = [
        *clips.problems(project, project_file.parent, ffprobe),
        *sounds.problems(project, project_file.parent, ffprobe),
    ]
    if unreadable:
        raise located(project_file, unreadable)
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
    unfrozen = rehearse.unfrozen(project, stores)
    if unfrozen:
        raise InvalidError([str(problem) for problem in unfrozen])
    try:
        owned = rehearse.owned(project, stores)
    except CharacterError as error:
        raise InvalidError([str(problem) for problem in error.problems]) from None
    wrong = rehearse.problems(project, stores)
    if wrong:
        raise located(project_file, wrong)
    own_files = {"/".join(path.parts[-3:]): digest(path) for path in owned}
    return Validated(project, engines, own_files, ffmpeg_version())
