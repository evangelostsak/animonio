from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING

from animonio.maintenance.images.versions import version

if TYPE_CHECKING:
    from pathlib import Path

    from animonio.maintenance.images.propose import Proposal

BASE = "main"
AUTHOR = "github-actions[bot]"
EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"
GITHUB = "https://github.com"
NOTES = {
    "aquasec/trivy": f"{GITHUB}/aquasecurity/trivy/releases/tag/v{{}}",
    "debian": "https://www.debian.org/releases/",
    "ghcr.io/astral-sh/uv": f"{GITHUB}/astral-sh/uv/releases/tag/{{}}",
    "ghcr.io/speaches-ai/speaches": f"{GITHUB}/speaches-ai/speaches/releases/tag/v{{}}",
    "nginx": f"{GITHUB}/nginx/nginx/releases/tag/release-{{}}",
    "node": f"{GITHUB}/nodejs/node/releases/tag/v{{}}",
    "ollama/ollama": f"{GITHUB}/ollama/ollama/releases/tag/v{{}}",
    "registry": f"{GITHUB}/distribution/distribution/releases/tag/v{{}}",
    "ubuntu": "https://documentation.ubuntu.com/release-notes/",
}


class PullError(Exception):
    pass


def notes(name: str, tag: str) -> str:
    """Returns the address of the release notes of a version."""
    found = version(tag)
    return NOTES[name].format(found.release if found is not None else tag)


def branch(proposal: Proposal) -> str:
    """Returns the branch of the pull request, which stays the same until the pin changes."""
    pinned = f"{proposal.old.name}-{proposal.old.tag}".lower()
    return f"chore/update-{re.sub(r'[^a-z0-9]+', '-', pinned)}"


def title(proposal: Proposal) -> str:
    name = proposal.old.name.rpartition("/")[2]
    if proposal.new.tag == proposal.old.tag:
        return f"Update {name} {proposal.old.tag} to its newest build"
    return f"Update {name} from {proposal.old.tag} to {proposal.new.tag}"


def body(proposal: Proposal, root: Path) -> str:
    old, new = proposal.old, proposal.new
    lines = [
        "## Summary",
        "",
        f"Updates the container image `{old.name}` to a version that is at least seven days old.",
        "",
        "| | Tag | Digest |",
        "|---|---|---|",
        f"| Old | `{old.tag}` | `{old.digest}` |",
        f"| New | `{new.tag}` | `{new.digest}` |",
        "",
        f"- Release notes: {notes(new.name, new.tag)}",
        *(f"- Pinned in `{path.relative_to(root).as_posix()}`" for path in proposal.paths),
        "",
    ]
    if proposal.major:
        lines += ["**New major version:** it may break what worked before.", ""]
    if proposal.rule is not None:
        lines += [f"**Rule:** the image {proposal.rule.says}: {proposal.rule.reason}.", ""]
    lines += [
        "## Tests",
        "",
        "Not run by the bot: approve the workflows of this pull request, or run the suites.",
        "",
    ]
    return "\n".join(lines)


@dataclass(frozen=True)
class Checkout:
    """Args:
    root: the repository, whose remote origin is the one on GitHub.
    """

    root: Path

    def run(self, *command: str) -> str:
        result = subprocess.run(command, cwd=self.root, capture_output=True, check=False, text=True)
        if result.returncode != 0:
            message = f"{' '.join(command[:3])} failed: {result.stderr.strip()}"
            raise PullError(message)
        return result.stdout.strip()

    def require_clean(self) -> None:
        """Fails unless everything in the repository is committed on the main branch."""
        if self.run("git", "branch", "--show-current") != BASE or self.run(
            "git", "status", "--porcelain"
        ):
            message = f"pull requests need a clean checkout of {BASE}"
            raise PullError(message)

    def strangers(self, name: str) -> str:
        """Fetches a branch and returns who else than the bot has a commit on it."""
        self.run("git", "fetch", "origin", f"+refs/heads/{name}:refs/remotes/origin/{name}")
        authors = self.run("git", "log", "--format=%ae", f"{BASE}..origin/{name}").splitlines()
        return ", ".join(sorted(set(authors) - {EMAIL}))

    def commit(self, proposal: Proposal, name: str) -> None:
        self.run("git", "switch", "--force-create", name, BASE)
        proposal.write()
        self.run("git", "add", "--", *(str(path) for path in proposal.paths))
        author = ("-c", f"user.name={AUTHOR}", "-c", f"user.email={EMAIL}")
        options = ("--no-gpg-sign", "--no-verify", "--message", title(proposal))
        self.run("git", *author, "commit", *options)

    def open(self, proposal: Proposal) -> str:
        """Pushes the branch of a proposal and opens its pull request or updates the open one.

        Returns what it did.
        """
        name = branch(proposal)
        pushed = self.run("git", "ls-remote", "--heads", "origin", name)
        if pushed and (strangers := self.strangers(name)):
            return f"left {name} alone, because it holds commits of {strangers}"
        try:
            self.commit(proposal, name)
            if not pushed or self.run("git", "diff", "--name-only", f"origin/{name}", name):
                self.run("git", "push", "--force", "origin", name)
        finally:
            self.run("git", "switch", "--discard-changes", BASE)
        listing = ("--head", name, "--state", "open", "--json", "number", "--jq", ".[].number")
        number = self.run("gh", "pr", "list", *listing)
        fields = [f"title={title(proposal)}", f"body={body(proposal, self.root)}"]
        pulls = "repos/{owner}/{repo}/pulls"
        if number:
            address = ("--method", "PATCH", f"{pulls}/{number}")
        else:
            address = ("--method", "POST", pulls)
            fields += [f"head={name}", f"base={BASE}"]
        texts = (f"--raw-field={field}" for field in fields)
        return self.run("gh", "api", *address, *texts, "--jq", ".html_url")
