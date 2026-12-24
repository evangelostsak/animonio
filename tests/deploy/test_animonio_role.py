import json
import os
import shutil
import subprocess
import time
import unittest
import uuid
from pathlib import Path

import yaml

from animonio.character.freeze import freeze
from animonio.character.load import load
from tests.deploy.servers import (
    GROUP_VARS,
    SUPPORTED,
    Deployment,
    Server,
    docker,
    start_server,
)
from tests.repository import ROOT, recap
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character

HOST = "debian-13"
STACK = "/opt/animonio"
CHARACTERS = f"{STACK}/characters"
COMPOSE = ("docker", "compose", "--project-directory", STACK)
EXAMPLE = ROOT / "examples" / "narrated-explainer"
SHIPPED = "/srv/example"
RENDERS = "/var/lib/animonio/deploy-test"
INPUT = f"{RENDERS}/project"
ARCHIVE = "/srv/animonio-app.tar"
REPOSITORY = "animonio.invalid/app"
PREVIOUS_VERSION = "0.0.1"
REGISTRY = "registry:3.0.0@sha256:6c5666b861f3505b116bb9aa9b25175e71210414bd010d92035ff64018f9457e"
REGISTRY_ATTEMPTS = 30
PULLED_REPOSITORY = "127.0.0.1:5000/animonio/app"
DESCRIPTION = "A cheerful owl in a blue scarf who waves at the viewer."


class AnimonioRoleTest(unittest.TestCase):
    server: Server
    version: str
    first: subprocess.CompletedProcess[str]
    second: subprocess.CompletedProcess[str]
    rollback: subprocess.CompletedProcess[str]
    pull: subprocess.CompletedProcess[str]
    before: dict[str, dict[str, str]]
    after: dict[str, dict[str, str]]
    pulled: dict[str, dict[str, str]]
    character: Path
    sent: list[subprocess.CompletedProcess[str]]
    kept: dict[str, dict[str, str]]
    rendered: subprocess.CompletedProcess[str]
    report: str
    described: list[subprocess.CompletedProcess[str]]
    suggestions: list[str]
    accepted: subprocess.CompletedProcess[str]
    brief: str

    @classmethod
    def containers(cls) -> dict[str, dict[str, str]]:
        listing = cls.server.run(
            "docker", "compose", "--project-directory", STACK, "ps", "--all", "--format", "json"
        )
        return {entry["Service"]: entry for entry in map(json.loads, listing.splitlines())}

    @classmethod
    def setUpClass(cls) -> None:
        deployment = Deployment(cls.addClassCleanup)
        image = os.environ["ANIMONIO_APP_IMAGE"]
        cls.version = image.rsplit(":", 1)[1]
        tags = [f"{REPOSITORY}:{cls.version}", f"{REPOSITORY}:{PREVIOUS_VERSION}"]
        for tag in tags:
            docker("image", "tag", image, tag)
        cls.addClassCleanup(lambda: docker("image", "rm", *tags))
        base_image, digest = SUPPORTED[HOST]
        cls.server = start_server(
            HOST, f"{base_image}@sha256:{digest}", deployment.public_key, cls.addClassCleanup
        )
        archive = deployment.workspace / "app.tar"
        docker("image", "save", "--output", str(archive), *tags)
        docker("cp", str(archive), f"{cls.server.container}:{ARCHIVE}")
        archive.unlink()
        variables = {
            **GROUP_VARS,
            "animonio_llm_enabled": True,
            "animonio_cubism_enabled": True,
            "animonio_image_repository": REPOSITORY,
            "animonio_image_source": "load",
            "animonio_image_archive": ARCHIVE,
        }
        current = deployment.inventory(
            "current", [cls.server], variables, {"animonio_version": cls.version}
        )
        rollback = deployment.inventory(
            "rollback", [cls.server], variables, {"animonio_version": PREVIOUS_VERSION}
        )
        cls.first = deployment.deploy(current)
        cls.before = cls.containers()
        cls.second = deployment.deploy(current)
        cls.rollback = deployment.deploy(rollback)
        cls.after = cls.containers()
        cls.publish_to_local_registry()
        pulled = deployment.inventory(
            "pulled",
            [cls.server],
            {
                **GROUP_VARS,
                "animonio_llm_enabled": True,
                "animonio_cubism_enabled": True,
                "animonio_image_repository": PULLED_REPOSITORY,
                "animonio_image_source": "pull",
            },
            {"animonio_version": cls.version},
        )
        cls.pull = deployment.deploy(pulled)
        cls.pulled = cls.containers()
        cls.write_character()
        cls.sent = [
            deployment.make("character-deploy", pulled, f"CHARACTER={cls.character.name}")
            for _ in range(2)
        ]
        cls.kept = cls.containers()
        cls.render_example()
        cls.describe_twice()

    # Exception: make mounts the checkout, so the character lives there for the run,
    # and a .gitignore of its own hides it from git.
    @classmethod
    def write_character(cls) -> None:
        store = ROOT / "characters"
        cls.character = store / f"deploy-test-{uuid.uuid4().hex[:12]}"
        cls.addClassCleanup(shutil.rmtree, cls.character, ignore_errors=True)
        write_character(store, cls.character.name, definition(), EVERY_LAYER)
        (cls.character / ".gitignore").write_text("*\n", encoding="utf-8")
        (cls.character / "photo.jpg").write_bytes(b"stays on the workstation")
        freeze(load(store, cls.character.name))

    @classmethod
    def worker(cls, *command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["docker", "exec", cls.server.container, *COMPOSE, "exec", "-T", "worker", *command],
            capture_output=True,
            check=False,
            text=True,
        )

    @classmethod
    def describe_twice(cls) -> None:
        characters = f"{RENDERS}/characters"
        describe = (
            *("animonio", "character", "describe", "--characters", characters),
            *("--engines", "/etc/animonio/engines.yml", "--kind", "generation"),
            *("--canvas", "512x512", "--candidates", "2", "--seed", "7"),
            *("--voice", "speech/kokoro/af_heart", "blue-owl", DESCRIPTION),
        )
        suggestion = f"{characters}/blue-owl/suggestion.yml"
        cls.described = []
        cls.suggestions = []
        for _ in range(2):
            cls.described.append(cls.worker(*describe))
            cls.suggestions.append(cls.worker("cat", suggestion).stdout)
        cls.accepted = cls.worker(
            "animonio", "character", "accept", "--characters", characters, "blue-owl"
        )
        cls.brief = cls.worker("cat", f"{characters}/blue-owl/generation.yml").stdout

    @classmethod
    def render_example(cls) -> None:
        docker("cp", str(EXAMPLE), f"{cls.server.container}:{SHIPPED}")
        cls.server.run(*COMPOSE, "exec", "-T", "worker", "mkdir", "-p", RENDERS)
        cls.server.run(*COMPOSE, "cp", SHIPPED, f"worker:{INPUT}")
        output = f"{RENDERS}/out/example.mp4"
        cls.rendered = subprocess.run(
            [
                *("docker", "exec", cls.server.container, *COMPOSE, "exec", "-T", "worker"),
                *("animonio", "render", "--engines", "/etc/animonio/engines.yml"),
                *("--characters", f"{RENDERS}/characters", "--work", f"{RENDERS}/work"),
                *("--workers", "2", "--output", output, f"{INPUT}/project.yml"),
            ],
            capture_output=True,
            check=False,
            text=True,
        )
        report = output.removesuffix(".mp4") + ".render.json"
        cls.report = cls.server.run(*COMPOSE, "exec", "-T", "worker", "cat", report)

    @classmethod
    def publish_to_local_registry(cls) -> None:
        cls.server.run("docker", "run", "--detach", "--publish", "127.0.0.1:5000:5000", REGISTRY)
        reference = f"{PULLED_REPOSITORY}:{cls.version}"
        cls.server.run("docker", "image", "tag", f"{REPOSITORY}:{cls.version}", reference)
        for _ in range(REGISTRY_ATTEMPTS):
            push = subprocess.run(
                ["docker", "exec", cls.server.container, "docker", "image", "push", reference],
                capture_output=True,
                check=False,
                text=True,
            )
            if push.returncode == 0:
                break
            time.sleep(1)
        else:
            message = f"the local registry refused the push: {push.stderr.strip()}"
            raise RuntimeError(message)
        cls.server.run("docker", "image", "rm", reference)

    def test_first_deploy_returns_with_every_service_healthy(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stdout[-4000:])
        self.assertEqual(sorted(self.before), ["llm", "speech", "worker"])
        for service, container in self.before.items():
            with self.subTest(service=service):
                self.assertEqual((container["State"], container["Health"]), ("running", "healthy"))

    def test_second_deploy_changes_nothing(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stdout[-4000:])
        self.assertEqual(recap(self.second.stdout)[HOST]["changed"], 0)

    def test_worker_runs_the_vault_version_loaded_from_the_unreachable_registry(self) -> None:
        self.assertEqual(self.before["worker"]["Image"], f"{REPOSITORY}:{self.version}")

    def test_stack_directory_holds_its_configuration_and_the_characters_directory(self) -> None:
        names = self.server.run(
            *("find", STACK, "-mindepth", "1", "-not", "-path", f"{CHARACTERS}/*"),
            *("-printf", "%P\n"),
        ).split()
        self.assertEqual(
            sorted(names), [".env", "characters", "compose.yml", "config", "config/engines.yml"]
        )

    def test_character_deploy_brings_only_the_frozen_versions(self) -> None:
        self.assertEqual(self.sent[0].returncode, 0, self.sent[0].stdout[-4000:])
        frozen = [path for path in (self.character / "v1").rglob("*") if path.is_file()]
        self.assertTrue(frozen)
        listing = self.server.run(
            "find", CHARACTERS, "-type", "f", "-printf", "%P %m %u %g\n"
        ).splitlines()
        self.assertEqual(
            sorted(listing),
            sorted(
                f"{path.relative_to(self.character.parent).as_posix()} 644 root root"
                for path in frozen
            ),
        )

    def test_a_second_character_deploy_changes_nothing(self) -> None:
        self.assertEqual(self.sent[1].returncode, 0, self.sent[1].stdout[-4000:])
        self.assertEqual(recap(self.sent[1].stdout)[HOST]["changed"], 0)

    def test_the_running_worker_reads_the_character_without_a_restart(self) -> None:
        self.assertEqual(
            {service: container["ID"] for service, container in self.kept.items()},
            {service: container["ID"] for service, container in self.pulled.items()},
        )
        manifest = Path(self.character.name) / "v1" / "manifest.yml"
        read = self.worker("cat", f"/usr/share/animonio/characters/{manifest.as_posix()}")
        self.assertEqual(read.returncode, 0, read.stderr)
        self.assertEqual(
            read.stdout, (self.character.parent / manifest).read_text(encoding="utf-8")
        )

    def test_the_engines_file_lets_rig_write_live2d_models_where_cubism_is_enabled(self) -> None:
        engines = yaml.safe_load(self.server.run("cat", f"{STACK}/config/engines.yml"))
        self.assertIsInstance(engines["cubism"], bool)
        self.assertTrue(engines["cubism"])

    def test_the_worker_renders_an_example_through_the_speech_service(self) -> None:
        self.assertEqual(self.rendered.returncode, 0, self.rendered.stderr[-4000:])
        report = json.loads(self.report)
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(report["verification"]["failures"], [])
        self.assertEqual({stage["status"] for stage in report["stages"]}, {"ran"})

    def test_the_worker_describes_a_character_through_the_llm_service(self) -> None:
        for described in self.described:
            with self.subTest(run=self.described.index(described)):
                self.assertEqual(described.returncode, 0, described.stderr[-4000:])
        self.assertEqual(self.suggestions[1], self.suggestions[0])
        self.assertEqual(self.accepted.returncode, 0, self.accepted.stderr[-4000:])
        self.assertIn(f"text: {DESCRIPTION}\n", self.brief)

    def test_env_file_is_readable_only_by_root(self) -> None:
        mode = self.server.run("stat", "--format", "%a %U %G", f"{STACK}/.env")
        self.assertEqual(mode.split(), ["600", "root", "root"])

    def test_version_change_recreates_only_the_app_services(self) -> None:
        self.assertEqual(self.rollback.returncode, 0, self.rollback.stdout[-4000:])
        self.assertEqual(self.after["worker"]["Image"], f"{REPOSITORY}:{PREVIOUS_VERSION}")
        self.assertNotEqual(self.after["worker"]["ID"], self.before["worker"]["ID"])
        self.assertEqual(self.after["speech"]["ID"], self.before["speech"]["ID"])
        self.assertEqual(self.after["llm"]["ID"], self.before["llm"]["ID"])

    def test_pull_source_runs_the_version_pulled_from_the_registry(self) -> None:
        self.assertEqual(self.pull.returncode, 0, self.pull.stdout[-4000:])
        worker = self.pulled["worker"]
        self.assertEqual(
            (worker["Image"], worker["Health"]), (f"{PULLED_REPOSITORY}:{self.version}", "healthy")
        )

    def test_rollback_returns_with_every_service_healthy(self) -> None:
        for service, container in self.after.items():
            with self.subTest(service=service):
                self.assertEqual((container["State"], container["Health"]), ("running", "healthy"))
