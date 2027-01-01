from __future__ import annotations

import posixpath
import re
import shutil
import sys
import tomllib
from pathlib import Path

from animonio import textfile

REPOSITORY = "https://github.com/evangelostsak/animonio"
WEBSITE = "website"
OUTPUT = "build/website"
CONFIG = "zensical.toml"
DOCS = "docs"
CODE_OR_LINK = re.compile(
    r"^ *```.*?^ *```|`[^`\n]+`|\]\((?P<target>[^)\s]+)\)", re.MULTILINE | re.DOTALL
)


def listed(nav: list[object]) -> list[str]:
    """Returns every page that the menu names, as a path below the folder of the documentation."""
    pages = []
    for entry in nav:
        if isinstance(entry, dict):
            for inside in entry.values():
                pages += listed(inside)
        else:
            pages.append(str(entry))
    return pages


def menu(root: Path) -> list[str]:
    """Returns every page of the website."""
    config = tomllib.loads(textfile.read(root / WEBSITE / CONFIG))
    return listed(config["project"]["nav"])


def address(root: Path, page: str, pages: list[str], target: str) -> str:
    """Args:
    root: the folder of the repository.
    page: the page that holds the link.
    pages: every page of the website.
    target: where the link leads on GitHub.

    Returns where it leads on the website: to the same place between two of its pages, and to
    GitHub for every other file of the repository.
    """
    file = target.partition("#")[0]
    if not file or ":" in file:
        return target
    path = posixpath.normpath(posixpath.join(DOCS, posixpath.dirname(page), file))
    if path in {f"{DOCS}/{name}" for name in pages}:
        return target
    view = "tree" if (root / path).is_dir() else "blob"
    return f"{REPOSITORY}/{view}/main/{path}{target.removeprefix(file)}"


def converted(root: Path, page: str, pages: list[str]) -> str:
    """Returns the text of a page with the links of the website."""

    def replaced(match: re.Match[str]) -> str:
        target = match["target"]
        return f"]({address(root, page, pages, target)})" if target else match[0]

    return CODE_OR_LINK.sub(replaced, textfile.read(root / DOCS / page))


def stage(root: Path, output: Path) -> int:
    """Args:
    root: the folder of the repository.
    output: a folder that does not exist yet, for everything that Zensical makes the website from.

    Returns the number of pages.
    """
    shutil.copytree(root / WEBSITE, output)
    pages = menu(root)
    for page in pages:
        target = output / DOCS / page
        target.parent.mkdir(parents=True, exist_ok=True)
        textfile.write(target, converted(root, page, pages))
    return len(pages)


def main() -> None:
    count = stage(Path.cwd(), Path(OUTPUT))
    sys.stdout.write(f"{count} pages are ready in {OUTPUT}\n")
