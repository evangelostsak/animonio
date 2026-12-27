import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animonio.maintenance.images import pins
from animonio.maintenance.images.pins import Pin, Rule
from tests.unit.maintenance.images.samples import digest, image

FILE = Path("Dockerfile")
NODE = image("node", "24.1.0-slim", "a")
UV = image("ghcr.io/astral-sh/uv", "0.13.5", "b")
HOLD = "# Exception: image stays below 25.1, because 24 has long-term support.\n"


class PinsTest(unittest.TestCase):
    def test_an_image_is_written_as_docker_reads_it(self) -> None:
        self.assertEqual(str(NODE), f"node:24.1.0-slim@{digest('a')}")

    def test_every_pin_of_a_file_is_found_in_order(self) -> None:
        text = f'FROM {NODE} AS node\nFROM node AS app\nIMAGE = "{UV}"\n'
        self.assertEqual(pins.pins(FILE, text), [Pin(FILE, NODE, None), Pin(FILE, UV, None)])

    def test_an_image_without_a_whole_digest_is_no_pin(self) -> None:
        for text in ("FROM node:24.1.0-slim", "FROM node:24@sha256:abc", f"node@{digest('a')}"):
            with self.subTest(text=text):
                self.assertEqual(pins.pins(FILE, text), [])


class RuleTest(unittest.TestCase):
    def rule(self, text: str) -> Rule | None:
        return pins.pins(FILE, text)[0].rule

    def test_every_rule_is_read_from_the_comment_above_the_pin(self) -> None:
        cases = {
            "stays below 25": (25,),
            "stays below 24.10": (24, 10),
            "stays as it is": None,
            "may be a prerelease": None,
        }
        for says, below in cases.items():
            with self.subTest(says=says):
                text = f"FROM a\n# Exception: image {says}, because v1. is odd.\nFROM {NODE}\n"
                self.assertEqual(self.rule(text), Rule(says, below, "v1. is odd"))

    def test_the_line_that_opens_the_value_may_stand_between(self) -> None:
        for opener in ("image: >-", 'NODE = {"node": ('):
            with self.subTest(opener=opener):
                rule = self.rule(f"  {HOLD}{opener}\n    {NODE}\n")
                self.assertEqual(
                    rule, Rule("stays below 25.1", (25, 1), "24 has long-term support")
                )

    def test_a_comment_further_up_belongs_to_another_pin(self) -> None:
        for between in ("\n", "WORKDIR /\n", "image: >-\nimage: >-\n"):
            with self.subTest(between=between):
                self.assertIsNone(self.rule(f"{HOLD}{between}FROM {NODE}\n"))

    def test_a_rule_holds_only_the_pin_below_it(self) -> None:
        found = pins.pins(FILE, f"{HOLD}FROM {NODE}\nFROM {UV}\n")
        self.assertEqual(
            [pin.rule is not None for pin in found],
            [True, False],
        )


class FilesTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_every_pin_of_the_files_that_git_does_not_ignore_is_found(self) -> None:
        dockerfile = self.write("Dockerfile", f"FROM {NODE}\n")
        makefile = self.write("Makefile", f"{HOLD}IMAGE := {UV}\n")
        listing = subprocess.CompletedProcess([], 0, "Dockerfile\0gone.yml\0Makefile\0", "")
        with mock.patch.object(subprocess, "run", return_value=listing) as run:
            found = pins.find(self.root)
        run.assert_called_once_with(
            [
                *("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"),
                *("--", "Makefile", "*Dockerfile", "*.yml", "*.j2", "*.py", "*.sh"),
            ],
            cwd=self.root,
            capture_output=True,
            check=True,
            text=True,
        )
        rule = Rule("stays below 25.1", (25, 1), "24 has long-term support")
        self.assertEqual(found, [Pin(dockerfile, NODE, None), Pin(makefile, UV, rule)])

    def test_a_new_image_replaces_the_old_one_in_every_file_whatever_its_digest(self) -> None:
        other = image("node", "24.1.0", "c")
        namesake = image("example/node", "24.1.0-slim", "c")
        first = self.write("a.yml", f"{HOLD}a: {NODE}\nb: {other}\nc: {namesake}\n")
        second = self.write("b.py", f'A = "{image("node", "24.1.0-slim", "d")}"\n')
        new = image("node", "24.2.0-slim", "e")
        pins.replace([first, second], NODE, new)
        self.assertEqual(
            first.read_text(encoding="utf-8"), f"{HOLD}a: {new}\nb: {other}\nc: {namesake}\n"
        )
        self.assertEqual(second.read_text(encoding="utf-8"), f'A = "{new}"\n')
