import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT

BUILDS = (
    ("character-build", "CHARACTER=dummy", "characters/dummy/model"),
    ("character-build", "CHARACTER=companions/dummy", "characters/companions/dummy/model"),
    ("environment-build", "ENVIRONMENT=forest", "environments/forest/models"),
)


def digests(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in directory.rglob("*.glb")
    }


class ModelBuildTest(unittest.TestCase):
    def test_the_public_scripts_write_the_committed_models_byte_for_byte(self) -> None:
        for target, variable, folder in BUILDS:
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as directory:
                workspace = Path(directory)
                shutil.copytree(
                    ROOT / folder, workspace / folder, ignore=shutil.ignore_patterns("*.glb")
                )
                (workspace / "cache").mkdir()
                for name in ("Makefile", "cache/hosts.txt", "workspace.yml"):
                    shutil.copy(ROOT / name, workspace / name)
                result = subprocess.run(
                    ["make", "--no-print-directory", target, "WORKSPACE=.", variable],
                    cwd=workspace,
                    capture_output=True,
                    check=False,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr[-4000:])
                committed = digests(ROOT / folder)
                self.assertTrue(committed)
                self.assertEqual(digests(workspace / folder), committed)
