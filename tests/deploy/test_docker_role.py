import json
import subprocess
import unittest

from tests.deploy.servers import (
    GROUP_VARS,
    SUPPORTED,
    UNSUPPORTED,
    Deployment,
    Server,
    start_server,
)
from tests.repository import TERMINAL_UNITS, recap

# Exception: make deploy checks the inventory schema before TAGS narrows the play,
# so an inventory deployed with TAGS=docker still needs the app image variables.
VARIABLES = {
    **GROUP_VARS,
    "animonio_version": "0.1.0",
    "animonio_image_repository": "animonio.invalid/app",
    "animonio_image_source": "pull",
}


class DockerRoleTest(unittest.TestCase):
    deployment: Deployment
    servers: list[Server]
    first: subprocess.CompletedProcess[str]
    second: subprocess.CompletedProcess[str]
    rejected: subprocess.CompletedProcess[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.deployment = Deployment(cls.addClassCleanup)
        public_key = cls.deployment.public_key
        cls.servers = [
            start_server(host, f"{image}@sha256:{digest}", public_key, cls.addClassCleanup)
            for host, (image, digest) in SUPPORTED.items()
        ]
        unsupported = [
            start_server(host, f"{image}@sha256:{digest}", public_key, cls.addClassCleanup)
            for host, (image, digest) in UNSUPPORTED.items()
        ]
        supported = cls.deployment.inventory("supported", cls.servers, VARIABLES, {})
        cls.first = cls.deployment.deploy(supported, "TAGS=docker")
        cls.second = cls.deployment.deploy(supported, "TAGS=docker")
        rejected = cls.deployment.inventory("unsupported", unsupported, VARIABLES, {})
        cls.rejected = cls.deployment.deploy(rejected, "TAGS=docker")

    def test_first_deploy_installs_docker_over_ssh_on_every_supported_release(self) -> None:
        self.assertEqual(self.first.returncode, 0, self.first.stdout[-4000:])
        hosts = recap(self.first.stdout)
        self.assertEqual(sorted(hosts), sorted(SUPPORTED))
        for host, counts in hosts.items():
            with self.subTest(host=host):
                self.assertEqual((counts["unreachable"], counts["failed"]), (0, 0))
                self.assertGreater(counts["changed"], 0)

    def test_second_deploy_changes_nothing(self) -> None:
        self.assertEqual(self.second.returncode, 0, self.second.stdout[-4000:])
        for host, counts in recap(self.second.stdout).items():
            with self.subTest(host=host):
                self.assertEqual(counts["changed"], 0)

    def test_no_getty_or_console_setup_touches_the_hosts_terminals(self) -> None:
        for server in self.servers:
            with self.subTest(host=server.host):
                states = server.run(
                    "systemctl", "show", "--property=LoadState", "--value", *TERMINAL_UNITS
                )
                self.assertEqual(states.split(), ["masked"] * len(TERMINAL_UNITS))

    def test_docker_runs_the_requested_engine_and_compose_versions(self) -> None:
        for server in self.servers:
            with self.subTest(host=server.host):
                engine = server.run("docker", "version", "--format", "{{.Server.Version}}")
                self.assertEqual(engine.strip(), GROUP_VARS["docker_version"])
                compose = server.run("docker", "compose", "version", "--short")
                self.assertEqual(compose.strip(), GROUP_VARS["docker_compose_version"])

    def test_daemon_rotates_container_logs(self) -> None:
        for server in self.servers:
            with self.subTest(host=server.host):
                self.assertEqual(
                    json.loads(server.run("cat", "/etc/docker/daemon.json")),
                    {"log-driver": "json-file", "log-opts": {"max-size": "10m", "max-file": "5"}},
                )
                driver = server.run("docker", "info", "--format", "{{.LoggingDriver}}")
                self.assertEqual(driver.strip(), "json-file")

    def test_docker_packages_are_held_at_their_versions(self) -> None:
        for server in self.servers:
            with self.subTest(host=server.host):
                held = server.run("apt-mark", "showhold").split()
                self.assertLessEqual(
                    {"docker-ce", "docker-ce-cli", "docker-compose-plugin"}, set(held)
                )

    def test_unsupported_release_is_rejected_by_name(self) -> None:
        self.assertNotEqual(self.rejected.returncode, 0)
        self.assertIn("Debian bookworm is not supported", self.rejected.stdout)
