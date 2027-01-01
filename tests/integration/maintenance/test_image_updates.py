import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from animonio.maintenance.images.pins import Image, find
from animonio.maintenance.images.propose import Proposal, groups
from animonio.maintenance.images.pulls import EMAIL, Checkout, PullError, branch

GH = """#!/bin/sh
printf '%s\\n' "$1 $2 $3 $4" >> "$GH_COMMANDS"
case "$1" in
pr) cat "$GH_OPEN" ;;
api) echo 7 > "$GH_OPEN" && echo https://github.com/example/animonio/pull/7 ;;
esac
"""


def image(tag: str, digit: str) -> Image:
    return Image("node", tag, f"sha256:{digit * 64}")


OLD, NEW, NEWER = image("24.1.0", "a"), image("24.2.0", "b"), image("26.0.0", "c")


class PullRequestTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        programs = self.folder / "bin"
        programs.mkdir()
        (programs / "gh").write_text(GH, encoding="utf-8")
        (programs / "gh").chmod(0o755)
        self.commands = self.folder / "commands"
        opened = self.folder / "open"
        opened.touch()
        environment = {
            "PATH": f"{programs}{os.pathsep}{os.environ['PATH']}",
            "GH_COMMANDS": str(self.commands),
            "GH_OPEN": str(opened),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        patch = mock.patch.dict(os.environ, environment)
        patch.start()
        self.addCleanup(patch.stop)
        self.origin = self.folder / "origin.git"
        self.root = self.folder / "checkout"
        self.git(self.folder, "init", "--quiet", "--bare", "--initial-branch=main", "origin.git")
        self.git(self.folder, "clone", "--quiet", str(self.origin), "checkout")
        self.git(self.root, "config", "user.name", "Ada")
        self.git(self.root, "config", "user.email", "ada@example.com")
        self.git(self.root, "switch", "--quiet", "--create", "main")
        for name in ("Dockerfile", "Makefile"):
            (self.root / name).write_text(f"IMAGE := {OLD}\n", encoding="utf-8")
        self.git(self.root, "add", "Dockerfile", "Makefile")
        self.git(self.root, "commit", "--quiet", "--message", "Pin the images")
        self.git(self.root, "push", "--quiet", "origin", "main")
        self.checkout = Checkout(self.root)

    def git(self, folder: Path, *arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments], cwd=folder, capture_output=True, check=True, text=True
        ).stdout

    def proposal(self, new: Image) -> Proposal:
        (pins,) = groups(find(self.root))
        return Proposal(sorted(pin.path for pin in pins), pins[0].image, new, None)

    def pushed(self) -> list[str]:
        name = branch(self.proposal(NEW))
        return self.git(self.origin, "log", "--format=%H %ae", f"main..{name}").splitlines()

    def test_the_change_of_every_file_is_one_commit_of_the_bot_on_its_own_branch(self) -> None:
        proposal = self.proposal(NEW)
        self.checkout.require_clean()
        self.assertEqual(self.checkout.open(proposal), "https://github.com/example/animonio/pull/7")
        (commit,) = self.pushed()
        self.assertTrue(commit.endswith(f" {EMAIL}"))
        for name in ("Dockerfile", "Makefile"):
            with self.subTest(name=name):
                text = self.git(self.origin, "show", f"{branch(proposal)}:{name}")
                self.assertEqual(text, f"IMAGE := {NEW}\n")
                self.assertEqual(
                    (self.root / name).read_text(encoding="utf-8"), f"IMAGE := {OLD}\n"
                )
        self.checkout.require_clean()

    def test_a_newer_version_replaces_the_commit_and_updates_the_pull_request(self) -> None:
        self.checkout.open(self.proposal(NEW))
        self.checkout.open(self.proposal(NEWER))
        self.assertEqual(len(self.pushed()), 1)
        text = self.git(self.origin, "show", f"{branch(self.proposal(NEWER))}:Dockerfile")
        self.assertEqual(text, f"IMAGE := {NEWER}\n")
        calls = self.commands.read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            [line for line in calls if line.startswith("api ")],
            [
                "api --method POST repos/{owner}/{repo}/pulls",
                "api --method PATCH repos/{owner}/{repo}/pulls/7",
            ],
        )

    def test_the_same_version_leaves_the_pushed_commit_as_it_is(self) -> None:
        self.checkout.open(self.proposal(NEW))
        before = self.pushed()
        (self.root / "notes.txt").write_text("a", encoding="utf-8")
        with mock.patch.dict(os.environ, {"GIT_COMMITTER_DATE": "2030-01-01T00:00:00Z"}):
            self.checkout.open(self.proposal(NEW))
        self.assertEqual(self.pushed(), before)

    def test_a_branch_that_someone_else_worked_on_is_left_alone(self) -> None:
        name = branch(self.proposal(NEW))
        self.checkout.open(self.proposal(NEW))
        self.git(self.root, "switch", "--quiet", name)
        self.git(self.root, "commit", "--quiet", "--allow-empty", "--message", "Fix the build")
        self.git(self.root, "push", "--quiet", "origin", name)
        self.git(self.root, "switch", "--quiet", "main")
        before = self.pushed()
        self.assertEqual(
            self.checkout.open(self.proposal(NEWER)),
            f"left {name} alone, because it holds commits of ada@example.com",
        )
        self.assertEqual(self.pushed(), before)

    def test_uncommitted_work_is_refused(self) -> None:
        (self.root / "notes.txt").write_text("a", encoding="utf-8")
        with self.assertRaisesRegex(PullError, "need a clean checkout of main"):
            self.checkout.require_clean()

    def test_a_push_that_fails_leaves_the_checkout_clean_on_main(self) -> None:
        proposal = self.proposal(NEW)
        hook = self.origin / "hooks" / "pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        with self.assertRaisesRegex(PullError, "^git push --force failed: "):
            self.checkout.open(proposal)
        self.checkout.require_clean()
