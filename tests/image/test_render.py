import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, ClassVar

import yaml

from animonio.stages.compose.build import COMPOSITION, compose
from tests.image.containers import image, offline
from tests.unit.stages.compose.studio import Studio, document

DRIVER = """\
import json
import sys
from pathlib import Path

from animonio.stages.render.hyperframes import HyperFrames

composition, output, cache, workers = sys.argv[1:]
renderer = HyperFrames(int(workers), Path(cache))
renderer.render(Path(composition), Path(output), lambda *done: print(json.dumps(done), flush=True))
"""
TITLE = {
    "format": {"width": 320, "height": 180, "fps": 30},
    "scenes": [
        {
            "id": "title",
            "min_duration": 2.0,
            "elements": [{"type": "text", "text": "Animonio", "enter": "rise"}],
        }
    ],
}


def checked(directory: Path, entrypoint: str, *arguments: str) -> str:
    result = offline(image("ANIMONIO_APP_IMAGE"), directory, entrypoint, *arguments)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout


def streams(video: Path) -> list[dict[str, Any]]:
    entries = "stream=codec_type,codec_name,pix_fmt,width,height,r_frame_rate,avg_frame_rate"
    probed = checked(
        video.parent,
        "ffprobe",
        "-v",
        "error",
        "-count_frames",
        "-show_entries",
        f"{entries},nb_read_frames",
        "-of",
        "json",
        str(video),
    )
    found: list[dict[str, Any]] = json.loads(probed)["streams"]
    return found


def frame_digests(video: Path) -> list[str]:
    listed = checked(video.parent, "ffmpeg", "-v", "error", "-i", str(video), "-f", "framemd5", "-")
    return [line.rsplit(",", 1)[1].strip() for line in listed.splitlines() if line[:1] != "#"]


class RendererContract(unittest.TestCase):
    __test__ = False
    FRAMES = 80
    studio: ClassVar[Studio]
    probed: ClassVar[dict[int, list[dict[str, Any]]]]
    digests: ClassVar[dict[int, list[str]]]
    reports: ClassVar[dict[int, list[tuple[int, int]]]]

    @classmethod
    def render(cls, composition: Path, output: Path, workers: int) -> list[tuple[int, int]]:
        raise NotImplementedError

    @classmethod
    def setUpClass(cls) -> None:
        cls.studio = Studio()
        work = cls.studio.work
        compose(cls.studio.project(document()), cls.studio.source, cls.studio.characters, work)
        cls.probed, cls.digests, cls.reports = {}, {}, {}
        for workers in (1, 2):
            video = work / f"video-{workers}.mp4"
            cls.reports[workers] = cls.render(work / COMPOSITION, video, workers)
            cls.probed[workers] = streams(video)
            cls.digests[workers] = frame_digests(video)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.studio.workspace.cleanup()

    def test_every_frame_of_the_timeline_is_rendered(self) -> None:
        for workers, probed in self.probed.items():
            with self.subTest(workers=workers):
                self.assertEqual([stream["nb_read_frames"] for stream in probed], ["80"])

    def test_frames_have_the_size_of_the_project(self) -> None:
        for workers, probed in self.probed.items():
            with self.subTest(workers=workers):
                self.assertEqual([(s["width"], s["height"]) for s in probed], [(64, 48)])

    def test_frames_come_at_the_frame_rate_of_the_project(self) -> None:
        for workers, probed in self.probed.items():
            with self.subTest(workers=workers):
                rates = [(s["r_frame_rate"], s["avg_frame_rate"]) for s in probed]
                self.assertEqual(rates, [("10/1", "10/1")])

    def test_the_video_is_silent_h264_in_yuv420p(self) -> None:
        for workers, probed in self.probed.items():
            with self.subTest(workers=workers):
                kinds = [(s["codec_type"], s["codec_name"], s["pix_fmt"]) for s in probed]
                self.assertEqual(kinds, [("video", "h264", "yuv420p")])

    def test_any_number_of_workers_renders_the_same_frames(self) -> None:
        self.assertEqual(len(self.digests[1]), self.FRAMES)
        self.assertEqual(self.digests[2], self.digests[1])

    def test_progress_counts_rendered_frames_up_to_the_total(self) -> None:
        for workers, reports in self.reports.items():
            with self.subTest(workers=workers):
                done = [count for count, _ in reports]
                self.assertEqual({total for _, total in reports}, {self.FRAMES})
                self.assertEqual(done, sorted(done))
                self.assertEqual(done[-1], self.FRAMES)


class HyperFramesContractTest(RendererContract):
    __test__ = True

    @classmethod
    def render(cls, composition: Path, output: Path, workers: int) -> list[tuple[int, int]]:
        cache = output.parent / "cache" / f"hyperframes-{workers}"
        printed = checked(
            output.parent,
            "python",
            "-c",
            DRIVER,
            str(composition),
            str(output),
            str(cache),
            str(workers),
        )
        return [(done, total) for done, total in map(json.loads, printed.splitlines())]


class VideoCommandTest(unittest.TestCase):
    def test_a_two_second_composition_renders_two_seconds_of_frames_offline(self) -> None:
        with tempfile.TemporaryDirectory() as workspace:
            root = Path(workspace)
            project, characters, work = root / "project.yml", root / "characters", root / "work"
            project.write_text(yaml.safe_dump(TITLE), encoding="utf-8")
            characters.mkdir()
            checked(root, "animonio", "timeline", "--work", str(work), str(project))
            checked(
                root,
                "animonio",
                "compose",
                "--characters",
                str(characters),
                "--work",
                str(work),
                str(project),
            )
            result = offline(
                image("ANIMONIO_APP_IMAGE"),
                root,
                "animonio",
                "video",
                "--workers",
                "2",
                "--work",
                str(work),
                str(project),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            video = work / "video.mp4"
            self.assertEqual(result.stdout, f"{video}: 60 frames at 30 fps\n")
            self.assertTrue(result.stderr.endswith(f"{project}: 60 of 60 frames rendered\n"))
            self.assertEqual([stream["nb_read_frames"] for stream in streams(video)], [str(2 * 30)])
