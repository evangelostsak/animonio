import re
import unittest

import yaml

from tests.repository import COLLECTIONS, PINNED_COLLECTION, ROOT

MAKEFILE = (ROOT / "Makefile").read_text(encoding="utf-8")
PRE_COMMIT = ROOT / ".pre-commit-config.yaml"
TARGET = re.compile(r"^(?P<name>[a-z][a-z0-9-]*):(?!=)(?P<rest>.*)$", re.MULTILINE)
PHONY = re.compile(r"^\.PHONY:\s*(?P<names>.+)$", re.MULTILINE)


def targets() -> dict[str, str]:
    return {match.group("name"): match.group("rest") for match in TARGET.finditer(MAKEFILE)}


class MakefileTest(unittest.TestCase):
    def test_help_is_the_default_goal(self) -> None:
        self.assertRegex(MAKEFILE, r"(?m)^\.DEFAULT_GOAL := help$")

    def test_every_target_has_a_help_description(self) -> None:
        undocumented = sorted(name for name, rest in targets().items() if "## " not in rest)
        self.assertEqual(undocumented, [])

    def test_every_target_is_phony(self) -> None:
        phony = {
            name for match in PHONY.finditer(MAKEFILE) for name in match.group("names").split()
        }
        self.assertEqual(sorted(set(targets()) - phony), [])

    def test_no_variable_has_a_conditional_default(self) -> None:
        self.assertNotRegex(MAKEFILE, r"(?m)^\s*[A-Za-z_][A-Za-z0-9_]*\s*\?=")

    def test_shell_fails_on_errors_and_pipe_failures(self) -> None:
        self.assertRegex(MAKEFILE, r"(?m)^\.SHELLFLAGS := -euo pipefail -c$")

    def test_the_only_pre_commit_hook_runs_make_lint_on_the_staged_files(self) -> None:
        repos = yaml.safe_load(PRE_COMMIT.read_text(encoding="utf-8"))["repos"]
        hooks = [
            (repo["repo"], hook["entry"], hook["language"], hook["pass_filenames"])
            for repo in repos
            for hook in repo["hooks"]
        ]
        self.assertEqual(hooks, [("local", "make lint STAGED=true", "system", False)])

    def test_every_collection_is_pinned_to_the_commit_of_a_stable_release(self) -> None:
        text = COLLECTIONS.read_text(encoding="utf-8")
        pinned = [f"https://github.com/{m['repo']}.git" for m in PINNED_COLLECTION.finditer(text)]
        listed = [collection["name"] for collection in yaml.safe_load(text)["collections"]]
        self.assertEqual(pinned, listed)
