import tempfile
import unittest
from pathlib import Path

from animonio.stages.render.hyperframes import (
    VERSION,
    Capture,
    HyperFrames,
    capture,
    check_version,
    failure,
)
from animonio.stages.render.port import RenderError
from tests.unit.stages.render.fakes import Answer, FakeHyperFrames, absent, progress

FLAGS = [
    "--format",
    "mp4",
    "--quality",
    "standard",
    "--workers",
    "3",
    "--no-low-memory-mode",
    "--no-browser-gpu",
    "--no-best-effort",
    "--strict",
]


class HyperFramesTest(unittest.TestCase):
    directory: Path
    fake: FakeHyperFrames

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.fake = self.enterContext(FakeHyperFrames(self.directory / "bin"))

    def failure(self, action: str) -> str:
        with self.assertRaises(RenderError) as raised:
            if action == "version":
                check_version()
            else:
                self.render([])
        return str(raised.exception)

    def render(self, reports: list[tuple[int, int]]) -> Path:
        output = self.directory / "video.mp4"
        renderer = HyperFrames(3, self.directory / "cache")
        renderer.render(self.directory / "composition", output, lambda *done: reports.append(done))
        return output


class FailureTest(unittest.TestCase):
    def test_the_last_message_line_explains_a_failure(self) -> None:
        stderr = "Checking browser...\n  EACCES: permission denied, mkdir '/.cache'  \n\n"
        self.assertEqual(
            str(failure(1, stderr)),
            "hyperframes exited with status 1: EACCES: permission denied, mkdir '/.cache'",
        )

    def test_a_failure_without_a_message_reports_its_status(self) -> None:
        self.assertEqual(str(failure(3, " \n")), "hyperframes exited with status 3")


class CheckVersionTest(HyperFramesTest):
    def test_the_pinned_release_passes(self) -> None:
        check_version()
        self.assertEqual(self.fake.calls, [{"arguments": ["--version"], "cache": None}])

    def test_any_other_release_is_refused(self) -> None:
        for output, reported in (("0.9.25\n", "0.9.25"), ("\xff\n", "�")):
            with self.subTest(reported=reported):
                self.fake.plan(version=Answer(output, "", 0))
                self.assertEqual(
                    self.failure("version"),
                    f"hyperframes --version reports {reported!r}, but animonio needs {VERSION}",
                )

    def test_a_missing_executable_is_reported(self) -> None:
        with absent(self.directory / "empty"):
            self.assertEqual(
                self.failure("version"), "cannot run hyperframes: No such file or directory"
            )

    def test_a_failed_version_query_reports_its_status_and_message(self) -> None:
        self.fake.plan(version=Answer("", "broken \xff install\n", 2))
        self.assertEqual(
            self.failure("version"), "hyperframes exited with status 2: broken � install"
        )


class CaptureTest(unittest.TestCase):
    def test_capture_reports_carry_the_frames_done_and_the_total(self) -> None:
        self.assertEqual(
            capture(progress("capture", 20, 80)), Capture(code="capture", done=20, total=80)
        )

    def test_every_other_line_is_no_capture_report(self) -> None:
        for line in (
            "  ███░░  39%  Streaming frame 20/80\n",
            progress("encode", 20, 80),
            "@hf-progress {broken\n",
            '@hf-progress {"code": "capture"}\n',
            ' @hf-progress {"code": "capture", "done": 1, "total": 2}\n',
        ):
            with self.subTest(line=line):
                self.assertIsNone(capture(line))


class RenderTest(HyperFramesTest):
    def test_the_composition_is_rendered_with_explicit_settings_and_its_own_cache(self) -> None:
        output = self.render([])
        self.assertEqual(output.read_bytes(), b"video")
        composition = str(self.directory / "composition")
        self.assertEqual(
            self.fake.calls,
            [
                {"arguments": ["--version"], "cache": None},
                {
                    "arguments": ["render", composition, "--output", str(output), *FLAGS],
                    "cache": str(self.directory / "cache"),
                },
            ],
        )

    def test_captured_frames_are_reported_in_order(self) -> None:
        stdout = "".join(
            (
                "Rendering composition \xff\n",
                progress("capture", 1, 80),
                progress("capture", 40, 80),
                progress("encode", 40, 80),
                progress("capture", 80, 80),
            )
        )
        self.fake.plan(render=Answer(stdout, "", 0))
        reports: list[tuple[int, int]] = []
        self.render(reports)
        self.assertEqual(reports, [(1, 80), (40, 80), (80, 80)])

    def test_the_version_is_checked_before_rendering(self) -> None:
        self.fake.plan(version=Answer("0.8.0\n", "", 0))
        self.assertEqual(
            self.failure("render"),
            f"hyperframes --version reports '0.8.0', but animonio needs {VERSION}",
        )
        self.assertEqual(len(self.fake.calls), 1)

    def test_a_failed_render_reports_its_status_and_last_message_line(self) -> None:
        stderr = "Checking browser...\nLint: 1 error(s)\nRender failed: bad \xff\n"
        self.fake.plan(render=Answer("", stderr, 1))
        self.assertEqual(
            self.failure("render"), "hyperframes exited with status 1: Render failed: bad �"
        )
        self.assertFalse((self.directory / "video.mp4").exists())
