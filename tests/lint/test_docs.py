import re
import unittest
from functools import cache
from pathlib import Path

from tests.repository import ROOT, files_with_suffix, relative

LINK = re.compile(r"\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(?P<title>.+?)\s*$", re.MULTILINE)
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]+`")
EXTERNAL = ("http://", "https://", "mailto:")


def markdown_files() -> tuple[Path, ...]:
    return files_with_suffix(".md")


def prose(path: Path) -> str:
    return INLINE_CODE.sub("", FENCE.sub("", path.read_text(encoding="utf-8")))


def slug(title: str) -> str:
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


@cache
def anchors(path: Path) -> frozenset[str]:
    text = FENCE.sub("", path.read_text(encoding="utf-8"))
    return frozenset(slug(title) for title in HEADING.findall(text))


class DocsStructureTest(unittest.TestCase):
    def test_every_docs_directory_has_a_readme(self) -> None:
        directories = {path.parent for path in markdown_files() if ROOT / "docs" in path.parents}
        missing = sorted(
            relative(directory)
            for directory in directories
            if not (directory / "README.md").is_file()
        )
        self.assertEqual(missing, [])


class MarkdownTest(unittest.TestCase):
    def test_no_em_dash_in_markdown(self) -> None:
        offenders = [relative(path) for path in markdown_files() if "—" in prose(path)]
        self.assertEqual(offenders, [])

    def test_relative_links_point_to_existing_files(self) -> None:
        broken = []
        for path in markdown_files():
            for match in LINK.finditer(prose(path)):
                target = match.group("target")
                file_part = target.partition("#")[0]
                if target.startswith(EXTERNAL) or not file_part:
                    continue
                if not (path.parent / file_part).resolve().exists():
                    broken.append(f"{relative(path)}: {target}")
        self.assertEqual(broken, [])

    def test_anchors_point_to_existing_headings(self) -> None:
        broken = []
        for path in markdown_files():
            for match in LINK.finditer(prose(path)):
                target = match.group("target")
                file_part, _, anchor = target.partition("#")
                if target.startswith(EXTERNAL) or not anchor:
                    continue
                destination = (path.parent / file_part).resolve() if file_part else path
                if destination.suffix == ".md" and anchor not in anchors(destination):
                    broken.append(f"{relative(path)}: {target}")
        self.assertEqual(broken, [])

    def test_full_urls_are_never_link_text(self) -> None:
        offenders = [
            f"{relative(path)}: {match.group('text')}"
            for path in markdown_files()
            for match in LINK.finditer(prose(path))
            if match.group("text").startswith(EXTERNAL)
        ]
        self.assertEqual(offenders, [])
