from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import ValidationError

from animonio.character import images
from animonio.character.errors import CharacterError, file_problem, located
from animonio.spec.load import parse
from animonio.spec.problems import SpecError, from_validation_error
from animonio.spec.recipe import Style

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from animonio.character.errors import FileProblem

STYLE = "style.yml"
SVG = ".svg"
SKIN = "#ff00ff"
HAIR = "#00ffff"
OUTFIT = "#ffff00"
ACCESSORY_LAYERS = ("body", "head", "eyes")
PROLOG = re.compile(r"\A\s*(?:<\?xml[^>]*\?>\s*)?(?:<!DOCTYPE[^>]*>\s*)?")


@dataclass(frozen=True)
class Library:
    directory: Path
    style: Style

    def files(self, folder: str) -> list[str]:
        found = (self.directory / folder).glob(f"*{SVG}")
        return sorted(path.stem for path in found if path.is_file())

    def folders(self, folder: str) -> list[str]:
        root = self.directory / folder
        found = root.iterdir() if root.is_dir() else ()
        return sorted(path.name for path in found if path.is_dir())

    def accessories(self) -> dict[str, str]:
        return {
            name: layer for layer in ACCESSORY_LAYERS for name in self.files(f"accessories/{layer}")
        }


def styles(parts: Path) -> list[str]:
    found = parts.iterdir() if parts.is_dir() else ()
    return sorted(path.name for path in found if (path / STYLE).is_file())


def library(parts: Path, name: str) -> Library:
    directory = parts / name
    path = directory / STYLE
    try:
        style = Style.model_validate(parse(path))
    except SpecError as error:
        raise CharacterError(located(path, error.problems)) from None
    except ValidationError as error:
        raise CharacterError(located(path, from_validation_error(error))) from None
    return Library(directory, style)


def read_part(path: Path, library: Library, colours: Mapping[str, str]) -> str | FileProblem:
    """Args:
    path: the SVG part to read.
    library: the style the part belongs to, whose canvas every part shares.
    colours: the colour that replaces each placeholder colour of the part.

    Returns the part's SVG element with its placeholder colours replaced, or its problem.
    """
    if not path.is_file():
        return file_problem(path, "is missing")
    data = path.read_bytes()
    try:
        image = images.read_svg(data)
        text = data.decode()
    except images.ImageError as error:
        return file_problem(path, str(error))
    except UnicodeDecodeError:
        return file_problem(path, "is not UTF-8 text")
    canvas = library.style.canvas
    if (image.width, image.height) != (canvas.width, canvas.height):
        return file_problem(
            path,
            f"is {image.width}x{image.height} pixels, but the canvas of the style is "
            f"{canvas.width}x{canvas.height}",
        )
    element = PROLOG.sub("", text).rstrip()
    for placeholder, colour in colours.items():
        element = element.replace(placeholder, colour)
    return element
