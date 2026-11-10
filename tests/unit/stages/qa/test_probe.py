import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path

from animonio.stages.qa.probe import FFprobe, Probed, ProbeError, Stream, probe, run
from tests.unit.stages.qa.fakes import FakeFFprobe, audio, described, video
from tests.unit.stages.render.fakes import absent

ENTRIES = "stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_packets,duration"


def answering(printed: str) -> FFprobe:
    def ffprobe(_: Sequence[str]) -> str:
        return printed

    return ffprobe


class RunTest(unittest.TestCase):
    directory: Path
    fake: FakeFFprobe

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.fake = self.enterContext(FakeFFprobe(self.directory / "bin"))

    def failure(self) -> str:
        with self.assertRaises(ProbeError) as raised:
            run(["out.mp4"])
        return str(raised.exception)

    def test_every_run_prints_only_errors_and_returns_the_standard_output(self) -> None:
        self.fake.plan('{"streams": []} \xff\n', "ignored\n", 0)
        self.assertEqual(run(["-of", "json", "out.mp4"]), '{"streams": []} �\n')
        self.assertEqual(self.fake.calls, [["-v", "error", "-of", "json", "out.mp4"]])

    def test_a_failed_run_reports_its_status_and_last_message_line(self) -> None:
        stderr = "first\nsecond\n  out.mp4: No such file or directory \xff \n\n"
        self.fake.plan("", stderr, 1)
        self.assertEqual(
            self.failure(), "ffprobe exited with status 1: out.mp4: No such file or directory �"
        )

    def test_a_failed_run_without_a_message_reports_its_status(self) -> None:
        self.fake.plan("", " \n", 2)
        self.assertEqual(self.failure(), "ffprobe exited with status 2")

    def test_a_missing_executable_is_reported(self) -> None:
        with absent(self.directory / "empty"):
            self.assertEqual(self.failure(), "cannot run ffprobe: No such file or directory")


class ProbeTest(unittest.TestCase):
    def test_the_streams_are_counted_packet_by_packet(self) -> None:
        calls: list[list[str]] = []

        def ffprobe(arguments: Sequence[str]) -> str:
            calls.append(list(arguments))
            return described(video(), audio())

        probed = probe(ffprobe, Path("out.mp4"))
        self.assertEqual(
            calls, [["-count_packets", "-show_entries", ENTRIES, "-of", "json", "out.mp4"]]
        )
        self.assertEqual(
            probed.of("video"),
            [
                Stream(
                    codec_type="video",
                    codec_name="h264",
                    width=64,
                    height=48,
                    r_frame_rate="10/1",
                    nb_read_packets=80,
                    duration=8.0,
                )
            ],
        )
        self.assertEqual(
            probed.of("audio"),
            [
                Stream(
                    codec_type="audio",
                    codec_name="aac",
                    width=None,
                    height=None,
                    r_frame_rate="0/0",
                    nb_read_packets=377,
                    duration=8.021333,
                )
            ],
        )
        self.assertEqual(Probed(streams=[]).of("video"), [])

    def test_a_description_without_streams_is_refused(self) -> None:
        for printed in ("", "{}", described({"codec_type": "video"})):
            with self.subTest(printed=printed), self.assertRaises(ProbeError) as raised:
                probe(answering(printed), Path("out.mp4"))
            self.assertEqual(
                str(raised.exception),
                "ffprobe described out.mp4 without the streams verification needs",
            )
