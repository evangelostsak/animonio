import unittest
from typing import Any

from animonio.spec.engines import Engine
from animonio.speech.client import SpeechError, reason, synthesize
from tests.unit.speech.fakes import FakeEngine, Reply, always, closed_port, wav

MODEL = "speaches-ai/Kokoro-82M-v1.0-ONNX"


def engine(url: str, timeout: float = 5.0) -> Engine:
    return Engine(url=url, timeout=timeout, models={"kokoro": MODEL})


def speak(url: str, timeout: float = 5.0, settings: dict[str, Any] | None = None) -> bytes:
    return synthesize(engine(url, timeout), MODEL, "af_heart", settings or {}, "Hi, I am Max.")


class SynthesizeTest(unittest.TestCase):
    def test_a_line_is_posted_to_the_openai_speech_api_and_its_wav_returned(self) -> None:
        with FakeEngine() as fake:
            self.assertEqual(speak(fake.url), wav((0, 900, -900, 0)))
        self.assertEqual(
            fake.requests,
            [
                (
                    "/v1/audio/speech",
                    {
                        "model": MODEL,
                        "voice": "af_heart",
                        "input": "Hi, I am Max.",
                        "response_format": "wav",
                    },
                )
            ],
        )
        self.assertEqual(fake.content_types, ["application/json"])

    def test_the_base_url_path_prefixes_the_api_path(self) -> None:
        with FakeEngine() as fake:
            speak(f"{fake.url}/speaches/")
            speak(f"{fake.url}/speaches")
        self.assertEqual(
            [path for path, _ in fake.requests],
            ["/speaches/v1/audio/speech", "/speaches/v1/audio/speech"],
        )

    def test_voice_settings_are_passed_unchanged_but_never_replace_the_request(self) -> None:
        with FakeEngine() as fake:
            speak(fake.url, settings={"speed": 1.2, "lang": "en-us", "model": "other"})
        self.assertEqual(
            fake.requests[0][1],
            {
                "speed": 1.2,
                "lang": "en-us",
                "model": MODEL,
                "voice": "af_heart",
                "input": "Hi, I am Max.",
                "response_format": "wav",
            },
        )

    def test_an_unreachable_engine_fails_with_the_reason(self) -> None:
        with self.assertRaises(SpeechError) as raised:
            speak(f"http://127.0.0.1:{closed_port()}")
        self.assertEqual(str(raised.exception), "cannot reach the engine: Connection refused")

    def test_an_error_status_fails_with_the_engine_detail(self) -> None:
        for body, detail in (
            (
                b'  {"detail": "Model is not installed locally."}\n',
                '{"detail": "Model is not installed locally."}',
            ),
            (b"bad \xff byte", "bad � byte"),
        ):
            with self.subTest(detail=detail):
                with (
                    FakeEngine(always(Reply(404, body))) as fake,
                    self.assertRaises(SpeechError) as raised,
                ):
                    speak(fake.url)
                self.assertEqual(str(raised.exception), f"the engine answered HTTP 404: {detail}")

    def test_a_take_cut_off_mid_answer_fails(self) -> None:
        with (
            FakeEngine(always(Reply(200, b"RIFF", missing=10))) as fake,
            self.assertRaises(SpeechError) as raised,
        ):
            speak(fake.url)
        self.assertEqual(
            str(raised.exception),
            "the engine broke off the take: IncompleteRead(4 bytes read, 10 more expected)",
        )

    def test_an_engine_slower_than_the_timeout_fails(self) -> None:
        with (
            FakeEngine(always(Reply(200, b"", delay=5.0))) as fake,
            self.assertRaises(SpeechError) as raised,
        ):
            speak(fake.url, timeout=0.05)
        self.assertEqual(str(raised.exception), "the engine broke off the take: timed out")


class ReasonTest(unittest.TestCase):
    def test_an_os_error_gives_its_description(self) -> None:
        self.assertEqual(
            reason(ConnectionRefusedError(111, "Connection refused")), "Connection refused"
        )

    def test_other_errors_give_their_text_or_their_kind(self) -> None:
        self.assertEqual(reason(TimeoutError("timed out")), "timed out")
        self.assertEqual(reason(ConnectionResetError()), "ConnectionResetError")
