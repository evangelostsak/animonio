import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

import yaml
from PIL import Image, ImageChops

from animonio.character.freeze import freeze
from animonio.character.layers import EXTENDED_MOUTHS, REQUIRED
from animonio.character.load import load as load_character
from animonio.spec.load import load
from animonio.stages.compose.acting.lively.files import Library
from animonio.stages.compose.build import COMPOSITION, compose
from animonio.stages.compose.inputs import Stores
from tests.image.containers import checked
from tests.image.stages.media import TOOLS
from tests.image.stages.test_render import DRIVER, frame_digests

SIDE = 512
TIMES = (0.0, 1.0, 1.7, 2.9)
SNAPSHOT = """\
import json
import sys
from pathlib import Path

from animonio.stages.render.hyperframes import snapshot

composition, output, cache, times = sys.argv[1:]
instants = [float(time) for time in times.split(",")]
shots = snapshot(Path(composition), instants, Path(output), Path(cache))
print(json.dumps([str(path) for path in shots]))
"""
PROJECT = {
    "format": {"width": SIDE, "height": SIDE, "fps": 10},
    "seed": 5,
    "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
    "characters": {"mia": {"ref": "mia@v1", "voice": "narrator"}},
    "scenes": [
        {
            "id": "talk",
            "elements": [
                {
                    "type": "character",
                    "character": "mia",
                    "turns": {"l1": {"head_roll": 20, "head_yaw": 25, "body_roll": -8}},
                }
            ],
            "lines": [{"id": "l1", "speaker": "mia", "text": "Hello there."}],
        }
    ],
}
TIMELINE = {
    "fps": 10,
    "frames": 30,
    "scenes": [
        {"id": "talk", "start": 0, "end": 30, "lines": [{"id": "l1", "start": 4, "end": 24}]}
    ],
}
CUES = [
    {"start": 0.0, "end": 0.5, "shape": "X"},
    {"start": 0.5, "end": 1.2, "shape": "D"},
    {"start": 1.2, "end": 2.0, "shape": "F"},
]


def picture(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGB")


def different(first: Image.Image, second: Image.Image) -> int:
    return sum(ImageChops.difference(first, second).convert("L").histogram()[17:])


def changed(first: Path, second: Path) -> int:
    return different(picture(first), picture(second))


class PuppetRenderTest(unittest.TestCase):
    workspace: ClassVar[tempfile.TemporaryDirectory[str]]
    root: ClassVar[Path]
    composition: ClassVar[Path]
    forward: ClassVar[list[Path]]
    backward: ClassVar[list[Path]]
    digests: ClassVar[dict[int, list[str]]]

    @classmethod
    def snapshots(cls, times: tuple[float, ...], name: str) -> list[Path]:
        printed = checked(
            cls.root,
            "python",
            "-c",
            SNAPSHOT,
            str(cls.composition),
            str(cls.root / name),
            str(cls.root / "cache" / name),
            ",".join(str(time) for time in times),
        )
        return [Path(path) for path in json.loads(printed)]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        cls.root = Path(cls.workspace.name)
        characters, work = cls.root / "characters", cls.root / "work"
        directory = characters / "mia"
        model = directory / "puppet" / "model.inp"
        model.parent.mkdir(parents=True)
        subprocess.run(
            [sys.executable, "-m", "image2live2d", "--sample", "--fullbody", "-o", str(model)],
            cwd=cls.root,
            capture_output=True,
            check=True,
        )
        blank = io.BytesIO()
        Image.new("RGBA", (SIDE, SIDE)).save(blank, format="PNG")
        for layer in (*REQUIRED, *EXTENDED_MOUTHS):
            path = directory / "layers" / f"{layer}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blank.getvalue())
        definition = {
            "name": "Mia",
            "kind": "puppet",
            "input": {"illustration": "illustration.png"},
            "voice": {"engine": "speech", "model": "kokoro", "voice": "af_heart"},
            "canvas": {"width": SIDE, "height": SIDE},
            "layer_format": "png",
            "anchors": {
                "head_pivot": {"x": 256, "y": 280},
                "eyes": {"x": 256, "y": 180},
                "mouth": {"x": 256, "y": 240},
            },
        }
        (directory / "character.yml").write_text(yaml.safe_dump(definition), encoding="utf-8")
        freeze(load_character(characters, "mia"))
        (work / "cues").mkdir(parents=True)
        (work / "timeline.json").write_text(json.dumps(TIMELINE), encoding="utf-8")
        (work / "cues" / "l1.json").write_text(
            json.dumps({"rhubarb": "1.14.0", "cues": CUES}), encoding="utf-8"
        )
        project = cls.root / "project.yml"
        project.write_text(yaml.safe_dump(PROJECT, sort_keys=False), encoding="utf-8")
        stores = Stores(characters, cls.root, Library(None))
        compose(load(project), cls.root, stores, work, TOOLS)
        cls.composition = work / COMPOSITION
        cls.forward = cls.snapshots(TIMES, "forward")
        cls.backward = cls.snapshots(TIMES[::-1], "backward")[::-1]
        cls.digests = {}
        for workers in (1, 2):
            video = cls.root / f"video-{workers}.mp4"
            cache = cls.root / "cache" / f"render-{workers}"
            checked(
                cls.root,
                "python",
                "-c",
                DRIVER,
                str(cls.composition),
                str(video),
                str(cache),
                str(workers),
            )
            cls.digests[workers] = frame_digests(video)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    def test_every_frame_is_the_same_whatever_the_seek_order(self) -> None:
        for time, forward, backward in zip(TIMES, self.forward, self.backward, strict=True):
            with self.subTest(time=time):
                self.assertEqual(forward.read_bytes(), backward.read_bytes())

    def test_any_number_of_workers_renders_the_same_frames(self) -> None:
        self.assertEqual(len(self.digests[1]), 30)
        self.assertEqual(self.digests[2], self.digests[1])

    def test_the_puppet_is_drawn(self) -> None:
        resting = picture(self.forward[0])
        self.assertGreater(different(resting, Image.new("RGB", resting.size)), 5000)

    def test_the_mouth_opens_while_the_puppet_speaks(self) -> None:
        mouth = (216, 220, 296, 262)
        before = picture(self.forward[0]).crop(mouth)
        open_mouth = picture(self.forward[1]).crop(mouth)
        self.assertGreater(different(before, open_mouth), 20)

    def test_the_puppet_turns_at_its_line(self) -> None:
        self.assertGreater(changed(self.forward[0], self.forward[3]), 1000)
