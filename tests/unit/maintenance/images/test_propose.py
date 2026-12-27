from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from animonio.maintenance.images import propose
from animonio.maintenance.images.pins import Pin, Rule
from animonio.maintenance.images.propose import Proposal
from animonio.maintenance.images.registry import Build
from tests.unit.maintenance.images.samples import CANDIDATE, FIXED, HELD, NOW, digest, image

NODE = image("node", "24.1.0", "a")
DEBIAN = image("debian", "trixie-slim", "a")
WEEK = timedelta(days=7)


def pin(path: str, pinned: str, rule: Rule | None) -> Pin:
    name, _, tag = pinned.partition(":")
    return Pin(Path(path), image(name, tag, "a"), rule)


class ProposalTest(unittest.TestCase):
    def test_only_another_first_number_is_a_new_major_version(self) -> None:
        self.assertTrue(Proposal([], NODE, image("node", "26.0.0", "b"), None).major)
        minor = image("node", "24.2.0", "b")
        for old, new in ((NODE, minor), (NODE, DEBIAN), (DEBIAN, NODE), (DEBIAN, DEBIAN)):
            with self.subTest(old=old, new=new):
                self.assertFalse(Proposal([], old, new, None).major)

    def test_a_new_digest_alone_is_a_change(self) -> None:
        self.assertTrue(Proposal([], NODE, image("node", "24.1.0", "b"), None).changes)
        self.assertFalse(Proposal([], NODE, NODE, None).changes)

    def test_writing_changes_every_file_that_pins_the_image(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder) / name for name in ("a", "b")]
            for path in paths:
                path.write_text(f"FROM {NODE}\n", encoding="utf-8")
            new = image("node", "24.2.0", "b")
            Proposal(paths, NODE, new, None).write()
            self.assertEqual(
                [path.read_text(encoding="utf-8") for path in paths], [f"FROM {new}\n"] * 2
            )


class GroupsTest(unittest.TestCase):
    def test_the_pins_of_one_name_and_tag_belong_together(self) -> None:
        first, second = pin("a", "uv:1", None), pin("b", "node:2", None)
        third, fourth = pin("c", "uv:1", HELD), pin("d", "node:1", None)
        self.assertEqual(
            propose.groups([first, second, third, fourth]), [[fourth], [second], [first, third]]
        )


class ProposeTest(unittest.TestCase):
    def serve(self, builds: dict[str, tuple[str, datetime]]) -> None:
        def tags(name: str) -> list[str]:
            self.assertIn(name, {"node", "debian"})
            return list(builds)

        def build(name: str, tag: str) -> Build:
            self.assertIn(name, {"node", "debian"})
            digit, published = builds[tag]
            return Build(digest(digit), published)

        for function in (tags, build):
            patch = mock.patch.object(propose, function.__name__, function)
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_newest_version_that_is_a_week_old_is_proposed_for_every_file(self) -> None:
        self.serve(
            {
                "24.1.0": ("a", NOW - 9 * WEEK),
                "24.2.0": ("b", NOW - 2 * WEEK),
                "24.3.0": ("c", NOW - WEEK),
                "24.4.0": ("d", NOW - WEEK + timedelta(seconds=1)),
            }
        )
        pins = [pin("b", "node:24.1.0", None), pin("a", "node:24.1.0", None)] * 2
        self.assertEqual(
            propose.propose(pins, NOW),
            Proposal([Path("a"), Path("b")], NODE, image("node", "24.3.0", "c"), None),
        )

    def test_the_rule_next_to_any_of_the_pins_holds_for_all(self) -> None:
        self.serve({"24.2.0": ("b", NOW - WEEK), "26.0.0": ("c", NOW - WEEK)})
        pins = [pin("a", "node:24.1.0", None), pin("b", "node:24.1.0", HELD)]
        found = propose.propose(pins, NOW)
        self.assertEqual((found.new, found.rule), (image("node", "24.2.0", "b"), HELD))

    def test_a_tag_without_a_version_gets_only_its_new_digest(self) -> None:
        self.serve({"trixie-slim": ("b", NOW - WEEK), "14.0": ("c", NOW - WEEK)})
        found = propose.propose([pin("a", "debian:trixie-slim", None)], NOW)
        self.assertEqual(found.new, image("debian", "trixie-slim", "b"))

    def test_an_image_whose_builds_are_all_too_young_stays(self) -> None:
        self.serve({"24.1.0": ("b", NOW), "24.2.0": ("c", NOW)})
        self.assertEqual(propose.propose([pin("a", "node:24.1.0", None)], NOW).new, NODE)

    def test_a_pin_that_stays_as_it_is_does_not_even_ask_the_registry(self) -> None:
        with mock.patch.object(propose, "tags", side_effect=AssertionError):
            found = propose.propose([pin("a", "node:24.1.0", FIXED)], NOW)
        self.assertEqual(found, Proposal([Path("a")], NODE, NODE, FIXED))

    def test_a_prerelease_is_proposed_only_where_the_rule_allows_it(self) -> None:
        self.serve({"24.1.0": ("a", NOW - WEEK), "24.2.0-rc.1": ("b", NOW - WEEK)})
        cases = {None: NODE, CANDIDATE: image("node", "24.2.0-rc.1", "b")}
        for rule, new in cases.items():
            with self.subTest(rule=rule):
                self.assertEqual(propose.propose([pin("a", "node:24.1.0", rule)], NOW).new, new)
