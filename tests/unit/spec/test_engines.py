import unittest
from typing import Any

from pydantic import ValidationError

from animonio.spec.engines import Engine, Engines, Generation, Transcription

KOKORO = "speaches-ai/Kokoro-82M-v1.0-ONNX"


def errors(document: object) -> list[tuple[object, ...]]:
    try:
        Engines.model_validate(document)
    except ValidationError as error:
        return [(*details["loc"], details["type"]) for details in error.errors()]
    return []


def engine(**fields: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "url": "http://speech:8000",
        "timeout": 120,
        "models": {"kokoro": KOKORO},
    }
    document.update(fields)
    return {"engines": {"speech": document}}


class EnginesTest(unittest.TestCase):
    def test_an_engine_has_a_url_a_timeout_and_its_models(self) -> None:
        self.assertEqual(
            Engines.model_validate(engine()).engines,
            {"speech": Engine(url="http://speech:8000", timeout=120.0, models={"kokoro": KOKORO})},
        )

    def test_every_field_is_required_and_an_engine_is_needed(self) -> None:
        self.assertEqual(
            errors({"engines": {"speech": {}}}),
            [("engines", "speech", field, "missing") for field in ("url", "timeout", "models")],
        )
        self.assertEqual(errors({"engines": {}}), [("engines", "too_short")])
        self.assertEqual(errors({}), [("engines", "missing")])

    def test_engine_ids_follow_the_id_rule(self) -> None:
        document = {"engines": {"Speech": engine()["engines"]["speech"]}}
        self.assertEqual(
            errors(document), [("engines", "Speech", "[key]", "string_pattern_mismatch")]
        )

    def test_the_url_is_plain_http_with_a_host_an_optional_port_and_path(self) -> None:
        for url in ("http://speech:8000", "http://127.0.0.1:8000/speaches/", "http://speech"):
            with self.subTest(url=url):
                self.assertEqual(errors(engine(url=url)), [])
        for url in (
            "https://speech:8000",
            "http://user:secret@speech:8000",
            "http://speech:8000/?debug=1",
            "http://speech:8000/#top",
            "http://speech:123456",
            "speech:8000",
            "http://speech:8000\n",
        ):
            with self.subTest(url=url):
                self.assertEqual(
                    errors(engine(url=url)),
                    [("engines", "speech", "url", "string_pattern_mismatch")],
                )

    def test_the_timeout_is_above_0_and_at_most_an_hour(self) -> None:
        self.assertEqual(errors(engine(timeout=3600)), [])
        self.assertEqual(errors(engine(timeout=0.5)), [])
        self.assertEqual(
            errors(engine(timeout=0)), [("engines", "speech", "timeout", "greater_than")]
        )
        self.assertEqual(
            errors(engine(timeout=3601)), [("engines", "speech", "timeout", "less_than_equal")]
        )

    def test_an_engine_maps_at_least_one_model_name_to_one_word(self) -> None:
        self.assertEqual(errors(engine(models={})), [("engines", "speech", "models", "too_short")])
        self.assertEqual(
            errors(engine(models={"kokoro": "Kokoro 82M"})),
            [("engines", "speech", "models", "kokoro", "string_pattern_mismatch")],
        )

    def test_unknown_fields_are_rejected(self) -> None:
        self.assertEqual(
            errors(engine(api_key="x")), [("engines", "speech", "api_key", "extra_forbidden")]
        )


class TranscriptionTest(unittest.TestCase):
    def test_without_a_transcription_takes_are_not_transcribed(self) -> None:
        self.assertIsNone(Engines.model_validate(engine()).transcription)

    def test_a_transcription_names_an_engine_and_a_model(self) -> None:
        document = {**engine(), "transcription": {"engine": "speech", "model": "whisper"}}
        self.assertEqual(
            Engines.model_validate(document).transcription,
            Transcription(engine="speech", model="whisper"),
        )
        self.assertEqual(
            errors({**engine(), "transcription": {}}),
            [("transcription", "engine", "missing"), ("transcription", "model", "missing")],
        )
        self.assertEqual(
            errors({**engine(), "transcription": {"engine": "Speech", "model": "faster whisper"}}),
            [
                ("transcription", "engine", "string_pattern_mismatch"),
                ("transcription", "model", "string_pattern_mismatch"),
            ],
        )


class GenerationTest(unittest.TestCase):
    def test_without_a_generation_service_workflows_cannot_run(self) -> None:
        self.assertIsNone(Engines.model_validate(engine()).generation)

    def test_a_generation_service_has_a_plain_http_url_and_a_timeout(self) -> None:
        document = {**engine(), "generation": {"url": "http://comfyui:8188", "timeout": 600}}
        self.assertEqual(
            Engines.model_validate(document).generation,
            Generation(url="http://comfyui:8188", timeout=600.0),
        )
        self.assertEqual(
            errors({**engine(), "generation": {}}),
            [("generation", "url", "missing"), ("generation", "timeout", "missing")],
        )
        self.assertEqual(
            errors({**engine(), "generation": {"url": "https://comfyui", "timeout": 600}}),
            [("generation", "url", "string_pattern_mismatch")],
        )

    def test_the_timeout_is_above_0_and_at_most_a_day(self) -> None:
        service = {"url": "http://comfyui:8188"}
        self.assertEqual(errors({**engine(), "generation": {**service, "timeout": 86400}}), [])
        self.assertEqual(
            errors({**engine(), "generation": {**service, "timeout": 0}}),
            [("generation", "timeout", "greater_than")],
        )
        self.assertEqual(
            errors({**engine(), "generation": {**service, "timeout": 86401}}),
            [("generation", "timeout", "less_than_equal")],
        )
