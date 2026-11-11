import json
import sys
from collections.abc import Sequence
from pathlib import Path
from types import TracebackType
from typing import Self

from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.loudness import EBUR128, Loudness
from tests.unit.stages.render.fakes import absent

SCRIPT = """\
#!{python}
import json
import sys
from pathlib import Path

here = Path(__file__).parent
plan = json.loads((here / "plan.json").read_text(encoding="utf-8"))
with (here / "calls.jsonl").open("a", encoding="utf-8") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\\n")
sys.stdout.buffer.write(plan["stdout"].encode("latin-1"))
sys.stderr.buffer.write(plan["stderr"].encode("latin-1"))
sys.exit(plan["status"])
"""
SUMMARY = """\
[Parsed_ebur128_0 @ 0x76c758004700] Summary:

  Integrated loudness:
    I:         {integrated:.1f} LUFS
    Threshold:   0.0 LUFS

  Loudness range:
    LRA:         0.0 LU
    Threshold:   0.0 LUFS
    LRA low:     0.0 LUFS
    LRA high:    0.0 LUFS

  True peak:
    Peak:       {true_peak:.1f} dBFS
[out#0/null @ 0x5d763cbf5d80] video:0KiB audio:375KiB subtitle:0KiB other streams:0KiB
"""
FIRST_PASS = {
    "input_i": "-22.98",
    "input_tp": "-6.49",
    "input_lra": "2.40",
    "input_thresh": "-33.75",
    "output_i": "-16.26",
    "output_tp": "-1.50",
    "output_lra": "1.60",
    "output_thresh": "-26.89",
    "normalization_type": "dynamic",
    "target_offset": "0.26",
}
BROKEN = "ffmpeg exited with status 183: Error opening input files: Invalid data"


def summary(loudness: Loudness) -> str:
    return SUMMARY.format(integrated=loudness.integrated, true_peak=loudness.true_peak)


def first_pass(**values: str) -> str:
    fields = {**FIRST_PASS, **values}
    body = ",\n".join(f'\t"{name}" : "{value}"' for name, value in fields.items())
    return f"[Parsed_loudnorm_1 @ 0x5f1c0a3c1b40] \n{{\n{body}\n}}\n[out#0/null @ 0x5d7] done\n"


class Recorder:
    def __init__(
        self, levels: Sequence[Loudness], first: str = first_pass(), broken: str | None = None
    ) -> None:
        self.levels = list(levels)
        self.first = first
        self.broken = broken
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        if self.broken in arguments:
            raise FFmpegError(BROKEN)
        chain = arguments[arguments.index("-filter_complex") + 1]
        if chain.endswith(f"{EBUR128}[out]"):
            return summary(self.levels.pop(0))
        if "print_format=json" in chain:
            return self.first
        for index, argument in enumerate(arguments):
            if argument == "-c:a":
                Path(arguments[index + 2]).write_bytes(b"RIFF")
        return ""


class FakeFFmpeg:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.environment = absent(directory)
        script = directory / "ffmpeg"
        script.write_text(SCRIPT.format(python=sys.executable), encoding="utf-8")
        script.chmod(0o755)
        self.plan("", 0)

    def plan(self, stderr: str, status: int, stdout: str = "") -> None:
        document = {"stdout": stdout, "stderr": stderr, "status": status}
        (self.directory / "plan.json").write_text(json.dumps(document), encoding="utf-8")

    @property
    def calls(self) -> list[list[str]]:
        log = self.directory / "calls.jsonl"
        if not log.is_file():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def __enter__(self) -> Self:
        self.environment.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.environment.stop()
