import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT, relative

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"
EXAMPLES = sorted((ROOT / "examples").glob("*/project.yml"))


def validate(project: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            str(CONSOLE_SCRIPT),
            "validate",
            "--characters",
            str(ROOT / "characters"),
            "--environments",
            str(ROOT / "environments"),
            str(project),
        ],
        capture_output=True,
        check=False,
        text=True,
    )


class ExamplesTest(unittest.TestCase):
    def test_examples_hold_at_least_one_project(self) -> None:
        self.assertTrue(EXAMPLES)

    def test_every_example_project_validates(self) -> None:
        for project in EXAMPLES:
            with self.subTest(project=relative(project)):
                result = validate(project)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f"{project}: valid\n")

    def test_an_invalid_project_exits_non_zero_and_prints_every_error_with_its_path(self) -> None:
        example = ROOT / "examples" / "narrated-explainer" / "project.yml"
        text = example.read_text(encoding="utf-8")
        broken = text.replace("fps: 30", "fps: 0").replace(
            "{id: intro-1, voice: narrator,", "{id: intro-1, voice: narrator, speaker: max,"
        )
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "project.yml"
            project.write_text(broken, encoding="utf-8")
            result = validate(project)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr.splitlines(),
            [
                f"{project}: format.fps: Input should be greater than or equal to 1",
                f"{project}: scenes[0].lines[0]: needs exactly one of speaker or voice",
            ],
        )
