import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

from animonio.maintenance.website.pages import CONFIG, REPOSITORY, menu, stage
from tests.repository import ROOT

ON_GITHUB = ("agents", "architecture", "contributing")
LOADED = re.compile(
    r"<(?:script|img|iframe|source|video|audio)\b[^>]*\ssrc=\"?(?P<address>[^\"> ]+)"
)
LINKED = re.compile(r"<link\b[^>]*>")


def build(folder: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["zensical", "build", "--strict", "--config-file", str(folder / CONFIG)],
        capture_output=True,
        check=False,
        text=True,
    )


def built(page: str) -> str:
    """Returns where the website holds a page."""
    path = Path(page)
    if path.name == "README.md":
        return (path.parent / "index.html").as_posix()
    return (path.with_suffix("") / "index.html").as_posix()


class WebsiteTest(unittest.TestCase):
    folder: ClassVar[Path]
    site: ClassVar[Path]
    pages: ClassVar[dict[str, str]]

    @classmethod
    def setUpClass(cls) -> None:
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name) / "website"
        stage(ROOT, cls.folder)
        result = build(cls.folder)
        if result.returncode != 0:
            raise AssertionError(result.stdout + result.stderr)
        cls.site = cls.folder / "site" / "docs"
        cls.pages = {
            page: (cls.site / built(page)).read_text(encoding="utf-8") for page in menu(ROOT)
        }

    def test_the_menu_holds_every_page_that_is_not_for_contributors(self) -> None:
        docs = ROOT / "docs"
        expected = [
            path.relative_to(docs).as_posix()
            for path in docs.rglob("*.md")
            if path.relative_to(docs).parts[0] not in ON_GITHUB
        ]
        self.assertEqual(sorted(menu(ROOT)), sorted(expected))

    def test_a_link_that_leads_nowhere_stops_the_build(self) -> None:
        for target in ("guides/nowhere.md", "commands.md#nowhere"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as name:
                folder = Path(name) / "website"
                stage(ROOT, folder)
                with (folder / "docs" / "README.md").open("a", encoding="utf-8") as page:
                    page.write(f"\n[Nowhere]({target})\n")
                result = build(folder)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("does not exist", result.stdout + result.stderr)

    def test_every_page_leads_to_its_source_and_its_neighbours(self) -> None:
        names = list(self.pages)
        for page, html in self.pages.items():
            with self.subTest(page=page):
                self.assertIn(f'href="{REPOSITORY}/blob/main/docs/{page}"', html)
                self.assertEqual("md-footer__link--prev" in html, page != names[0])
                self.assertEqual("md-footer__link--next" in html, page != names[-1])

    def test_no_page_loads_anything_from_another_server(self) -> None:
        for page, html in self.pages.items():
            with self.subTest(page=page):
                files = [match["address"] for match in LOADED.finditer(html)]
                self.assertTrue(files)
                files += [tag for tag in LINKED.findall(html) if 'rel="canonical"' not in tag]
                self.assertEqual([file for file in files if "//" in file], [])
                self.assertNotIn('data-md-component="source"', html)

    def test_the_search_knows_commands_and_fields(self) -> None:
        index = json.loads((self.site / "search.json").read_text(encoding="utf-8"))
        text = json.dumps(index)
        for words in ("make render", "animonio validate", "footsteps", "burn_in"):
            with self.subTest(words=words):
                self.assertIn(words, text)
