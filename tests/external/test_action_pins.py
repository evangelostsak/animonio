import json
import os
import unittest
import urllib.request

from tests.repository import (
    COLLECTIONS,
    PINNED_ACTION,
    PINNED_COLLECTION,
    action_references,
    relative,
    workflow_files,
)

API = "https://api.github.com"


def commit_sha(repository: str, revision: str) -> str:
    request = urllib.request.Request(  # noqa: S310
        f"{API}/repos/{repository}/commits/{revision}",
        headers={"Accept": "application/vnd.github+json"},
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        sha: str = json.load(response)["sha"]
    return sha


class ActionPinTest(unittest.TestCase):
    def test_every_pinned_commit_is_the_commit_of_its_tag(self) -> None:
        for path in workflow_files():
            for reference in action_references(path):
                match = PINNED_ACTION.match(reference)
                if match is None:
                    continue
                with self.subTest(workflow=relative(path), action=reference):
                    self.assertEqual(
                        commit_sha(match.group("repo"), match.group("tag")), match.group("sha")
                    )


class CollectionPinTest(unittest.TestCase):
    def test_every_pinned_commit_is_the_commit_of_its_release(self) -> None:
        for match in PINNED_COLLECTION.finditer(COLLECTIONS.read_text(encoding="utf-8")):
            with self.subTest(collection=match["repo"]):
                self.assertEqual(commit_sha(match["repo"], match["tag"]), match["sha"])
