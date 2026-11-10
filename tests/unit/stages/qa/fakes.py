import json
import sys
from collections.abc import Sequence
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from animonio.stages.audio.loudness import EBUR128, Loudness
from tests.unit.stages.audio.fakes import summary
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


def video(**fields: Any) -> dict[str, Any]:
    return {
        "codec_name": "h264",
        "codec_type": "video",
        "width": 64,
        "height": 48,
        "r_frame_rate": "10/1",
        "duration": "8.000000",
        "nb_read_packets": "80",
        **fields,
    }


def audio(**fields: Any) -> dict[str, Any]:
    return {
        "codec_name": "aac",
        "codec_type": "audio",
        "r_frame_rate": "0/0",
        "duration": "8.021333",
        "nb_read_packets": "377",
        **fields,
    }


def described(*streams: dict[str, Any]) -> str:
    return json.dumps({"programs": [], "stream_groups": [], "streams": list(streams)}, indent=4)


def silences(*spans: tuple[float, float]) -> str:
    return "".join(
        f"[silencedetect @ 0x7a3] silence_start: {start}\n"
        f"[silencedetect @ 0x7a3] silence_end: {end} | silence_duration: {end - start}\n"
        for start, end in spans
    )


class FakeFFmpeg:
    def __init__(self, loudness: Loudness, silent: str) -> None:
        self.loudness = loudness
        self.silent = silent
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        if "-filter_complex" not in arguments:
            Path(arguments[-1]).write_bytes(f"jpeg {arguments[1]}".encode())
            return ""
        chain = arguments[arguments.index("-filter_complex") + 1]
        return summary(self.loudness) if chain.endswith(f"{EBUR128}[out]") else self.silent


class FakeCapture:
    def __init__(self, *, differing: float | None = None) -> None:
        self.differing = differing
        self.calls: list[tuple[Path, list[float], Path]] = []

    def __call__(self, composition: Path, times: Sequence[float], output: Path) -> list[Path]:
        self.calls.append((composition, list(times), output))
        output.mkdir(parents=True, exist_ok=True)
        shots = []
        for time in times:
            shot = output / f"at-{time:.3f}s.png"
            moved = time == self.differing and output.name == "backward"
            shot.write_bytes(f"frame {time}{' moved' if moved else ''}".encode())
            shots.append(shot)
        return shots


class FakeFFprobe:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.environment = absent(directory)
        script = directory / "ffprobe"
        script.write_text(SCRIPT.format(python=sys.executable), encoding="utf-8")
        script.chmod(0o755)
        self.plan("", "", 0)

    def plan(self, stdout: str, stderr: str, status: int) -> None:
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
