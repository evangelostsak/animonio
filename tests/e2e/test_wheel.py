import subprocess
import tempfile
import unittest
import venv
import zipfile
from pathlib import Path

from animonio import __version__
from tests.repository import ROOT


class WheelTest(unittest.TestCase):
    workspace: tempfile.TemporaryDirectory[str]
    wheel: Path

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        output = Path(cls.workspace.name)
        subprocess.run(
            ["uv", "build", "--wheel", "--out-dir", str(output)],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        (cls.wheel,) = output.glob("animonio-*.whl")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    def test_wheel_ships_the_package_and_its_type_marker(self) -> None:
        names = set(zipfile.ZipFile(self.wheel).namelist())
        self.assertIn("animonio/cli.py", names)
        self.assertIn("animonio/py.typed", names)
        self.assertFalse(any(name.startswith("tests/") for name in names))

    def test_wheel_ships_the_composition_sources_and_the_font(self) -> None:
        names = set(zipfile.ZipFile(self.wheel).namelist())
        static = "animonio/stages/compose/static"
        for name in (
            "index.html",
            "composition.css",
            "player.js",
            "fonts/noto-sans-regular.ttf",
            "fonts/ofl.txt",
        ):
            with self.subTest(name=name):
                self.assertIn(f"{static}/{name}", names)

    def test_wheel_installs_with_the_locked_dependencies_and_runs(self) -> None:
        environment = Path(self.workspace.name) / "venv"
        requirements = Path(self.workspace.name) / "requirements.txt"
        subprocess.run(
            [
                "uv",
                "export",
                "--frozen",
                "--no-dev",
                "--no-emit-project",
                "--format",
                "requirements.txt",
                "--output-file",
                str(requirements),
            ],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        venv.create(environment, with_pip=True)
        pip = str(environment / "bin" / "pip")
        subprocess.run(
            [pip, "install", "--require-hashes", "--requirement", str(requirements)],
            capture_output=True,
            check=True,
        )
        subprocess.run(
            [pip, "install", "--no-index", "--no-deps", str(self.wheel)],
            capture_output=True,
            check=True,
        )
        result = subprocess.run(
            [str(environment / "bin" / "animonio"), "--version"],
            capture_output=True,
            check=True,
            text=True,
        )
        self.assertEqual(result.stdout, f"animonio {__version__}\n")
