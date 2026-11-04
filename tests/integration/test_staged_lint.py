import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT, relative

BROKEN_YAML = "key: [unclosed\n"


class StagedLintTest(unittest.TestCase):
    index: Path
    workspace: Path

    def setUp(self) -> None:
        (ROOT / "build").mkdir(exist_ok=True)
        workspace = tempfile.TemporaryDirectory(dir=ROOT / "build")
        self.addCleanup(workspace.cleanup)
        self.workspace = Path(workspace.name)
        self.index = self.workspace / "index"
        self.git("read-tree", "HEAD")

    def run_with_index(self, *command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            command,
            cwd=ROOT,
            env={**os.environ, "GIT_INDEX_FILE": str(self.index)},
            capture_output=True,
            check=False,
            text=True,
        )

    def git(self, *arguments: str) -> None:
        result = self.run_with_index("git", *arguments)
        if result.returncode != 0:
            raise AssertionError(result.stderr)

    def make(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return self.run_with_index("make", "--no-print-directory", *arguments)

    def test_staged_mode_lints_a_staged_file(self) -> None:
        broken = self.workspace / "broken.yml"
        broken.write_text(BROKEN_YAML, encoding="utf-8")
        self.git("add", "--force", relative(broken))
        result = self.make("lint-yaml", "STAGED=true")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(relative(broken), result.stdout)

    def test_staged_mode_skips_a_file_that_is_not_staged_in_every_linter(self) -> None:
        with tempfile.TemporaryDirectory(prefix="staged-lint-", dir=ROOT / "tests") as directory:
            broken = Path(directory) / "broken.yml"
            broken.write_text(BROKEN_YAML, encoding="utf-8")
            everything = self.make("lint-yaml")
            staged = self.make("lint", "STAGED=true")
        self.assertNotEqual(everything.returncode, 0)
        self.assertIn(relative(broken), everything.stdout)
        self.assertEqual(staged.returncode, 0, staged.stdout[-4000:] + staged.stderr[-4000:])

    def test_staged_other_than_true_or_false_is_refused(self) -> None:
        result = self.make("--dry-run", "lint-yaml", "STAGED=yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("STAGED must be true or false; got yes", result.stderr)
