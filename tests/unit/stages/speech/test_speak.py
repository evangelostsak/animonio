import json
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from animonio.spec.engines import Engines
from animonio.spec.models import Project, Voice
from animonio.spec.problems import Problem, SpecError
from animonio.stages.audio.ffmpeg import FFmpegError
from animonio.stages.audio.loudness import Loudness
from animonio.stages.speech import audio
from animonio.stages.speech.client import SpeechError
from animonio.stages.speech.speak import Source, Spoken, engine_problems, key, speak
from tests.unit.stages.speech.fakes import (
    Converter,
    FakeEngine,
    Reply,
    always,
    closed_port,
    wav,
)

KOKORO = "speaches-ai/Kokoro-82M-v1.0-ONNX"
LOUD = (0, 0, 900, 0, 0, 0, 0, -900, 0)


def project(**fields: Any) -> Project:
    document: dict[str, Any] = {
        "format": {"width": 2, "height": 2, "fps": 1},
        "voices": {
            "narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"},
            "max-voice": {
                "engine": "speech",
                "model": "kokoro",
                "voice": "am_michael",
                "settings": {"speed": 1.1},
            },
        },
        "speech": {"silence_dbfs": -40.0, "max_pause": 0.002},
        "characters": {"max": {"ref": "max@v1", "voice": "max-voice"}},
        "scenes": [
            {"id": "intro", "lines": [{"id": "l01", "voice": "narrator", "text": "Hi."}]},
            {"id": "outro", "lines": [{"id": "l02", "speaker": "max", "text": "Bye."}]},
        ],
    }
    document.update(fields)
    return Project.model_validate(document)


def engines(url: str) -> Engines:
    return Engines.model_validate(
        {"engines": {"speech": {"url": url, "timeout": 5, "models": {"kokoro": KOKORO}}}}
    )


def by_voice(request: dict[str, Any]) -> Reply:
    return Reply(200, wav(LOUD, rate=1000 if request["voice"] == "af_heart" else 2000))


def unused(arguments: Sequence[str]) -> str:
    message = f"ffmpeg ran without a recording: {arguments}"
    raise AssertionError(message)


ENGINES_ONLY = Source(Path("project"), unused)


class SpeakTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name) / "work"

    def test_every_line_is_spoken_into_a_trimmed_take_listed_in_the_manifest(self) -> None:
        with FakeEngine(by_voice) as fake:
            spoken = speak(project(), engines(fake.url), self.work, ENGINES_ONLY)
        self.assertEqual(
            [(body["voice"], body["model"], body["input"]) for _, body in fake.requests],
            [("af_heart", KOKORO, "Hi."), ("am_michael", KOKORO, "Bye.")],
        )
        self.assertEqual(fake.requests[1][1]["speed"], 1.1)
        self.assertEqual(spoken, Spoken(self.work / "takes.json", 2, 2, 0))
        self.assertEqual(spoken.report, "2 synthesised, 0 from the cache")
        trimmed = (900, 0, 0, 0, 0, -900)
        self.assertEqual(
            audio.decode((self.work / "takes" / "l01.wav").read_bytes()),
            audio.Audio(1000, (900, 0, 0, -900)),
        )
        self.assertEqual(
            audio.decode((self.work / "takes" / "l02.wav").read_bytes()), audio.Audio(2000, trimmed)
        )
        self.assertEqual(
            spoken.manifest.read_text(encoding="utf-8"),
            "{\n"
            '  "l01": {\n    "take": "takes/l01.wav",\n    "duration": 0.004\n  },\n'
            '  "l02": {\n    "take": "takes/l02.wav",\n    "duration": 0.003\n  }\n'
            "}\n",
        )

    def test_the_engine_output_is_cached_by_key_before_trimming(self) -> None:
        cache = self.work / "cache" / "speech"
        narrator = project().voices["narrator"]
        cached = cache / f"{key(narrator, KOKORO, 'Hi.')}.wav"
        cache.mkdir(parents=True)
        cached.with_suffix(".part").write_bytes(b"left by an interrupted run")
        with FakeEngine(by_voice) as fake:
            speak(project(), engines(fake.url), self.work, ENGINES_ONLY)
        self.assertEqual(cached.read_bytes(), wav(LOUD, rate=1000))
        self.assertEqual(sorted(path.suffix for path in cache.iterdir()), [".wav", ".wav"])

    def test_a_second_run_with_unchanged_lines_sends_no_request(self) -> None:
        with FakeEngine(by_voice) as fake:
            speak(project(), engines(fake.url), self.work, ENGINES_ONLY)
        first = (self.work / "takes.json").read_bytes()
        offline = engines(f"http://127.0.0.1:{closed_port()}")
        spoken = speak(project(), offline, self.work, ENGINES_ONLY)
        self.assertEqual((spoken.takes, spoken.synthesised), (2, 0))
        self.assertEqual((self.work / "takes.json").read_bytes(), first)

    def test_changing_one_line_re_synthesises_only_that_line(self) -> None:
        with FakeEngine(by_voice) as fake:
            speak(project(), engines(fake.url), self.work, ENGINES_ONLY)
            scenes = project().model_dump()["scenes"]
            scenes[1]["lines"][0]["text"] = "See you."
            spoken = speak(project(scenes=scenes), engines(fake.url), self.work, ENGINES_ONLY)
        self.assertEqual([body["input"] for _, body in fake.requests], ["Hi.", "Bye.", "See you."])
        self.assertEqual(spoken.synthesised, 1)

    def recorded(self) -> Project:
        """Returns the project with a recording for its first line, which needs no voice then."""
        scenes = project().model_dump()["scenes"]
        scenes[0]["lines"][0] |= {"voice": None, "recording": {"file": "own/hi.m4a", "by": "ann"}}
        return project(scenes=scenes)

    def test_a_recorded_line_is_trimmed_like_the_others_and_asks_no_engine(self) -> None:
        ffmpeg = Converter(Loudness(-23.0, -9.0), LOUD)
        with FakeEngine(by_voice) as fake:
            source = Source(Path("project"), ffmpeg)
            first = speak(self.recorded(), engines(fake.url), self.work, source)
            again = speak(self.recorded(), engines(fake.url), self.work, source)
        self.assertEqual([body["input"] for _, body in fake.requests], ["Bye."])
        self.assertEqual(first, Spoken(self.work / "takes.json", 2, 1, 1))
        self.assertEqual(first.report, "1 synthesised, 0 from the cache, 1 recorded")
        self.assertEqual(again.report, "0 synthesised, 1 from the cache, 1 recorded")
        self.assertEqual([call[1] for call in ffmpeg.calls], [str(Path("project/own/hi.m4a"))] * 4)
        self.assertEqual(ffmpeg.calls[1][-1], str(self.work / "cache" / "recordings" / "l01.wav"))
        trimmed = (900, 0, 0, 0, 0, -900)
        self.assertEqual(
            audio.decode((self.work / "takes" / "l01.wav").read_bytes()),
            audio.Audio(48000, trimmed),
        )
        manifest = json.loads((self.work / "takes.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["l01"], {"take": "takes/l01.wav", "duration": 6 / 48000})

    def test_a_project_of_recordings_alone_needs_no_engine_at_all(self) -> None:
        scenes = self.recorded().model_dump()["scenes"]
        scenes[1]["lines"][0]["recording"] = {"file": "own/bye.wav", "by": "ann"}
        value = project(scenes=scenes)
        source = Source(Path("project"), Converter(Loudness(-23.0, -9.0), LOUD))
        spoken = speak(value, engines(f"http://127.0.0.1:{closed_port()}"), self.work, source)
        self.assertEqual(spoken, Spoken(self.work / "takes.json", 2, 0, 2))

    def test_the_pause_cap_shortens_a_recording_too(self) -> None:
        held = (900, *[0] * 200, -900)
        source = Source(Path("project"), Converter(Loudness(-23.0, -9.0), held))
        with FakeEngine(by_voice) as fake:
            speak(self.recorded(), engines(fake.url), self.work, source)
        take = audio.decode((self.work / "takes" / "l01.wav").read_bytes())
        self.assertEqual(take.samples, (900, *[0] * 96, -900))

    def test_a_recording_that_cannot_be_used_is_named_with_its_line(self) -> None:
        nowhere = engines(f"http://127.0.0.1:{closed_port()}")
        for loudness, samples, problem in (
            (Loudness(-70.0, -80.0), LOUD, "holds no sound that is loud enough to measure"),
            (Loudness(-23.0, -9.0), (0, 1), "holds no sound above -40 dBFS"),
        ):
            with self.subTest(problem=problem):
                source = Source(Path("project"), Converter(loudness, samples))
                with self.assertRaises(SpeechError) as raised:
                    speak(self.recorded(), nowhere, self.work, source)
                self.assertEqual(str(raised.exception), f"line l01: recording own/hi.m4a {problem}")

    def test_a_recording_that_ffmpeg_cannot_read_keeps_the_output_of_ffmpeg(self) -> None:
        def broken(_: Sequence[str]) -> str:
            message = "ffmpeg exited with status 1: Invalid data"
            raise FFmpegError(message, "everything that it printed")

        nowhere = engines(f"http://127.0.0.1:{closed_port()}")
        with self.assertRaises(FFmpegError) as raised:
            speak(self.recorded(), nowhere, self.work, Source(Path("project"), broken))
        self.assertEqual(
            str(raised.exception),
            "line l01: recording own/hi.m4a: ffmpeg exited with status 1: Invalid data",
        )
        self.assertEqual(raised.exception.output, "everything that it printed")

    def test_the_pause_cap_and_silence_level_come_from_the_project(self) -> None:
        with FakeEngine(by_voice) as fake:
            patient = project(speech={"max_pause": 1.0})
            speak(patient, engines(fake.url), self.work, ENGINES_ONLY)
            self.assertEqual(
                audio.decode((self.work / "takes" / "l01.wav").read_bytes()).samples,
                (900, 0, 0, 0, 0, -900),
            )
            with self.assertRaises(SpeechError) as raised:
                loud = project(speech={"silence_dbfs": -30.0})
                speak(loud, engines(fake.url), self.work, ENGINES_ONLY)
        self.assertTrue(str(raised.exception).endswith("the take holds no sound above -30 dBFS"))

    def test_a_failed_take_names_the_line_voice_and_engine_and_is_not_cached(self) -> None:
        for reply, problem in (
            (
                Reply(500, b"Internal Server Error"),
                "the engine answered HTTP 500: Internal Server Error",
            ),
            (
                Reply(200, b"<html><body>Bad Gateway</body></html>"),
                "the take is not a PCM WAV file: file does not start with RIFF id",
            ),
            (Reply(200, wav((0, 1, 0))), "the take holds no sound above -40 dBFS"),
        ):
            with self.subTest(problem=problem):
                with (
                    FakeEngine(always(reply)) as fake,
                    self.assertRaises(SpeechError) as raised,
                ):
                    speak(project(), engines(fake.url), self.work, ENGINES_ONLY)
                self.assertEqual(
                    str(raised.exception), f"line l01: voice 'narrator' at {fake.url}: {problem}"
                )
                self.assertEqual(list((self.work / "cache" / "speech").iterdir()), [])
                self.assertFalse((self.work / "takes.json").exists())

    def test_an_unreachable_engine_is_named_by_its_url(self) -> None:
        url = f"http://127.0.0.1:{closed_port()}"
        with self.assertRaises(SpeechError) as raised:
            speak(project(), engines(url), self.work, ENGINES_ONLY)
        self.assertEqual(
            str(raised.exception),
            f"line l01: voice 'narrator' at {url}: cannot reach the engine: Connection refused",
        )


class EngineProblemsTest(unittest.TestCase):
    def test_every_voice_needs_a_configured_engine_and_model(self) -> None:
        voices = {
            "narrator": {"engine": "speech", "model": "piper", "voice": "amy"},
            "max-voice": {"engine": "premium", "model": "fish", "voice": "max"},
            "ann-voice": {"engine": "speech", "model": "kokoro", "voice": "af_bella"},
        }
        self.assertEqual(
            engine_problems(
                project(voices=voices, characters={}, scenes=[{"id": "a", "min_duration": 1}]),
                engines("http://speech:8000"),
            ),
            [
                Problem("voices.narrator.model", "unknown model 'piper', expected one of: kokoro"),
                Problem(
                    "voices.max-voice.engine", "unknown engine 'premium', expected one of: speech"
                ),
            ],
        )

    def test_a_voice_problem_stops_the_run_before_any_request(self) -> None:
        voices = {"narrator": {"engine": "tts", "model": "kokoro", "voice": "af_heart"}}
        lines = [{"id": "l01", "voice": "narrator", "text": "Hi."}]
        with FakeEngine() as fake, tempfile.TemporaryDirectory() as work:
            with self.assertRaises(SpecError) as raised:
                speak(
                    project(voices=voices, characters={}, scenes=[{"id": "a", "lines": lines}]),
                    engines(fake.url),
                    Path(work),
                    ENGINES_ONLY,
                )
            self.assertEqual(list(Path(work).iterdir()), [])
        self.assertEqual(
            [str(problem) for problem in raised.exception.problems],
            ["voices.narrator.engine: unknown engine 'tts', expected one of: speech"],
        )
        self.assertEqual(fake.requests, [])


class KeyTest(unittest.TestCase):
    voice = Voice(
        engine="speech", model="kokoro", voice="af_heart", settings={"speed": 1.0, "lang": "en-us"}
    )

    def test_the_key_stays_the_sha_256_digest_of_the_take_identity(self) -> None:
        self.assertEqual(
            key(self.voice, KOKORO, "Hi."),
            "9bb4e6b0086a0d5de867004594954f540ee7237b056841e9a1d2578d1c039d77",
        )

    def test_text_voice_engine_model_and_settings_each_change_the_key(self) -> None:
        base = key(self.voice, KOKORO, "Hi.")
        for voice, model, text in (
            (self.voice, KOKORO, "Hi!"),
            (self.voice, f"{KOKORO}-int8", "Hi."),
            (self.voice.model_copy(update={"voice": "af_bella"}), KOKORO, "Hi."),
            (self.voice.model_copy(update={"engine": "premium"}), KOKORO, "Hi."),
            (self.voice.model_copy(update={"model": "kokoro-2"}), KOKORO, "Hi."),
            (
                self.voice.model_copy(update={"settings": {"speed": 1.2, "lang": "en-us"}}),
                KOKORO,
                "Hi.",
            ),
        ):
            with self.subTest(voice=voice, model=model, text=text):
                self.assertNotEqual(key(voice, model, text), base)

    def test_the_order_of_settings_does_not_change_the_key(self) -> None:
        reordered = self.voice.model_copy(update={"settings": {"lang": "en-us", "speed": 1.0}})
        self.assertEqual(key(reordered, KOKORO, "Hi."), key(self.voice, KOKORO, "Hi."))
