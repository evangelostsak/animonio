import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from animonio.spec.models import Project
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.mux.mux import Muxed, MuxError, mux
from animonio.stages.timeline.layout import TimelineError
from tests.unit.stages.compose.studio import TIMELINE, WORDS, document

STREAMS = ["-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]


class Writer:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        Path(arguments[-1]).write_bytes(f"written by call {len(self.calls)}".encode())
        return ""


class MuxTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name)
        self.write("timeline.json", TIMELINE)
        self.write("words.json", {line: {"words": words} for line, words in WORDS.items()})
        (self.work / "video.mp4").write_bytes(b"video")
        (self.work / "mix.wav").write_bytes(b"mix")
        self.ffmpeg = Writer()

    def write(self, name: str, document: object) -> None:
        (self.work / name).write_text(json.dumps(document), encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.work / name).read_text(encoding="utf-8")

    def mux(self, **fields: Any) -> Muxed:
        return mux(Project.model_validate({**document(), **fields}), self.work, self.ffmpeg)

    def test_the_video_gets_the_mix_as_aac_the_captions_and_a_poster_of_its_middle(self) -> None:
        video, mixed = str(self.work / "video.mp4"), str(self.work / "mix.wav")
        muxed = self.mux()
        self.assertEqual(
            muxed,
            Muxed(
                self.work / "output.mp4",
                self.work / "captions.srt",
                self.work / "captions.vtt",
                self.work / "poster.png",
            ),
        )
        self.assertEqual(
            self.ffmpeg.calls,
            [
                [
                    *("-i", video, "-i", mixed, *STREAMS),
                    *("-movflags", "+faststart", str(self.work / "output.part.mp4")),
                ],
                [
                    *("-ss", "4.0", "-i", video, "-frames:v", "1"),
                    *("-update", "1", str(self.work / "poster.png")),
                ],
            ],
        )
        self.assertEqual(self.read("output.mp4"), "written by call 1")
        self.assertFalse((self.work / "output.part.mp4").exists())
        self.assertEqual(
            self.read("captions.srt"),
            "1\n00:00:00,400 --> 00:00:02,400\nHi, I am Max.\n\n"
            "2\n00:00:02,800 --> 00:00:05,200\nMax shows you around.\n",
        )
        self.assertTrue(self.read("captions.vtt").startswith("WEBVTT\n\n00:00:00.400 --> "))

    def test_the_poster_of_an_odd_frame_count_is_the_frame_before_the_middle(self) -> None:
        self.write("timeline.json", {**TIMELINE, "fps": 30, "frames": 81})
        self.mux(format={"width": 64, "height": 48, "fps": 30})
        self.assertEqual(self.ffmpeg.calls[1][:2], ["-ss", "1.333333"])

    def test_a_missing_video_or_mix_names_the_command_to_run(self) -> None:
        for name, message in (
            ("mix.wav", f"no mix at {self.work / 'mix.wav'}; run animonio mix first"),
            ("video.mp4", f"no video at {self.work / 'video.mp4'}; run animonio video first"),
        ):
            (self.work / name).unlink()
            with self.subTest(name=name), self.assertRaises(MuxError) as raised:
                self.mux()
            self.assertEqual(str(raised.exception), message)
        self.assertEqual(self.ffmpeg.calls, [])

    def test_a_missing_timeline_or_words_stop_the_mux(self) -> None:
        (self.work / "words.json").unlink()
        with self.assertRaises(ComposeError):
            self.mux()
        (self.work / "timeline.json").unlink()
        with self.assertRaises(TimelineError):
            self.mux()
        self.assertEqual(self.ffmpeg.calls, [])
