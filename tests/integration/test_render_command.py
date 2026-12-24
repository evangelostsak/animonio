import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from animonio.character.freeze import freeze
from animonio.character.load import load
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, write_character

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"
PROJECT = {
    "format": {"width": 64, "height": 48, "fps": 10},
    "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
    "characters": {"max": {"ref": "max@v1", "voice": "narrator"}},
    "scenes": [
        {
            "id": "intro",
            "elements": [{"type": "character", "character": "max"}],
            "lines": [{"id": "intro-1", "speaker": "max", "text": "Hi, I am Max."}],
        }
    ],
}
ENGINES = {
    "engines": {
        "speech": {
            "url": "http://127.0.0.1:9",
            "timeout": 5,
            "models": {"kokoro": "speaches-ai/Kokoro-82M-v1.0-ONNX", "whisper": "tiny"},
        }
    },
    "transcription": {"engine": "speech", "model": "whisper"},
}


class RenderCommandTest(unittest.TestCase):
    root: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.store = self.root / "characters"
        write_character(self.store, "max", definition(layer_format="svg"), EVERY_LAYER)
        freeze(load(self.store, "max"))
        self.project = self.root / "project.yml"
        self.project.write_text(yaml.safe_dump(PROJECT), encoding="utf-8")
        (self.root / "engines.yml").write_text(yaml.safe_dump(ENGINES), encoding="utf-8")
        self.output = self.root / "out" / "intro.mp4"

    def render(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                str(CONSOLE_SCRIPT),
                "render",
                *("--engines", str(self.root / "engines.yml"), "--characters", str(self.store)),
                *("--work", str(self.root / "work"), "--workers", "1"),
                *("--output", str(self.output), str(self.project)),
            ],
            capture_output=True,
            check=False,
            text=True,
        )

    def failed(self, problem: str) -> None:
        result = self.render()
        log = self.root / "work" / "logs" / "validate.log"
        report = self.output.with_suffix(".render.json")
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        self.assertEqual(
            result.stderr.splitlines(),
            [
                problem,
                f"{self.project}: validate failed; log: {log}",
                f"{self.output}: not delivered; report {report}",
            ],
        )
        self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["status"], "failed")
        self.assertFalse(self.output.exists())

    def test_rendering_fails_on_a_character_version_that_is_not_frozen(self) -> None:
        missing = {**PROJECT, "characters": {"max": {"ref": "max@v2", "voice": "narrator"}}}
        self.project.write_text(yaml.safe_dump(missing), encoding="utf-8")
        self.failed(f"{self.store / 'max' / 'v2'}: is missing, so max@v2 is not frozen")

    def test_rendering_fails_on_a_frozen_file_that_no_longer_matches_its_hash(self) -> None:
        layer = self.store / "max" / "v1" / "layers" / "mouth" / "a.svg"
        layer.chmod(0o644)
        layer.write_text("<svg/>", encoding="utf-8")
        self.failed(f"{layer}: no longer matches its hash in manifest.yml")
