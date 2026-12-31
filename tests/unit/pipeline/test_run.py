import hashlib
import json
import unittest
from dataclasses import replace
from typing import Any, ClassVar
from unittest import mock

from animonio import __version__
from animonio.pipeline.cache import key
from animonio.pipeline.run import render_project
from animonio.pipeline.stages import STAGES, Job, Tools
from animonio.pipeline.validate import validate
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.render.port import RenderError
from tests.unit.pipeline.studio import (
    FFMPEG_VERSION,
    KOKORO,
    LINES,
    WHISPER,
    Clock,
    Engine,
    Studio,
    document,
    take,
)
from tests.unit.stages.fakes import FakeClips
from tests.unit.stages.speech.fakes import FakeEngine, closed_port

NAMES = [
    "validate",
    "speak",
    "align",
    "lip-sync",
    "timeline",
    "compose",
    "mix",
    "render",
    "mux",
    "verify",
]
MEASURED = [
    "video h264 64x48 at 10/1 fps, 29 frames, 2.900 s",
    "audio aac, 2.900 s",
    (
        "loudness -16.0 LUFS, true peak -1.5 dBTP; target -16.0 LUFS within 1 LU, "
        "ceiling -1.5 dBTP plus 0.5 dB"
    ),
    "speech: 0 stretches without it longer than 1.2 s outside scenes without lines",
    "determinism: 5 sampled frames compared after seeking forward and backward",
]


class PipelineTest(unittest.TestCase):
    studio: Studio
    misheard: ClassVar[dict[str, str]] = {}

    def setUp(self) -> None:
        self.studio = self.enterContext(Studio())
        self.engine = self.enterContext(FakeEngine(Engine(self.misheard)))
        self.studio.write_engines(self.engine.url)

    def render(self, start: str | None = None) -> bool:
        studio = self.studio
        studio.said.clear()
        studio.warned.clear()
        return render_project(
            studio.request(start), studio.tools(), studio.console(), Clock(), STAGES
        )

    def line(self, stage: str, text: str) -> str:
        return f"{self.studio.project}: {stage}: {text}"

    def read(self, name: str) -> bytes:
        return (self.studio.work / name).read_bytes()

    def offline(self) -> None:
        self.studio.write_engines(f"http://127.0.0.1:{closed_port()}")


class FirstRenderTest(PipelineTest):
    def test_every_stage_runs_in_order_and_the_verified_files_land_next_to_the_mp4(self) -> None:
        studio = self.studio
        self.assertTrue(self.render())
        output = studio.output
        self.assertEqual(
            studio.said,
            [
                self.line("validate", "valid"),
                self.line("speak", "2 synthesised, 0 from the cache"),
                self.line("align", "2 transcribed, 0 from the cache"),
                self.line("lip-sync", "0 analysed, 0 from the cache"),
                self.line("timeline", "29 frames at 10 fps, scene intro changed first"),
                self.line("compose", "29 frames at 10 fps"),
                self.line(
                    "mix",
                    "29 frames at 10 fps, -16.0 LUFS, -1.5 dBTP; voice above the music: "
                    "0.0 dB while speaking, 0.0 dB between lines",
                ),
                self.line("render", "29 frames at 10 fps"),
                self.line("mux", "output.mp4 with AAC audio, captions, and a poster"),
                *(self.line("verify", measured) for measured in MEASURED),
                f"{output}: verified; report {output.with_suffix('.render.json')}",
            ],
        )
        self.assertEqual(studio.warned, [])
        self.assertEqual(studio.rendered, [(1, 2), (2, 2)])
        self.assertEqual(len(studio.renderer.calls), 1)
        self.assertEqual(len(self.engine.requests), 4)
        for name, suffix in (
            ("output.mp4", ".mp4"),
            ("captions.srt", ".srt"),
            ("captions.vtt", ".vtt"),
            ("poster.png", ".png"),
        ):
            with self.subTest(name=name):
                self.assertEqual(output.with_suffix(suffix).read_bytes(), self.read(name))

    def test_the_report_holds_durations_versions_models_and_verification(self) -> None:
        studio = self.studio
        self.render()
        logs = studio.work / "logs"
        output = studio.output
        self.assertEqual(
            studio.report(),
            {
                "project": str(studio.project),
                "status": "succeeded",
                "seconds": 10.5,
                "stages": [
                    {
                        "name": name,
                        "status": "ran",
                        "seconds": 0.5,
                        "log": str(logs / f"{name}.log"),
                    }
                    for name in NAMES
                ],
                "versions": {
                    "animonio": __version__,
                    "python": mock.ANY,
                    "ffmpeg": FFMPEG_VERSION,
                    "hyperframes": "0.9.26",
                    "rhubarb": "1.14.0",
                },
                "models": {
                    "voices": {
                        "narrator": {
                            "engine": "speech",
                            "model": "kokoro",
                            "voice": "af_heart",
                            "settings": {},
                            "engine_model": KOKORO,
                        }
                    },
                    "transcription": {
                        "engine": "speech",
                        "model": "whisper",
                        "engine_model": WHISPER,
                    },
                    "lip_sync": "pocketSphinx",
                },
                "own_files": {},
                "acting": {"intro": [], "outro": []},
                "verification": {"measured": MEASURED, "warnings": [], "failures": []},
                "failure": None,
                "files": {
                    "video": str(output),
                    "srt": str(output.with_suffix(".srt")),
                    "vtt": str(output.with_suffix(".vtt")),
                    "poster": str(output.with_suffix(".png")),
                },
                "withheld": None,
            },
        )

    def test_every_stage_keeps_a_stamp_and_a_log(self) -> None:
        studio = self.studio
        self.render()
        stamp = json.loads(self.read("stages/mux.json"))
        self.assertEqual(
            sorted(stamp["outputs"]), ["captions.srt", "captions.vtt", "output.mp4", "poster.png"]
        )
        self.assertEqual(stamp["summary"], ["output.mp4 with AAC audio, captions, and a poster"])
        logs = studio.work / "logs"
        self.assertEqual(sorted(path.stem for path in logs.iterdir()), sorted(NAMES))
        self.assertEqual(
            (logs / "validate.log").read_text(encoding="utf-8"), f"ffmpeg {FFMPEG_VERSION}\n"
        )
        render_log = (logs / "render.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            render_log[1:],
            ["1 of 2 frames rendered", "2 of 2 frames rendered", "29 frames at 10 fps"],
        )
        self.assertRegex(render_log[0], r"^render [0-9a-f]{64}$")
        mix_log = (logs / "mix.log").read_text(encoding="utf-8")
        self.assertIn(f"$ ffmpeg -i {studio.work / 'takes' / 'intro-1.wav'} ", mix_log)
        self.assertIn("Integrated loudness:", mix_log)
        verification = {"measured": MEASURED, "warnings": [], "failures": []}
        self.assertEqual(
            self.read("verification.json").decode(), json.dumps(verification, indent=2) + "\n"
        )

    def test_a_stamp_key_hashes_the_stage_name_the_version_and_its_inputs(self) -> None:
        studio = self.studio
        self.render()
        valid = validate(studio.project, studio.engines, studio.stores, studio.ffprobe, lambda: "")
        job = Job(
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
        mix = next(stage for stage in STAGES if stage.name == "mix")
        material = {"stage": "mix", "animonio": __version__, "inputs": mix.inputs(job)}
        self.assertEqual(json.loads(self.read("stages/mix.json"))["key"], key(material))

    def test_no_stages_after_validate_deliver_nothing(self) -> None:
        studio = self.studio
        renders = render_project(
            studio.request(None), studio.tools(), studio.console(), Clock(), ()
        )
        self.assertFalse(renders)
        self.assertEqual(
            studio.warned,
            [f"{studio.output}: not delivered; report {studio.output.with_suffix('.render.json')}"],
        )
        self.assertEqual(studio.statuses(), {"validate": "ran"})


class CacheTest(PipelineTest):
    def test_a_second_render_without_changes_calls_no_engine_and_no_renderer(self) -> None:
        studio = self.studio
        self.render()
        video = self.read("video.mp4")
        self.offline()
        self.assertTrue(self.render())
        self.assertEqual(
            studio.statuses(), {"validate": "ran", **dict.fromkeys(NAMES[1:], "skipped")}
        )
        self.assertEqual(
            studio.said,
            [
                self.line("validate", "valid"),
                *(self.line(name, "unchanged") for name in NAMES[1:]),
                f"{studio.output}: verified; report {studio.output.with_suffix('.render.json')}",
            ],
        )
        self.assertEqual(len(self.engine.requests), 4)
        self.assertEqual(len(studio.renderer.calls), 1)
        self.assertEqual(self.read("video.mp4"), video)
        self.assertEqual(studio.report()["verification"]["measured"], MEASURED)

    def test_a_music_change_reruns_only_mix_mux_and_verify(self) -> None:
        studio = self.studio
        self.render()
        changed: dict[str, Any] = {**document(), "music": {"asset": "bed", "gain": 0.5}}
        studio.write_project(changed)
        self.offline()
        self.assertTrue(self.render())
        ran = [name for name, status in studio.statuses().items() if status == "ran"]
        self.assertEqual(ran, ["validate", "mix", "mux", "verify"])
        self.assertEqual(len(studio.renderer.calls), 1)

    def test_a_new_music_file_reruns_only_mix_mux_and_verify(self) -> None:
        studio = self.studio
        self.render()
        (studio.source / "bed.wav").write_bytes(b"RIFF another bed")
        self.assertTrue(self.render())
        ran = [name for name, status in studio.statuses().items() if status == "ran"]
        self.assertEqual(ran, ["validate", "mix", "mux", "verify"])

    def test_a_new_recording_reruns_the_later_stages_and_asks_no_speech_engine(self) -> None:
        studio = self.studio
        self.render()
        asked = len(self.engine.requests)
        value = document()
        value["people"] = {"ann": {"name": "Ann Miller", "agreed_to": "My videos."}}
        value["scenes"][0]["lines"][1]["recording"] = {"file": "own.wav", "by": "ann"}
        studio.write_project(value)
        own = studio.source / "own.wav"
        bye, hello = LINES["intro-2"], LINES["intro-1"]
        warning = self.line(
            "align",
            "warning: line intro-2: likely bad take, word error rate 1.33 above 0.30, "
            f"heard {hello!r}",
        )
        for number, (recording, warned) in enumerate(
            ((take(bye, 700), []), (take(bye, 700, 700), []), (take(hello, 700), [warning])), 1
        ):
            with self.subTest(number=number):
                own.write_bytes(recording)
                self.assertTrue(self.render())
                self.assertIn(
                    self.line("speak", "0 synthesised, 1 from the cache, 1 recorded"), studio.said
                )
                new = self.engine.requests[asked:]
                self.assertEqual(len(new), number)
                self.assertFalse(any("input" in body for _, body in new))
                self.assertEqual(studio.warned, warned)
                statuses = studio.statuses()
                self.assertEqual(
                    [statuses[name] for name in ("speak", "align", "timeline", "mix")], ["ran"] * 4
                )
        speak_log = (studio.work / "logs" / "speak.log").read_text(encoding="utf-8")
        self.assertIn(f"$ ffmpeg -i {own} ", speak_log)

    def test_a_change_of_any_other_sound_reruns_the_mix_and_of_an_effect_the_acting(self) -> None:
        studio = self.studio
        wind = studio.source / "wind.wav"
        wind.write_bytes(b"RIFF wind")
        value = document()
        value["assets"]["wind"] = "wind.wav"
        studio.write_project(value)
        self.assertTrue(self.render())
        scene = value["scenes"][1]
        for change, heard in (
            ({"ambience": {"asset": "wind"}}, []),
            ({"ambience": {"asset": "wind", "gain": 0.3}}, []),
            ({"footsteps": {"asset": "wind"}}, []),
            ({"sounds": [{"asset": "wind"}]}, ["compose"]),
            ({"sounds": [{"asset": "wind", "after": 0.5}]}, ["compose"]),
            (None, []),
        ):
            with self.subTest(change=change):
                if change is None:
                    wind.write_bytes(b"RIFF another wind")
                else:
                    scene |= change
                    studio.write_project(value)
                self.assertTrue(self.render())
                ran = [name for name, status in studio.statuses().items() if status == "ran"]
                self.assertEqual(ran, ["validate", *heard, "mix", "mux", "verify"])
        self.assertEqual(len(studio.renderer.calls), 1)

    def test_a_change_of_an_own_file_reruns_what_it_shapes_and_the_report_names_it(self) -> None:
        studio = self.studio
        space = studio.write_moves()
        self.assertTrue(self.render())
        named = {
            name: hashlib.sha256((space / name).read_bytes()).hexdigest()
            for name in (
                "actions/two-legged/shrug.yml",
                "situations/two-legged/proud.yml",
                "movements/two-legged/nod.yml",
            )
        }
        self.assertEqual(studio.report()["own_files"], named)
        for name, before, after, rerun in (
            ("actions/two-legged/spare.yml", "seconds: 2.2", "seconds: 2.2 ", []),
            (
                "actions/two-legged/shrug.yml",
                "head: {x: 4}",
                "head: {x: 9}",
                ["compose", "render", "mux", "verify"],
            ),
        ):
            with self.subTest(name=name):
                path = space / name
                text = path.read_text(encoding="utf-8")
                self.assertIn(before, text)
                path.write_text(text.replace(before, after), encoding="utf-8")
                studio.open_workspace(space)
                self.assertTrue(self.render())
                ran = [stage for stage, status in studio.statuses().items() if status == "ran"]
                self.assertEqual(ran, ["validate", *rerun])
        changed = hashlib.sha256((space / "actions/two-legged/shrug.yml").read_bytes()).hexdigest()
        self.assertEqual(
            studio.report()["own_files"], named | {"actions/two-legged/shrug.yml": changed}
        )

    def test_from_forces_that_stage_and_every_later_one(self) -> None:
        studio = self.studio
        self.render()
        self.assertTrue(self.render("compose"))
        self.assertEqual(
            studio.statuses(),
            {
                **dict.fromkeys(NAMES[1:5], "skipped"),
                "validate": "ran",
                **dict.fromkeys(NAMES[5:], "ran"),
            },
        )
        self.assertEqual(len(studio.renderer.calls), 2)
        self.assertTrue(self.render("validate"))
        self.assertEqual(studio.statuses(), dict.fromkeys(NAMES, "ran"))
        self.assertIn(self.line("timeline", "29 frames at 10 fps, no scene changed"), studio.said)

    def test_an_edited_output_makes_its_stage_run_again(self) -> None:
        studio = self.studio
        self.render()
        timeline = studio.work / "timeline.json"
        timeline.write_text(timeline.read_text(encoding="utf-8") + " ", encoding="utf-8")
        self.assertTrue(self.render())
        ran = [name for name, status in studio.statuses().items() if status == "ran"]
        self.assertEqual(ran, ["validate", "timeline"])

    def test_a_broken_stamp_makes_its_stage_run_again(self) -> None:
        self.render()
        (self.studio.work / "stages" / "render.json").write_text("{}", encoding="utf-8")
        self.assertTrue(self.render())
        self.assertEqual(self.studio.statuses()["render"], "ran")
        self.assertEqual(len(self.studio.renderer.calls), 2)


class FailureTest(PipelineTest):
    def test_a_failed_verification_withholds_the_video_and_marks_the_render_failed(self) -> None:
        studio = self.studio
        self.render()
        strict: dict[str, Any] = {
            **document(),
            "loudness": {"integrated_lufs": -30.0, "true_peak_dbtp": -1.5},
        }
        studio.write_project(strict)
        self.assertFalse(self.render())
        output, kept = studio.output, studio.work / "output.mp4"
        failure = "integrated loudness -16.0 LUFS misses -30.0 LUFS by more than 1 LU"
        withheld = (
            f"{output}: not delivered, verification failed; the video stays at {kept}; "
            f"report {output.with_suffix('.render.json')}"
        )
        self.assertEqual(studio.warned, [f"{kept}: verify failed: {failure}", withheld])
        for suffix in (".mp4", ".srt", ".vtt", ".png"):
            with self.subTest(suffix=suffix):
                self.assertFalse(output.with_suffix(suffix).exists())
        report = studio.report()
        self.assertEqual(
            (report["status"], report["files"], report["withheld"]), ("failed", None, str(kept))
        )
        self.assertEqual(report["verification"]["failures"], [failure])
        verify_log = (studio.work / "logs" / "verify.log").read_text(encoding="utf-8")
        self.assertTrue(verify_log.endswith(f"\n{MEASURED[-1]}\nfailed: {failure}\n"), verify_log)
        self.assertIsNone(report["failure"])
        self.assertFalse(self.render())
        self.assertEqual(studio.statuses()["verify"], "skipped")
        self.assertEqual(studio.warned[0], f"{kept}: verify failed: {failure}")

    def test_a_failed_stage_names_the_stage_its_input_and_its_log(self) -> None:
        studio = self.studio
        self.render()
        url = f"http://127.0.0.1:{closed_port()}"
        studio.write_engines(url)
        changed = document()
        changed["scenes"][0]["lines"][0]["text"] = "Hello, I am Ada."
        studio.write_project(changed)
        self.assertFalse(self.render())
        log = studio.work / "logs" / "speak.log"
        message = (
            f"line intro-1: voice 'narrator' at {url}: cannot reach the engine: Connection refused"
        )
        output = studio.output
        self.assertEqual(
            studio.warned,
            [
                f"{studio.project}: speak failed: {message}; log: {log}",
                f"{output}: not delivered; report {output.with_suffix('.render.json')}",
            ],
        )
        self.assertEqual(log.read_text(encoding="utf-8").splitlines()[1:], [message])
        report = studio.report()
        self.assertEqual(
            report["failure"],
            {"stage": "speak", "input": str(studio.project), "message": message, "log": str(log)},
        )
        self.assertEqual(
            report["stages"][1:],
            [
                {"name": "speak", "status": "failed", "seconds": 0.5, "log": str(log)},
                *(
                    {"name": name, "status": "not run", "seconds": 0.0, "log": None}
                    for name in NAMES[2:]
                ),
            ],
        )
        self.assertEqual(
            (report["status"], report["files"], report["withheld"], report["verification"]),
            ("failed", None, None, None),
        )
        self.assertFalse(output.exists())
        self.assertFalse((studio.work / "stages" / "speak.json").exists())

    def test_a_failed_tool_leaves_its_whole_output_in_the_stage_log(self) -> None:
        studio = self.studio

        crashed = "hyperframes exited with status 1: Page crashed"

        def broken(*_: object) -> None:
            raise RenderError(crashed, "Fonts: 1 loaded\nPage crashed\n")

        studio.renderer.render = broken  # type: ignore[assignment,method-assign]
        self.assertFalse(self.render())
        log = studio.work / "logs" / "render.log"
        composition = studio.work / "composition"
        self.assertEqual(studio.warned[0], f"{composition}: render failed: {crashed}; log: {log}")
        self.assertEqual(
            log.read_text(encoding="utf-8").splitlines()[1:],
            [crashed, "Fonts: 1 loaded", "Page crashed"],
        )

    def test_an_invalid_project_fails_in_validate_with_every_problem(self) -> None:
        studio = self.studio
        studio.write_project(
            {**document(), "characters": {"ada": {"ref": "ada@v2", "voice": "narrator"}}}
        )
        self.assertFalse(self.render())
        problem = f"{studio.characters / 'ada' / 'v2'}: is missing, so ada@v2 is not frozen"
        log = studio.work / "logs" / "validate.log"
        report_file = studio.output.with_suffix(".render.json")
        self.assertEqual(
            studio.warned,
            [
                problem,
                f"{studio.project}: validate failed; log: {log}",
                f"{studio.output}: not delivered; report {report_file}",
            ],
        )
        self.assertEqual(log.read_text(encoding="utf-8"), f"{problem}\n")
        report = studio.report()
        self.assertEqual(
            report["failure"],
            {
                "stage": "validate",
                "input": str(studio.project),
                "message": problem,
                "log": str(log),
            },
        )
        self.assertEqual((report["models"], report["versions"]["ffmpeg"]), (None, None))
        self.assertIsNone(report["own_files"])
        self.assertEqual(
            [stage["status"] for stage in report["stages"]], ["failed", *(["not run"] * 9)]
        )

    def test_a_clip_that_holds_no_video_fails_in_validate(self) -> None:
        studio = self.studio
        value = document()
        value["assets"]["forest"] = "forest.mp4"
        value["scenes"][1]["background_video"] = {"asset": "forest"}
        studio.write_project(value)
        (studio.source / "forest.mp4").write_bytes(b"video")
        tools = replace(studio.tools(), ffprobe=FakeClips({"forest.mp4": None}).ffprobe)
        self.assertFalse(
            render_project(studio.request(None), tools, studio.console(), Clock(), STAGES)
        )
        self.assertEqual(
            studio.warned[0], f"{studio.project}: assets.forest: 'forest.mp4' holds no video"
        )

    def test_a_missing_ffmpeg_fails_in_validate(self) -> None:
        studio = self.studio

        failed = "ffmpeg exited with status 1: broken"

        def missing() -> str:
            raise FFmpegError(failed, "broken install\n")

        tools = studio.tools()
        broken = Tools(tools.ffmpeg, tools.ffprobe, tools.renderer, tools.capture, missing)
        self.assertFalse(
            render_project(studio.request(None), broken, studio.console(), Clock(), STAGES)
        )
        log = studio.work / "logs" / "validate.log"
        self.assertEqual(
            studio.warned[0],
            f"{studio.project}: validate failed: ffmpeg exited with status 1: broken; log: {log}",
        )
        self.assertEqual(
            log.read_text(encoding="utf-8"), "ffmpeg exited with status 1: broken\nbroken install\n"
        )
        self.assertEqual(
            studio.report()["failure"],
            {"stage": "validate", "input": str(studio.project), "message": failed, "log": str(log)},
        )


class WarningTest(PipelineTest):
    misheard: ClassVar[dict[str, str]] = {"Bye for now.": "By the cow."}

    def test_a_likely_bad_take_warns_in_the_console_and_the_log_on_every_run(self) -> None:
        studio = self.studio
        self.assertTrue(self.render())
        warning = (
            "line intro-2: likely bad take, word error rate 1.00 above 0.30, heard 'By the cow.'"
        )
        self.assertEqual(studio.warned, [self.line("align", f"warning: {warning}")])
        align_log = (studio.work / "logs" / "align.log").read_text(encoding="utf-8")
        self.assertTrue(align_log.endswith(f"from the cache\nwarning: {warning}\n"), align_log)
        self.assertTrue(self.render())
        self.assertEqual(studio.warned, [self.line("align", f"warning: {warning}")])
        self.assertEqual(studio.statuses()["align"], "skipped")
