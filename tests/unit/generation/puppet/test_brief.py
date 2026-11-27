import unittest
from typing import Any

from pydantic import ValidationError

from animonio.generation.puppet.brief import Brief
from tests.unit.generation.puppet.rigging import VOICE


def brief(**fields: object) -> dict[str, Any]:
    return {"name": "Mia", "voice": dict(VOICE), "layers": "mia.psd"} | fields


def errors(document: dict[str, Any]) -> list[tuple[tuple[int | str, ...], str]]:
    try:
        Brief.model_validate(document)
    except ValidationError as error:
        return [(entry["loc"], entry["type"]) for entry in error.errors()]
    return []


class BriefTest(unittest.TestCase):
    def test_a_brief_names_the_character_its_voice_and_its_layered_psd(self) -> None:
        parsed = Brief.model_validate(brief(text="A fox who sings"))
        self.assertEqual(
            (parsed.name, parsed.voice.voice, parsed.layers, parsed.text),
            ("Mia", "af_heart", "mia.psd", "A fox who sings"),
        )
        self.assertIsNone(Brief.model_validate(brief()).text)

    def test_every_field_but_the_text_is_required(self) -> None:
        self.assertEqual(
            errors({}),
            [(("name",), "missing"), (("voice",), "missing"), (("layers",), "missing")],
        )

    def test_the_layers_are_a_psd_inside_the_character_directory(self) -> None:
        for layers in ("art/mia.psd", "mia-2.psd"):
            with self.subTest(layers=layers):
                self.assertEqual(errors(brief(layers=layers)), [])
        for layers in (
            "mia.png",
            "/home/mia.psd",
            "../mia.psd",
            "Mia.psd",
            "mia.PSD",
            "art/",
            "x.psd.bak",
        ):
            with self.subTest(layers=layers):
                self.assertEqual(
                    errors(brief(layers=layers)), [(("layers",), "string_pattern_mismatch")]
                )

    def test_unknown_fields_and_blank_text_are_refused(self) -> None:
        self.assertEqual(
            errors(brief(text=" ", illustration="mia.png")),
            [(("text",), "string_pattern_mismatch"), (("illustration",), "extra_forbidden")],
        )
