from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.stages.captions.align import Word

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.spec.models import Captions

MILLISECONDS_PER_SECOND = 1000
MILLISECONDS_PER_MINUTE = 60_000
MILLISECONDS_PER_HOUR = 3_600_000


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    rows: tuple[str, ...]


def pieces(word: Word, width: int) -> list[Word]:
    return [
        Word(word.text[index : index + width], word.start, word.end)
        for index in range(0, len(word.text), width)
    ]


def joined(row: Sequence[Word]) -> str:
    return " ".join(word.text for word in row)


def rows(words: Sequence[Word], width: int) -> list[list[Word]]:
    filled: list[list[Word]] = []
    for piece in (piece for word in words for piece in pieces(word, width)):
        if filled and len(joined(filled[-1])) + 1 + len(piece.text) <= width:
            filled[-1].append(piece)
        else:
            filled.append([piece])
    return filled


def cues(words: Sequence[Word], start: int, end: int, captions: Captions) -> list[Cue]:
    filled = rows(words, captions.max_chars_per_line)
    height = captions.max_lines_per_cue
    groups = [filled[index : index + height] for index in range(0, len(filled), height)]
    starts = list(
        itertools.accumulate(
            (
                min(max(start + round(group[0][0].start * MILLISECONDS_PER_SECOND), start), end)
                for group in groups
            ),
            max,
        )
    )
    ends = [*starts[1:], end]
    return [
        Cue(starts[index], ends[index], tuple(joined(row).strip() for row in group))
        for index, group in enumerate(groups)
    ]


def escape(row: str) -> str:
    return row.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def timestamp(milliseconds: int, separator: str) -> str:
    hours, rest = divmod(milliseconds, MILLISECONDS_PER_HOUR)
    minutes, rest = divmod(rest, MILLISECONDS_PER_MINUTE)
    seconds, millis = divmod(rest, MILLISECONDS_PER_SECOND)
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{millis:03}"


def srt(every: Sequence[Cue]) -> str:
    return "\n".join(
        f"{number}\n{timestamp(cue.start, ',')} --> {timestamp(cue.end, ',')}\n"
        + "".join(f"{row}\n" for row in cue.rows)
        for number, cue in enumerate(every, start=1)
    )


def vtt(every: Sequence[Cue]) -> str:
    blocks = (
        f"{timestamp(cue.start, '.')} --> {timestamp(cue.end, '.')}\n"
        + "".join(f"{escape(row)}\n" for row in cue.rows)
        for cue in every
    )
    return "\n".join(["WEBVTT\n", *blocks])
