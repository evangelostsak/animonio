from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from animonio import textfile
from animonio.stages.captions.align import Word
from animonio.stages.captions.build import WORDS
from animonio.stages.lipsync.sync import CUES

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from animonio.stages.compose.acting.lively.files import Library


class ComposeError(Exception):
    pass


@dataclass(frozen=True)
class Stores:
    """Args:
    characters: the directory that holds the frozen character versions.
    environments: the directory that holds the frozen environment versions.
    library: the actions, small movements, and situations that have a name.
    """

    characters: Path
    environments: Path
    library: Library


class Read(BaseModel):
    model_config = ConfigDict(frozen=True)


class MouthCue(Read):
    start: float
    shape: Literal["A", "B", "C", "D", "E", "F", "G", "H", "X"]


class MouthCues(Read):
    cues: list[MouthCue]


class TimedWord(Read):
    text: str
    start: float
    end: float


class TimedLine(Read):
    words: list[TimedWord]


TIMED_LINES = TypeAdapter(dict[str, TimedLine])


def shapes(work: Path, line: str) -> tuple[tuple[float, str], ...]:
    path = work / CUES / f"{line}.json"
    if not path.is_file():
        message = f"line {line}: no mouth cues at {path}; run animonio lipsync first"
        raise ComposeError(message)
    try:
        document = MouthCues.model_validate_json(textfile.read(path))
    except ValidationError:
        message = f"line {line}: {path} holds no mouth cues; run animonio lipsync again"
        raise ComposeError(message) from None
    return tuple((cue.start, cue.shape) for cue in document.cues)


def words(work: Path, lines: Sequence[str]) -> dict[str, list[Word]]:
    path = work / WORDS
    try:
        document = TIMED_LINES.validate_json(textfile.read(path)) if path.is_file() else {}
    except ValidationError:
        message = f"{path} holds no word timings; run animonio captions again"
        raise ComposeError(message) from None
    missing = [line for line in lines if line not in document]
    if missing:
        message = f"no word timings in {path} for {', '.join(missing)}; run animonio captions first"
        raise ComposeError(message)
    return {
        line: [Word(word.text, word.start, word.end) for word in document[line].words]
        for line in lines
    }
