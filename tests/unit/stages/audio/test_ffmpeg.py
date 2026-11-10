import tempfile
import unittest
from pathlib import Path

from animonio.stages.audio.ffmpeg import FFmpegError, run
from tests.unit.stages.audio.fakes import FakeFFmpeg
from tests.unit.stages.render.fakes import absent


class RunTest(unittest.TestCase):
    directory: Path
    fake: FakeFFmpeg

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.fake = self.enterContext(FakeFFmpeg(self.directory / "bin"))

    def failure(self) -> str:
        with self.assertRaises(FFmpegError) as raised:
            run(["-i", "bed.mp3", "-f", "null", "-"])
        return str(raised.exception)

    def test_every_run_shares_its_options_and_returns_the_standard_error(self) -> None:
        self.fake.plan("Summary: I: -16.0 LUFS \xff\n", 0)
        self.assertEqual(run(["-i", "mix.wav", "-f", "null", "-"]), "Summary: I: -16.0 LUFS �\n")
        options = ["-hide_banner", "-nostdin", "-nostats", "-y"]
        self.assertEqual(self.fake.calls, [[*options, "-i", "mix.wav", "-f", "null", "-"]])

    def test_a_failed_run_reports_its_status_and_last_message_line(self) -> None:
        stderr = "Input #0, mp3, from 'bed.mp3':\nError opening input file bed.mp3.\n"
        self.fake.plan(f"{stderr}  Invalid data \xff  \n\n", 183)
        self.assertEqual(self.failure(), "ffmpeg exited with status 183: Invalid data �")

    def test_a_failed_run_without_a_message_reports_its_status(self) -> None:
        self.fake.plan(" \n", 1)
        self.assertEqual(self.failure(), "ffmpeg exited with status 1")

    def test_a_missing_executable_is_reported(self) -> None:
        with absent(self.directory / "empty"):
            self.assertEqual(self.failure(), "cannot run ffmpeg: No such file or directory")
