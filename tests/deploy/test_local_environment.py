import json
import os
import subprocess
import unittest

import yaml

from animonio import __version__
from tests.deploy.servers import recap
from tests.repository import ROOT

PROJECT = "animonio-deploy-test"
LOCAL_HOST = "controller"
LOCAL_VARIABLES = yaml.safe_load(
    (ROOT / "inventories" / "local" / "hosts.yml").read_text(encoding="utf-8")
)["animonio_servers"]["hosts"][LOCAL_HOST]
STACK = yaml.safe_load(
    (ROOT / "roles" / "animonio" / "vars" / "main.yml").read_text(encoding="utf-8")
)["animonio_stack_directory"]
PROJECT_LABEL = f"label=com.docker.compose.project={PROJECT}"


def environment() -> dict[str, str]:
    return {**os.environ, "COMPOSE_PROJECT_NAME": PROJECT}


def make(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=ROOT,
        env=environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        text=True,
    )


def run(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, cwd=ROOT, env=environment(), capture_output=True, check=False, text=True
    )


def in_controller(*command: str) -> subprocess.CompletedProcess[str]:
    return run("docker", "compose", "exec", "-T", "controller", *command)


def in_stack(*arguments: str) -> subprocess.CompletedProcess[str]:
    return in_controller("docker", "compose", "--project-directory", STACK, *arguments)


def project_resources() -> list[str]:
    containers = run("docker", "ps", "--all", "--filter", PROJECT_LABEL, "--format", "{{.Names}}")
    volumes = run("docker", "volume", "ls", "--filter", PROJECT_LABEL, "--format", "{{.Name}}")
    return sorted(containers.stdout.split() + volumes.stdout.split())


class LocalEnvironmentTest(unittest.TestCase):
    first: subprocess.CompletedProcess[str]
    second: subprocess.CompletedProcess[str]
    resources: list[str]
    engine: subprocess.CompletedProcess[str]
    services: subprocess.CompletedProcess[str]
    containers: dict[str, dict[str, str]]
    cli: subprocess.CompletedProcess[str]
    down: subprocess.CompletedProcess[str]
    remaining: list[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.addClassCleanup(lambda: make("down", "PURGE=true"))
        stale = make("down", "PURGE=true")
        if stale.returncode != 0:
            message = f"the stale {PROJECT} project could not be removed: {stale.stdout}"
            raise RuntimeError(message)
        cls.first = make("up")
        cls.second = make("up")
        cls.resources = project_resources()
        cls.engine = in_controller("docker", "version", "--format", "{{.Server.Version}}")
        cls.services = in_stack("config", "--services")
        listing = in_stack("ps", "--all", "--format", "json").stdout.splitlines()
        cls.containers = {entry["Service"]: entry for entry in map(json.loads, listing)}
        cls.cli = in_stack("exec", "-T", "worker", "animonio", "--version")
        cls.down = make("down", "PURGE=true")
        cls.remaining = project_resources()

    def test_first_run_deploys_the_local_inventory_into_a_fresh_controller(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stdout[-4000:])
        counts = recap(self.first.stdout)
        self.assertEqual(sorted(counts), [LOCAL_HOST])
        self.assertEqual((counts[LOCAL_HOST]["unreachable"], counts[LOCAL_HOST]["failed"]), (0, 0))
        self.assertGreater(counts[LOCAL_HOST]["changed"], 0)

    def test_second_run_changes_nothing(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stdout[-4000:])
        self.assertEqual(recap(self.second.stdout)[LOCAL_HOST]["changed"], 0)

    def test_controller_and_its_volumes_belong_to_their_own_project(self) -> None:
        self.assertEqual(
            self.resources,
            [f"{PROJECT}-controller-1", f"{PROJECT}_containerd-data", f"{PROJECT}_docker-data"],
        )

    def test_docker_runs_in_the_controller_at_the_local_inventory_version(self) -> None:
        self.assertEqual(self.engine.returncode, 0, self.engine.stderr)
        self.assertEqual(self.engine.stdout.strip(), LOCAL_VARIABLES["docker_version"])

    def test_every_application_service_is_healthy(self) -> None:
        self.assertEqual(self.services.returncode, 0, self.services.stderr)
        services = self.services.stdout.split()
        self.assertTrue(services)
        self.assertEqual(sorted(self.containers), sorted(services))
        for service, container in self.containers.items():
            with self.subTest(service=service):
                self.assertEqual((container["State"], container["Health"]), ("running", "healthy"))

    def test_worker_runs_the_animonio_cli(self) -> None:
        self.assertEqual(self.cli.returncode, 0, self.cli.stderr)
        self.assertEqual(self.cli.stdout, f"animonio {__version__}\n")

    def test_worker_runs_the_app_image_built_from_the_checkout(self) -> None:
        self.assertEqual(self.containers["worker"]["Image"], os.environ["ANIMONIO_APP_IMAGE"])

    def test_down_removes_the_controller_and_its_volumes(self) -> None:
        self.assertEqual(self.down.returncode, 0, self.down.stdout[-4000:])
        self.assertEqual(self.remaining, [])
