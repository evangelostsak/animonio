import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml

from animonio.maintenance.workspace import create
from tests.repository import ROOT, cache_host_arguments, cache_variable

TARGET_CONTEXT = ROOT / "tests" / "deploy" / "target"
SERVER_AUTHORITY = "/usr/local/share/ca-certificates/animonio-cache.crt"
BOOT_TIMEOUT_SECONDS = 300
OUTPUT_TAIL = 4000
SUPPORTED = {
    "debian-13": (
        "debian:trixie-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad"
    ),
    # Exception: image stays below 24.10, because it stands for servers that run Ubuntu 24.04.
    "ubuntu-24-04": (
        "ubuntu:24.04@sha256:fe81560990fae86dc4743202b2cb4d3df98d0bcf949173cecef15ce1127ef852"
    ),
    # Exception: image stays below 26.10, because it stands for servers that run Ubuntu 26.04.
    "ubuntu-26-04": (
        "ubuntu:26.04@sha256:6a06111c3b0a8600feadb270aec771dc239bf407b25625f93f44ab00e11f4d3c"
    ),
}
BOOKWORM = (
    "debian:bookworm-slim@sha256:99c0b25c46d0214d5a2091092e7908907dcaecd6a962cde0ac700acee222b6f3"
)
UNSUPPORTED = {"debian-12": BOOKWORM}
GROUP_VARS = {
    "ansible_connection": "ssh",
    "ansible_user": "animonio",
    "ansible_become": True,
    "ansible_ssh_common_args": "-o UserKnownHostsFile={{ inventory_dir }}/known-hosts",
    "animonio_gpu": False,
    "animonio_comfyui_models": [],
    "animonio_llm_enabled": False,
    "animonio_cubism_enabled": False,
    "docker_version": "29.9.2",
    "docker_compose_version": "5.6.1",
    "docker_log_max_size": "10m",
    "docker_log_max_file": 5,
    "animonio_download_cache": cache_variable(),
}
Cleanup = Callable[[Callable[[], object]], None]


def docker(*arguments: str, stdin: str | None = None) -> str:
    result = subprocess.run(
        ["docker", *arguments],
        capture_output=True,
        check=False,
        input=stdin,
        text=True,
    )
    if result.returncode != 0:
        message = (
            f"docker {' '.join(arguments[:2])} exited with status {result.returncode}:\n"
            f"{result.stderr[-OUTPUT_TAIL:]}"
        )
        raise RuntimeError(message)
    return result.stdout


@dataclass(frozen=True)
class Server:
    host: str
    container: str
    address: str
    host_key: str

    def run(self, *command: str) -> str:
        return docker("exec", self.container, *command)


def cache_trust() -> list[str]:
    authority = os.environ["ANIMONIO_CACHE_AUTHORITY"]
    return ["--volume", f"{authority}:{SERVER_AUTHORITY}:ro"] if authority else []


def start_server(host: str, base_image: str, public_key: str, cleanup: Cleanup) -> Server:
    image = f"animonio/deploy-target:{host}"
    docker(
        *("build", *cache_host_arguments(), "--build-arg", f"BASE_IMAGE={base_image}"),
        *("--tag", image, str(TARGET_CONTEXT)),
    )
    container = docker(
        "run",
        *cache_host_arguments(),
        *cache_trust(),
        "--detach",
        "--privileged",
        "--cgroupns=host",
        "--volume",
        "/sys/fs/cgroup:/sys/fs/cgroup:rw",
        "--volume",
        "/var/lib/docker",
        "--volume",
        "/var/lib/containerd",
        "--tmpfs",
        "/run",
        "--tmpfs",
        "/run/lock",
        image,
    ).strip()
    cleanup(lambda: docker("rm", "--force", "--volumes", container))
    subprocess.run(
        ["docker", "exec", container, "systemctl", "is-system-running", "--wait"],
        capture_output=True,
        check=False,
        timeout=BOOT_TIMEOUT_SECONDS,
    )
    if cache_trust():
        docker(
            *("exec", container, "sh", "-c"),
            "if command -v update-ca-certificates; then update-ca-certificates; fi",
        )
    docker(
        "exec",
        "--interactive",
        container,
        "install",
        "--mode=0600",
        "--owner=animonio",
        "--group=animonio",
        "/dev/stdin",
        "/home/animonio/.ssh/authorized_keys",
        stdin=public_key,
    )
    networks = json.loads(docker("inspect", container))[0]["NetworkSettings"]["Networks"]
    address = networks["bridge"]["IPAddress"]
    host_key = docker("exec", container, "cat", "/etc/ssh/ssh_host_ed25519_key.pub").split()
    return Server(host, container, address, f"{address} {host_key[0]} {host_key[1]}")


class SshAgent:
    def __init__(self, directory: Path) -> None:
        self.socket = directory / "agent.sock"
        output = subprocess.run(
            ["ssh-agent", "-a", str(self.socket)], capture_output=True, check=True, text=True
        ).stdout
        match = re.search(r"SSH_AGENT_PID=(\d+)", output)
        if match is None:
            message = f"ssh-agent printed no pid: {output}"
            raise RuntimeError(message)
        self.pid = match.group(1)

    def add(self, key: Path) -> None:
        subprocess.run(
            ["ssh-add", str(key)],
            capture_output=True,
            check=True,
            env={**os.environ, "SSH_AUTH_SOCK": str(self.socket)},
        )

    def require_reachable_from(self, image: str) -> None:
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--volume",
                f"{self.socket}:/run/ssh-agent.sock",
                "--env",
                "SSH_AUTH_SOCK=/run/ssh-agent.sock",
                "--entrypoint",
                "ssh-add",
                image,
                "-l",
            ],
            capture_output=True,
            check=False,
            text=True,
        )
        if result.returncode != 0:
            message = (
                f"the controller cannot use the SSH agent ({result.stderr.strip()}); "
                "ssh-agent only serves its own user and root, "
                "so run make test-deploy outside a user-namespace sandbox"
            )
            raise RuntimeError(message)

    def stop(self) -> None:
        subprocess.run(
            ["ssh-agent", "-k"],
            capture_output=True,
            check=True,
            env={**os.environ, "SSH_AGENT_PID": self.pid},
        )


class Deployment:
    def __init__(self, cleanup: Cleanup) -> None:
        (ROOT / "build").mkdir(exist_ok=True)
        scratch = tempfile.TemporaryDirectory(dir=ROOT / "build")
        cleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        workspace = tempfile.TemporaryDirectory()
        cleanup(workspace.cleanup)
        self.workspace = Path(workspace.name)
        create(ROOT, self.workspace)
        self.password = self.scratch / "vault-password"
        self.password.write_text("deploy test\n", encoding="utf-8")
        key = self.scratch / "id_ed25519"
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "deploy-test", "-f", str(key)],
            check=True,
        )
        self.public_key = key.with_suffix(".pub").read_text(encoding="utf-8")
        agent_directory = tempfile.TemporaryDirectory()
        cleanup(agent_directory.cleanup)
        self.agent = SshAgent(Path(agent_directory.name))
        cleanup(self.agent.stop)
        self.agent.add(key)
        self.agent.require_reachable_from(os.environ["ANIMONIO_CONTROLLER_IMAGE"])

    def inventory(
        self,
        name: str,
        servers: list[Server],
        variables: dict[str, object],
        secrets: dict[str, object],
    ) -> str:
        directory = self.workspace / "inventories" / name
        group_vars = directory / "group_vars" / "animonio_servers"
        group_vars.mkdir(parents=True)
        hosts = {
            "animonio_servers": {
                "hosts": {server.host: {"ansible_host": server.address} for server in servers},
                "children": {"gpu_servers": {"hosts": None}},
            }
        }
        (directory / "hosts.yml").write_text(yaml.safe_dump(hosts), encoding="utf-8")
        (group_vars / "main.yml").write_text(yaml.safe_dump(variables), encoding="utf-8")
        if secrets:
            vault = group_vars / "vault.yml"
            vault.write_text(yaml.safe_dump(secrets), encoding="utf-8")
            subprocess.run(
                [
                    str(Path(sys.executable).parent / "ansible-vault"),
                    "encrypt",
                    "--vault-password-file",
                    str(self.password),
                    str(vault),
                ],
                capture_output=True,
                check=True,
            )
        (directory / "known-hosts").write_text(
            "".join(f"{server.host_key}\n" for server in servers), encoding="utf-8"
        )
        return name

    def deploy(self, inventory: str, *variables: str) -> subprocess.CompletedProcess[str]:
        return self.make("deploy", inventory, *variables)

    def make(
        self, target: str, inventory: str, *variables: str
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                "make",
                "--no-print-directory",
                target,
                f"WORKSPACE={self.workspace}",
                f"INVENTORY={inventory}",
                f"VAULT_PASSWORD_FILE={self.password}",
                f"SSH_AUTH_SOCK={self.agent.socket}",
                *variables,
            ],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            text=True,
        )
