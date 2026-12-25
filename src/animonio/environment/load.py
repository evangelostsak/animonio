from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.character import images
from animonio.character.errors import CharacterError, file_problem, located
from animonio.character.figure.files import NO_RELEASE, parsed
from animonio.character.load import document
from animonio.environment import model
from animonio.environment.definition import Environment, Making
from animonio.spec.acts import FACES, LOOKS
from animonio.spec.models import ID_PATTERN
from animonio.spec.problems import Problem

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from animonio.character.errors import FileProblem
    from animonio.environment.definition import Edges, Spot, Thing

DEFINITION = "environment.yml"
MODELS = "models"
PICTURES = "pictures"
CLIPS = "clips"
SCRIPT = f"{MODELS}/build.py"
RECORD = ".yml"
MADE = "made.yml"
PICTURE_SUFFIXES = (".svg", ".png", ".webp")
CLIP_SUFFIXES = (".mp4", ".mov", ".mkv", ".webm")
FRAME = re.compile(r"^(?P<stem>.+)-(?P<number>[1-9][0-9]*)(?P<suffix>\.(png|webp))$")
NOT_AN_ID = "is not an environment id: lowercase letters and digits joined by single hyphens"
NOT_FRAMES = "must hold the frames <name>-1.png, <name>-2.png, and so on, and nothing but made.yml"


@dataclass(frozen=True)
class Footage:
    """Args:
    source: the video file, or the pattern of the frames in a folder.
    files: the video file, or every frame.
    record: the file that says what made it.
    fps: the frame rate of the frames in a folder; None for a video file.
    """

    source: Path
    files: tuple[Path, ...]
    record: Path
    fps: float | None


@dataclass(frozen=True)
class World:
    """Args:
    id: the id of the environment.
    directory: the folder of the environment or of one of its frozen versions.
    definition: its environment.yml.
    models, pictures: the files that it shows, by their name.
    clips: the clips that it shows, by their name.
    """

    id: str
    directory: Path
    definition: Environment
    models: dict[str, Path]
    pictures: dict[str, Path]
    clips: dict[str, Footage]

    @property
    def records(self) -> list[Path]:
        return [
            *(path.with_suffix(RECORD) for path in self.pictures.values()),
            *(clip.record for clip in self.clips.values()),
        ]

    @property
    def files(self) -> list[Path]:
        return [
            self.directory / DEFINITION,
            *self.models.values(),
            *self.pictures.values(),
            *(file for clip in self.clips.values() for file in clip.files),
            *self.records,
        ]


def pictures_of(environment: Environment) -> Iterator[tuple[str, str]]:
    """Returns every picture that is shown, with the field that names it."""
    for field, name in (
        ("ground.picture", environment.ground.picture),
        ("backdrop.picture", environment.backdrop.picture),
        *((f"things.{thing}.picture", it.picture) for thing, it in environment.things.items()),
    ):
        if name is not None:
            yield field, name


def among(folder: Path, name: str, suffixes: tuple[str, ...]) -> list[Path]:
    return [path for path in (folder / f"{name}{suffix}" for suffix in suffixes) if path.is_file()]


def only(folder: Path, name: str, suffixes: tuple[str, ...]) -> tuple[Path | None, str]:
    """Returns the one file of that name, or None and what is wrong."""
    found = among(folder, name, suffixes)
    if len(found) == 1:
        return found[0], ""
    listed = ", ".join(f"{name}{suffix}" for suffix in suffixes)
    if found:
        return None, f"{folder.name}/ holds more than one of {listed}"
    return None, f"{folder.name}/ holds none of {listed}"


def frames(folder: Path) -> tuple[Path, ...]:
    """Returns the frames of a folder in playing order, none when it holds anything else."""
    files = [path for path in folder.iterdir() if path.name != MADE]
    matches = [match for path in files if (match := FRAME.match(path.name))]
    if len(matches) != len(files) or len({(one["stem"], one["suffix"]) for one in matches}) != 1:
        return ()
    numbered = {int(match["number"]): folder / match[0] for match in matches}
    if sorted(numbered) != list(range(1, len(files) + 1)):
        return ()
    return tuple(numbered[number] for number in sorted(numbered))


def footage(folder: Path, thing: Thing, name: str) -> tuple[Footage | None, Problem | None]:
    """Args:
    folder: the folder clips/ of the environment.
    thing: the thing that shows the clip.
    name: the name of the clip.

    Returns the clip, or None and what is wrong, located in the thing.
    """
    if (folder / name).is_dir():
        found = frames(folder / name)
        if not found:
            return None, Problem("clip", f"{folder.name}/{name}/ {NOT_FRAMES}")
        if thing.fps is None:
            return None, Problem("fps", f"is required, as {folder.name}/{name}/ holds frames")
        stem, _, _ = found[0].stem.rpartition("-")
        pattern = folder / name / f"{stem}-%d{found[0].suffix}"
        return Footage(pattern, found, folder / name / MADE, thing.fps), None
    file, wrong = only(folder, name, CLIP_SUFFIXES)
    if file is None:
        return None, Problem("clip", wrong)
    if thing.fps is not None:
        return None, Problem("fps", f"is only for a folder of frames, and {file.name} is a video")
    return Footage(file, (file,), file.with_suffix(RECORD), None), None


def named_problems(environment: Environment) -> list[Problem]:
    """Returns every name that an act or a camera could not tell apart."""
    named = {f"places.{name}": name for name in environment.places}
    named |= {f"things.{name}": name for name in environment.things}
    return [
        *(
            Problem(path, "is the name of a direction")
            for path, name in named.items()
            if name in {*FACES, *LOOKS}
        ),
        *(
            Problem(f"things.{name}", "is also the name of a place")
            for name in environment.things
            if name in environment.places
        ),
    ]


def spot_problems(path: str, spot: Spot, edges: Edges) -> list[Problem]:
    if -edges.left <= spot.across <= edges.right and -edges.front <= spot.depth <= edges.back:
        return []
    message = f"({spot.across:g}, {spot.depth:g}) lies beyond the edges of the environment"
    return [Problem(path, message)]


def placed_problems(environment: Environment) -> list[Problem]:
    spots = {f"places.{name}": spot for name, spot in environment.places.items()}
    spots |= {f"things.{name}": thing for name, thing in environment.things.items()}
    return [
        problem
        for path, spot in spots.items()
        for problem in spot_problems(path, spot, environment.edges)
    ]


def picture_problems(path: Path) -> list[FileProblem]:
    try:
        images.read(path, path.suffix.removeprefix("."))
    except images.ImageError as error:
        return [file_problem(path, str(error))]
    return []


def model_problems(path: Path) -> list[FileProblem]:
    try:
        found = parsed(path, model.read)
    except CharacterError as error:
        return error.problems
    unknown = [] if found.blender else [NO_RELEASE]
    return [file_problem(path, problem) for problem in (*found.problems, *unknown)]


def record_problems(path: Path) -> list[FileProblem]:
    if not path.is_file():
        return [file_problem(path, "is missing: it says what made the picture or clip next to it")]
    try:
        document(path, Making)
    except CharacterError as error:
        return error.problems
    return []


def find(directory: Path, environment: Environment) -> tuple[dict[str, Path], dict[str, Path]]:
    """Returns the models and the pictures that the environment shows and that exist."""
    models = {
        thing.model: directory / MODELS / f"{thing.model}.glb"
        for thing in environment.things.values()
        if thing.model is not None
    }
    pictures = {
        name: file
        for _, name in pictures_of(environment)
        for file in among(directory / PICTURES, name, PICTURE_SUFFIXES)[:1]
    }
    return models, pictures


def open_world(directory: Path, environment_id: str) -> World:
    """Args:
    directory: the folder of the environment or of one of its frozen versions.
    environment_id: the id of the environment.

    Returns the environment with the files that exist, without a check of them.
    """
    environment = document(directory / DEFINITION, Environment)
    models, pictures = find(directory, environment)
    clips = {
        thing.clip: found
        for thing in environment.things.values()
        if thing.clip is not None
        and (found := footage(directory / CLIPS, thing, thing.clip)[0]) is not None
    }
    return World(environment_id, directory, environment, models, pictures, clips)


def named_files(directory: Path, environment: Environment) -> list[Problem]:
    """Returns every picture and clip that the environment names and that is not there once."""
    problems = []
    for field, name in pictures_of(environment):
        file, wrong = only(directory / PICTURES, name, PICTURE_SUFFIXES)
        if file is None:
            problems.append(Problem(field, wrong))
    rates: dict[str, float | None] = {}
    for thing, it in environment.things.items():
        if it.clip is None:
            continue
        _, problem = footage(directory / CLIPS, it, it.clip)
        if problem is not None:
            problems.append(Problem(f"things.{thing}.{problem.location}", problem.message))
        elif rates.setdefault(it.clip, it.fps) != it.fps:
            message = f"another thing shows {it.clip} at {rates[it.clip]:g} frames per second"
            problems.append(Problem(f"things.{thing}.fps", message))
    return problems


def load_world(store: Path, environment_id: str) -> World:
    directory = store / environment_id
    if not re.fullmatch(ID_PATTERN, environment_id):
        raise CharacterError([file_problem(directory, NOT_AN_ID)])
    world = open_world(directory, environment_id)
    environment = world.definition
    problems = located(
        directory / DEFINITION,
        [
            *named_problems(environment),
            *placed_problems(environment),
            *named_files(directory, environment),
        ],
    )
    if world.models and not (directory / SCRIPT).is_file():
        problems.append(file_problem(directory / SCRIPT, "is missing"))
    problems += [found for path in world.models.values() for found in model_problems(path)]
    problems += [found for path in world.pictures.values() for found in picture_problems(path)]
    problems += [found for path in world.records for found in record_problems(path)]
    if problems:
        raise CharacterError(problems)
    return world
