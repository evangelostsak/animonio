from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio import textfile

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

SOURCES = ("Makefile", "*Dockerfile", "*.yml", "*.j2", "*.py", "*.sh")
PIN = re.compile(
    r"(?P<name>[a-z0-9][a-z0-9._/-]*):(?P<tag>\w[\w.-]*)@(?P<digest>sha256:[0-9a-f]{64})"
)
RULE = re.compile(
    r"# Exception: image (?P<rule>stays below (?P<below>\d+(?:\.\d+)*)|stays as it is"
    r"|may be a prerelease), because (?P<reason>.+)\.\n"
    r"(?:.*(?:>-|\()\n)?.*\Z"
)


@dataclass(frozen=True)
class Image:
    """Args:
    name: the repository, with its registry unless that is Docker Hub.
    tag, digest: the version and what it holds.
    """

    name: str
    tag: str
    digest: str

    def __str__(self) -> str:
        return f"{self.name}:{self.tag}@{self.digest}"


@dataclass(frozen=True)
class Rule:
    """Args:
    says: what the comment next to a pin asks for.
    below: the first version that the image must not reach; None for no limit.
    reason: why.
    """

    says: str
    below: tuple[int, ...] | None
    reason: str


@dataclass(frozen=True)
class Pin:
    """Args:
    path: the file that pins the image.
    image: the pinned image.
    rule: what the comment next to the pin asks for, if there is one.
    """

    path: Path
    image: Image
    rule: Rule | None


def numbers(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def rule_before(text: str) -> Rule | None:
    """Returns the rule in the comment above the pin that the text ends before."""
    match = RULE.search(text)
    if match is None:
        return None
    below = match["below"]
    return Rule(match["rule"], numbers(below) if below else None, match["reason"])


def pins(path: Path, text: str) -> list[Pin]:
    return [
        Pin(
            path,
            Image(match["name"], match["tag"], match["digest"]),
            rule_before(text[: match.start()]),
        )
        for match in PIN.finditer(text)
    ]


def sources(root: Path) -> list[Path]:
    """Returns every file of the repository that may pin an image."""
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *SOURCES],
        cwd=root,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    return [root / name for name in listing.split("\0") if (root / name).is_file()]


def find(root: Path) -> list[Pin]:
    return [pin for path in sources(root) for pin in pins(path, textfile.read(path))]


def replace(paths: Iterable[Path], old: Image, new: Image) -> None:
    """Writes the new image wherever one of the files pins the name and tag of the old one."""
    for path in paths:
        text = PIN.sub(
            lambda match: (
                str(new) if (match["name"], match["tag"]) == (old.name, old.tag) else match[0]
            ),
            textfile.read(path),
        )
        textfile.write(path, text)
