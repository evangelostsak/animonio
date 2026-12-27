from __future__ import annotations

import socket
import threading
import unittest
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, override
from unittest import mock

from animonio.maintenance.images import registry
from animonio.maintenance.images.registry import Build, RegistryError
from tests.unit.maintenance.images.samples import digest

STUCK = 5
HUB_LOGIN = "https://auth.docker.io/token?service=registry.docker.io&scope=repository:{}:pull"
HUB = "https://registry-1.docker.io/v2"
GHCR_LOGIN = "https://ghcr.io/token?scope=repository:{}:pull"
UV = "https://ghcr.io/v2/astral-sh/uv"


class Handler(BaseHTTPRequestHandler):
    released: threading.Event
    seen: list[tuple[str, str | None, str | None]]

    def do_GET(self) -> None:
        self.seen.append((self.path, self.headers["Authorization"], self.headers["Accept"]))
        if self.path == "/stuck":
            self.released.wait(STUCK)
            return
        body = b"<html>" if self.path == "/page" else b'{"name": "node"}'
        self.send_response({"/moved": 307, "/missing": 404}.get(self.path, 200))
        self.send_header("Location", "/storage")
        cut = self.path == "/cut" or (self.path == "/flaky" and len(self.seen) < 3)
        self.send_header("Content-Length", str(len(body) + cut))
        self.end_headers()
        self.wfile.write(body)

    @override
    def log_message(self, format: str, *args: Any) -> None:
        pass


class FetchTest(unittest.TestCase):
    def setUp(self) -> None:
        Handler.released = threading.Event()
        Handler.seen = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(Handler.released.set)
        self.host = f"127.0.0.1:{self.server.server_address[1]}"

    def failure(self, path: str) -> str:
        with self.assertRaises(RegistryError) as caught:
            registry.fetch(f"http://{self.host}{path}")
        return str(caught.exception)

    def test_a_document_comes_with_the_headers_of_its_answer(self) -> None:
        document, headers = registry.fetch(f"http://{self.host}/tags")
        self.assertEqual(document, {"name": "node"})
        self.assertEqual(headers["Location"], "/storage")
        kinds = (
            "application/vnd.oci.image.index.v1+json, "
            "application/vnd.docker.distribution.manifest.list.v2+json, "
            "application/vnd.oci.image.manifest.v1+json, "
            "application/vnd.docker.distribution.manifest.v2+json, */*"
        )
        self.assertEqual(Handler.seen, [("/tags", None, kinds)])

    def test_a_token_goes_to_the_registry_and_not_to_where_it_redirects(self) -> None:
        registry.fetch(f"http://{self.host}/moved", "secret")
        self.assertEqual(
            [(path, token) for path, token, _ in Handler.seen],
            [("/moved", "Bearer secret"), ("/storage", None)],
        )

    def test_an_error_names_the_host_and_its_answer(self) -> None:
        self.assertEqual(self.failure("/missing"), f"{self.host} answered HTTP 404")
        self.assertEqual(
            self.failure("/page"), f"{self.host} answered with something other than JSON"
        )

    def test_an_error_that_the_host_answers_with_is_not_asked_again(self) -> None:
        self.failure("/missing")
        self.assertEqual(len(Handler.seen), 1)

    def test_a_cut_answer_is_an_error_after_the_third_attempt(self) -> None:
        self.assertRegex(self.failure("/cut"), rf"^cannot reach {self.host}: IncompleteRead")
        self.assertEqual(len(Handler.seen), 3)

    def test_a_connection_that_fails_is_tried_again_with_the_token(self) -> None:
        document, _ = registry.fetch(f"http://{self.host}/flaky", "secret")
        self.assertEqual(document, {"name": "node"})
        self.assertEqual([token for _, token, _ in Handler.seen], ["Bearer secret"] * 3)

    def test_a_host_that_does_not_answer_in_time_is_an_error(self) -> None:
        with mock.patch.object(registry, "TIMEOUT", 0.1):
            self.assertRegex(self.failure("/stuck"), rf"^cannot reach {self.host}: .*timed out")

    def test_a_host_that_nobody_listens_on_is_an_error(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.host = f"127.0.0.1:{probe.getsockname()[1]}"
        self.assertRegex(self.failure("/"), rf"^cannot reach {self.host}: .*refused")


class RegistryTest(unittest.TestCase):
    def serve(self, answers: dict[tuple[str, str | None], tuple[Any, dict[str, str]]]) -> None:
        def fetch(url: str, token: str | None = None) -> tuple[Any, dict[str, str]]:
            return answers[url, token]

        patch = mock.patch.object(registry, "fetch", fetch)
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_tags_of_every_page_are_listed(self) -> None:
        following = {"Link": '</v2/library/node/tags/list?last=b&n=1000>; rel="next"'}
        self.serve(
            {
                (HUB_LOGIN.format("library/node"), None): ({"token": "t"}, {}),
                (f"{HUB}/library/node/tags/list?n=1000", "t"): ({"tags": ["a", "b"]}, following),
                (f"{HUB}/library/node/tags/list?last=b&n=1000", "t"): ({"tags": ["c"]}, {}),
            }
        )
        self.assertEqual(registry.tags("node"), ["a", "b", "c"])

    def test_the_tags_of_an_image_on_github_come_from_its_registry(self) -> None:
        self.serve(
            {
                (GHCR_LOGIN.format("astral-sh/uv"), None): ({"token": "g"}, {}),
                (f"{UV}/tags/list?n=1000", "g"): ({"tags": ["0.14.0"]}, {}),
            }
        )
        self.assertEqual(registry.tags("ghcr.io/astral-sh/uv"), ["0.14.0"])

    def test_docker_hub_tells_when_a_tag_was_pushed(self) -> None:
        answer = {"digest": digest("a"), "tag_last_pushed": "2026-12-01T10:00:00.5Z"}
        site = "https://hub.docker.com/v2/repositories"
        self.serve(
            {
                (f"{site}/library/node/tags/24", None): (answer, {}),
                (f"{site}/aquasec/trivy/tags/24", None): (answer, {}),
            }
        )
        pushed = datetime(2026, 12, 1, 10, 0, 0, 500000, tzinfo=UTC)
        self.assertEqual(registry.build("node", "24"), Build(digest("a"), pushed))
        self.assertEqual(registry.build("aquasec/trivy", "24"), Build(digest("a"), pushed))

    def test_the_time_of_the_build_stands_in_for_the_push_on_github(self) -> None:
        index = {"manifests": [{"digest": digest("b")}, {"digest": digest("c")}]}
        manifest = {"config": {"digest": digest("d")}}
        self.serve(
            {
                (GHCR_LOGIN.format("astral-sh/uv"), None): ({"token": "g"}, {}),
                (f"{UV}/manifests/1", "g"): (index, {"Docker-Content-Digest": digest("a")}),
                (f"{UV}/manifests/{digest('b')}", "g"): (manifest, {}),
                (f"{UV}/manifests/2", "g"): (manifest, {"Docker-Content-Digest": digest("e")}),
                (f"{UV}/blobs/{digest('d')}", "g"): ({"created": "2026-12-02T00:00:00Z"}, {}),
            }
        )
        made = datetime(2026, 12, 2, tzinfo=UTC)
        self.assertEqual(registry.build("ghcr.io/astral-sh/uv", "1"), Build(digest("a"), made))
        self.assertEqual(registry.build("ghcr.io/astral-sh/uv", "2"), Build(digest("e"), made))
