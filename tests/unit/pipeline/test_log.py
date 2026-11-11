import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path

from animonio.pipeline.log import Log, log_path, logged
from animonio.stages.audio.ffmpeg import FFmpegError


class LogTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name)

    def read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")

    def test_a_stage_log_lives_in_the_logs_folder(self) -> None:
        self.assertEqual(log_path(self.work, "lip-sync"), self.work / "logs" / "lip-sync.log")

    def test_a_new_log_starts_empty_and_every_write_ends_in_a_newline(self) -> None:
        path = log_path(self.work, "mix")
        Log(path).write("old run")
        log = Log(path)
        self.assertEqual(self.read(path), "")
        log.write("first")
        log.write("")
        log.write("second\n")
        log.write("é")
        self.assertEqual(self.read(path), "first\nsecond\né\n")

    def test_logged_ffmpeg_writes_every_command_and_what_it_printed(self) -> None:
        log = Log(log_path(self.work, "mix"))

        failed = "ffmpeg exited with status 1: Invalid data"

        def ffmpeg(arguments: Sequence[str]) -> str:
            if "broken.wav" in arguments:
                raise FFmpegError(failed, "Invalid data\n")
            return "Summary: I: -16.0 LUFS\n"

        run = logged(ffmpeg, log)
        self.assertEqual(run(["-i", "mix 1.wav", "-f", "null", "-"]), "Summary: I: -16.0 LUFS\n")
        with self.assertRaises(FFmpegError):
            run(["-i", "broken.wav"])
        self.assertEqual(
            self.read(log.path),
            "$ ffmpeg -i 'mix 1.wav' -f null -\nSummary: I: -16.0 LUFS\n$ ffmpeg -i broken.wav\n",
        )
