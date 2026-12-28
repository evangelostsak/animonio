import base64
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

import yaml

from animonio.spec.load import load
from animonio.stages.compose.acting.lively.files import Library
from animonio.stages.compose.build import compose
from animonio.stages.compose.inputs import Stores
from animonio.stages.speech.audio import encode
from animonio.stages.timeline.layout import Layout, write
from tests.image.containers import checked, image, offline
from tests.image.stages.media import TAKE, TOOLS, chord

IMAGES = re.compile(r'href="data:image/jpeg;base64,([^"]+)"')
TEXT = "Hi there, I am Max, and I love a good story."
PROJECT = {
    "format": {"width": 320, "height": 180, "fps": 30},
    "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "am_michael"}},
    "assets": {"bed": "music.mp3"},
    "music": {"asset": "bed"},
    "scenes": [
        {
            "id": "intro",
            "elements": [{"type": "text", "text": "Animonio", "enter": "rise"}],
            "lines": [
                {"id": "l01", "voice": "narrator", "text": TEXT, "hold": 1.5},
                {"id": "l02", "voice": "narrator", "text": TEXT},
            ],
        },
        {"id": "outro", "min_duration": 2.0},
    ],
}


def mux(root: Path, work: Path, output: Path, *audio: str) -> None:
    checked(
        root,
        "ffmpeg",
        *("-v", "error", "-i", str(work / "video.mp4"), "-i", str(work / "mix.wav")),
        *("-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"),
        *audio,
        str(output),
    )


def animonio(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return offline(image("ANIMONIO_APP_IMAGE"), root, "animonio", *arguments)


class VerifyCommandTest(unittest.TestCase):
    workspace: ClassVar[tempfile.TemporaryDirectory[str]]
    root: ClassVar[Path]
    laid: ClassVar[Layout]
    verified: ClassVar[subprocess.CompletedProcess[str]]
    cut: ClassVar[subprocess.CompletedProcess[str]]
    strict: ClassVar[subprocess.CompletedProcess[str]]
    sheet: ClassVar[subprocess.CompletedProcess[str]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        cls.root = root = Path(cls.workspace.name)
        project, work, characters = root / "project.yml", root / "work", root / "characters"
        project.write_text(yaml.safe_dump(PROJECT), encoding="utf-8")
        chord(root / "music.mp3")
        (work / "takes").mkdir(parents=True)
        characters.mkdir()
        takes = {}
        for line in ("l01", "l02"):
            (work / "takes" / f"{line}.wav").write_bytes(encode(TAKE))
            takes[line] = {"take": f"takes/{line}.wav", "duration": TAKE.duration}
        (work / "takes.json").write_text(json.dumps(takes), encoding="utf-8")
        cls.laid = write(load(project), work).layout
        compose(load(project), root, Stores(characters, root, Library(None)), work, TOOLS)
        checked(root, "animonio", "video", "--workers", "2", "--work", str(work), str(project))
        checked(root, "animonio", "mix", "--work", str(work), str(project))
        mux(root, work, root / "out.mp4")
        mux(root, work, root / "cut.mp4", "-af", "atrim=end=2")
        cls.verified = animonio(
            root, "verify", "--work", str(work), str(root / "out.mp4"), str(project)
        )
        cls.cut = animonio(root, "verify", "--work", str(work), str(root / "cut.mp4"), str(project))
        strict = root / "strict.yml"
        limits = {"verification": {"warn_silence": 2.0}}
        targets = {"loudness": {"integrated_lufs": -30.0, "true_peak_dbtp": -1.5}}
        strict.write_text(yaml.safe_dump({**PROJECT, **limits, **targets}), encoding="utf-8")
        cls.strict = animonio(
            root, "verify", "--work", str(work), str(root / "out.mp4"), str(strict)
        )
        sheet = ["sheet", "--work", str(work), "--output", str(root / "sheet.svg")]
        cls.sheet = animonio(root, *sheet, str(root / "out.mp4"), str(project))

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    def test_a_rendered_and_mixed_video_verifies_with_its_measurements(self) -> None:
        video = self.root / "out.mp4"
        self.assertEqual(self.verified.returncode, 0, self.verified.stderr)
        reported = self.verified.stdout.splitlines()
        frames = self.laid.frames
        self.assertEqual(
            reported[0],
            f"{video}: video h264 320x180 at 30/1 fps, {frames} frames, {frames / 30:.3f} s",
        )
        self.assertIn(
            f"{video}: determinism: 5 sampled frames compared after seeking forward and backward",
            reported,
        )
        self.assertEqual(reported[-1], f"{video}: verified")

    def test_the_hold_after_the_first_line_warns_as_a_stretch_without_speech(self) -> None:
        warned = self.verified.stderr.splitlines()
        self.assertEqual(len(warned), 1, warned)
        self.assertRegex(
            warned[0],
            r": warning: no speech from \d+\.\d\d s to \d+\.\d\d s, 1\.\d\d s, longer than 1\.2 s$",
        )

    def test_audio_cut_short_fails_the_video(self) -> None:
        self.assertEqual(self.cut.returncode, 1)
        self.assertIn(": failed: audio lasts 2.0", self.cut.stderr)
        self.assertNotIn("verified", self.cut.stdout)

    def test_the_project_sets_the_loudness_target_and_the_speech_thresholds(self) -> None:
        self.assertEqual(self.strict.returncode, 1)
        self.assertRegex(
            self.strict.stderr,
            r"^\S+: failed: integrated loudness -1\d\.\d LUFS misses -30\.0 LUFS "
            r"by more than 1 LU\n$",
        )

    def test_the_sheet_has_a_jpeg_thumbnail_per_line(self) -> None:
        output = self.root / "sheet.svg"
        self.assertEqual(self.sheet.returncode, 0, self.sheet.stderr)
        self.assertEqual(self.sheet.stdout, f"{output}: 2 lines\n")
        thumbnails = IMAGES.findall(output.read_text(encoding="utf-8"))
        self.assertEqual(len(thumbnails), 2)
        for encoded in thumbnails:
            self.assertTrue(base64.b64decode(encoded).startswith(b"\xff\xd8"))
