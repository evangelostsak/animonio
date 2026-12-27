from __future__ import annotations

import contextlib
import io
import runpy
import sys
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING
from unittest import mock

from animonio.maintenance.images import cli
from animonio.maintenance.images.pins import Image, Pin, Rule
from animonio.maintenance.images.propose import Proposal
from animonio.maintenance.images.pulls import Checkout, PullError
from animonio.maintenance.images.registry import RegistryError
from tests.unit.maintenance.images.samples import FIXED, HELD, image

if TYPE_CHECKING:
    from collections.abc import Sequence

DEBIAN = image("debian", "trixie-slim", "a")
NODE = image("node", "24.1.0", "a")
UV = image("uv", "0.13.5", "a")
NEWER = {
    DEBIAN: image("debian", "trixie-slim", "b"),
    NODE: image("node", "26.0.0", "b"),
    UV: image("uv", "0.14.0", "b"),
}


class DescribedTest(unittest.TestCase):
    def test_a_line_shows_the_pinned_and_the_proposed_version(self) -> None:
        cases: list[tuple[Image, Image, Rule | None, str]] = [
            (UV, NEWER[UV], None, "uv:0.13.5: 0.14.0\n"),
            (NODE, NEWER[NODE], None, "node:24.1.0: 26.0.0 (new major version)\n"),
            (NODE, NODE, FIXED, "node:24.1.0: nothing newer; stays as it is: newer ones crash\n"),
            (
                *(DEBIAN, NEWER[DEBIAN], None),
                "debian:trixie-slim: newer build sha256:bbbbbbbbbbbb\n",
            ),
            (
                *(NODE, image("node", "24.2.0", "b"), HELD),
                "node:24.1.0: 24.2.0; stays below 25: 24 has long-term support\n",
            ),
        ]
        for old, new, rule, line in cases:
            with self.subTest(line=line):
                self.assertEqual(cli.described(Proposal([], old, new, rule)), line)


class CliTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / "Dockerfile"
        self.before = f"FROM {UV}\nFROM {NODE}\nFROM {DEBIAN}\n"
        self.file.write_text(self.before, encoding="utf-8")
        self.newer = dict(NEWER)
        self.failing: set[Image] = set()

    def find(self, root: Path) -> list[Pin]:
        self.assertEqual(root, self.root)
        return [Pin(self.file, pinned, None) for pinned in (UV, NODE, DEBIAN)]

    def propose(self, pins: Sequence[Pin], now: datetime) -> Proposal:
        self.assertLess(abs(datetime.now(UTC) - now), timedelta(minutes=1))
        old = pins[0].image
        if old in self.failing:
            message = "ghcr.io answered HTTP 503"
            raise RegistryError(message)
        return Proposal([self.file], old, self.newer[old], None)

    def run_cli(self, *argv: str) -> tuple[object, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        code: object
        with (
            mock.patch.object(cli, "find", self.find),
            mock.patch.object(cli, "propose", self.propose),
            mock.patch.object(Path, "cwd", return_value=self.root),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            try:
                code = cli.main(argv)
            except SystemExit as exit_:
                code = exit_.code
        return code, stdout.getvalue(), stderr.getvalue()

    def test_every_newer_version_is_listed_and_written(self) -> None:
        self.newer[NODE] = NODE
        lines = (
            "debian:trixie-slim: newer build sha256:bbbbbbbbbbbb\n"
            "node:24.1.0: nothing newer\n"
            "uv:0.13.5: 0.14.0\n"
        )
        self.assertEqual(self.run_cli(), (0, lines, ""))
        self.assertEqual(
            self.file.read_text(encoding="utf-8"),
            f"FROM {NEWER[UV]}\nFROM {NODE}\nFROM {NEWER[DEBIAN]}\n",
        )

    def test_a_dry_run_lists_the_versions_and_writes_nothing(self) -> None:
        code, stdout, _ = self.run_cli("--dry-run")
        self.assertEqual((code, len(stdout.splitlines())), (0, 3))
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.before)

    def test_a_registry_that_fails_costs_only_its_image_and_fails_the_run(self) -> None:
        self.failing = {DEBIAN, NODE}
        errors = (
            "debian:trixie-slim: ghcr.io answered HTTP 503\n"
            "node:24.1.0: ghcr.io answered HTTP 503\n"
        )
        self.assertEqual(self.run_cli(), (1, "uv:0.13.5: 0.14.0\n", errors))
        self.assertEqual(
            self.file.read_text(encoding="utf-8"),
            f"FROM {NEWER[UV]}\nFROM {NODE}\nFROM {DEBIAN}\n",
        )

    def test_every_change_gets_a_pull_request_instead_of_being_written(self) -> None:
        self.newer[DEBIAN] = DEBIAN
        opened = ["https://github.com/a/b/pull/7", PullError("git push --force failed: no")]
        with (
            mock.patch.object(Checkout, "require_clean") as clean,
            mock.patch.object(Checkout, "open", side_effect=opened) as pulls,
        ):
            result = self.run_cli("--pull-requests")
        clean.assert_called_once_with()
        self.assertEqual(
            [call.args[0].old for call in pulls.call_args_list],
            [NODE, UV],
        )
        lines = (
            "debian:trixie-slim: nothing newer\n"
            "node:24.1.0: 26.0.0 (new major version)\n"
            "  https://github.com/a/b/pull/7\n"
            "uv:0.13.5: 0.14.0\n"
        )
        self.assertEqual(result, (1, lines, "uv:0.13.5: git push --force failed: no\n"))
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.before)

    def test_pull_requests_from_an_unclean_checkout_are_refused(self) -> None:
        with mock.patch.object(Checkout, "require_clean", side_effect=PullError("not clean")):
            self.assertEqual(self.run_cli("--pull-requests"), (1, "", "not clean\n"))

    def test_a_dry_run_with_pull_requests_and_short_options_are_refused(self) -> None:
        for argv in (("--dry-run", "--pull-requests"), ("--dry",)):
            with self.subTest(argv=argv):
                code, stdout, stderr = self.run_cli(*argv)
                self.assertEqual((code, stdout), (2, ""))
                self.assertIn("usage: python -m animonio.maintenance.images [-h]", stderr)

    def test_the_package_runs_as_a_module(self) -> None:
        with (
            mock.patch.object(sys, "argv", ["images"]),
            mock.patch.object(cli, "main", return_value=3),
            self.assertRaises(SystemExit) as caught,
        ):
            runpy.run_module("animonio.maintenance.images", run_name="__main__")
        self.assertEqual(caught.exception.code, 3)
