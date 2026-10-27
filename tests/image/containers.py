import os
import subprocess


def image(variable: str) -> str:
    return os.environ[variable]


def run(image_name: str, entrypoint: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "run", "--rm", "--entrypoint", entrypoint, image_name, *arguments],
        capture_output=True,
        check=False,
        text=True,
    )
