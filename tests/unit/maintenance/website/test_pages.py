import contextlib
import io
import runpy
import tempfile
import unittest
from pathlib import Path

from animonio.maintenance.website.pages import address, converted, listed, menu, stage

GITHUB = "https://github.com/evangelostsak/animonio"
CONFIG = """\
[project]
nav = ["README.md", { "Guides" = [{ "Start" = ["guides/start/run.md"] }, "guides/walk.md"] }]
"""
PAGES = ["README.md", "guides/start/run.md", "guides/walk.md"]


class PagesTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "animonio"
        for name, text in {
            "website/zensical.toml": CONFIG,
            "website/theme/logo.html": "<svg/>\n",
            "website/docs/assets/colours.css": "body {}\n",
            "docs/README.md": (
                "# Docs\n\n[Walk](guides/walk.md) or [change](contributing/README.md)\n"
            ),
            "docs/guides/walk.md": "# Walk\n",
            "docs/guides/start/run.md": "# Run\n\n[Files](../../../examples/)\n",
            "docs/contributing/README.md": "# Contributing\n",
            "examples/README.md": "# Examples\n",
        }.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def written(self, output: Path) -> dict[str, str]:
        return {
            path.relative_to(output).as_posix(): path.read_text(encoding="utf-8")
            for path in output.rglob("*")
            if path.is_file()
        }

    def test_the_menu_names_the_pages_in_every_depth_in_order(self) -> None:
        self.assertEqual(menu(self.root), PAGES)
        self.assertEqual(listed([]), [])

    def test_a_link_between_two_pages_stays(self) -> None:
        for page, target in (
            ("README.md", "guides/walk.md"),
            ("guides/walk.md", "../README.md#docs-"),
            ("guides/walk.md", "start/run.md"),
            ("guides/start/run.md", "../walk.md#steps-"),
        ):
            with self.subTest(page=page, target=target):
                self.assertEqual(address(self.root, page, PAGES, target), target)

    def test_a_link_inside_a_page_and_to_another_website_stays(self) -> None:
        for target in ("#steps-", "https://example.com/walk.md#steps", "mailto:ada@example.com"):
            with self.subTest(target=target):
                self.assertEqual(address(self.root, "guides/walk.md", PAGES, target), target)

    def test_every_other_link_leads_to_github(self) -> None:
        for page, target, expected in (
            ("README.md", "contributing/README.md", "blob/main/docs/contributing/README.md"),
            ("README.md", "../examples/README.md#a-b", "blob/main/examples/README.md#a-b"),
            ("guides/start/run.md", "../../../examples/", "tree/main/examples"),
            ("guides/walk.md", "../../guides/walk.md", "blob/main/guides/walk.md"),
        ):
            with self.subTest(page=page, target=target):
                self.assertEqual(address(self.root, page, PAGES, target), f"{GITHUB}/{expected}")

    def test_code_keeps_its_text(self) -> None:
        link = "[a](../LICENSE)"
        fence = f"```text\n{link}\n```"
        inside = f"- item\n\n  ```text\n  {link}\n  ```"
        text = f"`{link}` and [`b`](../LICENSE)\n\n{fence}\n\n{inside}\n\n{link} {link}\n"
        (self.root / "docs" / "README.md").write_text(text, encoding="utf-8")
        there = f"{GITHUB}/blob/main/LICENSE"
        self.assertEqual(
            converted(self.root, "README.md", PAGES),
            (f"`{link}` and [`b`]({there})\n\n{fence}\n\n{inside}\n\n[a]({there}) [a]({there})\n"),
        )

    def test_only_the_pages_of_the_menu_and_the_files_of_the_website_are_staged(self) -> None:
        output = self.root / "out"
        self.assertEqual(stage(self.root, output), 3)
        self.assertEqual(
            self.written(output),
            {
                "zensical.toml": CONFIG,
                "theme/logo.html": "<svg/>\n",
                "docs/assets/colours.css": "body {}\n",
                "docs/README.md": (
                    "# Docs\n\n[Walk](guides/walk.md) or "
                    f"[change]({GITHUB}/blob/main/docs/contributing/README.md)\n"
                ),
                "docs/guides/walk.md": "# Walk\n",
                "docs/guides/start/run.md": f"# Run\n\n[Files]({GITHUB}/tree/main/examples)\n",
            },
        )

    def test_the_command_stages_the_folder_that_it_runs_in(self) -> None:
        printed = io.StringIO()
        with contextlib.chdir(self.root), contextlib.redirect_stdout(printed):
            runpy.run_module("animonio.maintenance.website", run_name="__main__")
        self.assertEqual(printed.getvalue(), "3 pages are ready in build/website\n")
        self.assertIn("docs/guides/walk.md", self.written(self.root / "build" / "website"))
