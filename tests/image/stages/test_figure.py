import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from typing import ClassVar

import numpy as np
import yaml
from PIL import Image

from animonio.character.freeze import freeze
from animonio.spec.load import load
from animonio.stages.compose.acting.lively.files import Library
from animonio.stages.compose.build import COMPOSITION, compose
from animonio.stages.compose.inputs import Stores
from tests.image.containers import checked
from tests.image.stages.media import TOOLS
from tests.image.stages.test_puppet import SNAPSHOT, different, picture
from tests.image.stages.test_render import DRIVER, frame_digests
from tests.unit.character.figure.action.bodies import Array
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
COAT = (732, 325, 766, 392)
BESIDE = (560, 200, 880, 460)
LEFT = (0, 0, 440, HEIGHT)
RIGHT = (1000, 0, 2 * HEIGHT, HEIGHT)
TIMES = (0.0, 1.2, 1.7, 2.9, 3.0, 4.9, 6.9, 7.5)
CROSSING = slice(4, 7)
HOLDING = 7
PURPLE = 15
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
        },
        {
            "id": "cross",
            "background": "paper",
            "min_duration": 4.0,
            "situations": [
                {"after": 2.0, "holds": ["cold", "unwell"], "who": ["winter"]},
            ],
            "elements": [
                {"type": "character", "character": "winter", "x": 0.5},
                {
                    "type": "character",
                    "character": "plain",
                    "x": 0.1,
                    "depth": 1,
                    "acts": [
                        {"face": "right"},
                        {"after": 0.3, "action": "run", "go": {"x": 0.9, "depth": 1}},
                    ],
                },
            ],
        },
        {
            "id": "hold",
            "background": "paper",
            "min_duration": 1.0,
            "elements": [
                {
                    "type": "character",
                    "character": "plain",
                    "x": 0.25,
                    "lively": 0,
                    "holds": {"left": "flag"},
                },
                {
                    "type": "character",
                    "character": "winter",
                    "x": 0.75,
                    "lively": 0,
                    "outfit": "plain",
                    "accessories": [],
                    "holds": {"right": "flag"},
                },
            ],
        },
    ],
}
TIMELINE = {
    "fps": 10,
    "frames": 80,
    "scenes": [
        {"id": "talk", "start": 0, "end": 30, "lines": [{"id": "l1", "start": 4, "end": 24}]},
        {"id": "cross", "start": 30, "end": 70, "lines": []},
        {"id": "hold", "start": 70, "end": 80, "lines": []},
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


def share(found: Counter[tuple[int, ...]], tone: tuple[int, ...]) -> float:
    """Returns how much of the drawn part has nearly that tone."""
    near = sum(
        count
        for other, count in found.items()
        if max(abs(one - two) for one, two in zip(tone, other, strict=True)) <= 6
    )
    return near / found.total()


def purple(image: Image.Image) -> Array:
    """Returns the row and the column of every pixel in the colour of the coat and the flag."""
    red, green, blue = np.moveaxis(np.asarray(image, dtype=np.int16), 2, 0)
    return np.argwhere(np.minimum(red, blue) - green > PURPLE).astype(float)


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

    def test_every_frame_is_the_same_whatever_the_seek_order(self) -> None:
        for time, forward, backward in zip(TIMES, self.forward, self.backward, strict=True):
            with self.subTest(time=time):
                self.assertEqual(forward.read_bytes(), backward.read_bytes())

    def test_any_number_of_workers_renders_the_same_frames(self) -> None:
        self.assertEqual(len(self.digests[1]), 80)
        self.assertEqual(self.digests[2], self.digests[1])

    def test_it_is_drawn_in_flat_tones_with_a_dark_outline(self) -> None:
        plain = half(self.forward[0], 0)
        cloth = tones(plain.crop(TUNIC))
        [(flat, _)] = cloth.most_common(1)
        self.assertGreater(share(cloth, flat), 0.95)
        legs = tones(plain.crop(LEGS))
        self.assertGreater(sum(count for tone, count in legs.items() if max(tone) < 130), 200)

    def test_its_shadow_lies_on_the_ground_beside_it(self) -> None:
        shadow = tones(half(self.forward[0], 0).crop(GROUND))
        [(tone, count)] = shadow.most_common(1)
        self.assertGreater(count, 1000)
        self.assertEqual(tone, (184, 184, 184))

    def test_only_the_speaker_opens_its_mouth(self) -> None:
        speaker = [half(path, 0).crop(FACE) for path in self.forward[: CROSSING.start]]
        listener = [half(path, 1).crop(FACE) for path in self.forward[: CROSSING.start]]
        self.assertGreater(different(speaker[0], speaker[1]), 20)
        self.assertGreater(different(speaker[0], speaker[1]), different(listener[0], listener[1]))

    def test_each_one_wears_its_own_outfit(self) -> None:
        plain, winter = (half(self.forward[0], number) for number in (0, 1))
        self.assertGreater(different(plain, winter), 5000)

    def test_a_scene_changes_the_outfit_and_the_flag_in_the_right_hand_mirrors_the_left(
        self,
    ) -> None:
        self.assertGreater(len(purple(half(self.forward[0], 1))), 10000)
        left, right = (purple(half(self.forward[HOLDING], number)) for number in (0, 1))
        self.assertGreater(len(left), 200)
        self.assertLess(len(left), 5000)
        self.assertGreater(left[:, 1].min(), HEIGHT / 2)
        mirrored = np.column_stack([right[:, 0], HEIGHT - 1 - right[:, 1]])
        for shape, other in (
            (left.min(axis=0), mirrored.min(axis=0)),
            (left.max(axis=0), mirrored.max(axis=0)),
        ):
            np.testing.assert_allclose(shape, other, atol=4)
        self.assertEqual(len(purple(half(self.forward[0], 0))), 0)

    def test_a_character_runs_from_one_side_to_the_other(self) -> None:
        before, _, after = (picture(path) for path in self.forward[CROSSING])
        for name, side, there, gone in (
            ("left", LEFT, before, after),
            ("right", RIGHT, after, before),
        ):
            with self.subTest(side=name):
                self.assertGreater(tones(there.crop(side)).total(), 10000)
                self.assertEqual(tones(gone.crop(side)).total(), 0)

    def test_a_situation_changes_how_a_character_stands(self) -> None:
        still, before, after = (picture(path).crop(BESIDE) for path in self.forward[CROSSING])
        self.assertGreater(different(still, after), 2 * different(still, before))

    def test_a_nearer_character_covers_the_one_that_runs_behind_it(self) -> None:
        alone, behind, _ = (picture(path) for path in self.forward[CROSSING])
        self.assertGreater(different(alone.crop(BESIDE), behind.crop(BESIDE)), 1000)
        [(coat, _)] = tones(alone.crop(COAT)).most_common(1)
        self.assertGreater(share(tones(behind.crop(COAT)), coat), 0.95)
