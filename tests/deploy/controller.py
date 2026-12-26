import os
import subprocess
from collections.abc import Callable

import yaml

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
Cleanup = Callable[[Callable[[], object]], None]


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


def up(*arguments: str) -> subprocess.CompletedProcess[str]:
    result = make("up", *arguments)
    if result.returncode != 0:
        message = f"{' '.join(result.args)} failed:\n{result.stdout[-4000:]}"
        raise RuntimeError(message)
    return result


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


def start_fresh(cleanup: Cleanup) -> None:
    cleanup(lambda: make("down", "PURGE=true"))
    stale = make("down", "PURGE=true")
    if stale.returncode != 0:
        message = f"the stale {PROJECT} project could not be removed: {stale.stdout}"
        raise RuntimeError(message)
