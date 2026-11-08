import json
import os
import sys
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from unittest import mock

PINNED = "\nRhubarb Lip Sync version 1.14.0\n\n"
SCRIPT = """\
#!{python}
import json
import sys
from pathlib import Path

here = Path(__file__).parent
plan = json.loads((here / "plan.json").read_text(encoding="utf-8"))
arguments = sys.argv[1:]
dialog = None
if "--dialogFile" in arguments:
    dialog = Path(arguments[arguments.index("--dialogFile") + 1]).read_text(encoding="utf-8")
with (here / "calls.jsonl").open("a", encoding="utf-8") as calls:
    calls.write(json.dumps({{"arguments": arguments, "dialog": dialog}}) + "\\n")
if arguments == ["--version"]:
    sys.stdout.buffer.write(plan["version"].encode("latin-1"))
    sys.exit(0)
answer = plan["answers"].get(Path(arguments[-1]).name, plan["answer"])
sys.stdout.buffer.write(answer.encode("latin-1"))
sys.stderr.buffer.write(plan["stderr"].encode("latin-1"))
sys.exit(plan["status"])
"""


def answer(*cues: tuple[float, float, str]) -> str:
    return json.dumps(
        {
            "metadata": {"soundFile": "takes/l01.wav", "duration": cues[-1][1]},
            "mouthCues": [
                {"start": start, "end": end, "value": value} for start, end, value in cues
            ],
        }
    )


def absent(directory: Path) -> mock._patch_dict:
    directory.mkdir(parents=True, exist_ok=True)
    return mock.patch.dict(os.environ, {"PATH": str(directory)})


class FakeRhubarb:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.environment = absent(directory)
        script = directory / "rhubarb"
        script.write_text(SCRIPT.format(python=sys.executable), encoding="utf-8")
        script.chmod(0o755)
        self.plan()

    def plan(
        self,
        *,
        version: str = PINNED,
        answers: dict[str, str] | None = None,
        default: str = "",
        status: int = 0,
        stderr: str = "",
    ) -> None:
        document = {
            "version": version,
            "answers": answers or {},
            "answer": default,
            "status": status,
            "stderr": stderr,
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
