from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

EXECUTABLE = "ffmpeg"
OPTIONS = ("-hide_banner", "-nostdin", "-nostats", "-y")

type FFmpeg = Callable[[Sequence[str]], str]


class FFmpegError(Exception):
    pass


def run(arguments: Sequence[str]) -> str:
    """Args:
    arguments: the inputs, filter graph, and outputs, after the options that every run shares.

    Returns the standard error of the run, where FFmpeg prints its measurements.
    """
    try:
        result = subprocess.run([EXECUTABLE, *OPTIONS, *arguments], capture_output=True, check=True)
    except OSError as error:
        message = f"cannot run {EXECUTABLE}: {error.strerror}"
        raise FFmpegError(message) from None
    except subprocess.CalledProcessError as error:
        stderr = error.stderr.decode(errors="replace")
        lines = [line.strip() for line in stderr.splitlines() if line.strip()]
        message = f"{EXECUTABLE} exited with status {error.returncode}"
        raise FFmpegError(f"{message}: {lines[-1]}" if lines else message) from None
    return result.stderr.decode(errors="replace")
