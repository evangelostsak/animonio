import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar

import yaml
from PIL import Image

from tests.image.containers import checked, image, offline
from tests.image.stages.media import chord
from tests.image.stages.test_puppet import SNAPSHOT
from tests.image.stages.test_render import DRIVER, frame_digests, streams

FPS = 10
FRAMES = 38
HOLD, FADE, CUT = 12, 24, 34
GREYS = [20, 60, 100, 140, 180, 220]
REDS = [80, 160, 240]
SHOWN = [index * 16 // FPS for index in range(4)]
TOLERANCE = 6
FOREST = "color=black:s=64x48:r=16:d=0.375,format=rgb24,geq=r=20+N*40:g=20+N*40:b=20+N*40"
SPARKS = (
    "color=black:s=32x32:r=4:d=0.75,format=rgba,geq=r=80+N*80:g=0:b=0:a=if(lt(X\\,16)\\,0\\,255)"
)
PROJECT: dict[str, Any] = {
    "format": {"width": 64, "height": 48, "fps": FPS},
    "assets": {"forest": "forest.mp4", "sparks": "sparks.webm", "bed": "music.mp3"},
    "music": {"asset": "bed"},
    "scenes": [
        {
            "id": "loop",
            "min_duration": 1.2,
            "background_video": {"asset": "forest", "after_end": "loop"},
            "elements": [{"type": "video", "asset": "sparks"}],
        },
        {"id": "hold", "min_duration": 1.2, "background_video": {"asset": "forest"}},
        {
            "id": "fade",
            "min_duration": 1.0,
            "elements": [
                {"type": "video", "asset": "sparks", "enter": "fade-in", "exit": "fade-out"}
            ],
        },
        {"id": "cut", "min_duration": 0.2, "background_video": {"asset": "forest"}},
        {"id": "empty", "min_duration": 0.2},
    ],
}


def animonio(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return offline(image("ANIMONIO_APP_IMAGE"), root, "animonio", *arguments)


def pixel(shot: Path, x: int, y: int) -> tuple[int, ...]:
    with Image.open(shot) as picture:
        found = picture.convert("RGB").getpixel((x, y))
    if not isinstance(found, tuple):
        raise TypeError(found)
    return found


class ClipTest(unittest.TestCase):
    workspace: ClassVar[tempfile.TemporaryDirectory[str]]
    root: ClassVar[Path]
    forward: ClassVar[list[Path]]
    backward: ClassVar[list[Path]]
    videos: ClassVar[dict[int, Path]]

    @classmethod
    def prepare(cls, name: str, project: dict[str, Any]) -> Path:
        path, work = cls.root / f"{name}.yml", cls.root / name
        path.write_text(yaml.safe_dump(project), encoding="utf-8")
        checked(cls.root, "animonio", "timeline", "--work", str(work), str(path))
        checked(cls.root, "animonio", "mix", "--work", str(work), str(path))
        return work

    @classmethod
    def snapshots(cls, composition: Path, frames: list[int], name: str) -> list[Path]:
        printed = checked(
            cls.root,
            *("python", "-c", SNAPSHOT, str(composition), str(cls.root / name)),
            str(cls.root / "cache" / name),
            ",".join(str(frame / FPS) for frame in frames),
        )
        return [Path(path) for path in json.loads(printed)]

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        cls.root = root = Path(cls.workspace.name)
        lavfi = ("-v", "error", "-f", "lavfi", "-i")
        checked(
            root,
            *("ffmpeg", *lavfi, FOREST, "-f", "lavfi", "-i", "sine=d=1"),
            *("-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p", str(root / "forest.mp4")),
        )
        vp9 = ("-c:v", "libvpx-vp9", "-crf", "8", "-b:v", "0", "-pix_fmt", "yuva420p")
        checked(root, "ffmpeg", *lavfi, SPARKS, *vp9, str(root / "sparks.webm"))
        chord(root / "music.mp3")
        (root / "characters").mkdir()
        work = cls.prepare("clips", PROJECT)
        checked(
            root,
            *("animonio", "compose", "--characters", str(root / "characters")),
            *("--work", str(work), str(root / "clips.yml")),
        )
        composition = work / "composition"
        frames = list(range(FRAMES))
        cls.forward = cls.snapshots(composition, frames, "forward")
        cls.backward = cls.snapshots(composition, frames[::-1], "backward")[::-1]
        cls.videos = {workers: root / f"video-{workers}.mp4" for workers in (1, 2)}
        for workers, video in cls.videos.items():
            cache = root / "cache" / f"render-{workers}"
            driven = (str(composition), str(video), str(cache), str(workers))
            checked(root, "python", "-c", DRIVER, *driven)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    def assert_colour(self, frame: int, at: tuple[int, int], expected: tuple[int, ...]) -> None:
        found = pixel(self.forward[frame], *at)
        with self.subTest(frame=frame, at=at, found=found, expected=expected):
            for channel, wanted in zip(found, expected, strict=True):
                self.assertAlmostEqual(channel, wanted, delta=TOLERANCE)

    def test_every_frame_shows_the_picture_of_its_instant_and_a_loop_starts_again(self) -> None:
        for index in range(HOLD):
            self.assert_colour(index, (4, 4), (GREYS[SHOWN[index % len(SHOWN)]],) * 3)

    def test_a_clip_that_ended_holds_its_last_picture(self) -> None:
        for index in range(FADE - HOLD):
            grey = GREYS[SHOWN[min(index, len(SHOWN) - 1)]]
            self.assert_colour(HOLD + index, (4, 4), (grey,) * 3)

    def test_a_clip_longer_than_its_scene_is_cut(self) -> None:
        for index, grey in enumerate((GREYS[0], GREYS[1], 0, 0)):
            self.assert_colour(CUT + index, (4, 4), (grey,) * 3)

    def test_transparent_parts_of_a_clip_show_what_is_behind_it(self) -> None:
        for index in range(HOLD):
            behind = (GREYS[SHOWN[index % len(SHOWN)]],) * 3
            self.assert_colour(index, (24, 24), behind)
            self.assert_colour(index, (40, 24), (REDS[min(index * 4 // FPS, 2)], 0, 0))

    def test_a_clip_fades_in_and_out(self) -> None:
        for index, red in ((0, 80 * 0.488), (4, 160), (9, 240 * 0.488)):
            self.assert_colour(FADE + index, (40, 24), (round(red), 0, 0))

    def test_every_frame_is_the_same_whatever_the_seek_order(self) -> None:
        self.assertEqual(len(self.forward), FRAMES)
        for frame, (forward, backward) in enumerate(zip(self.forward, self.backward, strict=True)):
            with self.subTest(frame=frame):
                self.assertEqual(forward.read_bytes(), backward.read_bytes())

    def test_any_number_of_workers_renders_the_same_silent_video(self) -> None:
        digests = {workers: frame_digests(video) for workers, video in self.videos.items()}
        self.assertEqual(len(digests[1]), FRAMES)
        self.assertEqual(digests[2], digests[1])
        self.assertEqual([found["codec_type"] for found in streams(self.videos[1])], ["video"])

    def test_the_sound_of_a_clip_does_not_reach_the_mix(self) -> None:
        silent = copy.deepcopy(PROJECT)
        for scene in silent["scenes"]:
            scene.pop("background_video", None)
            scene.pop("elements", None)
        without = self.prepare("without-clips", silent)
        self.assertEqual(
            (self.root / "clips" / "mix.wav").read_bytes(), (without / "mix.wav").read_bytes()
        )

    def test_validate_names_every_clip_that_is_missing_unreadable_or_no_video(self) -> None:
        project = self.root / "clips.yml"
        command = ("validate", "--characters", str(self.root))
        valid = animonio(self.root, *command, str(project))
        self.assertEqual((valid.returncode, valid.stdout), (0, f"{project}: valid\n"))
        (self.root / "torn.mp4").write_bytes((self.root / "forest.mp4").read_bytes()[:900])
        broken = {**PROJECT, "assets": {**PROJECT["assets"], "forest": "torn.mp4"}}
        broken["assets"]["sparks"] = "music.mp3"
        path = self.root / "broken.yml"
        path.write_text(yaml.safe_dump(broken), encoding="utf-8")
        result = animonio(self.root, *command, str(path))
        torn, song = result.stderr.splitlines()
        self.assertEqual((result.returncode, result.stdout), (1, ""))
        reason = f"ffprobe exited with status 1: {self.root / 'torn.mp4'}: Invalid data found"
        self.assertTrue(
            torn.startswith(f"{path}: assets.forest: 'torn.mp4' is no readable video: {reason}"),
            torn,
        )
        self.assertEqual(song, f"{path}: assets.sparks: 'music.mp3' holds no video")
        broken["assets"]["forest"] = "gone.mp4"
        path.write_text(yaml.safe_dump(broken), encoding="utf-8")
        self.assertEqual(
            animonio(self.root, *command, str(path)).stderr,
            f"{path}: assets.forest: 'gone.mp4' is not a file\n",
        )
