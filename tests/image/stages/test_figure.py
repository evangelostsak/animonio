import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from typing import ClassVar

import yaml
from PIL import Image

from animonio.character.freeze import freeze
from animonio.spec.load import load
from animonio.stages.compose.build import COMPOSITION, compose
from tests.image.containers import checked
from tests.image.stages.media import TOOLS
from tests.image.stages.test_puppet import SNAPSHOT, different, picture
from tests.image.stages.test_render import DRIVER, frame_digests
from tests.unit.stages.compose.studio import write_dummy

HEIGHT = 720
PAPER = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 2 1">'
    '<rect width="2" height="1" fill="#fff"/></svg>'
)
WHITE = (255, 255, 255)
FACE = (248, 80, 472, 272)
LEGS = (248, 500, 472, 680)
TUNIC = (320, 320, 400, 400)
GROUND = (0, 472, 248, 680)
TIMES = (0.0, 1.2, 1.7, 2.9)
PROJECT = {
    "format": {"width": 2 * HEIGHT, "height": HEIGHT, "fps": 10},
    "seed": 5,
    "voices": {"dummy": {"engine": "speech", "model": "kokoro", "voice": "am_puck"}},
    "characters": {
        "plain": {"ref": "dummy@v1", "voice": "dummy"},
        "winter": {"ref": "dummy@v1", "voice": "dummy", "outfit": "winter"},
    },
    "assets": {"paper": "paper.svg"},
    "scenes": [
        {
            "id": "talk",
            "background": "paper",
            "elements": [
                {"type": "character", "character": "plain", "x": 0.25},
                {"type": "character", "character": "winter", "x": 0.75},
            ],
            "lines": [{"id": "l1", "speaker": "plain", "text": "Hello there."}],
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


def half(path: Path, number: int) -> Image.Image:
    return picture(path).crop((number * HEIGHT, 0, (number + 1) * HEIGHT, HEIGHT))


def tones(image: Image.Image) -> Counter[tuple[int, ...]]:
    data = image.tobytes()
    return Counter(
        tone for tone in zip(data[0::3], data[1::3], data[2::3], strict=True) if tone != WHITE
    )


class FigureRenderTest(unittest.TestCase):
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
        cls.addClassCleanup(cls.workspace.cleanup)
        cls.root = Path(cls.workspace.name)
        characters, work = cls.root / "characters", cls.root / "work"
        freeze(write_dummy(characters))
        (work / "cues").mkdir(parents=True)
        (work / "timeline.json").write_text(json.dumps(TIMELINE), encoding="utf-8")
        (work / "cues" / "l1.json").write_text(
            json.dumps({"rhubarb": "1.14.0", "cues": CUES}), encoding="utf-8"
        )
        (cls.root / "paper.svg").write_text(PAPER, encoding="utf-8")
        project = cls.root / "project.yml"
        project.write_text(yaml.safe_dump(PROJECT, sort_keys=False), encoding="utf-8")
        compose(load(project), cls.root, characters, work, TOOLS)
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

    def test_every_frame_is_the_same_whatever_the_seek_order(self) -> None:
        for time, forward, backward in zip(TIMES, self.forward, self.backward, strict=True):
            with self.subTest(time=time):
                self.assertEqual(forward.read_bytes(), backward.read_bytes())

    def test_any_number_of_workers_renders_the_same_frames(self) -> None:
        self.assertEqual(len(self.digests[1]), 30)
        self.assertEqual(self.digests[2], self.digests[1])

    def test_it_is_drawn_in_flat_tones_with_a_dark_outline(self) -> None:
        plain = half(self.forward[0], 0)
        cloth = tones(plain.crop(TUNIC))
        [(flat, _)] = cloth.most_common(1)
        near = sum(
            count
            for tone, count in cloth.items()
            if max(abs(one - other) for one, other in zip(tone, flat, strict=True)) <= 6
        )
        self.assertGreater(near, 0.95 * sum(cloth.values()))
        legs = tones(plain.crop(LEGS))
        self.assertGreater(sum(count for tone, count in legs.items() if max(tone) < 130), 200)

    def test_its_shadow_lies_on_the_ground_beside_it(self) -> None:
        shadow = tones(half(self.forward[0], 0).crop(GROUND))
        [(tone, count)] = shadow.most_common(1)
        self.assertGreater(count, 1000)
        self.assertEqual(tone, (184, 184, 184))

    def test_only_the_speaker_opens_its_mouth(self) -> None:
        speaker = [half(path, 0).crop(FACE) for path in self.forward]
        listener = [half(path, 1).crop(FACE) for path in self.forward]
        self.assertGreater(different(speaker[0], speaker[1]), 20)
        self.assertGreater(different(speaker[0], speaker[1]), different(listener[0], listener[1]))

    def test_each_one_wears_its_own_outfit(self) -> None:
        plain, winter = (half(self.forward[0], number) for number in (0, 1))
        self.assertGreater(different(plain, winter), 5000)
