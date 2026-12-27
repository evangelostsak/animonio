import unittest

from hypothesis import given
from hypothesis import strategies as st

from animonio.maintenance.images.pins import Rule
from animonio.maintenance.images.versions import Version, newer, version
from tests.unit.maintenance.images.samples import CANDIDATE, HELD

NUMBERS = st.tuples(*(st.integers(0, 30) for _ in range(3)))


class VersionTest(unittest.TestCase):
    def test_a_tag_is_split_into_version_and_variant(self) -> None:
        cases = {
            "24.22.2-trixie-slim": ("24.22.2", (24, 22, 2), "", 0, ("", 3, "-trixie-slim")),
            "v1.2": ("1.2", (1, 2), "", 0, ("v", 2, "")),
            "0.9.0-rc.3-cpu": ("0.9.0-rc.3", (0, 9, 0), "rc", 3, ("", 3, "-cpu")),
            "0.4.1-rc0": ("0.4.1-rc0", (0, 4, 1), "rc", 0, ("", 3, "")),
            "3.0beta": ("3.0beta", (3, 0), "beta", 0, ("", 2, "")),
        }
        for tag, expected in cases.items():
            with self.subTest(tag=tag):
                self.assertEqual(version(tag), Version(tag, *expected))

    def test_a_tag_without_a_version_names_none(self) -> None:
        for tag in ("trixie-slim", "latest", "24.x", "1.2.3_4"):
            with self.subTest(tag=tag):
                self.assertIsNone(version(tag))

    @given(NUMBERS, NUMBERS)
    def test_versions_rank_by_their_numbers(
        self, one: tuple[int, ...], other: tuple[int, ...]
    ) -> None:
        first, second = (".".join(map(str, numbers)) for numbers in (one, other))
        expected = [second, first] if other > one else [first]
        self.assertEqual(newer(first, [second], None), expected)


class NewerTest(unittest.TestCase):
    def test_newer_versions_of_the_same_variant_come_newest_first(self) -> None:
        tags = [
            "1.9.0-cpu",
            "1.10.0-cpu",
            "2.0.0-cpu",
            "1.8.0-cpu",
            "3.0.0",
            "3.0-cpu",
            "v3.0.0-cpu",
        ]
        self.assertEqual(newer("1.9.0-cpu", tags, None), ["2.0.0-cpu", "1.10.0-cpu", "1.9.0-cpu"])

    def test_a_tag_without_a_version_stays(self) -> None:
        self.assertEqual(newer("trixie-slim", ["trixie-slim", "14.0"], None), ["trixie-slim"])

    def test_a_prerelease_is_offered_only_to_a_pin_that_allows_it(self) -> None:
        tags = ["1.0.0-rc.2", "1.0.0-rc.10", "1.0.0-beta.11", "1.0.0-rc.1"]
        self.assertEqual(newer("1.0.0-rc.1", tags, None), ["1.0.0-rc.1"])
        self.assertEqual(newer("1.0.0-rc.1", tags, HELD), ["1.0.0-rc.1"])
        self.assertEqual(
            newer("1.0.0-rc.1", tags, CANDIDATE), ["1.0.0-rc.10", "1.0.0-rc.2", "1.0.0-rc.1"]
        )

    def test_the_stable_version_follows_its_prereleases(self) -> None:
        tags = ["1.0.0-rc.2", "1.0.0"]
        self.assertEqual(newer("1.0.0-rc.1", tags, None), ["1.0.0", "1.0.0-rc.1"])
        self.assertEqual(
            newer("1.0.0-rc.1", tags, CANDIDATE), ["1.0.0", "1.0.0-rc.2", "1.0.0-rc.1"]
        )

    def test_a_held_pin_stays_below_the_version_of_its_rule(self) -> None:
        rule = Rule("stays below 1.31", (1, 31), "even versions are stable")
        self.assertEqual(newer("1.30", ["1.31", "1.32", "1.30.1"], rule), ["1.30"])
        self.assertEqual(newer("1.30.7", ["1.31.0", "1.30.8", "2.0.0"], rule), ["1.30.8", "1.30.7"])
