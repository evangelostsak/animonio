import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tests.deploy.servers import SUPPORTED, docker
from tests.repository import ROOT, repository_files

QUICK_START = ROOT / "docs" / "guides" / "start" / "quick-start.md"
INSTALL, FILM = re.findall(
    r"^```bash\n(.*?)^```", QUICK_START.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL
)
ADDRESS = "https://github.com/evangelostsak/animonio.git"
PROJECT = "animonio-quick-start-test"
TOOLS = (
    "docker --version",
    "docker compose version",
    "docker buildx version",
    "git --version",
    "make --version",
    "uv --version",
    "id --name --groups",
)
PREPARE = (
    "apt-get update && apt-get install --yes sudo "
    "&& useradd --create-home --shell /bin/bash ann "
    "&& echo 'ann ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/ann"
)
SHELL = ("bash", "-euo", "pipefail", "-c")
OUTPUT_TAIL = 4000


def installed(image: str) -> str:
    """Follows the first block of the quick start on a fresh system.

    Args:
        image: the container image of that system.

    Returns:
        What every tool prints in a new session afterwards.
    """
    container = docker("run", "--detach", "--rm", "--init", image, "sleep", "infinity").strip()
    try:
        docker("exec", container, *SHELL, PREPARE)
        ann = ("exec", "--user", "ann", "--workdir", "/home/ann", "--env", "USER=ann", container)
        docker(*ann, "bash", "--login", *SHELL[1:], INSTALL)
        return docker(*ann, "bash", "--login", *SHELL[1:], " && ".join(TOOLS))
    finally:
        docker("rm", "--force", container)


def folder_of_uv(kind: str) -> str:
    return subprocess.run(
        ["uv", kind, "dir"], capture_output=True, check=True, text=True
    ).stdout.strip()


class QuickStartTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "home"
        self.home.mkdir()
        self.published = Path(folder.name) / "published"
        kept = {
            name: value
            for name, value in os.environ.items()
            if name not in {"VIRTUAL_ENV", "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "WORKSPACE"}
        }
        self.environment = {
            **kept,
            "HOME": str(self.home),
            "UV_CACHE_DIR": folder_of_uv("cache"),
            "UV_PYTHON_INSTALL_DIR": folder_of_uv("python"),
            "COMPOSE_PROJECT_NAME": PROJECT,
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": f"url.{self.published.as_uri()}.insteadOf",
            "GIT_CONFIG_VALUE_0": ADDRESS,
        }

    def run_in(self, folder: Path, *command: str) -> str:
        result = subprocess.run(
            command,
            cwd=folder,
            env=self.environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            text=True,
        )
        self.assertEqual(result.returncode, 0, f"{command}:\n{result.stdout[-OUTPUT_TAIL:]}")
        return result.stdout

    def publish(self) -> None:
        for path in repository_files():
            copy = self.published / path.relative_to(ROOT)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy, follow_symlinks=False)
        person = {"NAME": "Ann Miller", "EMAIL": "ann@example.com"}
        for role in ("AUTHOR", "COMMITTER"):
            self.environment |= {f"GIT_{role}_{key}": value for key, value in person.items()}
        self.run_in(self.published, "git", "init", "--quiet")
        self.run_in(self.published, "git", "add", "--all")
        self.run_in(self.published, "git", "commit", "--quiet", "--message", "Publish")

    def remove(self) -> None:
        clone = self.home / "animonio"
        if not clone.is_dir():
            return
        head = self.run_in(clone, "git", "rev-parse", "--short=12", "HEAD").strip()
        self.run_in(clone, "make", "down", "PURGE=true")
        tags = docker("image", "ls", "--format", "{{.Repository}}:{{.Tag}}").split()
        mine = [tag for tag in tags if tag.startswith("animonio/") and tag.endswith(f"-{head}")]
        if mine:
            docker("image", "rm", *mine)

    def test_the_first_block_installs_every_tool_on_every_supported_system(self) -> None:
        with ThreadPoolExecutor() as pool:
            started = {name: pool.submit(installed, image) for name, image in SUPPORTED.items()}
        for name, answers in started.items():
            with self.subTest(system=name):
                self.assertIn("docker", answers.result().splitlines()[-1].split())

    def test_the_second_block_makes_the_film_that_the_page_describes(self) -> None:
        self.publish()
        self.addCleanup(self.remove)
        printed = self.run_in(self.home, *SHELL, FILM)
        self.assertRegex(printed, r"speaking-dummy\.mp4: verified; report \S+\.render\.json\n$")
        film = self.home / "animonio-workspace" / "videos" / "speaking-dummy.mp4"
        self.assertEqual(film.read_bytes()[4:8], b"ftyp")
        report = json.loads(film.with_suffix(".render.json").read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "succeeded")
