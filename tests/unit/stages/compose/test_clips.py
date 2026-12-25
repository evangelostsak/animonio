import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from animonio.character.errors import file_problem
from animonio.environment.load import load_world
from animonio.spec.models import Project
from animonio.spec.problems import Problem
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.compose.clips import (
    Cut,
    Tools,
    codec,
    extract,
    footage_problems,
    problems,
    used,
)
from animonio.stages.compose.inputs import ComposeError
from animonio.stages.qa.probe import ProbeError
from tests.unit.environment.worlds import write_world
from tests.unit.pipeline.documents import with_scene
from tests.unit.stages.fakes import FakeClips, picture


def project(*elements: dict[str, Any], **scene: Any) -> Project:
    document = with_scene(elements=list(elements), **scene)
    document["assets"] = {"forest": "clips/forest.mp4", "sparks": "sparks.webm", "logo": "logo.png"}
    return Project.model_validate(document)


def video(asset: str) -> dict[str, Any]:
    return {"type": "video", "asset": asset}


class UsedTest(unittest.TestCase):
    def test_backgrounds_and_video_elements_are_clips_and_images_are_not(self) -> None:
        shown = project(
            video("sparks"),
            {"type": "image", "asset": "logo"},
            video("sparks"),
            background_video={"asset": "forest"},
        )
        self.assertEqual(used(shown), ["forest", "sparks"])
        self.assertEqual(used(project({"type": "image", "asset": "logo"}, background="logo")), [])


class CodecTest(unittest.TestCase):
    def test_ffprobe_describes_the_first_video_that_is_no_cover_picture(self) -> None:
        fake = FakeClips({"forest.mp4": "h264", "song.mp3": None})
        self.assertEqual(codec(fake.ffprobe, Path("a/forest.mp4")), "h264")
        self.assertIsNone(codec(fake.ffprobe, Path("song.mp3")))
        asked = ["-select_streams", "V:0", "-show_entries", "stream=codec_name", "-of", "json"]
        self.assertEqual(fake.probed, [[*asked, "a/forest.mp4"], [*asked, "song.mp3"]])

    def test_a_video_without_a_known_codec_is_refused(self) -> None:
        for printed in ("", "{}", json.dumps({"streams": [{}]})):

            def ffprobe(_: Sequence[str], printed: str = printed) -> str:
                return printed

            with self.subTest(printed=printed), self.assertRaises(ProbeError) as raised:
                codec(ffprobe, Path("forest.mp4"))
            self.assertEqual(
                str(raised.exception), "ffprobe described forest.mp4 without the codec of its video"
            )


class ProblemsTest(unittest.TestCase):
    def test_every_clip_that_shows_no_video_is_reported_with_its_asset(self) -> None:
        shown = project(video("sparks"), background_video={"asset": "forest"})
        fake = FakeClips({"sparks.webm": None})
        self.assertEqual(
            problems(shown, Path("film"), fake.ffprobe),
            [
                Problem(
                    "assets.forest",
                    "'clips/forest.mp4' is no readable video: "
                    "ffprobe exited with status 1: forest.mp4: Invalid data found",
                ),
                Problem("assets.sparks", "'sparks.webm' holds no video"),
            ],
        )
        self.assertEqual(
            [call[-1] for call in fake.probed], ["film/clips/forest.mp4", "film/sparks.webm"]
        )

    def test_readable_clips_and_a_project_without_clips_have_no_problems(self) -> None:
        fake = FakeClips({"forest.mp4": "h264"})
        shown = project(background_video={"asset": "forest"})
        self.assertEqual(problems(shown, Path("film"), fake.ffprobe), [])
        fake.probed.clear()
        self.assertEqual(problems(project(), Path("film"), fake.ffprobe), [])
        self.assertEqual(fake.probed, [])


class FootageProblemsTest(unittest.TestCase):
    def test_every_clip_of_an_environment_has_to_be_a_readable_video(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            write_world(Path(directory), "meadow")
            world = load_world(Path(directory), "meadow")
        brook, mill = world.clips["brook"].source, world.clips["mill"].source
        fake = FakeClips({"brook.mp4": "h264", "mill-%d.png": "png"})
        self.assertEqual(footage_problems(world, fake.ffprobe), [])
        self.assertEqual([call[-1] for call in fake.probed], [str(brook), str(mill)])
        broken = "ffprobe exited with status 1: brook.mp4: Invalid data found"
        self.assertEqual(
            footage_problems(world, FakeClips({"mill-%d.png": None}).ffprobe),
            [
                file_problem(brook, f"is no readable video: {broken}"),
                file_problem(mill, "holds no video"),
            ],
        )


class ExtractTest(unittest.TestCase):
    target: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.target = Path(workspace.name) / "forest"

    def cut(self, name: str = "forest.mp4", frames: int = 12) -> Cut:
        return Cut("forest", Path("film") / name, 30, frames)

    def test_ffmpeg_writes_one_picture_per_frame_at_the_rate_of_the_project(self) -> None:
        fake = FakeClips({"forest.mp4": "h264"})
        pictures = extract(fake.tools(), self.cut(), self.target)
        self.assertEqual(
            fake.cut,
            [
                [
                    *("-i", "film/forest.mp4", "-map", "0:V:0"),
                    *("-vf", "setpts=PTS-STARTPTS,fps=30:round=up,format=bgra"),
                    *("-frames:v", "12", "-c:v", "libwebp", "-quality", "95"),
                    *("-compression_level", "0"),
                    f"{self.target}/%d.webp",
                ]
            ],
        )
        self.assertEqual(pictures, [self.target / f"{number}.webp" for number in range(1, 13)])
        self.assertEqual(
            [path.read_bytes() for path in pictures],
            [picture(Path("forest.mp4"), number) for number in range(1, 13)],
        )

    def test_numbered_pictures_are_read_at_their_own_rate(self) -> None:
        fake = FakeClips({"mill-%d.png": "png"})
        cut = Cut("mill", Path("clips/mill/mill-%d.png"), 30, 12, 12.5)
        extract(fake.tools(), cut, self.target)
        self.assertEqual(fake.cut[0][:4], ["-framerate", "12.5", "-i", "clips/mill/mill-%d.png"])

    def test_a_shorter_clip_gives_fewer_pictures(self) -> None:
        fake = FakeClips({"forest.mp4": "h264"}, frames=1)
        self.assertEqual(extract(fake.tools(), self.cut(), self.target), [self.target / "1.webp"])

    def test_vp8_and_vp9_are_decoded_by_libvpx_which_keeps_the_alpha_channel(self) -> None:
        for name, decoder in (("vp8", "libvpx"), ("vp9", "libvpx-vp9")):
            fake = FakeClips({"sparks.webm": name})
            with self.subTest(codec=name):
                extract(fake.tools(), self.cut("sparks.webm"), self.target.with_name(name))
                self.assertEqual(fake.cut[0][:4], ["-c:v", decoder, "-i", "film/sparks.webm"])

    def test_a_clip_that_cannot_be_probed_or_holds_no_video_names_its_asset(self) -> None:
        for codecs, reason in (
            ({}, "ffprobe exited with status 1: forest.mp4: Invalid data found"),
            ({"forest.mp4": None}, "film/forest.mp4 holds no video"),
        ):
            fake = FakeClips(dict(codecs))
            with self.subTest(reason=reason), self.assertRaises(ComposeError) as raised:
                extract(fake.tools(), self.cut(), self.target)
            self.assertEqual(str(raised.exception), f"asset forest: {reason}")
            self.assertEqual(fake.cut, [])

    def test_a_failed_ffmpeg_names_the_asset_and_keeps_its_output(self) -> None:
        def broken(_: Sequence[str]) -> str:
            message = "ffmpeg exited with status 1: Conversion failed!"
            raise FFmpegError(message, "every line\nConversion failed!\n")

        fake = FakeClips({"forest.mp4": "h264"})
        with self.assertRaises(FFmpegError) as raised:
            extract(Tools(broken, fake.ffprobe), self.cut(), self.target)
        self.assertEqual(
            str(raised.exception), "asset forest: ffmpeg exited with status 1: Conversion failed!"
        )
        self.assertEqual(raised.exception.output, "every line\nConversion failed!\n")

    def test_a_clip_without_a_frame_is_refused(self) -> None:
        fake = FakeClips({"forest.mp4": "h264"}, frames=0)
        with self.assertRaises(ComposeError) as raised:
            extract(fake.tools(), self.cut(), self.target)
        self.assertEqual(
            str(raised.exception),
            "asset forest: film/forest.mp4 has no frame that FFmpeg can decode",
        )
