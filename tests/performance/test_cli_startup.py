import statistics
import subprocess
import sys
import time
import unittest
from pathlib import Path

CONSOLE_SCRIPT = Path(sys.executable).parent / "animonio"
RUNS = 7
BUDGET_SECONDS = 1.0


def elapsed() -> float:
    start = time.perf_counter()
    subprocess.run([str(CONSOLE_SCRIPT), "--version"], capture_output=True, check=True)
    return time.perf_counter() - start


class CliStartupTest(unittest.TestCase):
    def test_median_startup_stays_within_budget(self) -> None:
        median = statistics.median(elapsed() for _ in range(RUNS))
        self.assertLess(median, BUDGET_SECONDS)
