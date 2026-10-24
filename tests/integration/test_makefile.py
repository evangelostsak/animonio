import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.lint.test_makefile import targets
from tests.repository import ROOT


def make(*arguments: str, directory: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=directory,
        capture_output=True,
        check=False,
        text=True,
    )


class MakefileBehaviourTest(unittest.TestCase):
    def test_help_lists_every_target_with_its_description(self) -> None:
        result = make("help")
        self.assertEqual(result.returncode, 0)
        listed = {line.split()[0] for line in result.stdout.splitlines() if line.strip()}
        self.assertEqual(listed, set(targets()))

    def test_running_make_without_a_goal_prints_help(self) -> None:
        self.assertEqual(make().stdout, make("help").stdout)

    def test_test_runs_lint_then_unit_then_integration(self) -> None:
        result = make("--dry-run", "test")
        self.assertEqual(result.returncode, 0)
        suites = [
            line.split("pytest tests/")[1].split()[0]
            for line in result.stdout.splitlines()
            if "pytest tests/" in line
        ]
        self.assertEqual(suites, ["lint", "unit", "integration"])

    def test_test_pattern_variable_limits_the_collected_files(self) -> None:
        result = make("--dry-run", "test-unit", "ANIMONIO_TEST_PATTERN=test_cli.py")
        self.assertIn("-o python_files='test_cli.py'", result.stdout)

    def test_missing_required_variable_fails_naming_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            probe = Path(directory) / "Makefile"
            probe.write_text(
                f"include {ROOT / 'Makefile'}\nprobe:\n\t$(call require_var,TARGET_PATH)\n",
                encoding="utf-8",
            )
            missing = make("-f", str(probe), "probe", directory=Path(directory))
            supplied = make("-f", str(probe), "probe", "TARGET_PATH=x", directory=Path(directory))
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn(
            "TARGET_PATH is required: run 'make probe TARGET_PATH=<value>'", missing.stderr
        )
        self.assertEqual(supplied.returncode, 0)

    def test_missing_tool_fails_with_an_install_hint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            shutil.copy(ROOT / "Makefile", directory)
            result = make("lint-python", directory=Path(directory))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ruff is missing from .venv: run 'make install'", result.stderr)
