from __future__ import annotations

from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from animonio.spec.acts import acting
from animonio.spec.models import CharacterElement, ImageElement, VideoElement
from animonio.spec.problems import Problem, unknown
from animonio.stages.compose.motion import ENTERS, EXITS

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.spec.models import Project, Recording, Scene


def animations(path: str, enter: str | None, leave: str | None) -> list[Problem]:
    return unknown(f"{path}.enter", "enter animation", enter, ENTERS) + unknown(
        f"{path}.exit", "exit animation", leave, EXITS
    )


def sound_references(project: Project, path: str, scene: Scene) -> list[Problem]:
    problems: list[Problem] = []
    for field, played in (("ambience", scene.ambience), ("footsteps", scene.footsteps)):
        if played is not None:
            problems += unknown(f"{path}.{field}.asset", "asset", played.asset, project.assets)
    order = [line.id for line in scene.lines]
    for index, sound in enumerate(scene.sounds):
        at = f"{path}.sounds[{index}]"
        problems += unknown(f"{at}.asset", "asset", sound.asset, project.assets)
        problems += unknown(f"{at}.line", "line", sound.line, order)
    return problems


def scene_references(project: Project, path: str, scene: Scene) -> list[Problem]:
    if scene.background_video is None:
        problems = unknown(f"{path}.background", "asset", scene.background, project.assets)
    else:
        clip = scene.background_video.asset
        problems = unknown(f"{path}.background_video.asset", "asset", clip, project.assets)
    for index, line in enumerate(scene.lines):
        at = f"{path}.lines[{index}]"
        problems += unknown(f"{at}.speaker", "character", line.speaker, project.characters)
        problems += unknown(f"{at}.voice", "voice", line.voice, project.voices)
        mute = line.speaker in project.characters and project.characters[line.speaker].voice is None
        if mute and line.recording is None:
            problems.append(Problem(f"{at}.speaker", f"character {line.speaker!r} has no voice"))
    order = [line.id for line in scene.lines]
    for index, element in enumerate(scene.elements):
        at = f"{path}.elements[{index}]"
        if isinstance(element, CharacterElement):
            problems += unknown(
                f"{at}.character", "character", element.character, project.characters
            )
            for switch in element.poses:
                problems += unknown(f"{at}.poses.{switch}", "line", switch, order)
            for switch in element.turns:
                problems += unknown(f"{at}.turns.{switch}", "line", switch, order)
        if isinstance(element, ImageElement | VideoElement):
            problems += unknown(f"{at}.asset", "asset", element.asset, project.assets)
        problems += animations(at, element.enter, element.exit)
        problems += unknown(f"{at}.from_line", "line", element.from_line, order)
        problems += unknown(f"{at}.until_line", "line", element.until_line, order)
        first, last = element.from_line, element.until_line
        if first in order and last in order and order.index(first) > order.index(last):
            problems.append(Problem(f"{at}.until_line", f"{last!r} comes before {first!r}"))
    return problems + acting(path, scene) + sound_references(project, path, scene)


def references(project: Project) -> list[Problem]:
    problems: list[Problem] = []
    for name, character in project.characters.items():
        problems += unknown(f"characters.{name}.voice", "voice", character.voice, project.voices)
    if project.music is not None:
        problems += unknown("music.asset", "asset", project.music.asset, project.assets)
    problems += animations("captions", project.captions.enter, project.captions.exit)
    for index, scene in enumerate(project.scenes):
        problems += scene_references(project, f"scenes[{index}]", scene)
    return problems


def first_use(seen: dict[str, str], kind: str, name: str, path: str) -> list[Problem]:
    if name in seen:
        return [Problem(path, f"{kind} id {name!r} is already used at {seen[name]}")]
    seen[name] = path
    return []


def duplicates(project: Project) -> list[Problem]:
    problems: list[Problem] = []
    scenes: dict[str, str] = {}
    lines: dict[str, str] = {}
    for index, scene in enumerate(project.scenes):
        problems += first_use(scenes, "scene", scene.id, f"scenes[{index}].id")
        for number, line in enumerate(scene.lines):
            problems += first_use(lines, "line", line.id, f"scenes[{index}].lines[{number}].id")
    return problems


def asset_problem(root: Path, relative: str) -> str | None:
    if PurePosixPath(relative).is_absolute():
        return f"{relative!r} must be relative to the project file"
    try:
        target = (root / relative).resolve()
    except (OSError, RuntimeError):
        return f"{relative!r} cannot be resolved"
    if not target.is_relative_to(root):
        return f"{relative!r} leaves the project directory"
    if not target.is_file():
        return f"{relative!r} is not a file"
    return None


def assets(project: Project, directory: Path) -> list[Problem]:
    root = directory.resolve()
    return [
        Problem(f"assets.{name}", problem)
        for name, relative in project.assets.items()
        if (problem := asset_problem(root, relative)) is not None
    ]


def recorded(project: Project) -> list[tuple[str, str, Recording]]:
    """Returns where every recording stands in the project, the id of its line, and itself."""
    return [
        (f"scenes[{index}].lines[{number}].recording", line.id, line.recording)
        for index, scene in enumerate(project.scenes)
        for number, line in enumerate(scene.lines)
        if line.recording is not None
    ]


def recordings(project: Project, directory: Path) -> list[Problem]:
    root = directory.resolve()
    problems: list[Problem] = []
    for path, line, recording in recorded(project):
        if recording.by is None:
            message = f"line {line}: nobody is named who speaks in the recording"
            problems.append(Problem(f"{path}.by", message))
        problems += [
            Problem(problem.location, f"line {line}: {problem.message}")
            for problem in unknown(f"{path}.by", "person", recording.by, project.people)
        ]
        missing = asset_problem(root, recording.file)
        if missing is not None:
            problems.append(Problem(f"{path}.file", f"line {line}: {missing}"))
    return problems


def check(project: Project, directory: Path) -> list[Problem]:
    return (
        references(project)
        + duplicates(project)
        + assets(project, directory)
        + recordings(project, directory)
    )
