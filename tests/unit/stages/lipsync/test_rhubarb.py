import tempfile
import unittest
from pathlib import Path

from animonio.stages.lipsync.rhubarb import (
    LipSyncError,
    MouthCue,
    analyse,
    check_version,
    mouth_cues,
    run,
)
from tests.unit.stages.lipsync.fakes import FakeRhubarb, absent, answer

HI = answer((0.0, 0.05, "X"), (0.05, 0.27, "D"), (0.27, 0.31, "C"), (0.31, 0.43, "B"))


class RhubarbTest(unittest.TestCase):
    directory: Path
    fake: FakeRhubarb

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        self.fake = self.enterContext(FakeRhubarb(self.directory / "bin"))

    def failure(self) -> str:
        with self.assertRaises(LipSyncError) as raised:
            run("take.wav")
        return str(raised.exception)


class RunTest(RhubarbTest):
    def test_the_output_of_a_successful_run_is_returned(self) -> None:
        self.fake.plan(default="cues")
        self.assertEqual(run("take.wav"), b"cues")
        self.assertEqual(self.fake.calls, [{"arguments": ["take.wav"], "dialog": None}])

    def test_a_missing_executable_is_reported(self) -> None:
        with absent(self.directory / "empty"):
            self.assertEqual(self.failure(), "cannot run rhubarb: No such file or directory")

    def test_a_failed_run_reports_its_status_and_every_message_line(self) -> None:
        self.fake.plan(status=1, stderr="[Fatal] Error processing file.\n  Bad \xff file.\n\n")
        self.assertEqual(
            self.failure(),
            "rhubarb exited with status 1: [Fatal] Error processing file.; Bad � file.",
        )

    def test_a_failed_run_without_a_message_reports_its_status(self) -> None:
        self.fake.plan(status=3)
        self.assertEqual(self.failure(), "rhubarb exited with status 3")


class CheckVersionTest(RhubarbTest):
    def test_the_pinned_release_passes(self) -> None:
        check_version()
        self.assertEqual(self.fake.calls, [{"arguments": ["--version"], "dialog": None}])

    def test_any_other_release_is_refused(self) -> None:
        for output, reported in (
            ("\nRhubarb Lip Sync version 1.13.0\n\n", "Rhubarb Lip Sync version 1.13.0"),
            ("\xff\n", "�"),
        ):
            with self.subTest(reported=reported):
                self.fake.plan(version=output)
                with self.assertRaises(LipSyncError) as raised:
                    check_version()
                self.assertEqual(
                    str(raised.exception),
                    f"rhubarb --version reports {reported!r}, "
                    "but animonio needs Rhubarb Lip Sync version 1.14.0",
                )


class AnalyseTest(RhubarbTest):
    def test_the_take_is_analysed_with_its_dialog_and_extended_shapes_into_json(self) -> None:
        take, dialog = self.directory / "take.wav", self.directory / "dialog.txt"
        dialog.write_text("Hi.", encoding="utf-8")
        self.fake.plan(default=HI)
        for shapes in ("GX", ""):
            with self.subTest(shapes=shapes):
                self.assertEqual(analyse(take, dialog, shapes), HI.encode())
                self.assertEqual(
                    self.fake.calls[-1],
                    {
                        "arguments": [
                            "--quiet",
                            "--recognizer",
                            "pocketSphinx",
                            "--exportFormat",
                            "json",
                            "--dialogFile",
                            str(dialog),
                            "--extendedShapes",
                            shapes,
                            str(take),
                        ],
                        "dialog": "Hi.",
                    },
                )


class MouthCuesTest(unittest.TestCase):
    def test_every_cue_keeps_its_times_and_shape(self) -> None:
        self.assertEqual(
            mouth_cues(HI.encode()),
            [
                MouthCue(start=0.0, end=0.05, value="X"),
                MouthCue(start=0.05, end=0.27, value="D"),
                MouthCue(start=0.27, end=0.31, value="C"),
                MouthCue(start=0.31, end=0.43, value="B"),
            ],
        )

    def test_every_rhubarb_shape_is_accepted(self) -> None:
        shapes = "ABCDEFGHX"
        cues = answer(
            *((index / 10, (index + 1) / 10, shape) for index, shape in enumerate(shapes))
        )
        self.assertEqual("".join(cue.value for cue in mouth_cues(cues.encode())), shapes)

    def test_an_answer_without_mouth_cues_is_refused(self) -> None:
        for data in (b'{"metadata": {}}', b"Error", answer((0.0, 1.0, "Z")).encode()):
            with self.subTest(data=data):
                with self.assertRaises(LipSyncError) as raised:
                    mouth_cues(data)
                self.assertEqual(str(raised.exception), "rhubarb answered without mouth cues")
