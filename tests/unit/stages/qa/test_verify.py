import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path

from animonio.spec.models import Project
from animonio.stages.audio.graph import ALONE, measuring
from animonio.stages.audio.loudness import Loudness
from animonio.stages.qa.checks import Findings
from animonio.stages.qa.verify import Tools, VerifyError, verify
from animonio.stages.timeline.layout import TimelineError
from tests.unit.stages.compose.studio import TIMELINE, document
from tests.unit.stages.qa.fakes import FakeCapture, FakeFFmpeg, audio, described, silences, video

DISCARDED = ["-map", "[out]", "-f", "null", "-"]
TIMES = [0.0, 2.0, 4.0, 5.9, 7.9]
MEASURED = (
    "video h264 64x48 at 10/1 fps, 80 frames, 8.000 s",
    "audio aac, 8.021 s",
    (
        "loudness -16.2 LUFS, true peak -1.6 dBTP; target -16.0 LUFS within 1 LU, "
        "ceiling -1.5 dBTP plus 0.5 dB"
    ),
    "speech: 1 stretches without it longer than 1.2 s outside scenes without lines",
    "determinism: 5 sampled frames compared after seeking forward and backward",
)


class VerifyTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name) / "work"
        (self.work / "stems").mkdir(parents=True)
        (self.work / "composition").mkdir()
        (self.work / "timeline.json").write_text(json.dumps(TIMELINE), encoding="utf-8")
        (self.work / "stems" / "voice.wav").write_bytes(b"RIFF")
        (self.work / "composition" / "index.html").write_text("<html></html>", encoding="utf-8")
        self.video = self.work / "out.mp4"
        self.video.write_bytes(b"mp4")
        self.ffmpeg = FakeFFmpeg(Loudness(-16.2, -1.6), silences((4.5, 8.0)))
        self.capture = FakeCapture()
        self.probed: list[list[str]] = []
        self.description = described(video(), audio())

    def ffprobe(self, arguments: Sequence[str]) -> str:
        self.probed.append(list(arguments))
        return self.description

    def verify(self) -> Findings:
        tools = Tools(self.ffmpeg, self.ffprobe, self.capture)
        return verify(Project.model_validate(document()), self.work, self.video, tools)

    def test_every_check_runs_on_the_video_the_voice_stem_and_the_composition(self) -> None:
        self.assertEqual(
            self.verify(),
            Findings(MEASURED, ("no speech from 4.50 s to 6.00 s, 1.50 s, longer than 1.2 s",), ()),
        )
        self.assertEqual(self.probed[0][-1], str(self.video))
        voice = str(self.work / "stems" / "voice.wav")
        self.assertEqual(
            self.ffmpeg.calls,
            [
                ["-i", str(self.video), "-filter_complex", measuring(ALONE), *DISCARDED],
                [
                    *("-i", voice, "-filter_complex"),
                    "[0:a]silencedetect=noise=-50.0dB:duration=1.2[out]",
                    *DISCARDED,
                ],
            ],
        )
        composition, snapshots = self.work / "composition", self.work / "verify"
        self.assertEqual(
            self.capture.calls,
            [
                (composition, TIMES, snapshots / "forward"),
                (composition, TIMES[::-1], snapshots / "backward"),
            ],
        )

    def test_a_frame_that_depends_on_the_seek_order_fails(self) -> None:
        self.capture = FakeCapture(differing=4.0)
        self.assertEqual(
            self.verify().failures,
            ("the frame at 4.000 s differs between seeking forward and backward",),
        )

    def test_a_video_without_audio_is_not_measured_for_loudness(self) -> None:
        self.description = described(video())
        found = self.verify()
        self.assertEqual(found.failures, ("0 audio streams, expected 1",))
        self.assertEqual(len(self.ffmpeg.calls), 1)
        self.assertEqual(found.measured[1], MEASURED[3])

    def test_a_missing_video_is_named_before_any_tool_runs(self) -> None:
        self.video.unlink()
        with self.assertRaises(VerifyError) as raised:
            self.verify()
        self.assertEqual(str(raised.exception), f"no video at {self.video}")
        self.assertEqual((self.probed, self.ffmpeg.calls, self.capture.calls), ([], [], []))

    def test_missing_inputs_name_the_stage_that_writes_them(self) -> None:
        index = self.work / "composition" / "index.html"
        index.unlink()
        with self.assertRaises(VerifyError) as raised:
            self.verify()
        self.assertEqual(
            str(raised.exception), f"no composition at {index}; run animonio compose first"
        )
        voice = self.work / "stems" / "voice.wav"
        voice.unlink()
        with self.assertRaises(VerifyError) as raised:
            self.verify()
        self.assertEqual(str(raised.exception), f"no voice stem at {voice}; run animonio mix first")
        (self.work / "timeline.json").unlink()
        with self.assertRaises(TimelineError):
            self.verify()
        self.assertEqual((self.probed, self.ffmpeg.calls, self.capture.calls), ([], [], []))
