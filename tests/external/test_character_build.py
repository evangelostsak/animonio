import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT

MODEL = "character.glb"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CharacterBuildTest(unittest.TestCase):
    def test_the_scripts_of_the_dummies_write_the_committed_models_byte_for_byte(self) -> None:
        for character in ("dummy", "companions/dummy"):
            with self.subTest(character=character), tempfile.TemporaryDirectory() as directory:
                workspace = Path(directory)
                model = Path("characters") / character / "model"
                shutil.copytree(
                    ROOT / model, workspace / model, ignore=shutil.ignore_patterns(MODEL)
                )
                (workspace / "cache").mkdir()
                for name in ("Makefile", "cache/hosts.txt"):
                    shutil.copy(ROOT / name, workspace / name)
                result = subprocess.run(
                    [
                        *("make", "--no-print-directory", "character-build"),
                        f"CHARACTER={character}",
                    ],
                    cwd=workspace,
                    capture_output=True,
                    check=False,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr[-4000:])
                self.assertEqual(digest(workspace / model / MODEL), digest(ROOT / model / MODEL))
