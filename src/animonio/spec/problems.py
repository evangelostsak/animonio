from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.spec.character import FILE_PATTERN, ID_PATH_PATTERN, SHA256_PATTERN
from animonio.spec.engines import URL_PATTERN
from animonio.spec.models import (
    CHARACTER_ID_PATTERN,
    CHARACTER_REF_PATTERN,
    ENVIRONMENT_REF_PATTERN,
    ID_PATTERN,
    LANGUAGE_PATTERN,
    NAME_PATTERN,
    NAMED,
    PLACED,
    TEXT_PATTERN,
)
from animonio.spec.recipe import COLOUR_PATTERN
from animonio.spec.workflow import NODE_PATTERN

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from pydantic import ValidationError
    from pydantic_core import ErrorDetails

KEY = "[key]"
UNSEEN = frozenset({KEY, NAMED, PLACED})
TAGGED_LISTS = frozenset({"elements"})
MESSAGES = {
    "missing": "is required",
    "extra_forbidden": "is not a known field",
    "model_type": "must be a mapping",
    "dict_type": "must be a mapping",
    "list_type": "must be a list",
}
PATTERN_MESSAGES = {
    ID_PATTERN: "must be lowercase letters and digits joined by single hyphens, such as intro-2",
    CHARACTER_ID_PATTERN: "must be a character id, such as max or companions/rex",
    CHARACTER_REF_PATTERN: (
        "must name a frozen character version as <id>@v<N>, such as max@v2 or companions/rex@v1"
    ),
    ENVIRONMENT_REF_PATTERN: (
        "must name a frozen environment version as <id>@v<N>, such as forest@v2"
    ),
    NAME_PATTERN: "must be one word without spaces",
    TEXT_PATTERN: "must not be blank",
    LANGUAGE_PATTERN: "must be a two-letter ISO 639-1 language code, such as en",
    SHA256_PATTERN: "must be a SHA-256 digest of 64 lowercase hex digits",
    COLOUR_PATTERN: "must be a colour as # and six lowercase hex digits, such as #2e8b57",
    FILE_PATTERN: "must be a relative path of lowercase names, such as layers/mouth/a.svg",
    ID_PATH_PATTERN: "must be an id, alone or under a folder id, such as mouth/a",
    URL_PATTERN: "must be a plain http URL without a query, such as http://speech:8000",
    NODE_PATTERN: "must be a node id of the graph, such as 6 or 75:12",
}


@dataclass(frozen=True)
class Problem:
    location: str
    message: str

    def __str__(self) -> str:
        return f"{self.location}: {self.message}" if self.location else self.message


def unknown(path: str, kind: str, name: str | None, known: Collection[str]) -> list[Problem]:
    if name is None or name in known:
        return []
    listed = ", ".join(sorted(known)) if known else "(none declared)"
    return [Problem(path, f"unknown {kind} {name!r}, expected one of: {listed}")]


class SpecError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("\n".join(str(problem) for problem in problems))
        self.problems = problems


def is_union_tag(loc: Sequence[str | int], index: int) -> bool:
    return (
        index > 1
        and index < len(loc) - 1
        and isinstance(loc[index - 1], int)
        and loc[index - 2] in TAGGED_LISTS
    )


def location(loc: Sequence[str | int]) -> str:
    path = ""
    for index, segment in enumerate(loc):
        if isinstance(segment, int):
            path += f"[{segment}]"
        elif segment not in UNSEEN and not is_union_tag(loc, index):
            path += f".{segment}" if path else segment
    return path


def describe(error: ErrorDetails) -> Problem:
    path = location(error["loc"])
    kind = error["type"]
    if kind == "union_tag_invalid":
        return Problem(f"{path}.type", f"must be one of {error['ctx']['expected_tags']}")
    if kind == "union_tag_not_found":
        return Problem(f"{path}.type", "is required")
    if kind == "string_pattern_mismatch":
        message = PATTERN_MESSAGES[error["ctx"]["pattern"]]
    else:
        message = MESSAGES.get(kind, error["msg"])
    if error["loc"][-1:] == (KEY,):
        message = f"key {message}"
    return Problem(path, message)


def from_validation_error(error: ValidationError) -> list[Problem]:
    return [describe(details) for details in error.errors()]
