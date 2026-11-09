import unittest
from pathlib import Path

from animonio.stages.render.port import Progress, RenderError
from animonio.stages.render.video import CACHE, Rendered, render
from animonio.stages.timeline.layout import TimelineError
from tests.unit.stages.compose.studio import Studio, document


class Recorder:
    def __init__(self, *, fails: bool) -> None:
        self.fails = fails
        self.calls: list[tuple[Path, Path, bool]] = []

    def render(self, composition: Path, output: Path, progress: Progress) -> None:
        self.calls.append((composition, output, output.exists()))
        progress(80, 80)
        if self.fails:
            message = "hyperframes exited with status 1"
            raise RenderError(message)
        output.write_bytes(b"frames")


class VideoTest(unittest.TestCase):
    studio: Studio

    def setUp(self) -> None:
        self.studio = Studio()
        self.addCleanup(self.studio.workspace.cleanup)
        self.project = self.studio.project(document())
        self.composition = self.studio.work / "composition"
        self.composition.mkdir()
        (self.composition / "index.html").write_text("<html></html>", encoding="utf-8")
        self.reports: list[tuple[int, int]] = []

    def render(self, renderer: Recorder) -> Rendered:
        return render(
            self.project, self.studio.work, renderer, lambda *done: self.reports.append(done)
        )

    def test_the_composition_becomes_the_video_of_the_timeline(self) -> None:
        renderer = Recorder(fails=False)
        video = self.studio.work / "video.mp4"
        self.assertEqual(self.render(renderer), Rendered(video, 80, 10))
        self.assertEqual(video.read_bytes(), b"frames")
        partial = self.studio.work / "video.part.mp4"
        self.assertEqual(renderer.calls, [(self.composition, partial, False)])
        self.assertFalse(partial.exists())
        self.assertEqual(self.reports, [(80, 80)])

    def test_a_leftover_partial_video_is_removed_before_rendering(self) -> None:
        (self.studio.work / "video.part.mp4").write_bytes(b"stale")
        renderer = Recorder(fails=False)
        self.render(renderer)
        self.assertFalse(renderer.calls[0][2])

    def test_a_failed_render_leaves_the_previous_video_in_place(self) -> None:
        video = self.studio.work / "video.mp4"
        video.write_bytes(b"previous")
        with self.assertRaises(RenderError):
            self.render(Recorder(fails=True))
        self.assertEqual(video.read_bytes(), b"previous")

    def test_a_missing_composition_is_reported(self) -> None:
        (self.composition / "index.html").unlink()
        with self.assertRaises(RenderError) as raised:
            self.render(Recorder(fails=False))
        self.assertEqual(
            str(raised.exception),
            f"no composition at {self.composition}; run animonio compose first",
        )

    def test_the_timeline_is_read_first(self) -> None:
        (self.studio.work / "timeline.json").unlink()
        renderer = Recorder(fails=False)
        with self.assertRaises(TimelineError):
            self.render(renderer)
        self.assertEqual(renderer.calls, [])

    def test_hyperframes_keeps_its_cache_in_the_work_directory(self) -> None:
        self.assertEqual(CACHE, Path("cache", "hyperframes"))
