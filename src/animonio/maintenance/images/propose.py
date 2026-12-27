from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from animonio.maintenance.images.pins import Image, Rule, replace
from animonio.maintenance.images.registry import build, tags
from animonio.maintenance.images.versions import newer, version

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime
    from pathlib import Path

    from animonio.maintenance.images.pins import Pin

AGE = timedelta(days=7)
FIXED = "stays as it is"


@dataclass(frozen=True)
class Proposal:
    """Args:
    paths: the files that pin the image.
    old, new: what they pin now and what they should pin; the same when there is nothing newer.
    rule: what the comment next to one of the pins asks for, if there is one.
    """

    paths: Sequence[Path]
    old: Image
    new: Image
    rule: Rule | None

    @property
    def changes(self) -> bool:
        return self.new != self.old

    @property
    def major(self) -> bool:
        """Whether the first number of the version changes."""
        old, new = version(self.old.tag), version(self.new.tag)
        return old is not None and new is not None and old.numbers[0] != new.numbers[0]

    def write(self) -> None:
        replace(self.paths, self.old, self.new)


def groups(pins: Sequence[Pin]) -> list[list[Pin]]:
    """Returns the pins of the same name and tag together, in the order of the names."""
    found: dict[tuple[str, str], list[Pin]] = {}
    for pin in pins:
        found.setdefault((pin.image.name, pin.image.tag), []).append(pin)
    return [found[key] for key in sorted(found)]


def newest(image: Image, rule: Rule | None, now: datetime) -> Image:
    """Returns the newest version of an image that has been out for long enough, or the image."""
    if rule is not None and rule.says == FIXED:
        return image
    for tag in newer(image.tag, tags(image.name), rule):
        found = build(image.name, tag)
        if now - found.published >= AGE:
            return Image(image.name, tag, found.digest)
    return image


def propose(pins: Sequence[Pin], now: datetime) -> Proposal:
    """Args:
    pins: every pin of one image.
    now: the time to count the age of a version from.
    """
    image = pins[0].image
    rule = next((pin.rule for pin in pins if pin.rule is not None), None)
    paths = sorted({pin.path for pin in pins})
    return Proposal(paths, image, newest(image, rule, now), rule)
