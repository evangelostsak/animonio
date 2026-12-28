import unittest

from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from animonio.spec.character import Manifest
from animonio.spec.engines import Engines
from animonio.spec.models import Project
from animonio.spec.problems import (
    Problem,
    SpecError,
    describe,
    from_validation_error,
    location,
    unknown,
)
from tests.unit.pipeline.documents import minimal, with_line, with_scene

ID_MESSAGE = "must be lowercase letters and digits joined by single hyphens, such as intro-2"
REF_MESSAGE = (
    "must name a frozen character version as <id>@v<N>, such as max@v2 or companions/rex@v1"
)


def problems(document: object) -> list[str]:
    try:
        Project.model_validate(document)
    except ValidationError as error:
        return [str(problem) for problem in from_validation_error(error)]
    return []


class ProblemTest(unittest.TestCase):
    def test_a_problem_prints_its_location_before_its_message(self) -> None:
        self.assertEqual(str(Problem("format.fps", "is required")), "format.fps: is required")

    def test_a_problem_without_location_prints_only_its_message(self) -> None:
        self.assertEqual(str(Problem("", "is not UTF-8 text")), "is not UTF-8 text")


class UnknownTest(unittest.TestCase):
    def test_an_unset_or_known_name_is_fine(self) -> None:
        self.assertEqual(unknown("a.voice", "voice", None, []), [])
        self.assertEqual(unknown("a.voice", "voice", "narrator", ["narrator"]), [])

    def test_an_unknown_name_lists_the_known_ones_sorted(self) -> None:
        message = "unknown voice 'narator', expected one of: host, narrator"
        self.assertEqual(
            unknown("a.voice", "voice", "narator", ["narrator", "host"]),
            [Problem("a.voice", message)],
        )

    def test_an_unknown_name_says_when_nothing_is_declared(self) -> None:
        self.assertEqual(
            unknown("a.asset", "asset", "logo", {}),
            [Problem("a.asset", "unknown asset 'logo', expected one of: (none declared)")],
        )


class SpecErrorTest(unittest.TestCase):
    def test_the_error_carries_and_prints_every_problem(self) -> None:
        problems = [Problem("format", "is required"), Problem("", "must be a mapping")]
        error = SpecError(problems)
        self.assertEqual(error.problems, problems)
        self.assertEqual(str(error), "format: is required\nmust be a mapping")


class LocationTest(unittest.TestCase):
    def test_fields_are_joined_by_dots_and_indexes_are_bracketed(self) -> None:
        self.assertEqual(location(("scenes", 2, "lines", 0, "voice")), "scenes[2].lines[0].voice")

    def test_the_root_has_an_empty_location(self) -> None:
        self.assertEqual(location(()), "")

    def test_the_key_marker_is_dropped(self) -> None:
        self.assertEqual(location(("voices", "Narrator", "[key]")), "voices.Narrator")

    def test_a_name_or_a_place_is_not_part_of_the_path(self) -> None:
        self.assertEqual(location(("acts", 1, "face", "[name]")), "acts[1].face")
        self.assertEqual(location(("acts", 1, "look", "[place]", "y")), "acts[1].look.y")
        acts = [{"face": "Left"}, {"look": {"x": 3}}, {"line": "l01"}]
        element = {"type": "character", "character": "max", "acts": acts}
        self.assertEqual(
            problems(with_scene(elements=[element])),
            [
                f"scenes[0].elements[0].acts[0].face: {ID_MESSAGE}",
                ("scenes[0].elements[0].acts[1].look.x: Input should be less than or equal to 2"),
                (
                    "scenes[0].elements[0].acts[2]: "
                    "needs an action, go, face, look, expression, hands, follow, or sound"
                ),
            ],
        )

    def test_the_element_type_tag_is_dropped(self) -> None:
        self.assertEqual(location(("elements", 0, "text", "x")), "elements[0].x")
        self.assertEqual(
            location(("scenes", 0, "elements", 1, "image", "asset")), "scenes[0].elements[1].asset"
        )

    def test_a_trailing_segment_after_an_element_index_is_kept(self) -> None:
        self.assertEqual(
            location(("scenes", 0, "elements", 1, "text")), "scenes[0].elements[1].text"
        )

    def test_only_element_lists_carry_a_type_tag(self) -> None:
        self.assertEqual(
            location(("scenes", 0, "lines", 1, "speaker", "x")), "scenes[0].lines[1].speaker.x"
        )
        self.assertEqual(location(("x", "elements", "key", "tag", "y")), "x.elements.key.tag.y")

    def test_a_tag_needs_an_element_list_two_segments_back(self) -> None:
        self.assertEqual(location((0, "tag", "x", "elements")), "[0].tag.x.elements")

    @given(st.lists(st.one_of(st.integers(min_value=0), st.from_regex(r"[a-z]+", fullmatch=True))))
    def test_locations_without_element_lists_keep_every_segment(self, loc: list[str | int]) -> None:
        if "elements" in loc:
            return
        expected = "".join(
            f"[{segment}]" if isinstance(segment, int) else f".{segment}" for segment in loc
        ).removeprefix(".")
        self.assertEqual(location(loc), expected)


class DescribeTest(unittest.TestCase):
    def test_missing_fields_are_required(self) -> None:
        self.assertEqual(
            problems({"format": {"width": 2, "height": 2}, "scenes": []})[0],
            "format.fps: is required",
        )

    def test_unknown_fields_are_named(self) -> None:
        self.assertEqual(
            problems(with_line(hlod=1)), ["scenes[0].lines[0].hlod: is not a known field"]
        )

    def test_sections_of_the_wrong_kind_are_named(self) -> None:
        document = minimal()
        document.update(format=5, voices=[], scenes={})
        self.assertEqual(
            problems(document),
            ["format: must be a mapping", "voices: must be a mapping", "scenes: must be a list"],
        )

    def test_a_document_that_is_not_a_mapping_is_named(self) -> None:
        self.assertEqual(problems(["format"]), ["must be a mapping"])

    def test_every_pattern_has_its_own_message(self) -> None:
        document = with_scene(id="Intro")
        document["voices"]["narrator"]["voice"] = "af heart"
        document["characters"] = {"max": {"ref": "max", "voice": "narrator"}}
        document["scenes"][0]["lines"][0]["text"] = " "
        document["alignment"] = {"language": "eng"}
        self.assertEqual(
            problems(document),
            [
                "voices.narrator.voice: must be one word without spaces",
                f"characters.max.ref: {REF_MESSAGE}",
                "alignment.language: must be a two-letter ISO 639-1 language code, such as en",
                f"scenes[0].id: {ID_MESSAGE}",
                "scenes[0].lines[0].text: must not be blank",
            ],
        )

    def test_manifest_patterns_have_their_own_messages(self) -> None:
        with self.assertRaises(ValidationError) as raised:
            Manifest.model_validate(
                {
                    "character": "max",
                    "version": 1,
                    "animonio": "0.1.0",
                    "input": {"recipe": "max"},
                    "provenance": {"workflows": {"cutout": "F00"}},
                    "files": {"../character.yml": "0" * 64},
                }
            )
        self.assertEqual(
            [str(problem) for problem in from_validation_error(raised.exception)],
            [
                "provenance.workflows.cutout: must be a SHA-256 digest of 64 lowercase hex digits",
                (
                    "files.../character.yml: key must be a relative path of lowercase names, "
                    "such as layers/mouth/a.svg"
                ),
            ],
        )

    def test_a_manifest_names_a_character_or_a_companion(self) -> None:
        document = {
            "version": 1,
            "animonio": "0.1.0",
            "input": {"recipe": "max"},
            "provenance": {},
            "files": {"character.yml": "0" * 64},
        }
        for character_id in ("max", "companions/rex"):
            with self.subTest(character_id=character_id):
                found = Manifest.model_validate(document | {"character": character_id})
                self.assertEqual(found.character, character_id)
        with self.assertRaises(ValidationError) as raised:
            Manifest.model_validate(document | {"character": "pets/rex"})
        self.assertEqual(
            from_validation_error(raised.exception),
            [Problem("character", "must be a character id, such as max or companions/rex")],
        )

    def test_the_engine_url_pattern_has_its_own_message(self) -> None:
        with self.assertRaises(ValidationError) as raised:
            Engines.model_validate(
                {"engines": {"speech": {"url": "ftp://x", "timeout": 1, "models": {"a": "b"}}}}
            )
        self.assertEqual(
            [str(problem) for problem in from_validation_error(raised.exception)],
            [
                (
                    "engines.speech.url: must be a plain http URL without a query, "
                    "such as http://speech:8000"
                )
            ],
        )

    def test_a_key_problem_says_it_is_about_the_key(self) -> None:
        document = minimal()
        document["voices"]["Narrator"] = document["voices"]["narrator"]
        self.assertEqual(problems(document), [f"voices.Narrator: key {ID_MESSAGE}"])

    def test_element_type_problems_point_at_the_type(self) -> None:
        self.assertEqual(
            problems(with_scene(elements=[{"type": "sound"}, {"text": "a"}])),
            [
                "scenes[0].elements[0].type: must be one of 'character', 'image', 'video', 'text'",
                "scenes[0].elements[1].type: is required",
            ],
        )

    def test_other_problems_keep_the_validator_message(self) -> None:
        document = minimal()
        document["format"]["fps"] = "30"
        self.assertEqual(problems(document), ["format.fps: Input should be a valid integer"])

    def test_model_rules_keep_their_own_message(self) -> None:
        self.assertEqual(
            problems(with_line(speaker="max")),
            ["scenes[0].lines[0]: needs exactly one of speaker or voice"],
        )

    def test_describe_formats_one_error(self) -> None:
        with self.assertRaises(ValidationError) as raised:
            Project.model_validate({"format": {"width": 2, "height": 2, "fps": 0}, "scenes": [1]})
        first, second = raised.exception.errors()
        self.assertEqual(
            describe(first), Problem("format.fps", "Input should be greater than or equal to 1")
        )
        self.assertEqual(describe(second), Problem("scenes[0]", "must be a mapping"))
