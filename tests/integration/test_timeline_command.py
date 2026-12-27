import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.repository import ROOT

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"
PROJECT = ROOT / "examples" / "narrated-explainer" / "project.yml"
LINES = ("intro-1", "intro-2", "steps-1", "steps-2", "steps-3")


class TimelineCommandTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name)

    def takes(self, **longer: float) -> None:
        manifest = {
            line: {"take": f"takes/{line}.wav", "duration": longer.get(line.replace("-", "_"), 2.0)}
            for line in LINES
        }
        (self.work / "takes.json").write_text(json.dumps(manifest), encoding="utf-8")

    def timeline(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(CONSOLE_SCRIPT), "timeline", "--work", str(self.work), str(PROJECT)],
            capture_output=True,
            check=False,
            text=True,
        )

    def test_the_example_is_laid_out_and_a_longer_take_moves_its_scene(self) -> None:
        path = self.work / "timeline.json"
        self.takes()
        first = self.timeline()
        self.assertEqual(
            (first.returncode, first.stdout, first.stderr),
            (0, f"{path}: 471 frames at 30 fps, scene intro changed first\n", ""),
        )
        scenes = json.loads(path.read_text(encoding="utf-8"))["scenes"]
        self.assertEqual(
            [(scene["id"], scene["start"], scene["end"]) for scene in scenes],
            [("intro", 0, 170), ("steps", 170, 411), ("outro", 411, 471)],
        )
        self.assertEqual(
            [(line["start"], line["end"]) for line in scenes[1]["lines"]],
            [(182, 242), (253, 313), (324, 384)],
        )
        self.takes(steps_2=3.0)
        moved = self.timeline()
        self.assertEqual(moved.stdout, f"{path}: 501 frames at 30 fps, scene steps changed first\n")


class ActingCommandTest(unittest.TestCase):
    def test_another_seed_gives_another_list_without_a_take_or_a_picture(self) -> None:
        project = str(ROOT / "examples" / "forest-walk" / "project.yml")
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        manifest = {
            line: {"take": f"takes/{line}.wav", "duration": 2.5}
            for line in ("arrive-1", "arrive-2", "look-1", "look-2")
        }
        (work / "takes.json").write_text(json.dumps(manifest), encoding="utf-8")

        def run(*arguments: str) -> str:
            return subprocess.run(
                [str(CONSOLE_SCRIPT), *arguments, "--work", str(work), project],
                capture_output=True,
                check=True,
                text=True,
            ).stdout

        run("timeline")
        stores = (
            *("--characters", str(ROOT / "characters")),
            *("--environments", str(ROOT / "environments")),
        )
        first, again, other = (
            run("acting", *seed, *stores) for seed in ((), ("--seed", "11"), ("--seed", "12"))
        )
        self.assertIn(": plain looks at winter for ", first)
        self.assertIn(": plain plays startle for ", first)
        self.assertIn(" because sound wonder\n", first)
        self.assertEqual(again, first)
        self.assertNotEqual(other, first)
        self.assertEqual(
            sorted(path.name for path in work.iterdir()), ["takes.json", "timeline.json"]
        )
