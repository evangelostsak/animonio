import os
import subprocess
import tempfile
import time
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import yaml

from tests.image.cache.registry import FETCHED_ONCE, MANIFEST, MEDIA_TYPE, REFUSED_ONCE, TAG
from tests.image.containers import image
from tests.repository import ROOT

CACHE = ROOT / "cache"
HOST = "registry-1.docker.io"
MANIFESTS = f"https://{HOST}/v2/library/sample/manifests"
STORE = "/var/cache/animonio"
TLS = f"{STORE}/tls"
TRUST = f"#!/bin/sh\ncp {TLS}/certificates.crt /etc/ssl/certs/ca-certificates.crt\n"
TOKEN = ("--header", "Authorization: Bearer token")
READY_SECONDS = 60


@dataclass(frozen=True)
class Answer:
    status: int
    headers: dict[str, str]
    body: str


def docker(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *arguments], capture_output=True, check=False, text=True)


def checked(*arguments: str) -> str:
    result = docker(*arguments)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout


def cache_volumes(store: str) -> list[str]:
    service = yaml.safe_load((CACHE / "compose.yml").read_text(encoding="utf-8"))["services"]
    return [
        argument
        for volume in service["cache"]["volumes"]
        for argument in (
            "--volume",
            volume.replace("store:", f"{store}:", 1)
            if volume.startswith("store:")
            else f"{CACHE}/{volume.removeprefix('./')}",
        )
    ]


class ManifestTest(unittest.TestCase):
    name: ClassVar[str]

    @classmethod
    def wait_for(cls, *command: str) -> None:
        deadline = time.monotonic() + READY_SECONDS
        while docker("exec", cls.name, "curl", "--silent", *command).returncode != 0:
            if time.monotonic() > deadline:
                logs = docker("logs", cls.name).stderr[-4000:]
                message = f"{command[-1]} did not answer in {READY_SECONDS} s: {logs}"
                raise AssertionError(message)
            time.sleep(0.2)

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        trust = Path(workspace.name) / "trust.sh"
        trust.write_text(TRUST, encoding="utf-8")
        trust.chmod(0o755)
        cls.name = f"animonio-cache-test-{os.getpid()}"
        registry = f"{cls.name}-registry"
        checked("network", "create", "--internal", cls.name)
        cls.addClassCleanup(docker, "network", "rm", cls.name)
        checked("volume", "create", cls.name)
        cls.addClassCleanup(docker, "volume", "rm", cls.name)
        cls.addClassCleanup(docker, "rm", "--force", cls.name, registry)
        checked(
            *("run", "--detach", "--name", cls.name, "--network", cls.name),
            *("--env", "ANIMONIO_CACHE_SIZE=1g", "--env", "NGINX_ENTRYPOINT_LOCAL_RESOLVERS=true"),
            *cache_volumes(cls.name),
            *("--volume", f"{trust}:/docker-entrypoint.d/50-trust.sh:ro"),
            image("ANIMONIO_CACHE_IMAGE"),
        )
        cls.wait_for("--fail", "http://127.0.0.1/.health")
        checked(
            *("run", "--detach", "--name", registry, "--network", cls.name),
            *("--network-alias", HOST, "--user", "0:0", "--volume", f"{cls.name}:{STORE}:ro"),
            *("--volume", f"{Path(__file__).with_name('registry.py')}:/registry.py:ro"),
            *("--entrypoint", "python", image("ANIMONIO_APP_IMAGE")),
            *("/registry.py", f"{TLS}/server.crt", f"{TLS}/server.key"),
        )
        cls.wait_for("--cacert", f"{TLS}/authority.crt", f"https://{HOST}/v2/")

    def ask(self, reference: str, *options: str) -> Answer:
        output = checked(
            *("exec", self.name, "curl", "--silent", "--show-error", "--include"),
            *("--resolve", f"{HOST}:443:127.0.0.1", "--cacert", f"{TLS}/authority.crt"),
            *(*options, f"{MANIFESTS}/{reference}"),
        )
        head, _, body = output.replace("\r\n", "\n").partition("\n\n")
        status, *lines = head.splitlines()
        headers = dict(line.split(": ", 1) for line in lines)
        return Answer(int(status.split()[1]), headers, body)

    def test_a_manifest_named_by_its_digest_is_fetched_once_and_then_comes_from_the_store(
        self,
    ) -> None:
        self.assertEqual(self.ask(FETCHED_ONCE).status, 401)
        self.assertEqual(self.ask(FETCHED_ONCE, "--head", *TOKEN).status, 200)
        for options in (("--head", *TOKEN), TOKEN, ()):
            with self.subTest(options=options):
                answer = self.ask(FETCHED_ONCE, *options)
                self.assertEqual(answer.status, 200)
                self.assertEqual(answer.headers["Content-Type"], MEDIA_TYPE)
                self.assertEqual(answer.headers["Content-Length"], str(len(MANIFEST)))
                self.assertEqual(answer.body, "" if "--head" in options else MANIFEST.decode())

    def test_a_refused_manifest_is_asked_for_again(self) -> None:
        self.assertEqual([self.ask(REFUSED_ONCE, *TOKEN).status for _ in range(2)], [429, 200])

    def test_a_manifest_named_by_its_tag_is_never_stored(self) -> None:
        self.assertEqual([self.ask(TAG, *TOKEN).body for _ in range(2)], ["1", "2"])
