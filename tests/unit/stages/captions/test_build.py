import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from animonio.spec.engines import Engines, Transcription
from animonio.spec.models import Project
from animonio.spec.problems import Problem, SpecError
from animonio.stages.captions.align import Word
from animonio.stages.captions.build import (
    BadTake,
    Captioned,
    Transcribed,
    align_takes,
    build,
    key,
    line_spans,
    milliseconds,
    transcription_problems,
)
from animonio.stages.speech.client import SpeechError
from animonio.stages.timeline.layout import TimelineError
from tests.unit.stages.speech.fakes import FakeEngine, Reply, always, closed_port, verbose, wav

KOKORO = "speaches-ai/Kokoro-82M-v1.0-ONNX"
WHISPER = "Systran/faster-whisper-tiny.en"
GOLDEN = "f634f3b67d8f9dd70a36b1d681ee289359acaad26bc0cbf1a3a369852c2bb5d1"
FIRST = wav((0, 900, -900, 0))
SECOND = wav((0, 700, -700, 0))
HEARD = {
    FIRST: verbose(
        (" Hi,", 0.0, 0.25), (" I", 0.2501, 0.375), (" am", 0.375, 0.5), (" Max.", 0.5, 0.6789)
    ),
    SECOND: verbose((" By", 0.0, 0.125), (" for", 0.125, 0.25), (" now.", 0.25, 0.5)),
}
TIMELINE = {
    "fps": 30,
    "frames": 108,
    "scenes": [
        {"id": "intro", "start": 0, "end": 54, "lines": [{"id": "l01", "start": 12, "end": 42}]},
        {"id": "outro", "start": 54, "end": 108, "lines": [{"id": "l02", "start": 66, "end": 81}]},
    ],
}


def project(**fields: Any) -> Project:
    document: dict[str, Any] = {
        "format": {"width": 2, "height": 2, "fps": 30},
        "voices": {"narrator": {"engine": "speech", "model": "kokoro", "voice": "af_heart"}},
        "scenes": [
            {"id": "intro", "lines": [{"id": "l01", "voice": "narrator", "text": "Hi, I am Max."}]},
            {"id": "outro", "lines": [{"id": "l02", "voice": "narrator", "text": "Bye for now."}]},
        ],
        **fields,
    }
    return Project.model_validate(document)


def engines(url: str, whisper: str = WHISPER, **transcription: str) -> Engines:
    return Engines.model_validate(
        {
            "engines": {
                "speech": {
                    "url": url,
                    "timeout": 5,
                    "models": {"kokoro": KOKORO, "whisper": whisper},
                }
            },
            "transcription": {"engine": "speech", "model": "whisper", **transcription},
        }
    )


def by_take(request: dict[str, Any]) -> Reply:
    return Reply(200, HEARD[request["file"]])


class BuildTest(unittest.TestCase):
    work: Path

    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.work = Path(workspace.name) / "work"
        (self.work / "takes").mkdir(parents=True)
        takes = {"l01": (FIRST, 1.0), "l02": (SECOND, 0.5)}
        for line, (data, _) in takes.items():
            (self.work / "takes" / f"{line}.wav").write_bytes(data)
        manifest = {
            line: {"take": f"takes/{line}.wav", "duration": duration}
            for line, (_, duration) in takes.items()
        }
        self.write("takes.json", manifest)
        self.write("timeline.json", TIMELINE)

    def write(self, name: str, document: object) -> None:
        (self.work / name).write_text(json.dumps(document), encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.work / name).read_text(encoding="utf-8")

    def test_every_take_is_timed_word_by_word_and_captioned_on_the_timeline(self) -> None:
        with FakeEngine(by_take) as fake:
            captioned = build(project(), engines(fake.url), self.work)
        self.assertEqual(
            captioned,
            Captioned(
                self.work / "captions.srt",
                self.work / "captions.vtt",
                2,
                0,
                (BadTake("l02", 1 / 3, "By for now."),),
            ),
        )
        self.assertEqual([body["model"] for _, body in fake.requests], [WHISPER, WHISPER])
        self.assertNotIn("language", fake.requests[0][1])
        expected = {
            "l01": {
                "heard": "Hi, I am Max.",
                "word_error_rate": 0.0,
                "words": [
                    {"text": "Hi,", "start": 0.0, "end": 0.25},
                    {"text": "I", "start": 0.25, "end": 0.375},
                    {"text": "am", "start": 0.375, "end": 0.5},
                    {"text": "Max.", "start": 0.5, "end": 0.679},
                ],
            },
            "l02": {
                "heard": "By for now.",
                "word_error_rate": 0.333,
                "words": [
                    {"text": "Bye", "start": 0.0, "end": 0.125},
                    {"text": "for", "start": 0.125, "end": 0.25},
                    {"text": "now.", "start": 0.25, "end": 0.5},
                ],
            },
        }
        self.assertEqual(self.read("words.json"), json.dumps(expected, indent=2) + "\n")
        self.assertEqual(
            self.read("captions.srt"),
            "1\n00:00:00,400 --> 00:00:01,400\nHi, I am Max.\n\n"
            "2\n00:00:02,200 --> 00:00:02,700\nBye for now.\n",
        )
        self.assertEqual(
            self.read("captions.vtt"),
            "WEBVTT\n\n00:00:00.400 --> 00:00:01.400\nHi, I am Max.\n\n"
            "00:00:02.200 --> 00:00:02.700\nBye for now.\n",
        )

    def test_aligning_alone_needs_no_timeline_and_returns_words_rounded_to_milliseconds(
        self,
    ) -> None:
        (self.work / "timeline.json").unlink()
        with FakeEngine(by_take) as fake:
            timed = align_takes(project(), engines(fake.url), self.work)
        self.assertEqual(
            timed,
            Transcribed(
                self.work / "words.json",
                {
                    "l01": [
                        Word("Hi,", 0.0, 0.25),
                        Word("I", 0.25, 0.375),
                        Word("am", 0.375, 0.5),
                        Word("Max.", 0.5, 0.679),
                    ],
                    "l02": [
                        Word("Bye", 0.0, 0.125),
                        Word("for", 0.125, 0.25),
                        Word("now.", 0.25, 0.5),
                    ],
                },
                2,
                0,
                (BadTake("l02", 1 / 3, "By for now."),),
            ),
        )
        self.assertTrue((self.work / "words.json").is_file())
        self.assertFalse((self.work / "captions.srt").exists())

    def test_cached_transcripts_send_no_request_until_the_language_or_model_changes(self) -> None:
        with FakeEngine(by_take) as fake:
            build(project(), engines(fake.url), self.work)
        offline = engines(f"http://127.0.0.1:{closed_port()}")
        again = build(project(), offline, self.work)
        self.assertEqual((again.transcribed, again.cached), (0, 2))
        english = project(alignment={"language": "en", "max_word_error_rate": 1 / 3})
        with FakeEngine(by_take) as fake:
            relabelled = build(english, engines(fake.url), self.work)
        self.assertEqual((relabelled.transcribed, relabelled.cached, relabelled.bad), (2, 0, ()))
        self.assertEqual([body["language"] for _, body in fake.requests], ["en", "en"])
        with FakeEngine(by_take) as fake:
            remodelled = build(english, engines(fake.url, f"{WHISPER}-int8"), self.work)
        self.assertEqual((remodelled.transcribed, remodelled.cached), (2, 0))

    def test_the_cue_layout_follows_the_project(self) -> None:
        with FakeEngine(by_take) as fake:
            build(
                project(captions={"max_chars_per_line": 10, "max_lines_per_cue": 1}),
                engines(fake.url),
                self.work,
            )
        self.assertEqual(
            self.read("captions.srt"),
            "1\n00:00:00,400 --> 00:00:00,900\nHi, I am\n\n"
            "2\n00:00:00,900 --> 00:00:01,400\nMax.\n\n"
            "3\n00:00:02,200 --> 00:00:02,450\nBye for\n\n"
            "4\n00:00:02,450 --> 00:00:02,700\nnow.\n",
        )

    def test_an_unreachable_engine_names_the_line_and_the_engine(self) -> None:
        url = f"http://127.0.0.1:{closed_port()}"
        with self.assertRaises(SpeechError) as raised:
            build(project(), engines(url), self.work)
        self.assertEqual(
            str(raised.exception),
            f"line l01: transcription at {url}: cannot reach the engine: Connection refused",
        )

    def test_an_answer_without_word_timestamps_fails_and_is_not_cached(self) -> None:
        with (
            FakeEngine(always(Reply(200, b'{"text": "Hi."}'))) as fake,
            self.assertRaises(SpeechError) as raised,
        ):
            build(project(), engines(fake.url), self.work)
        self.assertEqual(
            str(raised.exception),
            f"line l01: transcription at {fake.url}: the engine answered without word timestamps",
        )
        self.assertEqual(list((self.work / "cache" / "transcripts").iterdir()), [])

    def test_transcription_problems_stop_the_run_before_any_request(self) -> None:
        with self.assertRaises(SpecError) as raised:
            build(project(), engines("http://speech:8000", model="large"), self.work)
        self.assertEqual(
            raised.exception.problems,
            [
                Problem(
                    "transcription.model", "unknown model 'large', expected one of: kokoro, whisper"
                )
            ],
        )

    def test_missing_takes_or_timeline_lines_name_the_command_to_run(self) -> None:
        (self.work / "timeline.json").unlink()
        timeline = self.work / "timeline.json"
        with self.assertRaises(TimelineError) as raised:
            build(project(), engines("http://speech:8000"), self.work)
        self.assertEqual(
            str(raised.exception),
            f"no timeline in {timeline} for l01, l02; run animonio timeline first",
        )
        (self.work / "takes.json").unlink()
        with self.assertRaises(TimelineError) as raised:
            build(project(), engines("http://speech:8000"), self.work)
        self.assertIn("run animonio speak first", str(raised.exception))


class TranscriptionProblemsTest(unittest.TestCase):
    def test_the_transcription_names_a_configured_engine_and_one_of_its_models(self) -> None:
        self.assertEqual(transcription_problems(engines("http://speech:8000")), [])
        self.assertEqual(
            transcription_problems(engines("http://speech:8000", engine="whisper")),
            [Problem("transcription.engine", "unknown engine 'whisper', expected one of: speech")],
        )
        self.assertEqual(
            transcription_problems(engines("http://speech:8000", model="large")),
            [
                Problem(
                    "transcription.model", "unknown model 'large', expected one of: kokoro, whisper"
                )
            ],
        )

    def test_captions_need_a_transcription(self) -> None:
        bare = engines("http://speech:8000").model_copy(update={"transcription": None})
        self.assertEqual(
            transcription_problems(bare),
            [Problem("transcription", "is required to time the words of the takes")],
        )


class LineSpansTest(unittest.TestCase):
    def test_line_times_turn_from_frames_into_milliseconds(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "timeline.json").write_text(json.dumps(TIMELINE), encoding="utf-8")
            self.assertEqual(line_spans(project(), work), {"l01": (400, 1400), "l02": (2200, 2700)})

    def test_a_project_without_lines_needs_no_timeline(self) -> None:
        silent = project(scenes=[{"id": "title", "min_duration": 2.0}])
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(line_spans(silent, Path(directory)), {})

    def test_milliseconds_round_to_the_nearest(self) -> None:
        self.assertEqual(milliseconds(1, 30), 33)
        self.assertEqual(milliseconds(2, 30), 67)
        self.assertEqual(milliseconds(48, 24), 2000)


class KeyTest(unittest.TestCase):
    chosen = Transcription(engine="speech", model="whisper")

    def test_the_key_stays_the_sha_256_digest_of_the_transcript_identity(self) -> None:
        self.assertEqual(key(self.chosen, WHISPER, "en", FIRST), GOLDEN)

    def test_take_language_engine_and_models_each_change_the_key(self) -> None:
        base = key(self.chosen, WHISPER, "en", FIRST)
        for chosen, model, language, take in (
            (self.chosen, WHISPER, "en", SECOND),
            (self.chosen, WHISPER, None, FIRST),
            (self.chosen, f"{WHISPER}-int8", "en", FIRST),
            (self.chosen.model_copy(update={"engine": "stt"}), WHISPER, "en", FIRST),
            (self.chosen.model_copy(update={"model": "tiny"}), WHISPER, "en", FIRST),
        ):
            with self.subTest(chosen=chosen, model=model, language=language):
                self.assertNotEqual(key(chosen, model, language, take), base)
