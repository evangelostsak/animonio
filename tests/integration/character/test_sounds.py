import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT

SOUNDS = ROOT / "characters" / "companions" / "dummy" / "sounds"


class SoundsTest(unittest.TestCase):
    def test_the_public_script_writes_the_committed_sounds_byte_for_byte(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run([sys.executable, str(SOUNDS / "build.py"), directory], check=True)
            made = {path.name: path.read_bytes() for path in Path(directory).iterdir()}
        committed = {path.name: path.read_bytes() for path in SOUNDS.glob("*.wav")}
        self.assertEqual(made.keys(), {"bark.wav", "whine.wav", "howl.wav"})
        self.assertTrue(made == committed)
