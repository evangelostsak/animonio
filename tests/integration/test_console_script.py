import subprocess
import sys
import unittest
from pathlib import Path

from animonio import __version__, cli

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"


def run(*argv: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, check=False, text=True)


class ConsoleScriptTest(unittest.TestCase):
    def test_installed_console_script_prints_version(self) -> None:
        result = run(str(CONSOLE_SCRIPT), "--version")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, f"animonio {__version__}\n")

    def test_module_invocation_prints_version(self) -> None:
        result = run(sys.executable, "-m", "animonio", "--version")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, f"animonio {__version__}\n")

    def test_console_script_without_arguments_prints_help(self) -> None:
        result = run(str(CONSOLE_SCRIPT))
        self.assertEqual(result.returncode, 0)
        self.assertIn(cli.DESCRIPTION, result.stdout)

    def test_console_script_rejects_unknown_arguments(self) -> None:
        result = run(str(CONSOLE_SCRIPT), "--unknown")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --unknown", result.stderr)
