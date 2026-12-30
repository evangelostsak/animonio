import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT

IDENTITY = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_AUTHOR_NAME": "Ann",
    "GIT_AUTHOR_EMAIL": "ann@example.org",
    "GIT_COMMITTER_NAME": "Ann",
    "GIT_COMMITTER_EMAIL": "ann@example.org",
}


class PrivateCheckTest(unittest.TestCase):
    checkout: Path
    words: Path

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.words = Path(directory.name) / "words.txt"
        self.words.write_text("marzipan\n", encoding="utf-8")
        self.checkout = Path(directory.name) / "checkout"
        (self.checkout / "cache").mkdir(parents=True)
        shutil.copy(ROOT / "Makefile", self.checkout)
        shutil.copy(ROOT / "cache" / "hosts.txt", self.checkout / "cache")
        self.git("init", "--quiet")
        self.track(".gitignore", "build/\n")
        self.commit("Start")

    def run_here(self, *command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            command,
            cwd=self.checkout,
            env={**os.environ, **IDENTITY},
            capture_output=True,
            check=False,
            text=True,
        )

    def git(self, *arguments: str) -> str:
        result = self.run_here("git", *arguments)
        if result.returncode != 0:
            raise AssertionError(result.stderr)
        return result.stdout.strip()

    def track(self, name: str, content: str | bytes) -> None:
        path = self.checkout / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode() if isinstance(content, str) else content)
        self.git("add", "--", name)

    def commit(self, message: str) -> str:
        self.git("add", "--", "Makefile", "cache")
        self.git("commit", "--quiet", "--allow-empty", "--message", message)
        return self.git("log", "-1", "--format=%h")

    def check(self, words: Path | str) -> subprocess.CompletedProcess[str]:
        return self.run_here("make", "--no-print-directory", "private-check", f"WORDS={words}")

    def assert_clean(self) -> None:
        result = self.check(self.words)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            f"no word of {self.words} is in a tracked file, a file name,"
            " or a commit message of the branch\n",
        )

    def assert_found(self, *findings: str) -> None:
        result = self.check(self.words)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        *found, summary, _make = result.stderr.splitlines()
        self.assertEqual(found, list(findings))
        self.assertEqual(summary, f"words of {self.words} are in what git would publish")

    def assert_refused(self, words: Path | str, message: str) -> None:
        result = self.check(words)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message, result.stderr)

    def test_a_branch_without_the_words_passes(self) -> None:
        self.assert_clean()

    def test_every_tracked_place_that_holds_a_word_is_named(self) -> None:
        self.track("docs/tour.md", "# Tour\n\nMarzipan here, and MARZIPAN there.\n")
        self.track("art/marzipan-cake.svg", "<svg/>\n")
        self.track("model.glb", b"\x00\x01marzipan\x00\xff")
        commit = self.commit("Paint the marzipan")
        self.assert_found(
            "docs/tour.md:3:Marzipan ",
            "docs/tour.md:3: MARZIPAN ",
            "Binary file model.glb matches",
            "file name: art/marzipan-cake.svg",
            f"commit {commit}: Paint the marzipan",
        )

    def test_a_word_in_the_body_of_a_commit_message_is_found(self) -> None:
        commit = self.commit("Paint the cake\n\nIt is made of marzipan.")
        self.assert_found(f"commit {commit}: Paint the cake")

    def test_commits_that_the_main_branch_of_a_remote_holds_are_left_out(self) -> None:
        self.commit("Paint the marzipan")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assert_clean()

    def test_a_word_counts_between_everything_but_letters(self) -> None:
        self.track("names.txt", "old_marzipan_2\nmarzipans\nsupermarzipan\n")
        self.assert_found("names.txt:1:_marzipan_")

    def test_a_list_holds_phrases_expressions_and_letters_beyond_ascii(self) -> None:
        self.words.write_text("\n  the old mill \n\nhaz[ae]l\nöl", encoding="utf-8")
        self.track("a.txt", "At the old mill\nTwo hazel trees\nIm Öl\nKöln, the mill\n")
        self.assert_found("a.txt:1: the old mill", "a.txt:2: hazel ", "a.txt:3: Öl")

    def test_a_file_that_git_does_not_track_is_left_out(self) -> None:
        (self.checkout / "draft.txt").write_text("marzipan\n", encoding="utf-8")
        self.assert_clean()

    def test_a_list_without_words_is_refused(self) -> None:
        self.words.write_text("\n  \n", encoding="utf-8")
        self.assert_refused(self.words, f"{self.words} holds no words")

    def test_a_missing_list_is_refused(self) -> None:
        self.assert_refused("", "WORDS is required: run 'make private-check WORDS=<value>'")
        self.assert_refused("none.txt", "none.txt is missing")

    def test_a_broken_expression_is_refused(self) -> None:
        self.words.write_text("marzipan(\n", encoding="utf-8")
        result = self.check(self.words)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_a_list_in_the_repository_must_be_ignored(self) -> None:
        inside = self.checkout / "words.txt"
        shutil.copy(self.words, inside)
        self.assert_refused("words.txt", "words.txt lies in the repository, where git could")
        (self.checkout / "build").mkdir()
        self.words = inside.rename(self.checkout / "build" / "words.txt")
        self.assert_clean()
