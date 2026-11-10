import base64
import json
import tempfile
import unittest
from pathlib import Path

from animonio.spec.models import Project
from animonio.stages.audio.loudness import Loudness
from animonio.stages.qa.sheet import Card, SheetError, contact_sheet, render
from animonio.stages.timeline.layout import TimelineError
from tests.unit.stages.compose.studio import TIMELINE, document
from tests.unit.stages.qa.fakes import FakeFFmpeg

TEXT = 'font-family="sans-serif" font-size="14"'


def image(data: bytes) -> str:
    return f"data:image/jpeg;base64,{base64.b64encode(data).decode()}"


class ContactSheetTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name) / "work"
        self.work.mkdir()
        self.video = self.work / "out.mp4"
        self.video.write_bytes(b"mp4")
        self.ffmpeg = FakeFFmpeg(Loudness(-16.0, -1.5), "")

    def lay_out(self, timeline: dict[str, object]) -> None:
        (self.work / "timeline.json").write_text(json.dumps(timeline), encoding="utf-8")

    def test_every_line_gets_a_card_with_its_thumbnail_text_and_times(self) -> None:
        self.lay_out(TIMELINE)
        drawn, count = contact_sheet(
            Project.model_validate(document()), self.work, self.video, self.ffmpeg
        )
        first, second = str((4 / 10 + 24 / 10) / 2), str((28 / 10 + 52 / 10) / 2)
        thumbnails = self.work / "sheet"
        self.assertEqual(
            self.ffmpeg.calls,
            [
                [
                    *("-ss", seconds, "-i", str(self.video), "-frames:v", "1"),
                    *("-vf", "scale=320:-2", str(thumbnails / f"{line}.jpg")),
                ]
                for seconds, line in ((first, "intro-1"), (second, "intro-2"))
            ],
        )
        self.assertEqual(count, 2)
        self.assertEqual(
            drawn.splitlines(),
            [
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1056 328">',
                '<rect width="1056" height="328" fill="#ffffff"/>',
                '<g transform="translate(24 24)">',
                f'<image width="320" height="240" href="{image(f"jpeg {first}".encode())}"/>',
                f'<text y="260" {TEXT} font-weight="bold">intro-1, 0.40 s to 2.40 s</text>',
                f'<text y="280" {TEXT}>Hi, I am Max.</text>',
                "</g>",
                '<g transform="translate(368 24)">',
                f'<image width="320" height="240" href="{image(f"jpeg {second}".encode())}"/>',
                f'<text y="260" {TEXT} font-weight="bold">intro-2, 2.80 s to 5.20 s</text>',
                f'<text y="280" {TEXT}>Max shows you around.</text>',
                "</g>",
                "</svg>",
            ],
        )

    def test_a_project_without_lines_has_nothing_to_show(self) -> None:
        self.lay_out(
            {
                "fps": 10,
                "frames": 20,
                "scenes": [{"id": "title", "start": 0, "end": 20, "lines": []}],
            }
        )
        title = {
            "format": {"width": 64, "height": 48, "fps": 10},
            "scenes": [{"id": "title", "min_duration": 2.0}],
        }
        with self.assertRaises(SheetError) as raised:
            contact_sheet(Project.model_validate(title), self.work, self.video, self.ffmpeg)
        self.assertEqual(
            str(raised.exception), "the project has no lines to put on a contact sheet"
        )
        self.assertEqual(self.ffmpeg.calls, [])

    def test_a_second_sheet_takes_its_thumbnails_again(self) -> None:
        self.lay_out(TIMELINE)
        project = Project.model_validate(document())
        first = contact_sheet(project, self.work, self.video, self.ffmpeg)
        self.assertEqual(contact_sheet(project, self.work, self.video, self.ffmpeg), first)
        self.assertEqual(len(self.ffmpeg.calls), 4)

    def test_a_missing_video_is_named(self) -> None:
        self.lay_out(TIMELINE)
        self.video.unlink()
        with self.assertRaises(SheetError) as raised:
            contact_sheet(Project.model_validate(document()), self.work, self.video, self.ffmpeg)
        self.assertEqual(str(raised.exception), f"no video at {self.video}")
        self.assertEqual(self.ffmpeg.calls, [])

    def test_a_missing_timeline_is_named(self) -> None:
        with self.assertRaises(TimelineError):
            contact_sheet(Project.model_validate(document()), self.work, self.video, self.ffmpeg)


class RenderTest(unittest.TestCase):
    def test_long_texts_wrap_and_every_card_grows_to_the_tallest(self) -> None:
        cards = [
            Card("l01", 0.0, 1.5, "one two three four five six seven eight nine ten <&>", b"a"),
            *(Card(f"l0{index}", 2.0, 3.0, "Hi.", b"b") for index in (2, 3, 4)),
        ]
        drawn = render(cards, 1920, 1080).splitlines()
        self.assertEqual(
            drawn[0], '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1056 552">'
        )
        self.assertIn(f'<text y="220" {TEXT}>one two three four five six seven eight</text>', drawn)
        self.assertIn(f'<text y="240" {TEXT}>nine ten &lt;&amp;&gt;</text>', drawn)
        self.assertIn('<g transform="translate(24 288)">', drawn)
