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

    def test_wheel_installs_into_a_clean_environment_and_runs(self) -> None:
        environment = Path(self.workspace.name) / "venv"
        venv.create(environment, with_pip=True)
        subprocess.run(
            [str(environment / "bin" / "pip"), "install", "--no-index", str(self.wheel)],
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
