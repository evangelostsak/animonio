from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from animonio.stages.speech.client import Heard


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Aligned:
    words: tuple[Word, ...]
    word_error_rate: float


def normal(word: str) -> str:
    return "".join(character for character in word.casefold() if character.isalnum())


def script_words(text: str) -> list[str]:
    words: list[str] = []
    for token in text.split():
        if words and not (normal(token) and normal(words[-1])):
            words[-1] += f" {token}"
        else:
            words.append(token)
    return words


def spread(words: Sequence[str], start: float, end: float) -> list[Word]:
    step = (end - start) / len(words)
    return [
        Word(text, start + index * step, start + (index + 1) * step)
        for index, text in enumerate(words)
    ]


def clamp(word: Word, duration: float) -> Word:
    start = min(max(word.start, 0.0), duration)
    return Word(word.text, start, min(max(word.end, start), duration))


def align(text: str, heard: Sequence[Heard], duration: float) -> Aligned:
    script = script_words(text)
    recognised = [word for word in heard if normal(word.word)]
    matcher = difflib.SequenceMatcher(None, autojunk=False)  # pragma: no mutate
    matcher.set_seqs([normal(word) for word in script], [normal(word.word) for word in recognised])
    words: list[Word] = []
    errors = 0
    for kind, first, last, heard_first, heard_last in matcher.get_opcodes():
        block, spoken = script[first:last], recognised[heard_first:heard_last]
        if kind != "equal":
            errors += max(len(block), len(spoken))
        if not block:
            continue
        if len(block) == len(spoken):
            words += [Word(block[index], said.start, said.end) for index, said in enumerate(spoken)]
        elif spoken:
            words += spread(block, spoken[0].start, spoken[-1].end)
        else:
            start = words[-1].end if words else 0.0
            later = recognised[heard_first:]
            words += spread(block, start, max(later[0].start if later else duration, start))
    return Aligned(tuple(clamp(word, duration) for word in words), errors / len(script))
