import tempfile
import unittest
from pathlib import Path

from animonio.stages.audio.ffmpeg import FFmpegError, run, version
from tests.unit.stages.audio.fakes import FakeFFmpeg
from tests.unit.stages.render.fakes import absent

PRINTED_VERSION = (
    "ffmpeg version 7.1.5-0+deb13u1 Copyright (c) 2000-2025 the FFmpeg developers\n"
    "built with gcc 14 (Debian 14.2.0-19)\n"
)


class RunTest(unittest.TestCase):
    directory: Path
    fake: FakeFFmpeg

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.fake = self.enterContext(FakeFFmpeg(self.directory / "bin"))

    def failure(self) -> FFmpegError:
        with self.assertRaises(FFmpegError) as raised:
            run(["-i", "bed.mp3", "-f", "null", "-"])
        return raised.exception

    def test_every_run_shares_its_options_and_returns_the_standard_error(self) -> None:
        self.fake.plan("Summary: I: -16.0 LUFS \xff\n", 0, "ignored\n")
        self.assertEqual(run(["-i", "mix.wav", "-f", "null", "-"]), "Summary: I: -16.0 LUFS �\n")
        options = ["-hide_banner", "-nostdin", "-nostats", "-y"]
        self.assertEqual(self.fake.calls, [[*options, "-i", "mix.wav", "-f", "null", "-"]])

    def test_a_failed_run_reports_its_status_and_last_message_line_and_keeps_its_output(
        self,
    ) -> None:
        stderr = "Input #0, mp3, from 'bed.mp3':\nError opening input file bed.mp3.\n"
        self.fake.plan(f"{stderr}  Invalid data \xff  \n\n", 183)
        failure = self.failure()
        self.assertEqual(str(failure), "ffmpeg exited with status 183: Invalid data �")
        self.assertEqual(failure.output, f"{stderr}  Invalid data �  \n\n")

    def test_a_failed_run_without_a_message_reports_its_status(self) -> None:
        self.fake.plan(" \n", 1)
        failure = self.failure()
        self.assertEqual(str(failure), "ffmpeg exited with status 1")
        self.assertEqual(failure.output, " \n")

    def test_a_missing_executable_is_reported(self) -> None:
        with absent(self.directory / "empty"):
            failure = self.failure()
        self.assertEqual(str(failure), "cannot run ffmpeg: No such file or directory")
        self.assertEqual(failure.output, "")


class VersionTest(unittest.TestCase):
    directory: Path
    fake: FakeFFmpeg

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.fake = self.enterContext(FakeFFmpeg(self.directory / "bin"))

    def test_the_version_is_the_word_after_ffmpeg_version(self) -> None:
        self.fake.plan("ignored\n", 0, PRINTED_VERSION)
        self.assertEqual(version(), "7.1.5-0+deb13u1")
        self.assertEqual(self.fake.calls, [["-version"]])
        self.fake.plan("", 0, "ffmpeg version 7.1\xff Copyright\n")
        self.assertEqual(version(), "7.1�")

    def test_output_without_a_version_fails(self) -> None:
        for printed in ("", f"built with gcc 14\n{PRINTED_VERSION}"):
            with self.subTest(printed=printed), self.assertRaises(FFmpegError) as raised:
                self.fake.plan("", 0, printed)
                version()
            self.assertEqual(str(raised.exception), "ffmpeg -version printed no version")

    def test_a_failed_version_query_fails_like_a_run(self) -> None:
        self.fake.plan("broken install\n", 1)
        with self.assertRaises(FFmpegError) as raised:
            version()
        self.assertEqual(str(raised.exception), "ffmpeg exited with status 1: broken install")
