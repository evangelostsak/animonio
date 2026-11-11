from __future__ import annotations

import re
import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

EXECUTABLE = "ffmpeg"
OPTIONS = ("-hide_banner", "-nostdin", "-nostats", "-y")
VERSION = re.compile(r"ffmpeg version (\S+)")

type FFmpeg = Callable[[Sequence[str]], str]


class FFmpegError(Exception):
    def __init__(self, message: str, output: str = "") -> None:
        """Args:
        message: what went wrong, in one line.
        output: everything the failed run printed on standard error, for the stage log.
        """
        super().__init__(message)
        self.output = output


def execute(arguments: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run([EXECUTABLE, *arguments], capture_output=True, check=True)
    except OSError as error:
        message = f"cannot run {EXECUTABLE}: {error.strerror}"
        raise FFmpegError(message) from None
    except subprocess.CalledProcessError as error:
        stderr = error.stderr.decode(errors="replace")
        lines = [line.strip() for line in stderr.splitlines() if line.strip()]
        message = f"{EXECUTABLE} exited with status {error.returncode}"
        raise FFmpegError(f"{message}: {lines[-1]}" if lines else message, stderr) from None


def run(arguments: Sequence[str]) -> str:
    """Args:
    arguments: the inputs, filter graph, and outputs, after the options that every run shares.

    Returns the standard error of the run, where FFmpeg prints its measurements.
    """
    return execute([*OPTIONS, *arguments]).stderr.decode(errors="replace")


def version() -> str:
    printed = execute(["-version"]).stdout.decode(errors="replace")
    found = VERSION.match(printed)
    if found is None:
        message = f"{EXECUTABLE} -version printed no version"
        raise FFmpegError(message)
    return found[1]
