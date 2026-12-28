from __future__ import annotations

from typing import TYPE_CHECKING

from animonio.character.errors import CharacterError, located
from animonio.character.figure.definition import KIND
from animonio.character.figure.files import load_figure
from animonio.character.load import DEFINITION, folder, load
from animonio.spec.load import parse
from animonio.spec.problems import SpecError

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.character.figure.files import Figure
    from animonio.character.load import Character


def is_figure(directory: Path) -> bool:
    path = directory / DEFINITION
    try:
        document = parse(path)
    except SpecError as error:
        raise CharacterError(located(path, error.problems)) from None
    return isinstance(document, dict) and document.get("kind") == KIND


def load_any(store: Path, character_id: str) -> Character | Figure:
    directory = folder(store, character_id)
    if is_figure(directory):
        return load_figure(directory, character_id)
    return load(store, character_id)
