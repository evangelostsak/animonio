from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from math import ceil
from typing import TYPE_CHECKING

from pydantic import TypeAdapter, ValidationError

from animonio import textfile
from animonio.stages.speech.speak import MANIFEST

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.spec.models import Project, Scene

TIMELINE = "timeline.json"
HALF_MINUTE = 30


class TimelineError(Exception):
    pass


class DamagedTimelineError(TimelineError):
    pass


@dataclass(frozen=True)
class LineTime:
    id: str
    start: int
    end: int


@dataclass(frozen=True)
class SceneTime:
    id: str
    start: int
    end: int
    lines: tuple[LineTime, ...]


@dataclass(frozen=True)
class Layout:
    fps: int
    frames: int
    scenes: tuple[SceneTime, ...]


LAYOUT = TypeAdapter(Layout)


@dataclass(frozen=True)
class Written:
    path: Path
    layout: Layout
    changed: str | None
    replaced: bool

    @property
    def report(self) -> str:
        """Returns the length of the video and what is new about its timeline."""
        damaged = f"replaced a damaged {TIMELINE}, " if self.replaced else ""
        news = f"scene {self.changed} changed first" if self.changed else "no scene changed"
        return f"{self.layout.frames} frames at {self.layout.fps} fps, {damaged}{news}"


class Reel:
    """Joins scenes to a video, and knows its length so far and the silence that it ends with."""

    def __init__(self, project: Project) -> None:
        self.fps = project.format.fps
        self.line_gap = self.lasting(project.timeline.line_gap)
        self.scene_gap = self.lasting(project.timeline.scene_gap)
        self.tail = self.scene_gap // 2
        self.half_beat: float | None = None
        if project.music is not None and project.music.bpm is not None:
            self.half_beat = HALF_MINUTE * self.fps / project.music.bpm
        self.length = 0
        self.silence = self.tail

    def lasting(self, seconds: float) -> int:
        """Returns the whole frames that a length in seconds needs."""
        # Exception: 0.1 s at 30 fps is 3.0000000000000004 frames as a float, which would round up
        # to a fourth frame.
        return ceil(round(seconds * self.fps, 6))

    def join(self, scene: Scene, takes: Mapping[str, float]) -> SceneTime:
        """Args:
        scene: the scene that comes next.
        takes: how long every line takes, in seconds, by its id.

        Returns when the scene and its lines start and end.
        """
        start = self.length
        shortest = start + self.lasting(scene.min_duration)
        if not scene.lines:
            self.length, self.silence = max(shortest, start + 1), self.tail
            return SceneTime(scene.id, start, self.length, ())
        said = []
        quiet = start
        gap = max(self.line_gap, self.scene_gap - self.silence)
        for line in scene.lines:
            begins = quiet + gap
            ends = begins + self.lasting(takes[line.id])
            said.append(LineTime(line.id, begins, ends))
            quiet, gap = ends + self.lasting(line.hold), self.line_gap
        self.length = self.cut(max(quiet, shortest), max(quiet + self.tail, shortest))
        self.silence = self.length - quiet
        return SceneTime(scene.id, start, self.length, tuple(said))

    def cut(self, earliest: int, best: int) -> int:
        """Returns the frame closest to the best one that a scene can end on."""
        if self.half_beat is None:
            return best
        nearest = round(best / self.half_beat)
        frame = round(nearest * self.half_beat)
        return frame if frame >= earliest else round((nearest + 1) * self.half_beat)


def layout(project: Project, takes: Mapping[str, float]) -> Layout:
    """Args:
    project: the project.
    takes: how long every line takes, in seconds, by its id.

    Returns when every scene and line starts and ends, in frames.
    """
    reel = Reel(project)
    scenes = tuple(reel.join(scene, takes) for scene in project.scenes)
    return Layout(reel.fps, reel.length, scenes)


def durations(project: Project, work: Path) -> dict[str, float]:
    """Returns how long the take of every line is, in seconds, by the id of the line."""
    path = work / MANIFEST
    takes = json.loads(textfile.read(path)) if path.is_file() else {}
    lines = [line.id for scene in project.scenes for line in scene.lines]
    silent = [line for line in lines if line not in takes]
    if silent:
        message = f"no take in {path} for {', '.join(silent)}; run animonio speak first"
        raise TimelineError(message)
    return {line: takes[line]["duration"] for line in lines}


def stored(path: Path) -> Layout | None:
    """Returns the layout in a file, or None when there is no such file."""
    try:
        return LAYOUT.validate_json(path.read_bytes())
    except FileNotFoundError:
        return None
    except OSError as error:
        message = f"{path} cannot be read: {error.strerror}"
        raise TimelineError(message) from None
    except ValidationError:
        message = f"{path} is not a timeline; run animonio timeline again"
        raise DamagedTimelineError(message) from None


def write(project: Project, work: Path) -> Written:
    """Args:
    project: the project.
    work: the work directory with the takes, which receives the timeline.

    Returns the timeline, the first scene that the one before it did not hold like this, and
    whether it took the place of a damaged one.
    """
    laid = layout(project, durations(project, work))
    path = work / TIMELINE
    try:
        before, damaged = stored(path), False
    except DamagedTimelineError:
        before, damaged = None, True
    known = () if before is None else before.scenes
    try:
        work.mkdir(parents=True, exist_ok=True)
        textfile.write(path, json.dumps(asdict(laid), indent=2) + "\n")
    except OSError as error:
        message = f"{path} cannot be written: {error.strerror}"
        raise TimelineError(message) from None
    changed = next((scene.id for scene in laid.scenes if scene not in known), None)
    return Written(path, laid, changed, damaged)


def read(project: Project, work: Path) -> Layout:
    """Returns the timeline in the work directory, which has to be one of this project."""
    path = work / TIMELINE
    laid = stored(path)
    if laid is None:
        message = f"no timeline at {path}; run animonio timeline first"
        raise TimelineError(message)
    planned = [(scene.id, [line.id for line in scene.lines]) for scene in project.scenes]
    found = [(scene.id, [line.id for line in scene.lines]) for scene in laid.scenes]
    if (laid.fps, found) != (project.format.fps, planned):
        message = f"{path} lays out other scenes, lines, or fps; run animonio timeline again"
        raise TimelineError(message)
    return laid
