import hashlib
import unittest
from typing import Any

from animonio.spec.engines import Engine
from animonio.stages.speech.client import (
    Heard,
    SpeechError,
    heard,
    reason,
    synthesize,
    transcribe,
)
from tests.unit.stages.speech.fakes import FakeEngine, Reply, always, closed_port, verbose, wav

MODEL = "speaches-ai/Kokoro-82M-v1.0-ONNX"
WHISPER = "Systran/faster-whisper-tiny.en"


def engine(url: str, timeout: float = 5.0) -> Engine:
    return Engine(url=url, timeout=timeout, models={"kokoro": MODEL, "whisper": WHISPER})


def field(boundary: str, name: str, value: str) -> bytes:
    return (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    )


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


class TranscribeTest(unittest.TestCase):
    take = wav((0, 900, -900, 0))
    answer = verbose((" Hi.", 0.0, 0.5))

    def test_a_take_is_posted_as_a_form_that_asks_for_word_timestamps(self) -> None:
        with FakeEngine(always(Reply(200, self.answer))) as fake:
            self.assertEqual(transcribe(engine(fake.url), WHISPER, "en", self.take), self.answer)
        boundary = hashlib.sha256(self.take).hexdigest()
        self.assertEqual(fake.content_types, [f"multipart/form-data; boundary={boundary}"])
        self.assertEqual(fake.requests[0][0], "/v1/audio/transcriptions")
        self.assertEqual(
            fake.bodies,
            [
                b"".join(
                    [
                        field(boundary, "model", WHISPER),
                        field(boundary, "response_format", "verbose_json"),
                        field(boundary, "timestamp_granularities[]", "word"),
                        field(boundary, "language", "en"),
                        (
                            f"--{boundary}\r\n"
                            'Content-Disposition: form-data; name="file"; filename="take.wav"\r\n'
                            "Content-Type: audio/wav\r\n\r\n"
                        ).encode(),
                        self.take,
                        f"\r\n--{boundary}--\r\n".encode(),
                    ]
                )
            ],
        )

    def test_without_a_language_the_engine_detects_it(self) -> None:
        with FakeEngine(always(Reply(200, self.answer))) as fake:
            transcribe(engine(f"{fake.url}/speaches/"), WHISPER, None, self.take)
        self.assertEqual(
            fake.requests,
            [
                (
                    "/speaches/v1/audio/transcriptions",
                    {
                        "model": WHISPER,
                        "response_format": "verbose_json",
                        "timestamp_granularities[]": "word",
                        "file": self.take,
                    },
                )
            ],
        )

    def test_an_error_status_fails_with_the_engine_detail(self) -> None:
        with (
            FakeEngine(
                always(Reply(404, b'{"detail": "Model is not installed locally."}'))
            ) as fake,
            self.assertRaises(SpeechError) as raised,
        ):
            transcribe(engine(fake.url), WHISPER, None, self.take)
        self.assertEqual(
            str(raised.exception),
            'the engine answered HTTP 404: {"detail": "Model is not installed locally."}',
        )


class HeardTest(unittest.TestCase):
    def test_every_heard_word_keeps_its_text_and_times(self) -> None:
        self.assertEqual(
            heard(verbose((" Hi,", 0, 0.3), (" Max.", 0.3, 0.8))),
            [Heard(word=" Hi,", start=0.0, end=0.3), Heard(word=" Max.", start=0.3, end=0.8)],
        )

    def test_an_answer_without_word_timestamps_fails(self) -> None:
        for data in (
            b"<html></html>",
            b'{"text": "Hi."}',
            b'{"text": "Hi.", "words": null}',
            b'{"words": [{"word": " Hi.", "start": 0.0}]}',
        ):
            with self.subTest(data=data), self.assertRaises(SpeechError) as raised:
                heard(data)
            self.assertEqual(str(raised.exception), "the engine answered without word timestamps")


class ReasonTest(unittest.TestCase):
    def test_an_os_error_gives_its_description(self) -> None:
        self.assertEqual(
            reason(ConnectionRefusedError(111, "Connection refused")), "Connection refused"
        )

    def test_other_errors_give_their_text_or_their_kind(self) -> None:
        self.assertEqual(reason(TimeoutError("timed out")), "timed out")
        self.assertEqual(reason(ConnectionResetError()), "ConnectionResetError")
