import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Self

import yaml

from animonio.character.figure.files import Figure, load_figure
from animonio.character.freeze import freeze
from animonio.character.layers import REQUIRED
from animonio.character.load import load as load_character
from animonio.spec.load import load
from animonio.spec.models import Project
from animonio.stages.compose.acting.lively.files import Library
from animonio.stages.compose.inputs import Stores
from tests.repository import ROOT
from tests.unit.character.samples.drawings import EVERY_LAYER, definition, png, svg, write_character

PAPER = svg(64, 48, "paper")
LOGO = png(8, 8, 6, [])
TIMELINE = {
    "fps": 10,
    "frames": 80,
    "scenes": [
        {
            "id": "intro",
            "start": 0,
            "end": 60,
            "lines": [
                {"id": "intro-1", "start": 4, "end": 24},
                {"id": "intro-2", "start": 28, "end": 52},
            ],
        },
        {"id": "outro", "start": 60, "end": 80, "lines": []},
    ],
}
CUES = {
    "intro-1": [
        {"start": 0.0, "end": 0.5, "shape": "X"},
        {"start": 0.5, "end": 1.2, "shape": "B"},
        {"start": 1.2, "end": 2.0, "shape": "G"},
    ]
}
WORDS = {
    "intro-1": [
        {"text": "Hi,", "start": 0.0, "end": 0.4},
        {"text": "I", "start": 0.5, "end": 0.6},
        {"text": "am", "start": 0.7, "end": 0.9},
        {"text": "Max.", "start": 1.0, "end": 1.8},
    ],
    "intro-2": [
        {"text": "Max", "start": 0.0, "end": 0.4},
        {"text": "shows", "start": 0.5, "end": 0.9},
        {"text": "you", "start": 1.0, "end": 1.2},
        {"text": "around.", "start": 1.3, "end": 2.2},
    ],
}


def document() -> dict[str, Any]:
    return {
        "format": {"width": 64, "height": 48, "fps": 10},
        "seed": 3,
        "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
        "characters": {
            "max": {"ref": "max@v1", "voice": "narrator"},
            "ada": {"ref": "ada@v1", "voice": "narrator"},
        },
        "assets": {"paper": "paper.svg", "logo": "logo.png"},
        "captions": {"burn_in": True, "enter": "fade-in", "exit": "fade-out"},
        "scenes": [
            {
                "id": "intro",
                "background": "paper",
                "elements": [
                    {
                        "type": "character",
                        "character": "max",
                        "x": 0.3,
                        "y": 0.6,
                        "pose": "wave",
                        "poses": {"intro-2": None},
                        "enter": "slide-in-left",
                        "exit": "fade-out",
                    },
                    {
                        "type": "text",
                        "text": "Meet Max",
                        "y": 0.2,
                        "enter": "rise",
                        "exit": "sink",
                        "until_line": "intro-1",
                    },
                    {
                        "type": "image",
                        "asset": "logo",
                        "x": 0.85,
                        "y": 0.15,
                        "enter": "pop-in",
                        "exit": "slide-out-right",
                        "from_line": "intro-2",
                    },
                ],
                "lines": [
                    {"id": "intro-1", "speaker": "max", "text": "Hi, I am Max."},
                    {"id": "intro-2", "voice": "narrator", "text": "Max shows you around."},
                ],
            },
            {
                "id": "outro",
                "min_duration": 2.0,
                "elements": [{"type": "character", "character": "ada"}],
            },
        ],
    }


def write_dummy(store: Path) -> Figure:
    folder = store / "dummy"
    shutil.copytree(ROOT / "characters" / "dummy", folder, ignore=shutil.ignore_patterns("v*"))
    return load_figure(folder, "dummy")


class Studio:
    def __init__(self) -> None:
        self.workspace = tempfile.TemporaryDirectory()
        root = Path(self.workspace.name)
        self.source, self.characters, self.work = (
            root / "project",
            root / "characters",
            root / "work",
        )
        self.stores = Stores(self.characters, root / "environments", Library(None))
        self.source.mkdir()
        (self.work / "cues").mkdir(parents=True)
        (self.source / "paper.svg").write_bytes(PAPER)
        (self.source / "logo.png").write_bytes(LOGO)
        write_character(self.characters, "max", definition(), EVERY_LAYER)
        freeze(load_character(self.characters, "max"))
        write_character(self.characters, "ada", definition(name="Ada", kind="portrait"), REQUIRED)
        freeze(load_character(self.characters, "ada"))
        self.write_json("timeline.json", TIMELINE)
        self.write_json("words.json", {line: {"words": words} for line, words in WORDS.items()})
        for line, cues in CUES.items():
            self.write_json(f"cues/{line}.json", {"rhubarb": "1.14.0", "cues": cues})

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.workspace.cleanup()

    def write_json(self, relative: str, value: object) -> None:
        (self.work / relative).write_text(json.dumps(value), encoding="utf-8")

    def project(self, value: dict[str, Any]) -> Project:
        path = self.source / "project.yml"
        path.write_text(yaml.safe_dump(value), encoding="utf-8")
        return load(path)
