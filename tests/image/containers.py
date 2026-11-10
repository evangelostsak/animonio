import os
import subprocess
from pathlib import Path


def image(variable: str) -> str:
    return os.environ[variable]


def mounted(image_name: str, directory: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--volume",
            f"{directory}:{directory}",
            image_name,
            *arguments,
        ],
        capture_output=True,
        check=False,
        text=True,
    )


def offline(
    image_name: str, directory: Path, entrypoint: str, *arguments: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--volume",
            f"{directory}:{directory}",
            "--entrypoint",
            entrypoint,
            image_name,
            *arguments,
        ],
        capture_output=True,
        check=False,
        text=True,
    )


def checked(directory: Path, entrypoint: str, *arguments: str) -> str:
    result = offline(image("ANIMONIO_APP_IMAGE"), directory, entrypoint, *arguments)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout


def run(image_name: str, entrypoint: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "run", "--rm", "--entrypoint", entrypoint, image_name, *arguments],
        capture_output=True,
        check=False,
        text=True,
    )
