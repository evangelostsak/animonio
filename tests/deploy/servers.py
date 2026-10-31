import json
import os
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tests.repository import ROOT

TARGET_CONTEXT = ROOT / "tests" / "deploy" / "target"
BOOT_TIMEOUT_SECONDS = 300
RECAP = re.compile(
    r"^(?P<host>\S+)\s+: ok=(?P<ok>\d+)\s+changed=(?P<changed>\d+)\s+"
    r"unreachable=(?P<unreachable>\d+)\s+failed=(?P<failed>\d+)",
    re.MULTILINE,
)


def docker(*arguments: str, stdin: str | None = None) -> str:
    return subprocess.run(
        ["docker", *arguments],
        capture_output=True,
        check=True,
        input=stdin,
        text=True,
    ).stdout


@dataclass(frozen=True)
class Server:
    host: str
    container: str
    address: str
    host_key: str

    def run(self, *command: str) -> str:
        return docker("exec", self.container, *command)


def start_server(
    host: str, base_image: str, public_key: str, cleanup: Callable[[Callable[[], object]], None]
) -> Server:
    image = f"animonio/deploy-target:{host}"
    docker("build", "--build-arg", f"BASE_IMAGE={base_image}", "--tag", image, str(TARGET_CONTEXT))
    container = docker(
        "run",
        "--detach",
        "--privileged",
        "--cgroupns=host",
        "--volume",
        "/sys/fs/cgroup:/sys/fs/cgroup:rw",
        "--volume",
        "/var/lib/docker",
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


def recap(output: str) -> dict[str, dict[str, int]]:
    return {
        match["host"]: {key: int(match[key]) for key in ("ok", "changed", "unreachable", "failed")}
        for match in RECAP.finditer(output)
    }
