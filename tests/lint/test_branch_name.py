import os
import re
import subprocess
import unittest

from tests.repository import ROOT

BRANCH = re.compile(
    r"^(main|(feature|fix|chore|documentation|agent)/[a-z0-9]+(-[a-z0-9]+)*|dependabot/.+)$"
)


def current_branch() -> str:
    head_ref = os.environ.get("GITHUB_HEAD_REF")
    if head_ref:
        return head_ref
    return subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.strip()


class BranchNameTest(unittest.TestCase):
    def test_branch_uses_an_allowed_prefix_and_kebab_case_topic(self) -> None:
        branch = current_branch()
        if branch == "HEAD":
            self.skipTest("detached HEAD outside a pull request has no branch name")
        self.assertRegex(branch, BRANCH)
