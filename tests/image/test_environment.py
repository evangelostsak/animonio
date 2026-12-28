import itertools
import json
import shutil
import struct
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import yaml
from PIL import Image

from animonio.character.freeze import freeze
from animonio.environment.frozen import freeze as freeze_world
from animonio.environment.load import load_world
from animonio.stages.compose.acting.lively.files import Library
from animonio.stages.compose.acting.space import Space
from animonio.stages.compose.build import COMPOSITION
from animonio.stages.compose.inputs import Stores
from animonio.stages.compose.tracks import at
from tests.image.containers import checked
from tests.image.stages.test_puppet import SNAPSHOT
from tests.image.stages.test_render import DRIVER, frame_digests
from tests.repository import ROOT
from tests.unit.character.figure.glbs import BLENDER, glb
from tests.unit.stages.compose.acting.test_space import seen
from tests.unit.stages.compose.studio import write_dummy

type Colour = tuple[int, int, int]
type Pixels = np.ndarray[tuple[int, ...], np.dtype[np.int16]]

WIDTH, HEIGHT, FPS = 960, 540, 10
GROUND, WALL, SHADE = (200, 200, 200), (90, 140, 200), (150, 150, 150)
NEAR, FAR = (20, 40, 220), (220, 30, 30)
GLOW = ((250, 200, 0), (0, 200, 90), (200, 0, 200))
WHITE = (255, 255, 255)
WALK = (0.0, 1.0, 2.0, 3.0, 4.9)
STILL = tuple(round(5 + step / FPS, 1) for step in range(30))
DUSK = (8.5,)
TIMES = (*WALK, *STILL, *DUSK)
FOREST = ROOT / "environments" / "forest" / "models"
DRAWN = {"drawn": "This test"}
LIGHT = {
    "side": -50,
    "height": 45,
    "colour": "#ffffff",
    "strength": 2,
    "sky": "#ffffff",
    "bounce": "#ffffff",
    "fill": 2,
    "shadow": 0.25,
}
YARD: dict[str, Any] = {
    "name": "Yard",
    "edges": {"left": 9, "right": 9, "back": 8, "front": 2.5, "top": 7},
    "ground": {"colour": "#c8c8c8"},
    "backdrop": {"colour": "#5a8cc8"},
    "light": LIGHT,
    "places": {
        "start": {"across": -2, "depth": 0.4},
        "end": {"across": 2, "depth": 0.4},
        "middle": {"across": 0, "depth": 0.4},
        "side": {"across": 0.6, "depth": 0.4},
    },
    "things": {
        "near": {"picture": "near", "across": -0.4, "depth": -0.6, "height": 0.4},
        "far": {"picture": "far", "across": -0.6, "depth": 5, "height": 2},
        "tree": {"model": "tree", "across": 2.8, "depth": 4, "height": 3},
        "glow": {"clip": "glow", "across": 1.5, "depth": 2, "height": 0.6, "lift": 0.6, "fps": 5},
    },
}
CARD: dict[str, Any] = {"across": -1.2, "depth": 2, "height": 0.4, "lift": 0.6}
CARDS = {"slow": {"model": "slow"} | CARD, "quick": {"model": "quick"} | CARD}
SLOW, QUICK = (255, 0, 255), (0, 255, 255)
HEAVY = 32 * 1024 * 1024
PROJECT: dict[str, Any] = {
    "format": {"width": WIDTH, "height": HEIGHT, "fps": FPS},
    "seed": 5,
    "voices": {"dummy": {"engine": "speech", "model": "kokoro", "voice": "am_puck"}},
    "characters": {"plain": {"ref": "dummy@v1", "voice": "dummy"}},
    "captions": {"burn_in": True},
    "scenes": [
        {
            "id": "walk",
            "environment": "yard@v1",
            "camera": [{"frame": "wide", "show": ["plain"], "follow": True}],
            "elements": [
                {
                    "type": "character",
                    "character": "plain",
                    "place": "start",
                    "acts": [{"go": "end"}],
                },
                {"type": "text", "text": "Title", "x": 0.15, "y": 0.08},
            ],
            "lines": [{"id": "l1", "voice": "dummy", "text": "Hello there."}],
        },
        {
            "id": "still",
            "environment": "yard@v1",
            "min_duration": 3.0,
            "camera": [{"show": ["plain"]}, {"after": 0.3, "show": ["side"], "seconds": 2.4}],
            "elements": [{"type": "character", "character": "plain", "place": "middle"}],
        },
        {
            "id": "dusk",
            "environment": "dusk@v1",
            "min_duration": 1.0,
            "elements": [{"type": "character", "character": "plain", "place": "middle"}],
        },
    ],
}
TIMELINE = {
    "fps": FPS,
    "frames": 90,
    "scenes": [
        {"id": "walk", "start": 0, "end": 50, "lines": [{"id": "l1", "start": 0, "end": 50}]},
        {"id": "still", "start": 50, "end": 80, "lines": []},
        {"id": "dusk", "start": 80, "end": 90, "lines": []},
    ],
}
WORDS = {
    "l1": {
        "words": [
            {"text": "Hello", "start": 0.0, "end": 2.0},
            {"text": "there.", "start": 2.0, "end": 5.0},
        ]
    }
}


def write_yaml(path: Path, document: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def card(colour: Colour, padding: int) -> bytes:
    """Returns the model of an upright square of one plain colour, with that many unused bytes."""
    corners = struct.pack("<12f", -0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0)
    data = corners + struct.pack("<6H", 0, 1, 2, 0, 2, 3) + bytes(padding)
    document = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0], "extras": {"blender": BLENDER}}],
        "nodes": [{"name": "card", "mesh": 0, "extras": {"shading": "flat"}}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
        "materials": [
            {"pbrMetallicRoughness": {"baseColorFactor": [*(part / 255 for part in colour), 1]}}
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 4,
                "type": "VEC3",
                "min": [-0.5, 0, 0],
                "max": [0.5, 1, 0],
            },
            {"bufferView": 1, "componentType": 5123, "count": 6, "type": "SCALAR"},
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(corners)},
            {"buffer": 0, "byteOffset": len(corners), "byteLength": 12},
        ],
        "buffers": [{"byteLength": len(data)}],
    }
    return glb(document, data)


def write_world(store: Path, name: str, document: dict[str, Any]) -> None:
    directory = store / name
    write_yaml(directory / "environment.yml", document)
    (directory / "models").mkdir()
    for file in ("build.py", "tree.glb"):
        shutil.copy(FOREST / file, directory / "models" / file)
    (directory / "models" / "slow.glb").write_bytes(card(SLOW, HEAVY))
    (directory / "models" / "quick.glb").write_bytes(card(QUICK, 0))
    (directory / "pictures").mkdir()
    for picture, colour in (("near", NEAR), ("far", FAR)):
        Image.new("RGB", (40, 80), colour).save(directory / "pictures" / f"{picture}.png")
        write_yaml(directory / "pictures" / f"{picture}.yml", DRAWN)
    (directory / "clips" / "glow").mkdir(parents=True)
    for number, colour in enumerate(GLOW, start=1):
        Image.new("RGB", (32, 32), colour).save(directory / "clips/glow" / f"glow-{number}.png")
    write_yaml(directory / "clips" / "glow" / "made.yml", DRAWN)
    freeze_world(load_world(store, name))


def like(pixels: Pixels, colour: Colour, reach: int = 8) -> Any:
    """Returns which pixels have nearly that colour."""
    return np.abs(pixels - np.array(colour)).max(axis=-1) <= reach


class EnvironmentTest(unittest.TestCase):
    root: ClassVar[Path]
    composition: ClassVar[Path]
    forward: ClassVar[dict[float, Path]]
    backward: ClassVar[dict[float, Path]]
    digests: ClassVar[dict[int, list[str]]]
    pixels: ClassVar[dict[float, Pixels]]

    @classmethod
    def snapshots(cls, times: tuple[float, ...], name: str) -> dict[float, Path]:
        printed = checked(
            cls.root,
            *("python", "-c", SNAPSHOT, str(cls.composition), str(cls.root / name)),
            str(cls.root / "cache" / name),
            ",".join(str(time) for time in times),
        )
        return dict(zip(times, (Path(path) for path in json.loads(printed)), strict=True))

    @classmethod
    def rendered(cls, workers: int) -> list[str]:
        video = cls.root / f"video-{workers}.mp4"
        cache = cls.root / "cache" / f"render-{workers}"
        driven = (str(cls.composition), str(video), str(cache), str(workers))
        checked(cls.root, "python", "-c", DRIVER, *driven)
        return frame_digests(video)

    @classmethod
    def setUpClass(cls) -> None:
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.root = Path(workspace.name)
        stores = Stores(cls.root / "characters", cls.root / "environments", Library(None))
        freeze(write_dummy(stores.characters))
        write_world(stores.environments, "yard", YARD)
        evening = LIGHT | {"side": 50, "colour": "#ff4000", "fill": 1}
        things = YARD["things"] | CARDS
        write_world(stores.environments, "dusk", YARD | {"light": evening, "things": things})
        work = cls.root / "work"
        work.mkdir()
        (work / "timeline.json").write_text(json.dumps(TIMELINE), encoding="utf-8")
        (work / "words.json").write_text(json.dumps(WORDS), encoding="utf-8")
        write_yaml(cls.root / "project.yml", PROJECT)
        checked(
            cls.root,
            *("animonio", "compose", "--characters", str(stores.characters)),
            *("--environments", str(stores.environments), "--work", str(work)),
            str(cls.root / "project.yml"),
        )
        cls.composition = work / COMPOSITION
        with ThreadPoolExecutor(4) as pool:
            forward = pool.submit(cls.snapshots, TIMES, "forward")
            backward = pool.submit(cls.snapshots, TIMES[::-1], "backward")
            videos = {workers: pool.submit(cls.rendered, workers) for workers in (1, 2)}
            cls.forward, cls.backward = forward.result(), backward.result()
            cls.digests = {workers: video.result() for workers, video in videos.items()}
        cls.pixels = {}
        for time, path in cls.forward.items():
            with Image.open(path) as image:
                cls.pixels[time] = np.asarray(image.convert("RGB"), np.int16)

    def spot(self, scene: str, time: float, point: tuple[float, float, float]) -> tuple[int, int]:
        """Returns the pixel, across and down, where the camera of a scene shows a point."""
        path = self.composition / "stages" / f"{scene}.json"
        camera = json.loads(path.read_text(encoding="utf-8"))["camera"]
        across, up, back = at(camera, round(time * FPS))
        x, y, z = point
        right, down, _ = seen(Space(WIDTH / HEIGHT).aspect, (x - across, y - up, z - back))
        return round(right * WIDTH), round(down * HEIGHT)

    def around(self, time: float, spot: tuple[int, int], reach: int = 3) -> Pixels:
        across, down = spot
        return self.pixels[time][
            max(0, down - reach) : down + reach + 1, max(0, across - reach) : across + reach + 1
        ]

    def drawn(self, time: float) -> Any:
        """Returns which pixels show the character, away from everything else that is not grey."""
        pixels = self.pixels[time]
        grey = np.ptp(pixels, axis=-1) <= 8
        behind = like(pixels, WALL) | (grey & (pixels.min(axis=-1) >= SHADE[0] - 8))
        for colour in (NEAR, FAR, *GLOW):
            behind |= like(pixels, colour)
        return ~behind

    def test_every_frame_is_the_same_whatever_the_seek_order(self) -> None:
        for time in TIMES:
            with self.subTest(time=time):
                self.assertEqual(self.forward[time].read_bytes(), self.backward[time].read_bytes())

    def test_any_number_of_workers_renders_the_same_frames(self) -> None:
        self.assertEqual(len(self.digests[1]), 90)
        self.assertEqual(self.digests[2], self.digests[1])

    def test_the_later_of_two_things_in_one_place_shows_however_long_the_other_loads(self) -> None:
        spot = self.spot("dusk", 8.5, (-1.2, 0.8, -2.0))
        self.assertTrue(like(self.around(8.5, spot), QUICK).all(), self.around(8.5, spot, 0))

    def test_a_wide_shot_shows_the_walking_character_from_the_hair_to_the_feet(self) -> None:
        for time in WALK:
            with self.subTest(time=time):
                above_caption = slice(0, round(0.835 * HEIGHT))
                middle = slice(round(0.4 * WIDTH), round(0.6 * WIDTH))
                drawn = self.drawn(time)[above_caption, middle]
                rows = np.flatnonzero(drawn.sum(axis=1) >= 8) / HEIGHT
                self.assertGreater(rows.min(), 0.1)
                self.assertLess(rows.min(), 0.15)
                self.assertGreater(rows.max(), 0.76)
                self.assertLess(rows.max(), 0.825)

    def test_things_stand_still_in_the_environment_while_the_camera_moves(self) -> None:
        for time in WALK:
            for name, point, colour in (
                ("near", (-0.4, 0.3, 0.6), NEAR),
                ("far", (-0.6, 1.5, -5.0), FAR),
            ):
                across, down = self.spot("walk", time, point)
                if 10 < across < WIDTH - 10:
                    with self.subTest(time=time, name=name):
                        self.assertTrue(like(self.around(time, (across, down)), colour).all())

    def test_near_things_pass_faster_than_far_ones(self) -> None:
        moved = {}
        for colour in (NEAR, FAR):
            across = [
                float(np.flatnonzero(like(self.pixels[time], colour).any(axis=0)).mean())
                for time in (1.0, 2.0)
            ]
            moved[colour] = across[0] - across[1]
        self.assertGreater(moved[FAR], 50)
        self.assertGreater(moved[NEAR], 1.8 * moved[FAR])

    def test_a_character_is_covered_by_what_is_before_it_and_covers_what_is_behind_it(self) -> None:
        across, down = self.spot("walk", 3.0, (-0.4, 0.3, 0.6))
        self.assertLess(abs(across - WIDTH / 2), 0.05 * WIDTH)
        self.assertTrue(like(self.around(3.0, (across, down), 12), NEAR).all())
        head = round(0.25 * HEIGHT)
        beside, on = (round(0.42 * WIDTH), head), (round(0.5 * WIDTH), head)
        self.assertTrue(like(self.around(3.0, beside), FAR).all())
        self.assertFalse(like(self.around(3.0, on), FAR).any())

    def test_text_and_captions_keep_their_place_while_the_camera_moves(self) -> None:
        for name, rows, columns in (
            ("title", slice(0, round(0.16 * HEIGHT)), slice(0, round(0.3 * WIDTH))),
            ("caption", slice(round(0.82 * HEIGHT), HEIGHT), slice(0, WIDTH)),
        ):
            shown = [self.pixels[time][rows, columns] for time in WALK]
            letters = like(shown[0], WHITE, 2)
            with self.subTest(name=name):
                self.assertGreater(int(letters.sum()), 100)
                for other in shown[1:]:
                    self.assertTrue(like(other, WHITE, 12)[letters].all())
                    self.assertTrue(like(shown[0], WHITE, 12)[like(other, WHITE, 2)].all())

    def test_a_clip_shows_its_frames_at_their_own_rate(self) -> None:
        for step, time in enumerate(STILL):
            with self.subTest(time=time):
                spot = self.spot("still", time, (1.5, 0.9, -2.0))
                shown = [bool(like(self.around(time, spot), colour).all()) for colour in GLOW]
                playing = step // 2 % len(GLOW)
                self.assertEqual(shown, [number == playing for number in range(len(GLOW))])

    def shadow(self, time: float) -> Any:
        """Returns which pixels show the shadow of the character, which lies before the tree's."""
        shaded = like(self.pixels[time], SHADE, 3)
        shaded[: round(0.65 * HEIGHT)] = False
        return shaded

    def test_a_shadow_has_one_tone_and_a_smooth_edge(self) -> None:
        pixels = self.pixels[5.0]
        shadow = self.shadow(5.0)
        self.assertGreater(int(shadow.sum()), 2000)
        grey = np.ptp(pixels, axis=-1) <= 2
        between = grey & (pixels[..., 0] > SHADE[0] + 3) & (pixels[..., 0] < GROUND[0] - 3)
        edge = int(between.sum())
        self.assertGreater(edge, 50)
        self.assertLess(edge, 0.3 * int(shadow.sum()))

    def test_a_shadow_does_not_flicker_while_the_camera_moves(self) -> None:
        areas = [int(self.shadow(time).sum()) for time in STILL]
        steps = [abs(one - other) / one for one, other in itertools.pairwise(areas)]
        self.assertLess(max(steps), 0.03)

    def test_the_light_of_the_environment_falls_on_the_character(self) -> None:
        sides, tones = [], []
        for scene, time in (("still", 5.0), ("dusk", 8.5)):
            across = np.flatnonzero(self.shadow(time).any(axis=0))
            left, right = across.min(), across.max()
            feet, _ = self.spot(scene, time, (0, 0, -0.4))
            sides.append((right - feet) - (feet - left))
            chest = self.around(time, self.spot(scene, time, (0, 0.55, -0.4)), 10)
            tones.append(float(chest[..., 0].mean() - chest[..., 2].mean()))
        self.assertGreater(sides[0], 60)
        self.assertLess(sides[1], -60)
        self.assertGreater(tones[1], tones[0] + 30)
