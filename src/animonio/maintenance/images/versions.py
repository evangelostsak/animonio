from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.maintenance.images.pins import numbers

if TYPE_CHECKING:
    from collections.abc import Iterable

    from animonio.maintenance.images.pins import Rule

PRERELEASE = "may be a prerelease"
TAG = re.compile(
    r"(?P<prefix>v?)(?P<release>(?P<numbers>\d+(?:\.\d+)*)"
    r"(?:-?(?P<stage>alpha|beta|rc)[.-]?(?P<round>\d*))?)(?P<variant>(?:-.+)?)"
)


@dataclass(frozen=True)
class Version:
    """Args:
    tag: the tag that names the version.
    release: the version without what stands around it in the tag, such as 24.22.2.
    numbers: its numbers.
    stage, round: alpha, beta, or rc and its number; an empty stage for a stable version.
    family: what a tag must share to be another version of the same variant.
    """

    tag: str
    release: str
    numbers: tuple[int, ...]
    stage: str
    round: int
    family: tuple[str, int, str]

    @property
    def rank(self) -> tuple[tuple[int, ...], bool, str, int]:
        return self.numbers, not self.stage, self.stage, self.round


def version(tag: str) -> Version | None:
    """Returns the version that a tag names; None for a tag such as trixie-slim."""
    match = TAG.fullmatch(tag)
    if match is None:
        return None
    found = numbers(match["numbers"])
    family = (match["prefix"], len(found), match["variant"])
    stage, number = match["stage"] or "", int(match["round"] or 0)
    return Version(tag, match["release"], found, stage, number, family)


def newer(tag: str, tags: Iterable[str], rule: Rule | None) -> list[str]:
    """Args:
    tag: the pinned tag.
    tags: every tag of the image.
    rule: what the comment next to the pin asks for.

    Returns the tags that may take its place, the newest first and the tag itself last.
    """
    pinned = version(tag)
    if pinned is None:
        return [tag]
    prereleases = rule is not None and rule.says == PRERELEASE
    below = rule.below if rule is not None else None
    found = [
        one
        for one in map(version, tags)
        if one is not None
        and one.family == pinned.family
        and one.rank > pinned.rank
        and (prereleases or not one.stage)
        and (below is None or one.numbers < below)
    ]
    return [one.tag for one in sorted(found, key=lambda one: one.rank, reverse=True)] + [tag]
