import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any

from animonio.pipeline.cache import digest, tree
from animonio.pipeline.log import Log
from animonio.pipeline.run import render_project
from animonio.pipeline.stages import STAGES, Job, Stage, drawn_assets
from animonio.pipeline.validate import validate
from animonio.spec.models import Project
from tests.unit.environment.worlds import frozen_world
from tests.unit.pipeline.studio import (
    FFMPEG_VERSION,
    KOKORO,
    LINES,
    WHISPER,
    Clock,
    Engine,
    Studio,
    document,
)
from tests.unit.stages.fakes import FakeClips
from tests.unit.stages.speech.fakes import FakeEngine

NARRATOR = {"engine": "speech", "model": "kokoro", "voice": "af_heart", "settings": {}}
SPEECH = {"silence_dbfs": -50.0, "max_pause": 0.5}
LOUDNESS = {"integrated_lufs": -16.0, "true_peak_dbtp": -1.5}
CAPTIONS = {
    "burn_in": True,
    "max_chars_per_line": 42,
    "max_lines_per_cue": 2,
    "enter": None,
    "exit": None,
}
FORMAT = {"width": 64, "height": 48, "fps": 10}


class StagesTest(unittest.TestCase):
    studio: Studio

    @classmethod
    def setUpClass(cls) -> None:
        cls.studio = Studio()
        cls.addClassCleanup(cls.studio.workspace.cleanup)
        with FakeEngine(Engine({})) as engine:
            cls.studio.write_engines(engine.url)
            studio = cls.studio
            render_project(studio.request(None), studio.tools(), studio.console(), Clock(), STAGES)

    def job(self, **fields: Any) -> Job:
        studio = self.studio
        if fields:
            studio.write_project({**document(), **fields})
            self.addCleanup(studio.write_project, document())
        valid = validate(
            studio.project,
            studio.engines,
            studio.stores,
            studio.ffprobe,
            lambda: FFMPEG_VERSION,
        )
        return Job(
            valid.project,
            studio.project,
            valid.engines,
            studio.stores,
            valid.own_files,
            studio.work,
            studio.tools(),
            FFMPEG_VERSION,
            lambda *_: None,
        )

    def sounding(self) -> Job:
        """Returns a job without music whose second scene has every other sound."""
        value = document()
        names = ("bark", "step", "wind")
        for name in names:
            sound = self.studio.source / f"{name}.wav"
            sound.write_bytes(name.encode())
            self.addCleanup(sound.unlink)
        value["scenes"][1] |= {
            "ambience": {"asset": "wind"},
            "footsteps": {"asset": "step"},
            "sounds": [{"asset": "bark", "after": 0.5}],
        }
        assets = value["assets"] | {name: f"{name}.wav" for name in names}
        return self.job(assets=assets, scenes=value["scenes"], music=None)

    def barking(self) -> Job:
        """Returns a job without music in which a character makes a sound."""
        job = self.job(music=None)
        value = job.project.model_dump()
        barks = {"type": "character", "character": "ada", "acts": [{"sound": "bark"}]}
        value["scenes"][1]["elements"] = [barks]
        return replace(job, project=Project.model_validate(value))

    def stage(self, name: str) -> Stage:
        (found,) = (stage for stage in STAGES if stage.name == name)
        return found

    def digest(self, relative: str) -> str | None:
        return digest(self.studio.work / relative)

    def takes(self) -> dict[str, str | None]:
        return {
            "takes.json": self.digest("takes.json"),
            "takes/intro-1.wav": self.digest("takes/intro-1.wav"),
            "takes/intro-2.wav": self.digest("takes/intro-2.wav"),
        }

    def frozen(self) -> dict[str, dict[str, str | None]]:
        manifest = self.studio.characters / "ada" / "v1" / "manifest.yml"
        return {"ada": {"ref": "ada@v1", "manifest": digest(manifest)}}


class OrderTest(StagesTest):
    def test_the_stages_run_in_the_order_of_the_render_command(self) -> None:
        self.assertEqual(
            [stage.name for stage in STAGES],
            ["speak", "align", "lip-sync", "timeline", "compose", "mix", "render", "mux", "verify"],
        )

    def test_every_stage_names_the_input_a_failure_points_at(self) -> None:
        job, work = self.job(), self.studio.work
        self.assertEqual(
            {stage.name: stage.subject(job) for stage in STAGES},
            {
                "speak": self.studio.project,
                "align": work / "takes",
                "lip-sync": work / "takes",
                "timeline": work / "takes.json",
                "compose": self.studio.project,
                "mix": self.studio.project,
                "render": work / "composition",
                "mux": work / "video.mp4",
                "verify": work / "output.mp4",
            },
        )

    def test_every_stage_lists_the_outputs_its_stamp_records(self) -> None:
        job, work = self.job(), self.studio.work
        self.assertEqual(
            {stage.name: stage.outputs(job) for stage in STAGES},
            {
                "speak": [
                    work / "takes.json",
                    work / "takes/intro-1.wav",
                    work / "takes/intro-2.wav",
                ],
                "align": [work / "words.json"],
                "lip-sync": [work / "cues"],
                "timeline": [work / "timeline.json"],
                "compose": [
                    work / "composition",
                    work / "steps.json",
                    work / "calls.json",
                    work / "calls",
                    work / "acting.json",
                ],
                "mix": [work / "mix.wav", work / "stems/voice.wav", work / "stems/music.wav"],
                "render": [work / "video.mp4"],
                "mux": [
                    work / "output.mp4",
                    work / "captions.srt",
                    work / "captions.vtt",
                    work / "poster.png",
                ],
                "verify": [work / "verification.json"],
            },
        )
        silent = self.job(music=None)
        self.assertEqual(
            self.stage("mix").outputs(silent), [work / "mix.wav", work / "stems/voice.wav"]
        )
        self.assertEqual(
            self.stage("mix").outputs(self.sounding()),
            [
                work / "mix.wav",
                *(work / "stems" / f"{name}.wav" for name in ("voice", "ambience", "effects")),
            ],
        )
        self.assertEqual(
            self.stage("mix").outputs(self.barking()),
            [work / "mix.wav", work / "stems/voice.wav", work / "stems/effects.wav"],
        )


class InputsTest(StagesTest):
    def test_speak_keys_on_every_line_its_voice_and_the_trimming(self) -> None:
        self.assertEqual(
            self.stage("speak").inputs(self.job()),
            {
                "lines": [
                    {"id": line, "text": text, "voice": NARRATOR, "engine_model": KOKORO}
                    for line, text in LINES.items()
                ],
                "speech": SPEECH,
            },
        )

    def test_speak_keys_a_recorded_line_on_its_file_and_the_ffmpeg_that_reads_it(self) -> None:
        recording = self.studio.source / "own.wav"
        recording.write_bytes(b"RIFF own")
        self.addCleanup(recording.unlink)
        scenes = document()["scenes"]
        lines = scenes[0]["lines"]
        lines[0] = {
            "id": "intro-1",
            "text": LINES["intro-1"],
            "recording": {"file": "own.wav", "by": "ann"},
        }
        people = {"ann": {"name": "Ann Miller", "agreed_to": "My videos."}}
        found: Any = self.stage("speak").inputs(self.job(scenes=scenes, people=people))
        self.assertEqual(
            found["lines"],
            [
                {"id": "intro-1", "recording": digest(recording), "ffmpeg": FFMPEG_VERSION},
                {
                    "id": "intro-2",
                    "text": LINES["intro-2"],
                    "voice": NARRATOR,
                    "engine_model": KOKORO,
                },
            ],
        )

    def test_align_keys_on_the_takes_the_script_and_the_transcription(self) -> None:
        self.assertEqual(
            self.stage("align").inputs(self.job()),
            {
                "takes": self.takes(),
                "lines": [{"id": line, "text": text} for line, text in LINES.items()],
                "alignment": {"language": None, "max_word_error_rate": 0.3},
                "transcription": {"engine": "speech", "model": "whisper", "engine_model": WHISPER},
            },
        )

    def test_lip_sync_keys_on_the_takes_the_speakers_and_the_frozen_characters(self) -> None:
        self.assertEqual(
            self.stage("lip-sync").inputs(self.job()),
            {
                "rhubarb": "1.14.0",
                "takes": self.takes(),
                "lines": [
                    {"id": "intro-1", "text": LINES["intro-1"], "speaker": "ada"},
                    {"id": "intro-2", "text": LINES["intro-2"], "speaker": None},
                ],
                "characters": self.frozen(),
            },
        )

    def test_the_timeline_keys_on_the_durations_the_spacing_and_the_tempo(self) -> None:
        expected = {
            "takes": self.digest("takes.json"),
            "fps": 10,
            "timeline": {"line_gap": 0.35, "scene_gap": 0.8},
            "scenes": [
                {
                    "id": "intro",
                    "min_duration": 0.0,
                    "lines": [{"id": "intro-1", "hold": 0.0}, {"id": "intro-2", "hold": 0.5}],
                },
                {"id": "outro", "min_duration": 1.0, "lines": []},
            ],
            "bpm": None,
        }
        self.assertEqual(self.stage("timeline").inputs(self.job()), expected)
        tempo = self.job(music={"asset": "bed", "gain": 0.25, "bpm": 120})
        self.assertEqual(self.stage("timeline").inputs(tempo), {**expected, "bpm": 120})
        self.assertEqual(self.stage("timeline").inputs(self.job(music=None)), expected)

    def test_compose_keys_on_what_the_frames_draw_and_the_sounds_that_characters_hear(self) -> None:
        job = self.job()
        expected: dict[str, Any] = {
            "timeline": self.digest("timeline.json"),
            "cues": tree(self.studio.work / "cues"),
            "words": self.digest("words.json"),
            "format": FORMAT,
            "seed": 0,
            "captions": CAPTIONS,
            "scenes": [
                {
                    name: value
                    for name, value in scene.model_dump(mode="json").items()
                    if name not in {"ambience", "footsteps"}
                }
                for scene in job.project.scenes
            ],
            "characters": self.frozen(),
            "environments": {},
            "own_files": {},
            "assets": {
                "paper": {
                    "path": "paper.svg",
                    "digest": digest(self.studio.source / "paper.svg"),
                }
            },
            "ffmpeg": None,
        }
        self.assertEqual(self.stage("compose").inputs(job), expected)
        intro, outro = expected["scenes"]
        bark = {"asset": "bark", "line": None, "after": 0.5, "gain": 0.5}
        self.assertEqual(
            self.stage("compose").inputs(self.sounding()),
            {**expected, "scenes": [intro, {**outro, "sounds": [bark]}]},
        )
        own: dict[str, str | None] = {"actions/two-legged/shrug.yml": "abc"}
        self.assertEqual(
            self.stage("compose").inputs(replace(job, own_files=own)),
            {**expected, "own_files": own},
        )
        unburnt = self.job(captions={"burn_in": False})
        self.assertIsNone(self.stage("compose").inputs(unburnt)["words"])

    def clipped(self) -> Job:
        clip = self.studio.source / "forest.mp4"
        clip.write_bytes(b"video")
        self.addCleanup(clip.unlink)
        value = document()
        value["scenes"][1]["background_video"] = {"asset": "forest"}
        return self.job(assets={**value["assets"], "forest": "forest.mp4"}, scenes=value["scenes"])

    def test_compose_keys_on_its_clips_and_the_ffmpeg_that_cuts_them(self) -> None:
        inputs = self.stage("compose").inputs(self.clipped())
        clip = self.studio.source / "forest.mp4"
        self.assertEqual(
            inputs["assets"],
            {
                "forest": {"path": "forest.mp4", "digest": digest(clip)},
                "paper": {
                    "path": "paper.svg",
                    "digest": digest(self.studio.source / "paper.svg"),
                },
            },
        )
        self.assertEqual(inputs["ffmpeg"], FFMPEG_VERSION)

    def test_compose_keys_on_the_frozen_environments_and_the_ffmpeg_that_cuts_their_clips(
        self,
    ) -> None:
        store = self.studio.stores.environments
        frozen_world(store, "meadow")
        self.addCleanup(shutil.rmtree, store)
        scenes = document()["scenes"]
        scenes[1] |= {"environment": "meadow@v1", "camera": [{"show": ["oak"]}]}
        inputs = self.stage("compose").inputs(self.job(scenes=scenes))
        manifest = store / "meadow" / "v1" / "manifest.yml"
        self.assertEqual(inputs["environments"], {"meadow@v1": digest(manifest)})
        self.assertIsNotNone(digest(manifest))
        self.assertEqual(inputs["ffmpeg"], FFMPEG_VERSION)

    def test_compose_cuts_its_clips_and_logs_the_command(self) -> None:
        job, fake = self.clipped(), FakeClips({"forest.mp4": "h264"})
        composition = self.studio.work / "composition"
        with tempfile.TemporaryDirectory() as directory:
            kept = Path(directory) / "composition"
            shutil.copytree(composition, kept)
            log = Log(Path(directory) / "compose.log")
            tools = replace(job.tools, ffmpeg=fake.ffmpeg, ffprobe=fake.ffprobe)
            self.stage("compose").run(replace(job, tools=tools), log)
            self.assertTrue((composition / "assets" / "forest" / "10.webp").is_file())
            self.assertIn("-frames:v 10", (Path(directory) / "compose.log").read_text("utf-8"))
            shutil.rmtree(composition)
            shutil.copytree(kept, composition)

    def test_the_mix_keys_on_the_takes_every_sound_and_the_loudness(self) -> None:
        quiet: dict[str, object] = {"ambience": None, "footsteps": None, "sounds": []}
        source = self.studio.source
        expected = {
            "timeline": self.digest("timeline.json"),
            "takes": self.takes(),
            "music": {"asset": "bed", "gain": 0.25, "bpm": None},
            "scenes": [quiet, quiet],
            "sounds": {"bed": digest(source / "bed.wav")},
            "steps": None,
            "calls": None,
            "loudness": LOUDNESS,
            "ffmpeg": FFMPEG_VERSION,
        }
        self.assertEqual(self.stage("mix").inputs(self.job()), expected)
        self.assertEqual(
            self.stage("mix").inputs(self.job(music=None)),
            {**expected, "music": None, "sounds": {}},
        )
        heard = {
            "ambience": {"asset": "wind", "gain": 0.15},
            "footsteps": {"asset": "step", "gain": 0.25},
            "sounds": [{"line": None, "after": 0.5, "asset": "bark", "gain": 0.5}],
        }
        self.assertIsNotNone(self.digest("steps.json"))
        self.assertEqual(
            self.stage("mix").inputs(self.sounding()),
            {
                **expected,
                "music": None,
                "scenes": [quiet, heard],
                "sounds": {
                    name: digest(source / f"{name}.wav") for name in ("bark", "step", "wind")
                },
                "steps": self.digest("steps.json"),
            },
        )
        self.assertIsNotNone(self.digest("calls.json"))
        self.assertEqual(
            self.stage("mix").inputs(self.barking())["calls"],
            [self.digest("calls.json"), tree(self.studio.work / "calls")],
        )

    def test_the_render_keys_on_the_composition_and_the_renderer(self) -> None:
        self.assertEqual(
            self.stage("render").inputs(self.job()),
            {"composition": tree(self.studio.work / "composition"), "hyperframes": "0.9.26"},
        )

    def test_the_mux_keys_on_the_video_the_mix_and_the_captions(self) -> None:
        self.assertEqual(
            self.stage("mux").inputs(self.job()),
            {
                "video": self.digest("video.mp4"),
                "mix": self.digest("mix.wav"),
                "timeline": self.digest("timeline.json"),
                "words": self.digest("words.json"),
                "captions": CAPTIONS,
                "ffmpeg": FFMPEG_VERSION,
            },
        )

    def test_verify_keys_on_the_mp4_and_every_threshold_it_checks(self) -> None:
        self.assertEqual(
            self.stage("verify").inputs(self.job()),
            {
                "output": self.digest("output.mp4"),
                "timeline": self.digest("timeline.json"),
                "voice": self.digest("stems/voice.wav"),
                "composition": tree(self.studio.work / "composition"),
                "format": FORMAT,
                "loudness": LOUDNESS,
                "verification": {
                    "integrated_tolerance": 1.0,
                    "true_peak_tolerance": 0.5,
                    "warn_silence": 1.2,
                    "fail_silence": 2.5,
                },
                "silence_dbfs": -50.0,
                "hyperframes": "0.9.26",
                "ffmpeg": FFMPEG_VERSION,
            },
        )


class DrawnAssetsTest(unittest.TestCase):
    def test_backgrounds_images_and_clips_are_drawn_but_music_is_not(self) -> None:
        project = Project.model_validate(
            {
                **document(),
                "assets": {"paper": "p.svg", "logo": "l.png", "bed": "b.wav", "forest": "f.mp4"},
                "scenes": [
                    {
                        "id": "intro",
                        "elements": [
                            {"type": "image", "asset": "logo"},
                            {"type": "video", "asset": "forest"},
                        ],
                        "lines": [{"id": "l01", "voice": "narrator", "text": "Hi."}],
                    },
                    {"id": "outro", "background": "paper", "min_duration": 1.0},
                    {"id": "end", "background": "paper", "min_duration": 1.0},
                ],
            }
        )
        self.assertEqual(drawn_assets(project), ["forest", "logo", "paper"])
