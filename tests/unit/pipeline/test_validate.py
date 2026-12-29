import unittest
from typing import Any

from animonio.pipeline.cache import digest
from animonio.pipeline.validate import InvalidError, Validated, validate
from animonio.spec.engines import Engines
from animonio.spec.load import load, load_engines
from animonio.stages.audio.ffmpeg import FFmpegError
from tests.unit.pipeline.studio import FFMPEG_VERSION, Studio, document
from tests.unit.stages.fakes import FakeClips


class ValidateTest(unittest.TestCase):
    studio: Studio
    clips: FakeClips

    def setUp(self) -> None:
        self.studio = self.enterContext(Studio())
        self.clips = FakeClips({"bed.wav": "pcm_s16le"})
        self.asked: list[str] = []

    def version(self) -> str:
        self.asked.append("version")
        return FFMPEG_VERSION

    def validate(self) -> Validated:
        studio = self.studio
        return validate(
            studio.project, studio.engines, studio.stores, self.clips.ffprobe, self.version
        )

    def problems(self) -> list[str]:
        with self.assertRaises(InvalidError) as raised:
            self.validate()
        self.assertEqual(str(raised.exception), "\n".join(raised.exception.problems))
        self.assertEqual(self.asked, [])
        return raised.exception.problems

    def engines_without(self, field: str) -> None:
        engines = load_engines(self.studio.engines).model_dump(mode="json")
        del engines[field]
        self.studio.engines.write_text(Engines.model_validate(engines).model_dump_json(), "utf-8")

    def test_a_valid_project_comes_back_with_its_engines_and_the_ffmpeg_version(self) -> None:
        studio = self.studio
        self.assertEqual(
            self.validate(),
            Validated(load(studio.project), load_engines(studio.engines), {}, FFMPEG_VERSION),
        )
        self.assertEqual(self.asked, ["version"])

    def test_project_problems_carry_the_project_file(self) -> None:
        broken: dict[str, Any] = {**document(), "format": {"width": 64, "height": 48, "fps": 0}}
        self.studio.write_project(broken)
        self.assertEqual(
            self.problems(),
            [f"{self.studio.project}: format.fps: Input should be greater than or equal to 1"],
        )

    def test_a_clip_that_holds_no_video_carries_the_project_file(self) -> None:
        value = document()
        value["assets"]["forest"] = "forest.mp4"
        value["scenes"][1]["background_video"] = {"asset": "forest"}
        self.studio.write_project(value)
        clip = self.studio.source / "forest.mp4"
        clip.write_bytes(b"video")
        self.clips.codecs["forest.mp4"] = None
        self.assertEqual(
            self.problems(),
            [f"{self.studio.project}: assets.forest: 'forest.mp4' holds no video"],
        )
        bed = self.studio.source / "bed.wav"
        self.assertEqual([call[-1] for call in self.clips.probed], [str(clip), str(bed)])
        self.clips.codecs["forest.mp4"] = "h264"
        self.assertEqual(self.validate().project, load(self.studio.project))

    def test_every_clip_and_sound_that_is_unreadable_is_reported_together(self) -> None:
        value = document()
        value["assets"] |= {"forest": "forest.mp4", "wind": "wind.ogg"}
        value["scenes"][1] |= {
            "background_video": {"asset": "forest"},
            "ambience": {"asset": "wind"},
        }
        self.studio.write_project(value)
        (self.studio.source / "forest.mp4").write_bytes(b"video")
        (self.studio.source / "wind.ogg").write_bytes(b"OggS")
        self.clips.codecs = {"forest.mp4": None, "bed.wav": None}
        project = self.studio.project
        self.assertEqual(
            self.problems(),
            [
                f"{project}: assets.forest: 'forest.mp4' holds no video",
                f"{project}: assets.bed: 'bed.wav' holds no sound",
                (
                    f"{project}: assets.wind: 'wind.ogg' is no readable sound: "
                    "ffprobe exited with status 1: wind.ogg: Invalid data found"
                ),
            ],
        )

    def test_engines_problems_carry_the_engines_file(self) -> None:
        self.studio.engines.write_text("engines: {}\n", encoding="utf-8")
        problem = "engines: Dictionary should have at least 1 item after validation, not 0"
        self.assertEqual(self.problems(), [f"{self.studio.engines}: {problem}"])

    def test_a_voice_on_an_unknown_engine_carries_the_project_file(self) -> None:
        voices = {"narrator": {"engine": "studio", "model": "kokoro", "voice": "af_heart"}}
        self.studio.write_project({**document(), "voices": voices})
        problem = "voices.narrator.engine: unknown engine 'studio', expected one of: speech"
        self.assertEqual(self.problems(), [f"{self.studio.project}: {problem}"])

    def test_engines_without_a_transcription_carry_the_engines_file(self) -> None:
        self.engines_without("transcription")
        self.assertEqual(
            self.problems(),
            [f"{self.studio.engines}: transcription: is required to time the words of the takes"],
        )

    def test_a_missing_or_changed_character_version_names_its_files(self) -> None:
        version = self.studio.characters / "ada" / "v1"
        layer = version / "layers" / "head.svg"
        layer.chmod(0o644)
        layer.write_text("changed", encoding="utf-8")
        self.assertEqual(self.problems(), [f"{layer}: no longer matches its hash in manifest.yml"])
        refs = {"ada": "ada@v2", "unseen": "ada@v3"}
        characters = {name: {"ref": ref, "voice": "narrator"} for name, ref in refs.items()}
        self.studio.write_project({**document(), "characters": characters})
        store = self.studio.characters / "ada"
        self.assertEqual(
            self.problems(),
            [f"{store / v}: is missing, so ada@{v} is not frozen" for v in ("v2", "v3")],
        )

    def test_what_a_character_cannot_do_carries_the_project_file(self) -> None:
        value = document()
        value["scenes"][0]["elements"][0].update(pose="jump", depth=1)
        self.studio.write_project(value)
        self.assertEqual(
            self.problems(),
            [
                (
                    f"{self.studio.project}: scenes[0].elements[0].depth: "
                    "ada@v1 is a portrait character, and only a 3D character has depth"
                ),
                f"{self.studio.project}: scenes[0].elements[0].pose: ada@v1 has no pose 'jump'",
            ],
        )

    def test_the_files_of_the_workspace_come_back_with_their_digests_or_problems(self) -> None:
        space = self.studio.write_moves()
        names = (
            "actions/two-legged/shrug.yml",
            "situations/two-legged/proud.yml",
            "movements/two-legged/nod.yml",
        )
        self.assertEqual(self.validate().own_files, {name: digest(space / name) for name in names})
        self.asked.clear()
        for name in names:
            path = space / name
            path.write_text(f"{path.read_text('utf-8')}shine: 1\n", encoding="utf-8")
        self.studio.open_workspace(space)
        self.assertEqual(
            self.problems(),
            [f"{space / name}: shine: is not a known field" for name in names[:2]],
        )

    def test_a_missing_ffmpeg_stops_the_run(self) -> None:
        def broken() -> str:
            message = "cannot run ffmpeg: No such file or directory"
            raise FFmpegError(message)

        studio = self.studio
        with self.assertRaises(FFmpegError):
            validate(studio.project, studio.engines, studio.stores, self.clips.ffprobe, broken)


class InvalidErrorTest(unittest.TestCase):
    def test_the_message_lists_every_problem_on_its_own_line(self) -> None:
        error = InvalidError(("a.yml: one", "b.yml: two"))
        self.assertEqual(str(error), "a.yml: one\nb.yml: two")
        self.assertEqual(error.problems, ["a.yml: one", "b.yml: two"])
