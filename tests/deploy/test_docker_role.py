import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from tests.deploy.servers import Server, SshAgent, recap, start_server
from tests.repository import ROOT

SUPPORTED = {
    "debian-13": (
        "debian:trixie-slim",
        "62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad",
    ),
    "ubuntu-24-04": (
        "ubuntu:24.04",
        "fe81560990fae86dc4743202b2cb4d3df98d0bcf949173cecef15ce1127ef852",
    ),
    "ubuntu-26-04": (
        "ubuntu:26.04",
        "6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c",
    ),
}
UNSUPPORTED = {
    "debian-12": (
        "debian:bookworm-slim",
        "99c0b25c46d0214d5a2091092e7908907dcaecd6a962cde0ac700acee222b6f3",
    ),
}
GROUP_VARS = {
    "ansible_connection": "ssh",
    "ansible_user": "animonio",
    "ansible_become": True,
    "ansible_ssh_common_args": "-o UserKnownHostsFile={{ inventory_dir }}/known-hosts",
    "animonio_gpu": False,
    "docker_version": "29.9.2",
    "docker_compose_version": "5.6.1",
    "docker_log_max_size": "10m",
    "docker_log_max_file": 5,
}


def write_inventory(directory: Path, servers: list[Server]) -> str:
    directory.mkdir(parents=True)
    hosts = {
        "animonio_servers": {
            "hosts": {server.host: {"ansible_host": server.address} for server in servers},
            "children": {"gpu_servers": {"hosts": None}},
        }
    }
    (directory / "hosts.yml").write_text(yaml.safe_dump(hosts), encoding="utf-8")
    group_vars = directory / "group_vars"
    group_vars.mkdir()
    (group_vars / "animonio_servers.yml").write_text(yaml.safe_dump(GROUP_VARS), encoding="utf-8")
    (directory / "known-hosts").write_text(
        "".join(f"{server.host_key}\n" for server in servers), encoding="utf-8"
    )
    return directory.relative_to(ROOT).as_posix()


class DockerRoleTest(unittest.TestCase):
    workspace: tempfile.TemporaryDirectory[str]
    agent_directory: tempfile.TemporaryDirectory[str]
    agent: SshAgent
    servers: list[Server]
    unsupported: list[Server]
    first: subprocess.CompletedProcess[str]
    second: subprocess.CompletedProcess[str]
    rejected: subprocess.CompletedProcess[str]

    @classmethod
    def deploy(cls, inventory: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                "make",
                "--no-print-directory",
                "deploy",
                f"INVENTORY={inventory}",
                f"VAULT_PASSWORD_FILE={Path(cls.workspace.name) / 'vault-password'}",
                f"SSH_AUTH_SOCK={cls.agent.socket}",
            ],
            cwd=ROOT,
            capture_output=True,
            check=False,
            text=True,
        )

    @classmethod
    def setUpClass(cls) -> None:
        (ROOT / "build").mkdir(exist_ok=True)
        cls.workspace = tempfile.TemporaryDirectory(dir=ROOT / "build")
        cls.addClassCleanup(cls.workspace.cleanup)
        root = Path(cls.workspace.name)
        (root / "vault-password").write_text("deploy test\n", encoding="utf-8")
        key = root / "id_ed25519"
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "deploy-test", "-f", str(key)],
            check=True,
        )
        public_key = key.with_suffix(".pub").read_text(encoding="utf-8")
        cls.agent_directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.agent_directory.cleanup)
        cls.agent = SshAgent(Path(cls.agent_directory.name))
        cls.addClassCleanup(cls.agent.stop)
        cls.agent.add(key)
        cls.agent.require_reachable_from(os.environ["ANIMONIO_CONTROLLER_IMAGE"])
        cls.servers = [
            start_server(host, f"{image}@sha256:{digest}", public_key, cls.addClassCleanup)
            for host, (image, digest) in SUPPORTED.items()
        ]
        cls.unsupported = [
            start_server(host, f"{image}@sha256:{digest}", public_key, cls.addClassCleanup)
            for host, (image, digest) in UNSUPPORTED.items()
        ]
        supported_inventory = write_inventory(root / "supported", cls.servers)
        cls.first = cls.deploy(supported_inventory)
        cls.second = cls.deploy(supported_inventory)
        cls.rejected = cls.deploy(write_inventory(root / "unsupported", cls.unsupported))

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
