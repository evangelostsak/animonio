import hashlib
import json
import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any, Self

import yaml

from animonio.character.freeze import freeze
from animonio.character.layers import REQUIRED
from animonio.character.load import load as load_character
from animonio.pipeline.cache import tree
from animonio.pipeline.run import Console, Request
from animonio.pipeline.stages import Tools
from animonio.stages.audio.loudness import EBUR128, Loudness
from animonio.stages.captions.align import script_words
from animonio.stages.compose.acting.lively.files import ACTIONS, MOVEMENTS, SITUATIONS, Library
from animonio.stages.compose.inputs import Stores
from animonio.stages.render.port import Progress
from animonio.stages.speech import audio
from tests.repository import ROOT
from tests.unit.character.samples.drawings import definition, svg, write_character
from tests.unit.stages.audio.fakes import summary
from tests.unit.stages.compose.studio import write_dummy
from tests.unit.stages.qa.fakes import FakeCapture, described
from tests.unit.stages.qa.fakes import audio as audio_stream
from tests.unit.stages.qa.fakes import video as video_stream
from tests.unit.stages.speech.fakes import Reply, verbose, wav

KOKORO = "speaches-ai/Kokoro-82M-v1.0-ONNX"
WHISPER = "Systran/faster-whisper-tiny.en"
FFMPEG_VERSION = "7.1.5-0+deb13u1"
PAPER = svg(64, 48, "paper")
BED = b"RIFF bed"
MIXED = Loudness(-16.0, -1.5)
LINES = {"intro-1": "Hi, I am Ada.", "intro-2": "Bye for now."}


def document() -> dict[str, Any]:
    return {
        "format": {"width": 64, "height": 48, "fps": 10},
        "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
        "characters": {"ada": {"ref": "ada@v1", "voice": "narrator"}},
        "assets": {"paper": "paper.svg", "bed": "bed.wav"},
        "music": {"asset": "bed", "gain": 0.25},
        "captions": {"burn_in": True},
        "scenes": [
            {
                "id": "intro",
                "background": "paper",
                "elements": [{"type": "character", "character": "ada"}],
                "lines": [
                    {"id": "intro-1", "speaker": "ada", "text": LINES["intro-1"]},
                    {"id": "intro-2", "voice": "narrator", "text": LINES["intro-2"], "hold": 0.5},
                ],
            },
            {"id": "outro", "min_duration": 1.0},
        ],
    }


def level(text: str) -> int:
    return 1000 + sum(map(ord, text)) % 1000


def take(text: str, *rest: int) -> bytes:
    """Args:
    text: what the engine hears in the take, once it has spoken the same text itself.
    rest: more samples at the end, which make the take longer.
    """
    return wav((0, 900, level(text), 800, -900, *rest, 0))


class Engine:
    def __init__(self, misheard: dict[str, str]) -> None:
        self.misheard = misheard
        self.spoken: dict[int, str] = {}

    def __call__(self, request: dict[str, Any]) -> Reply:
        if "input" in request:
            text = request["input"]
            self.spoken[level(text)] = text
            return Reply(200, take(text))
        heard = audio.decode(request["file"])
        text = self.spoken[heard.samples[1]]
        words = script_words(self.misheard.get(text, text))
        step = heard.duration / len(words)
        return Reply(
            200,
            verbose(
                *(
                    (f" {word}", index * step, (index + 1) * step)
                    for index, word in enumerate(words)
                )
            ),
        )


class FFmpeg:
    def __init__(self, loudness: Loudness) -> None:
        self.loudness = loudness
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        sources = [
            Path(arguments[index + 1]) for index, part in enumerate(arguments) if part == "-i"
        ]
        heard = hashlib.sha256(json.dumps(list(arguments)).encode())
        for source in sources:
            heard.update(source.read_bytes() if source.is_file() else b"missing")
        written = heard.hexdigest().encode()
        if "-filter_complex" not in arguments:
            Path(arguments[-1]).write_bytes(written)
            return ""
        chain = arguments[arguments.index("-filter_complex") + 1]
        if chain.endswith(f"{EBUR128}[out]"):
            return summary(self.loudness)
        for index, part in enumerate(arguments):
            if part == "-c:a":
                output = Path(arguments[index + 2])
                recorded = output.parent.name == "recordings"
                output.write_bytes(sources[0].read_bytes() if recorded else written)
        return ""


class FFprobe:
    def __init__(self, work: Path) -> None:
        self.work = work
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str:
        self.calls.append(list(arguments))
        if "a:0" in arguments:
            return json.dumps({"frames": [{"nb_samples": 1024}]})
        laid = json.loads((self.work / "timeline.json").read_text(encoding="utf-8"))
        seconds = f"{laid['frames'] / laid['fps']:.6f}"
        return described(
            video_stream(
                r_frame_rate=f"{laid['fps']}/1",
                nb_read_packets=str(laid["frames"]),
                duration=seconds,
            ),
            audio_stream(duration=seconds),
        )


class Renderer:
    def __init__(self) -> None:
        self.calls: list[Path] = []

    def render(self, composition: Path, output: Path, progress: Progress) -> None:
        self.calls.append(composition)
        progress(1, 2)
        progress(2, 2)
        output.write_bytes(json.dumps(tree(composition)).encode())


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 0.5
        return self.now


class Studio:
    def __init__(self) -> None:
        self.workspace = tempfile.TemporaryDirectory()
        root = Path(self.workspace.name)
        self.source, self.characters = root / "project", root / "characters"
        self.stores = Stores(self.characters, root / "environments", Library(None))
        self.work = root / "build" / "work"
        self.output = root / "out" / "renders" / "intro.mp4"
        self.project = self.source / "project.yml"
        self.engines = root / "engines.yml"
        self.source.mkdir()
        (self.source / "paper.svg").write_bytes(PAPER)
        (self.source / "bed.wav").write_bytes(BED)
        self.write_project(document())
        self.write_engines("http://127.0.0.1:9")
        write_character(self.characters, "ada", definition(name="Ada", kind="portrait"), REQUIRED)
        freeze(load_character(self.characters, "ada"))
        self.ffmpeg = FFmpeg(MIXED)
        self.ffprobe = FFprobe(self.work)
        self.renderer = Renderer()
        self.capture = FakeCapture()
        self.said: list[str] = []
        self.warned: list[str] = []
        self.rendered: list[tuple[int, int]] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.workspace.cleanup()

    def write_project(self, value: dict[str, Any]) -> None:
        self.project.write_text(yaml.safe_dump(value), encoding="utf-8")

    def write_moves(self) -> Path:
        """Lets a 3D character play the own files of the examples in the second scene.

        Returns the workspace that holds these, and an action that the project does not name.
        """
        space = Path(self.workspace.name) / "space"
        for name in (ACTIONS, MOVEMENTS, SITUATIONS):
            shutil.copytree(ROOT / "examples" / name, space / name)
        shrug = space / ACTIONS / "two-legged" / "shrug.yml"
        shutil.copyfile(shrug, shrug.with_name("spare.yml"))
        freeze(write_dummy(self.characters))
        value = document()
        value["characters"]["ann"] = {"ref": "dummy@v1", "voice": "narrator"}
        value["scenes"][1] |= {
            "elements": [{"type": "character", "character": "ann", "acts": [{"action": "shrug"}]}],
            "situations": [{"holds": ["proud"]}],
        }
        self.write_project(value)
        self.open_workspace(space)
        return space

    def open_workspace(self, space: Path) -> None:
        """Reads the files of a workspace anew, as every command does."""
        self.stores = replace(self.stores, library=Library(space))

    def write_engines(self, url: str) -> None:
        engines = {
            "engines": {
                "speech": {
                    "url": url,
                    "timeout": 5,
                    "models": {"kokoro": KOKORO, "whisper": WHISPER},
                }
            },
            "transcription": {"engine": "speech", "model": "whisper"},
        }
        self.engines.write_text(yaml.safe_dump(engines), encoding="utf-8")

    def tools(self) -> Tools:
        return Tools(self.ffmpeg, self.ffprobe, self.renderer, self.capture, lambda: FFMPEG_VERSION)

    def console(self) -> Console:
        return Console(
            self.said.append, self.warned.append, lambda *done: self.rendered.append(done)
        )

    def request(self, start: str | None) -> Request:
        return Request(self.project, self.engines, self.stores, self.work, self.output, start)

    def report(self) -> dict[str, Any]:
        text = self.output.with_suffix(".render.json").read_text(encoding="utf-8")
        loaded: dict[str, Any] = json.loads(text)
        return loaded

    def statuses(self) -> dict[str, str]:
        return {stage["name"]: stage["status"] for stage in self.report()["stages"]}
