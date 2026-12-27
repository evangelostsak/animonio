import json
import tempfile
import unittest
from pathlib import Path

from animonio.pipeline.report import (
    Failure,
    Step,
    Summary,
    deliverables,
    document,
    report_path,
    write_report,
)
from animonio.pipeline.stages import Outcome

WORK = Path("work")


def summary(**fields: object) -> Summary:
    values: dict[str, object] = {
        "project": Path("project.yml"),
        "work": WORK,
        "seconds": 1.23456,
        "steps": (Step("validate", "ran", 0.12345, WORK / "logs" / "validate.log"),),
        "valid": None,
        "verification": None,
        "failure": None,
        "delivered": None,
    }
    values.update(fields)
    return Summary(**values)  # type: ignore[arg-type]


class DeliverablesTest(unittest.TestCase):
    def test_captions_poster_and_report_share_the_name_of_the_mp4(self) -> None:
        output = Path("out", "intro.mp4")
        self.assertEqual(
            deliverables(output),
            {
                "video": output,
                "srt": Path("out", "intro.srt"),
                "vtt": Path("out", "intro.vtt"),
                "poster": Path("out", "intro.png"),
            },
        )
        self.assertEqual(report_path(output), Path("out", "intro.render.json"))


class DocumentTest(unittest.TestCase):
    def test_durations_round_to_milliseconds_and_an_unrun_stage_has_no_log(self) -> None:
        steps = (
            Step("validate", "ran", 0.12345, WORK / "v.log"),
            Step("speak", "not run", 0.0, None),
        )
        found = document(summary(steps=steps))
        self.assertEqual(found["seconds"], 1.235)
        self.assertEqual(
            found["stages"],
            [
                {"name": "validate", "status": "ran", "seconds": 0.123, "log": "work/v.log"},
                {"name": "speak", "status": "not run", "seconds": 0.0, "log": None},
            ],
        )

    def test_a_render_that_stopped_before_validating_has_no_models(self) -> None:
        failure = Failure("validate", Path("project.yml"), "problems", WORK / "logs" / "v.log")
        found = document(summary(failure=failure))
        self.assertEqual(
            (found["status"], found["models"], found["files"], found["withheld"]),
            ("failed", None, None, None),
        )
        self.assertEqual(
            found["failure"],
            {
                "stage": "validate",
                "input": "project.yml",
                "message": "problems",
                "log": "work/logs/v.log",
            },
        )
        self.assertIsNone(found["verification"])

    def test_a_failed_verification_names_the_withheld_mp4(self) -> None:
        verification = Outcome(("measured",), ("warned",), ("failed",))
        found = document(summary(verification=verification))
        self.assertEqual(found["withheld"], "work/output.mp4")
        self.assertEqual(
            found["verification"],
            {"measured": ["measured"], "warnings": ["warned"], "failures": ["failed"]},
        )
        passed = document(summary(verification=Outcome((), ("warned",), ())))
        self.assertIsNone(passed["withheld"])

    def test_the_report_tells_what_the_characters_did_on_their_own(self) -> None:
        told = {"intro": [{"character": "max", "does": "looks around"}]}
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "acting.json").write_text(json.dumps(told), encoding="utf-8")
            for status, expected in (
                ("ran", told),
                ("skipped", told),
                ("failed", None),
                ("not run", None),
            ):
                with self.subTest(status=status):
                    steps = (Step("validate", "ran", 0, None), Step("compose", status, 0, None))
                    found = document(summary(work=work, steps=steps))
                    self.assertEqual(found["acting"], expected)

    def test_a_delivered_render_lists_its_files(self) -> None:
        delivered = {"video": Path("out.mp4"), "poster": Path("out.png")}
        found = document(summary(delivered=delivered))
        self.assertEqual(
            (found["status"], found["files"]),
            ("succeeded", {"video": "out.mp4", "poster": "out.png"}),
        )


class WriteReportTest(unittest.TestCase):
    def test_the_report_lands_next_to_the_mp4_as_indented_json(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out" / "renders" / "intro.mp4"
            path = write_report(output, summary())
            self.assertEqual(path, output.with_suffix(".render.json"))
            text = path.read_text(encoding="utf-8")
        self.assertEqual(text, json.dumps(document(summary()), indent=2) + "\n")
