from __future__ import annotations

import zipfile
from typing import TYPE_CHECKING

from animonio.character.errors import file_problem
from animonio.generation.puppet.model import MAKE_AGAIN, PuppetError, read

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.errors import FileProblem

FOLDER = "puppet"
MODEL = "model.inp"
LIVE2D = "live2d.zip"
FILES = (MODEL, LIVE2D)
UNKNOWN = "is not a file of a puppet: only model.inp and live2d.zip"
NOT_A_PUPPET = "belongs only to a character of kind puppet"


def live2d_problems(path: Path) -> list[str]:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
    except (OSError, zipfile.BadZipFile):
        return ["is not a zip archive of a Live2D model"]
    if not any("/" not in name and name.endswith(".model3.json") for name in names):
        return ["holds no .model3.json at its top, so it is no Live2D model"]
    return []


def find(directory: Path, kind: str) -> tuple[dict[str, Path], list[FileProblem]]:
    root = directory / FOLDER
    files = sorted(path for path in root.rglob("*") if path.is_file())
    if kind != "puppet":
        return {}, [file_problem(path, NOT_A_PUPPET) for path in files]
    found = {
        path.relative_to(root).as_posix(): path
        for path in files
        if path.relative_to(root).as_posix() in FILES
    }
    problems = [file_problem(path, UNKNOWN) for path in files if path not in found.values()]
    if MODEL not in found:
        problems.insert(0, file_problem(root / MODEL, f"is missing; {MAKE_AGAIN}"))
    return found, problems


def problems(found: dict[str, Path]) -> list[FileProblem]:
    issues: list[FileProblem] = []
    if MODEL in found:
        try:
            read(found[MODEL])
        except PuppetError as error:
            issues.append(file_problem(found[MODEL], str(error)))
    if LIVE2D in found:
        issues += [file_problem(found[LIVE2D], issue) for issue in live2d_problems(found[LIVE2D])]
    return issues
