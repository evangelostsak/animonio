import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from unittest import mock

SCRIPT = """\
#!{python}
import json
import os
import sys
from pathlib import Path

here = Path(__file__).parent
plan = json.loads((here / "plan.json").read_text(encoding="utf-8"))
arguments = sys.argv[1:]
with (here / "calls.jsonl").open("a", encoding="utf-8") as calls:
    cache = os.environ.get("HYPERFRAMES_CACHE_DIR")
    calls.write(json.dumps({{"arguments": arguments, "cache": cache}}) + "\\n")
answer = plan["version"] if arguments == ["--version"] else plan[arguments[0]]
sys.stdout.buffer.write(answer["stdout"].encode("latin-1"))
sys.stdout.flush()
sys.stderr.buffer.write(answer["stderr"].encode("latin-1"))
if answer["status"] == 0 and arguments[0] == "render":
    Path(arguments[arguments.index("--output") + 1]).write_bytes(b"video")
sys.exit(answer["status"])
"""


@dataclass(frozen=True)
class Answer:
    stdout: str
    stderr: str
    status: int


PINNED = Answer("0.9.26\n", "", 0)
SILENT = Answer("", "", 0)


def progress(code: str, done: int, total: int) -> str:
    report = {"code": code, "done": done, "total": total, "pct": 50}
    return f"@hf-progress {json.dumps(report)}\n"


def absent(directory: Path) -> mock._patch_dict:
    directory.mkdir(parents=True, exist_ok=True)
    return mock.patch.dict(os.environ, {"PATH": str(directory)})


class FakeHyperFrames:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.environment = absent(directory)
        script = directory / "hyperframes"
        script.write_text(SCRIPT.format(python=sys.executable), encoding="utf-8")
        script.chmod(0o755)
        self.plan()

    def plan(
        self, *, version: Answer = PINNED, render: Answer = SILENT, snapshot: Answer = SILENT
    ) -> None:
        document = {
            "version": asdict(version),
            "render": asdict(render),
            "snapshot": asdict(snapshot),
        }
        (self.directory / "plan.json").write_text(json.dumps(document), encoding="utf-8")

    @property
    def calls(self) -> list[dict[str, Any]]:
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
