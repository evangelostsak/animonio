from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import override
from unittest import mock

from animonio.maintenance.images import pulls
from animonio.maintenance.images.propose import Proposal
from animonio.maintenance.images.pulls import Checkout, PullError
from tests.unit.maintenance.images.samples import HELD, digest, image

NAME = "chore/update-node-24-1-0-slim"
OLD = image("node", "24.1.0-slim", "a")
NEW = image("node", "24.2.0-slim", "b")
MAJOR = image("node", "26.0.0-slim", "b")
AUTHOR = (
    *("-c", "user.name=github-actions[bot]"),
    *("-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"),
)
BOT = "41898282+github-actions[bot]@users.noreply.github.com"
LISTING = ("--state", "open", "--json", "number", "--jq", ".[].number")
MADE = "https://github.com/example/animonio/pull/7"
LEAVE = ("git", "switch", "--discard-changes", "main")
PUSH = ("git", "push", "--force", "origin", NAME)


class TextTest(unittest.TestCase):
    def test_release_notes_are_found_by_the_version_without_its_variant(self) -> None:
        site = "https://github.com"
        self.assertEqual(
            pulls.notes("node", "26.0.0-slim"), f"{site}/nodejs/node/releases/tag/v26.0.0"
        )
        self.assertEqual(
            pulls.notes("nginx", "1.30.8-trixie"),
            f"{site}/nginx/nginx/releases/tag/release-1.30.8",
        )
        self.assertEqual(pulls.notes("debian", "trixie-slim"), "https://www.debian.org/releases/")

    def test_the_branch_follows_from_the_pinned_version_alone(self) -> None:
        self.assertEqual(pulls.branch(Proposal([], OLD, NEW, None)), NAME)
        self.assertEqual(pulls.branch(Proposal([], OLD, MAJOR, None)), NAME)
        old = image("ghcr.io/speaches-ai/speaches", "0.9.0-RC.3_cpu", "a")
        self.assertEqual(
            pulls.branch(Proposal([], old, NEW, None)),
            "chore/update-ghcr-io-speaches-ai-speaches-0-9-0-rc-3-cpu",
        )

    def test_the_title_names_the_image_and_what_changes(self) -> None:
        old, new = (image("ghcr.io/astral-sh/uv", tag, "a") for tag in ("0.13.5", "0.14.0"))
        self.assertEqual(
            pulls.title(Proposal([], old, new, None)), "Update uv from 0.13.5 to 0.14.0"
        )
        self.assertEqual(
            pulls.title(Proposal([], OLD, image("node", OLD.tag, "b"), None)),
            "Update node 24.1.0-slim to its newest build",
        )

    def test_the_text_shows_both_versions_the_notes_and_the_files(self) -> None:
        proposal = Proposal([Path("/r/Dockerfile"), Path("/r/roles/a.yml")], OLD, NEW, None)
        self.assertEqual(
            pulls.body(proposal, Path("/r")),
            "## Summary\n\n"
            "Updates the container image `node` to a version that is at least seven days old.\n\n"
            "| | Tag | Digest |\n|---|---|---|\n"
            f"| Old | `24.1.0-slim` | `{digest('a')}` |\n"
            f"| New | `24.2.0-slim` | `{digest('b')}` |\n\n"
            "- Release notes: https://github.com/nodejs/node/releases/tag/v24.2.0\n"
            "- Pinned in `Dockerfile`\n"
            "- Pinned in `roles/a.yml`\n\n"
            "## Tests\n\n"
            "Not run by the bot: approve the workflows of this pull request, or run the suites.\n",
        )

    def test_the_text_marks_a_new_major_version_and_names_the_rule(self) -> None:
        text = pulls.body(Proposal([], OLD, MAJOR, HELD), Path("/r"))
        self.assertIn(
            "/v26.0.0\n\n"
            "**New major version:** it may break what worked before.\n\n"
            "**Rule:** the image stays below 25: 24 has long-term support.\n\n"
            "## Tests\n",
            text,
        )


class Recorder(Checkout):
    """Args:
    answers: what the commands that start with these words print; an error to raise instead.
    """

    answers: dict[str, str | PullError]
    commands: list[tuple[str, ...]]

    @override
    def run(self, *command: str) -> str:
        self.commands.append(command)
        for start, answer in self.answers.items():
            if " ".join(command).startswith(start):
                if isinstance(answer, PullError):
                    raise answer
                return answer
        return ""


class CheckoutTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / "Dockerfile"
        self.file.write_text(f"FROM {OLD}\n", encoding="utf-8")
        self.proposal = Proposal([self.file], OLD, NEW, None)
        self.commit = [
            ("git", "switch", "--force-create", NAME, "main"),
            ("git", "add", "--", str(self.file)),
            (
                *("git", *AUTHOR, "commit", "--no-gpg-sign", "--no-verify", "--message"),
                "Update node from 24.1.0-slim to 24.2.0-slim",
            ),
        ]
        self.texts = (
            "--raw-field=title=Update node from 24.1.0-slim to 24.2.0-slim",
            f"--raw-field=body={pulls.body(self.proposal, self.root)}",
        )
        self.list = ("gh", "pr", "list", "--head", NAME, *LISTING)

    def recorder(self, answers: dict[str, str | PullError]) -> Recorder:
        recorder = Recorder(self.root)
        # Exception: the dataclass is frozen, so the recorder takes its attributes past it.
        object.__setattr__(recorder, "answers", answers)
        object.__setattr__(recorder, "commands", [])
        return recorder

    def test_a_command_runs_in_the_repository_and_gives_its_output(self) -> None:
        done = subprocess.CompletedProcess([], 0, " main\n", "")
        with mock.patch.object(subprocess, "run", return_value=done) as run:
            self.assertEqual(Checkout(self.root).run("git", "status"), "main")
        run.assert_called_once_with(
            ("git", "status"), cwd=self.root, capture_output=True, check=False, text=True
        )

    def test_a_failed_command_is_named_with_its_error(self) -> None:
        failed = subprocess.CompletedProcess([], 1, "", "no such branch\n")
        with (
            mock.patch.object(subprocess, "run", return_value=failed),
            self.assertRaises(PullError) as caught,
        ):
            Checkout(self.root).run("git", "switch", "main", "--quiet")
        self.assertEqual(str(caught.exception), "git switch main failed: no such branch")

    def test_pull_requests_need_the_main_branch_with_nothing_uncommitted(self) -> None:
        clean = self.recorder({"git branch --show-current": "main"})
        clean.require_clean()
        self.assertEqual(
            clean.commands,
            [("git", "branch", "--show-current"), ("git", "status", "--porcelain")],
        )
        cases: list[dict[str, str | PullError]] = [
            {"git branch --show-current": "feature/lamp"},
            {"git branch --show-current": "main", "git status --porcelain": "?? notes.txt"},
        ]
        for answers in cases:
            with self.subTest(answers=answers), self.assertRaises(PullError) as caught:
                self.recorder(answers).require_clean()
            self.assertEqual(str(caught.exception), "pull requests need a clean checkout of main")

    def test_a_new_proposal_is_pushed_and_gets_a_pull_request(self) -> None:
        recorder = self.recorder({"gh api": MADE})
        self.assertEqual(recorder.open(self.proposal), MADE)
        self.assertEqual(
            recorder.commands,
            [
                ("git", "ls-remote", "--heads", "origin", NAME),
                *self.commit,
                PUSH,
                LEAVE,
                self.list,
                (
                    *("gh", "api", "--method", "POST", "repos/{owner}/{repo}/pulls"),
                    *(*self.texts, f"--raw-field=head={NAME}", "--raw-field=base=main"),
                    *("--jq", ".html_url"),
                ),
            ],
        )
        self.assertEqual(self.file.read_text(encoding="utf-8"), f"FROM {NEW}\n")

    def test_a_newer_proposal_updates_the_open_pull_request(self) -> None:
        recorder = self.recorder(
            {
                "git ls-remote": f"abc refs/heads/{NAME}",
                "git log": BOT,
                "git diff": "Dockerfile",
                "gh pr list": "7",
                "gh api": MADE,
            }
        )
        self.assertEqual(recorder.open(self.proposal), MADE)
        remote = f"origin/{NAME}"
        self.assertEqual(
            recorder.commands,
            [
                ("git", "ls-remote", "--heads", "origin", NAME),
                ("git", "fetch", "origin", f"+refs/heads/{NAME}:refs/remotes/{remote}"),
                ("git", "log", "--format=%ae", f"main..{remote}"),
                *self.commit,
                ("git", "diff", "--name-only", remote, NAME),
                PUSH,
                LEAVE,
                self.list,
                (
                    *("gh", "api", "--method", "PATCH", "repos/{owner}/{repo}/pulls/7"),
                    *(*self.texts, "--jq", ".html_url"),
                ),
            ],
        )

    def test_a_branch_that_already_holds_the_proposal_is_not_pushed_again(self) -> None:
        recorder = self.recorder(
            {"git ls-remote": f"abc refs/heads/{NAME}", "git log": BOT, "gh pr list": "7"}
        )
        recorder.open(self.proposal)
        self.assertNotIn(PUSH, recorder.commands)

    def test_a_branch_with_commits_of_someone_else_is_left_alone(self) -> None:
        recorder = self.recorder(
            {
                "git ls-remote": f"abc refs/heads/{NAME}",
                "git log": f"zoe@example.com\n{BOT}\nada@example.com\nzoe@example.com",
            }
        )
        self.assertEqual(
            recorder.open(self.proposal),
            f"left {NAME} alone, because it holds commits of ada@example.com, zoe@example.com",
        )
        self.assertEqual(len(recorder.commands), 3)
        self.assertEqual(self.file.read_text(encoding="utf-8"), f"FROM {OLD}\n")

    def test_a_failed_push_goes_back_to_the_main_branch(self) -> None:
        recorder = self.recorder({"git push": PullError("git push --force failed: rejected")})
        with self.assertRaisesRegex(PullError, "rejected"):
            recorder.open(self.proposal)
        self.assertEqual(recorder.commands[-1], LEAVE)
