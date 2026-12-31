from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ValidationError

from animonio.spec.checks import recorded
from animonio.spec.models import CharacterElement
from animonio.spec.problems import Problem
from animonio.stages.qa.probe import EXECUTABLE, ProbeError

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.spec.models import Project
    from animonio.stages.qa.probe import FFprobe

# Exception: the first packet of a Vorbis file decodes to nothing, so one packet is not enough to
# tell whether FFmpeg can read a sound.
DECODED = (
    *("-select_streams", "a:0", "-read_intervals", "%+#8"),
    *("-show_entries", "frame=nb_samples", "-of", "json"),
)


class MixError(Exception):
    pass


class Heard(BaseModel):
    nb_samples: int


class Decoded(BaseModel):
    frames: list[Heard] = []


def effects(project: Project) -> list[str]:
    """Returns the assets that a scene plays as a footstep or a sound effect, by their id."""
    steps = {scene.footsteps.asset for scene in project.scenes if scene.footsteps is not None}
    return sorted(steps.union(sound.asset for scene in project.scenes for sound in scene.sounds))


def called(project: Project) -> bool:
    """Returns whether an act has a character make a sound."""
    return any(
        act.sound is not None
        for scene in project.scenes
        for element in scene.elements
        if isinstance(element, CharacterElement)
        for act in element.acts
    )


def used(project: Project) -> list[str]:
    """Returns every asset that the mix plays, by its id."""
    beds = {scene.ambience.asset for scene in project.scenes if scene.ambience is not None}
    if project.music is not None:
        beds.add(project.music.asset)
    return sorted(beds.union(effects(project)))


def decodes(ffprobe: FFprobe, file: Path) -> bool:
    """Returns whether FFmpeg finds a sound in the file that it can decode."""
    try:
        found = Decoded.model_validate_json(ffprobe([*DECODED, str(file)]))
    except ValidationError:
        message = f"{EXECUTABLE} described {file} without its sound"
        raise ProbeError(message) from None
    return any(frame.nb_samples > 0 for frame in found.frames)


def problems(project: Project, directory: Path, ffprobe: FFprobe) -> list[Problem]:
    """Args:
    project: a project whose assets and recordings all exist.
    directory: the directory of the project file, which their paths start from.
    ffprobe: runs ffprobe, only for the assets that the mix plays and the recordings.

    Returns one problem for every sound that is unreadable or holds nothing to hear.
    """
    played = [(f"assets.{name}", "", project.assets[name]) for name in used(project)]
    played += [
        (f"{path}.file", f"line {line}: ", recording.file)
        for path, line, recording in recorded(project)
    ]
    found: list[Problem] = []
    for path, line, relative in played:
        try:
            readable = decodes(ffprobe, directory / relative)
        except ProbeError as error:
            found.append(Problem(path, f"{line}{relative!r} is no readable sound: {error}"))
            continue
        if not readable:
            found.append(Problem(path, f"{line}{relative!r} holds no sound"))
    return found
